"""Read-only qualification of the full transfer panel. Never search for another route."""
from collections import Counter
import json
import lzma
from pathlib import Path
from statistics import median
import sys
from unittest.mock import patch

from transfer import (Clock, FROZEN, HERE, NAMES, RAW, SIMON, a, binary, inputs, m, plan,
                      profile, require, sha)
import verify_correction as corr

audit = corr.v.previous
MAGIC = ('t','tdg')
NULLS = ('ls_tau','h_layers','template_blocks_z','qec_rounds','stim_ticks','nanoseconds',
         'ideal_hash','noisy_hash','dem_hash')


def certify_graph(t, program, requests, mode, delay):
    """Precedences for an observed policy. No recorded start or Commit as an anchor."""
    nodes, edges, stock, last = {}, [], {}, {}
    src = t['complete_source_events']

    def link(u, v, kind, lag=None):
        edges.append(dict(kind=kind, lag=nodes[u]['duration'] if lag is None else lag,
                          **{'from':u, 'to':v}))

    for e in t['events']:
        k, action = e['owner'], e['action']
        if action in ('initialize','release','commit'):
            continue
        nodes[k] = dict(action=action, start=e['start'], duration=e['end']-e['start'])
        if action == 'prepare_magic':
            stock[e['factory']] = k
        if action in MAGIC:
            link(stock.pop(e['magic_factory']), k, 'consume')
            result = f"result:{e['source_id']}"
            nodes[result] = dict(action='controller', start=e['end'], duration=delay)
            link(k, result, 'measure')
        if 'parent' in e:
            i = e['parent']
            link(f'result:{i}', k, 'feedback')
            if action == 'z':
                link(f'correction:{i}', k, 'frame')
        if e['end']>e['start']:
            for tile in e['tiles']:
                if tile in last:
                    link(last[tile], k, 'tile')
                last[tile] = k
    for s in src:
        for i in s['predecessors']:
            owner = 'frame' if src[i]['name'] in MAGIC else 'source'
            link(f'{owner}:{i}', f"source:{s['source_id']}", 'source')
    for r in requests:
        early = r['trigger']=='cx_launch'
        now = r['time']
        require(r['requested'] and (r['trigger']=='ready' or early and mode=='overlap'), 'trigger')
        witnesses = []
        for rid in r['requested']:
            child = src[program['routed_source_ids'][rid]]
            i, = child['predecessors']
            p = src[i]
            require(child['name'] in MAGIC and p['name'] in ('h','cx'), 'supply parent')
            # A burst can contain both H and CX children. A zero-lag edge
            # is legal only for an already launched CX, never a future H.
            at_launch = early and p['name']=='cx'
            release = p['start'] if at_launch else p['end']
            require(release<=now<=child['start'], 'noncausal request')
            if at_launch and release==now:
                witnesses.append(i)
            link(f'source:{i}',r['owner'],r['trigger'],0 if at_launch else None)
        require(not early or witnesses, 'missing CX launch')
    proof = m.base.graph.longest(nodes, edges)
    gaps = {k:n['start']-proof['starts'][k] for k,n in nodes.items() if n['start']!=proof['starts'][k]}
    require(not stock and not gaps and proof['makespan']==t['time_step'], f'event graph {gaps}')
    chain = Counter()
    for edge in proof['critical_edges']:
        chain[nodes[edge['from']]['action']] += edge['lag']
    chain[nodes[proof['terminal_node']]['action']] += proof['terminal_duration']
    require(sum(chain.values())==proof['makespan'], 'chain')
    return dict(actors=len(nodes), edges=len(edges), makespan=proof['makespan'],
                graph_sha256=sha(binary([nodes,edges])), critical_steps=dict(chain),
                critical_chain_sha256=sha(binary(proof['critical_edges'])))


def check_tiles(t, case, d):
    """Reconstruct orientation, contacts, correction occupancy and idle from source order."""
    prog, pos, board = case['program'], dict(case['mapping']), case['architecture']
    sites, w = set(board['magic_states']), board['width']
    require(set(pos)==set(range(prog['logical_qubits'])) and len(set(pos.values()))==len(pos)
            and set(pos.values())<=set(board['alg_qubits']) and not sites.intersection(pos.values()),'layout')
    empty = set(range(board['height']*w))-sites-set(pos.values())
    horizon = t['time_step']
    events, space = corr.footprints(t,pos,sites)
    src = t['complete_source_events']
    require(max(s['end'] for s in src)==horizon,'last source end')
    adj = audit.grid.adjacent
    ori, busy = dict.fromkeys(pos,0), {q:set() for q in pos}
    stats, measured, helpers = Counter(), Counter(), Counter()
    for i,(s,op) in enumerate(zip(src,prog['operations'],strict=True)):
        e = events[f'source:{i}']
        k, qs = op['name'], op['qubits']
        require(s['source_id']==e['source_id']==op['id']==i and k==e['action']
                and all(op[f]==s[f] for f in ('name','qubits','clbits','predecessors'))
                and all(src[p]['end']<=s['start'] for p in s['predecessors'])
                and s['start']==e['start'] and e['end']==e['start']+m.PROFILE['costs'][k], 'source order')
        end, q = e['end'], qs[0]
        for wire in qs:
            busy[wire].update(range(e['start'],end))
        if k in (*MAGIC,'cx'):
            path = e['native_path']
            middle = path if k=='cx' else path[:-1]
            port = set(adj(pos[q],w,ori[q]==0))
            require(middle and set(middle)<=empty and path[0] in port and len(set(path))==len(path)
                    and all(y in adj(x,w,None) for x,y in zip(path,path[1:]))
                    and set(e['tiles'])==set(path)|{pos[x] for x in qs}, 'corridor')
            full = [pos[q],*path]
            if k=='cx':
                full.append(pos[qs[1]])
                require(path[-1] in adj(full[-1],w,ori[qs[1]]==1),'target X')
            else:
                require(path[-1]==e['magic_factory'] and path[-1] in sites
                        and path[-2] in adj(path[-1],w,False), 'factory Z')
                slot = corr.validate_slot(i,op,e,events,d,pos[q],empty,port)
                measured[e['end']] += 1
                helpers[slot['start']] += 1
                busy[q].add(slot['start'])
                end = slot['end']
                stats['helper_wait'] += slot['start']-slot['available']
                stats['feedback_slots'] += 1
            group = 'cx' if k=='cx' else 'joint'
            stats[group+'_middle'] += len(middle)
            stats[group+'_bends'] += sum(y-x!=z-y for x,y,z in zip(full,full[1:],full[2:]))
        else:
            require(e['orientation_before']=={str(x):ori[x] for x in qs}, 'orientation in')
            if k=='h':
                ori[q] ^= 1
            require(e['clbits']==op['clbits'] and set(e['tiles'])=={pos[x] for x in qs}
                    and e['orientation_after']=={str(x):ori[x] for x in qs}, 'local action')
        require(s['end']==end,'early release')
    require(len(t['data_lifetimes'])==len(pos) and len(t['factory_tiles_live'])==len(sites)
            and {r['tile'] for r in t['factory_tiles_live'] if r['start']==0 and r['end']==horizon}==sites,
            'lifetimes')
    for q,life in enumerate(t['data_lifetimes']):
        idle = sorted(set(range(horizon))-busy[q])
        require(life==dict(qubit=q,start=0,end=horizon,initial_tile=pos[q],final_tile=pos[q],
                           busy_steps=sorted(busy[q]),protected_idle_steps=idle),'idle')
        stats['idle_if_all_correct'] += len(idle)
    stats['idle_if_all_pad'] = stats['idle_if_all_correct']+stats['feedback_slots']
    require(len(events)==len(src)+2*len(pos)+3*stats['feedback_slots'],'unexpected actor')
    return dict(peak_result_pairs=max(measured.values()), peak_helper_slots=max(helpers.values()),
                **space, **stats)


def semantics(name, case, t):
    if name == SIMON:
        _,meta = m.base.lower(m.base.SRC)
        cert,_ = audit.v.check.logical_certificate(m.base.SRC,m.base.CCX/'lowered.qasm',
                                                 case['program'],t,meta)
        require(len(cert['macro_events'])==24 and len(cert['full_output_povm_effects'])==64, 'Simon')
    elif name == '3_17_13':
        # The two conditional internal corrections were checked as part of
        # each instrument. Count the logical T once in the unitary audit.
        source = [e for e in t['events'] if 'source_id' in e]
        cert = audit.v.logical(m.AUTHOR,case,dict(t,events=source))
        require(len(cert['spectator_qubits'])==13,'spectators')
        return dict(operator_error=cert['max_error'],spectators=cert['spectator_qubits'],outputs=0,
                    logical_sha256=cert['source_logical_matrix_sha256'])
    else:
        cert = audit.v.logical(m.ENC,case,t)
        require(len(cert['full_output_povm_effects'])==32,'encoder')
    return dict(operator_error=cert['scheduled_operator_error'],spectators=cert['spectator_qubits'],
                outputs=cert['classical_outputs'],logical_sha256=cert['original_matrix_sha256'],
                measurement_effects=len(cert['full_output_povm_effects']),
                max_effect_error=max(x['max_error'] for x in cert['full_output_povm_effects']))


def verify_row(job,row,case,router):
    name,d,rep,mode = job
    if 'error' in row:
        require(row['time_step'] is None,'partial')
        return dict(job=job,error=row['error'],time_step=None,budget=row['budget'])
    t, cost, timing = row['timeline'],row['budget'],row['timing']
    require(cost['accepted'] and cost['limit_cpu_seconds']==1 and
            timing['compile_cpu_s']==cost['consumed_cpu_seconds']<=1 and
            cost['wall_seconds']==timing['compile_wall_s'], 'CPU')
    require(row['mode']==mode and t['time_profile']==profile(mode,d)
            and all(t[k] is None for k in NULLS) and t['shots']==t['mu']==0 and
            not t['physical_coded_circuit'], 'profile')
    tiles = check_tiles(t,case,d)
    pairs = audit.inventory(row,10,100,0)
    require(len(pairs)==tiles['feedback_slots'] and
            sha(audit.reader.producer_bytes(t))==row['raw_timeline_sha256'] and
            sha(binary(row['steps']))==row['plan_sha256'], 'hashes and inventory')
    graph = certify_graph(t,case['program'],row['supply'],mode,d)
    def clock(*args,mode,**kwargs):
        return Clock(*args,mode=mode,delay=d)
    with patch.object(a.joint,'Joint',clock):
        checked = audit.replay(case,row,(name,10,100,0,mode),router)
    trials = [p['raw_trials'] for p in row['pools']]
    require(sum(map(len,trials))==row['tried'],'trials')
    accounted = sum(timing[key] for key in ('clock_lowering_including_probes_s',
                    'routing_excluding_clock_scorer_observer_s','scorer_inclusive_seconds',
                    'pool_observer_seconds','frontend_s','setup_and_ledger_residual_s'))
    require(abs(accounted-timing['compile_wall_s'])<1e-9, 'wall clock accounting')
    return dict(job=job,time_step=t['time_step'],timing=timing,graph=graph,
                semantics=semantics(name,case,t),checked=checked,orders=row['tried'],
                pool_content_sha256=sha(binary(trials)),plan_sha256=row['plan_sha256'],
                timeline_sha256=row['raw_timeline_sha256'],profile_sha256=sha(binary(t['time_profile'])),
                held=sum(e['take']-e['ready'] for e in pairs),
                cx_triggered=sum(x['trigger']=='cx_launch' for x in row['supply']),**tiles)


def evaluate(raw):
    p = plan()
    require(binary(p)==FROZEN.read_bytes(),'protocol')
    result = dict(raw_sha256=sha(raw.read_bytes()),freeze_sha256=sha(binary(p)),
                  verifier_sha256=sha(Path(__file__).read_bytes()),instrument_errors=audit.injection(),
                  clocks=dict.fromkeys(NULLS),units={},jobs=[],pairs=[],mu=0,new_shots=0)
    router = m.base.graph.native_router()
    cases, groups, matched = {}, {}, {}
    with lzma.open(raw,'rt') as stream:
        require(json.loads(next(stream))==dict(freeze_sha256=result['freeze_sha256']),'header')
        for name in NAMES:
            header = json.loads(next(stream))
            _,case,ref = inputs(name)
            require(header['name']==name and header['case']==case and len(header['unit'])==2
                    and all(x[k]==ref[k] for x in header['unit'] for k in m.UNIT),'unit')
            cases[name] = case
            result['units'][name] = dict(scmr_routing_time_steps=len(ref['steps']),
                schedule_sha256=ref['schedule_sha256'],source_h=case['program']['operation_counts']['h'])
        for job,line in zip(p['jobs'],stream,strict=True):
            item = json.loads(line)
            require(job==item['job'],'frozen order')
            row = item['row']
            out = verify_row(job,row,cases[job[0]],router)
            result['jobs'].append(out)
            name,d,rep,mode = job
            groups.setdefault((name,d,mode),[]).append(out)
            if 'error' not in row:
                matched[name,d,rep,mode] = audit.v.events(row['timeline'])
    for d in sorted({j[1] for j in p['jobs']}):
        counts = Counter(dict(win=0,tie=0,loss=0,incomplete=0))
        for name in NAMES:
            pair = [groups[name,d,mode] for mode in m.MODES]
            if any(x['time_step'] is None for runs in pair for x in runs):
                counts['incomplete'] += 1
                result['pairs'].append(dict(name=name,delay=d,verdict='incomplete'))
                continue
            for runs in pair:
                require(len({(x['timeline_sha256'],x['plan_sha256'],x['pool_content_sha256'])
                             for x in runs})==1,'repeat mismatch')
            left,right = [runs[0] for runs in pair]
            if name=='qec_en_n5':
                require(not right['cx_triggered'] and all(
                    matched[name,d,i,'demand']==matched[name,d,i,'overlap'] for i in range(len(pair[0]))),
                    'H-only control changed')
            delta = right['time_step']-left['time_step']
            verdict = 'win' if delta<0 else 'loss' if delta>0 else 'tie'
            counts[verdict] += 1
            result['pairs'].append(dict(name=name,delay=d,verdict=verdict,delta=delta,
                steps=[x['time_step'] for x in (left,right)],
                compile_wall_median_ms=[median(x['timing']['compile_wall_s'] for x in runs)*1000 for runs in pair],
                same_selected_paths=left['plan_sha256']==right['plan_sha256'],
                same_ordered_trials=left['pool_content_sha256']==right['pool_content_sha256']))
        result.setdefault('by_delay',{})[str(d)] = dict(counts)
    return result


if __name__=='__main__':
    path = Path(sys.argv[1]) if len(sys.argv)>1 else RAW
    result = evaluate(path)
    if len(sys.argv)==3:
        m.write(Path(sys.argv[2]),binary(result))
    elif path==RAW:
        require(binary(result)==(HERE/'summary.json').read_bytes(),'published result')
    for row in result['pairs']:
        print(row)
