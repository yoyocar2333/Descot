"""Read-only evidence checks. Driver, path search, order trials and scoring are disabled."""
import argparse
import gzip
import json
from pathlib import Path
from statistics import median
import time

import mixed as m
from mixed import base, binary, require, read, sha
from ta_cost.verify import verify

check = base.module(m.YESTERDAY/'check.py','simon_reader')
author = base.module(m.AUTHOR/'run.py','author_semantics')


def events(t):
    return {k:v for k,v in t.items() if k not in ('profile','time_profile')}


def logical(folder, case, t):
    program = case['program']
    if folder == m.AUTHOR:
        return author.logical_check(program, t)
    path = m.ROOT / read(folder/'protocol.json')['source']
    ops = program['operations']
    mapping = [dict(original_id=o['id'], lowered_ids=[o['id']]) for o in ops]
    reads = [dict(qubit=o['qubits'][0], clbit=o['clbits'][0]) for o in ops if o['name']=='measure']
    require(sorted(r['qubit'] for r in reads) == sorted(r['clbit'] for r in reads)
            == list(range(program['logical_qubits'])), 'terminal readout coverage')
    proof,_ = check.logical_certificate(path,path,program,t,dict(source_map=mapping,readout_map=reads))
    return proof


def historical(c, t, mode):
    """Execute only recorded launches on the new clock. No new routing choices."""
    router = base.graph.native_router()
    clock = m.MixedClock(c['program'],c['architecture'],c['mapping'],router,mode=mode)
    ids = {sid:i for i,sid in enumerate(clock.source_ids)}
    batches = {}
    for e in t['events']:
        if e['action'] in ('cx','t','tdg'):
            sid = e['source_id']
            s = t['complete_source_events'][sid]
            batches.setdefault(s['start'], []).append((ids[sid],s['qubits'],e['native_path']))
    table = dict(enumerate(c['program']['routing_gates']))
    for f in t['fronts']:
        executable,remaining = router.executable_subset(table)
        while True:
            clock.settle()
            clock.local()
            ready = {i:g for i,g in executable.items() if
                     set(c['program']['operations'][clock.source_ids[i]]['predecessors']) <= clock.done
                     and not set(g).intersection(clock.busy_qubits())}
            clock.demand_supply(ready)
            if clock.now >= f['time']:
                break
            clock.commit()
        require(clock.now == f['time'] and list(ready) == f['source_ready'], 'saved readiness')
        step = batches.pop(clock.now)
        require({i for i,_,_ in step} <= set(f['feasible']) <= ready.keys(), 'saved feasible')
        clock.launch(step)
        clock.commit()
        table = {**{i:table[i] for i in f['feasible'] if i not in {i for i,_,_ in step}},
                 **{i:g for i,g in executable.items() if i not in f['feasible']},**remaining}
    require(not table and not batches, 'saved completeness')
    clock.finish()
    result = clock.record()
    result.update(fronts=t['fronts'],scmr_native_launch_fronts=len(t['fronts']))
    require(events(base.graph.normalized(result)) == events(t), 'saved timeline differs')
    return dict(steps=result['time_step'], mode=mode, events_equal=True, new_routes=0,
                preparations=len(clock.orders), normalized_timeline_sha256=sha(binary(t)))


def archive_checks():
    _,simon = base.frozen(m.YESTERDAY)
    previous = json.loads(gzip.decompress((m.YESTERDAY/'raw.json.gz').read_bytes()))
    result = {'simon_'+k:historical(simon,previous[k+'0']['timeline'],k) for k in m.MODES}
    for layout in ('compact','square_sparse'):
        folder = m.SDG/layout
        _,c = m.case(folder)
        result['sdg_'+layout] = historical(c,read(m.baseline(folder)),'overlap')
    return result


def contention(row, program):
    """Scarcity witness at a launch: more individually feasible deliveries than prepared units."""
    result = []
    for f,pool,step in zip(row['timeline']['fronts'],row['pools'],row['steps'],strict=True):
        state = pool['state']
        feasible = [i for i in f['feasible'] if len(program['routing_gates'][i])==1]
        if not feasible:
            continue
        ready = sorted(int(a) for a,s in state['factories'].items() if s['state']=='ready')
        delivered = {i:path[-1] for i,qs,path in step if len(qs)==1}
        require(delivered.keys() <= set(feasible) and set(delivered.values()) <= set(ready)
                and len(set(delivered.values()))==len(delivered), 'stock reuse')
        first = set()
        for trial in pool['raw_trials']:
            head = f['feasible'][trial['order'][0]]
            if head in feasible:
                require(trial['step'][0][0]==head and trial['step'][0][2][-1] in ready, 'first choice')
                first.add(head)
        ids = program['routed_source_ids']
        result.append(dict(time=f['time'], ready_sites=ready, individually_feasible=[ids[i] for i in feasible],
            selected=[[ids[i],a] for i,a in delivered.items()], tried_first=sorted(ids[i] for i in first),
            shortage=len(feasible)>len(ready), witnessed_shortage=len(first)>len(ready)))
    return result


def inspect_row(name, folder, c, r, p, router):
    t = r['timeline']
    b = r['budget']
    require(b['accepted'] and b['consumed_cpu_seconds'] <= b['limit_cpu_seconds'] == p['cpu_limit_seconds']
            and b['wall_seconds']==r['timing']['compile_wall_s']
            and b['consumed_cpu_seconds']==r['timing']['compile_cpu_s'], 'CPU acceptance')
    require(r['plan_sha256'] == sha(binary(r['steps'])) and
            sha(binary(t['time_profile'])) == p['profiles'][r['mode']], 'plan/profile')
    if r['mode']=='demand':
        require(r['raw_timeline_sha256'] == p['cases'][name]['uncapped_timeline_sha256']
                and t==read(m.baseline(folder)), 'uncapped baseline')
    require(r['tried']==sum(len(x['raw_trials']) for x in r['pools']), 'orders')
    proof = verify(c['program'],c['architecture'],c['mapping'],t)
    trials = check.replay(c,r,router)
    dag = check.certify(t,r['supply'])
    triggers = [x for x in r['supply'] if x['trigger']=='cx_launch']
    for x in triggers:
        sources = [t['complete_source_events'][j] for j in x['parents']]
        require(any(s['name']=='cx' and s['start']==x['time'] for s in sources), 'missing CX trigger')
        require(all(s['name']=='cx' or s['end']<=x['time'] for s in sources), 'unfinished H')
    require(len(dag['inventory']) == len(r['supply']) == len(m.parents(
        c['program'],c['program']['routed_source_ids'])), 'one supply per T')
    return dict(dag=dag, clock=proof, logical=logical(folder,c,t), saved_candidates=trials,
                stock=contention(r,c['program']))


def stats(c, r, proof, slots):
    # Replace the old reader's Simon-specific 22 with the actual verified unit projection.
    values = check.stats(c,r,proof['dag'])
    values.update(scmr_unit_projection_slots=slots, rotation_events=r['timeline']['action_counts'].get('rotate',0),
        ready_triggered=len(r['supply'])-values['cx_triggered'],
        scarce_fronts=sum(x['witnessed_shortage'] for x in proof['stock']),
        within_pool_gate_count_disagreements=sum(max(x['candidates'],key=lambda a:a['gates_routed'])['step']
                                                 !=x['selected'] for x in r['pools']))
    return values


def evaluate(out):
    p = m.frozen(out)
    data = (out/'raw.json.gz').read_bytes()
    logs = [json.loads(x) for x in (out/'journal.jsonl').read_text().splitlines()]
    require(logs[-1]['kind']=='finished' and sha(data)==logs[-1]['raw_sha256'], 'unfinished or modified')
    expected = [(n,k+str(i)) for n in m.CASES for i,pair in enumerate(p['order']) for k in pair]
    for kind in ('start','compiled'):
        require([(x['case'],x['key']) for x in logs if x['kind']==kind]==expected, 'execution order')
    raw = json.loads(gzip.decompress(data))
    router = base.graph.native_router()
    summary = dict(raw_sha256=sha(data), counts=p['counts'], historical=archive_checks(), results={},
                   WTL=[0,0,0], records=[], physical_T=False, split='development')
    saved = {}
    for name,folder in m.CASES.items():
        _,c = m.case(folder)
        ref = m.reference(folder)
        for label in ('original','off'):
            require(all(raw[name][label][k]==ref[k] for k in m.UNIT), 'unit control')
        pair = summary['results'][name] = {}
        saved[name] = {}
        for mode in m.MODES:
            rows = [raw[name][mode+str(i)] for i in range(len(p['order']))]
            for i,r in enumerate(rows):
                require(r['mode']==mode and all(r[k]==rows[0][k] for k in
                    ('timeline','supply','steps','pools','trace','plan_sha256')), 'stability')
                proof = inspect_row(name,folder,c,r,p,router)
                if i == 0:
                    saved[name][mode] = proof
                summary['records'].append(dict(case=name,mode=mode,repeat=i,time_step=proof['dag']['makespan'],
                    candidates=proof['saved_candidates'], **r['timing']))
            values = stats(c,rows[0],proof,len(ref['steps']))
            values['median_seconds'] = {k:median(r['timing'][k] for r in rows)
                for k,v in rows[0]['timing'].items() if v is not None and k!='scorer_calls'}
            pair[mode] = values
        a,b = (raw[name][mode+'0'] for mode in m.MODES)
        if folder==m.ENC:
            require(events(a['timeline'])==events(b['timeline']) and a['pools']==b['pools']
                    and a['supply']==b['supply'], 'negative control changed')
        pair['same_paths'] = a['steps']==b['steps']
        pair['same_ordered_trials'] = [x['raw_trials'] for x in a['pools']]==[x['raw_trials'] for x in b['pools']]
        pair['delta'] = diff = pair['overlap']['time_step']-pair['demand']['time_step']
        summary['WTL'][0 if diff<0 else 1 if diff==0 else 2] += 1
    return summary,saved


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,default=m.HERE)
    parser.add_argument('--publish',action='store_true')
    args = parser.parse_args()
    start = time.perf_counter()
    report,proofs = evaluate(args.out)
    for name,data in [('proof.json.gz',gzip.compress(binary(proofs),mtime=0)),('summary.json',binary(report))]:
        if args.publish:
            m.write(args.out/name,data)
        else:
            require((args.out/name).read_bytes()==data,name)
    print('PASS',report['WTL'],'validation wall s',time.perf_counter()-start)
