"""Joint model, 28 frozen assignments. Reuse native data and the existing bridge."""
import argparse
from collections import Counter
import json
import lzma
from pathlib import Path
from time import perf_counter, process_time

from boundary import HERE, MAX_NODES, RULES, contacts, middle, require, rt, solve, validate_members
from capture import binary, m, rtl, sha
import check24
import experiment24 as prev
import paired

c = rt.c
FREEZE = HERE/'freeze.json'
CPU = 1.0
MAX_STEPS = 10000


def design():
    p = prev.design()
    files = [HERE/f for f in ('experiment25.py','boundary.py','test_boundary.py')]
    files += [rt.HERE/f for f in ('freeze.json','summary.json','raw.jsonl.xz','check24.py')]
    return dict(base='6a81140fc8aa919289c11b49f83271f0c93feef2',
        sha256={str(f.relative_to(m.ROOT)):rtl.digest(f) for f in files},
        parent='12/24 freeze checked recursively with all pinned plans, code and dependencies',
        jobs=p['jobs'],native_seed=p['native_seed'],native_budget=p['native_budget'],
        scope='All 28 existing development assignments, offline only. Preserve trial, position, '
              'tile order, requests, inventory, feedback lane and protocol offsets. No reward '
              'change, new search, cap, added resource, extra register or physical calibration.',
        rule='For every listed direct CX parent, issue exactly at its start or at/after its end. '
             'H complete. All existing data dependencies retained. No restriction after completion.',
        compare='Replay 12/24 launch and finish. From the same launch graph, defer always waits '
                'out the earliest mid-CX conflict. Boundary also explores moving CX to synchronize. '
                'Depth first, sync first, first optimum retained, alternating arm order per job.',
        metrics='Full makespan, W/T/L vs launch, finish and defer per fixed assignment, '
                'inventory, idle, peak, timing and tree proof. No inference across families.',
        validation='Full parent checks, four deterministic signs per schedule, instrumented RTL '
                   'and generic netlist. Share replay only for identical vectors and bindings '
                   'within a job. Keep both complete timelines. Stop on integrity mismatch.',
        limits='One pass per arm. CPU includes graph, solution and materialization, excludes '
               'validation and controller replay. Retain budget misses. No rerun to rescue.',
        cpu_per_arm_s=CPU,max_nodes=MAX_NODES,max_steps=MAX_STEPS,
        native_compiles=0,new_shots=0,mu=0,held_out=0)


def project(old,row,case,spans,base,rule):
    job = old['job']
    wall,cpu = perf_counter(),process_time()
    ref,dur,edges,actor,orders,signature = rt.graph(job,row,case,spans)
    edges = rt.release(edges,row['timeline']['complete_source_events'],'launch')
    built = perf_counter()
    try:
        root,start,arcs,tree = solve(dur,edges,rule,deadline=cpu+CPU)
    except TimeoutError as exc:
        return dict(error=str(exc)),None,[],dict(cpu_s=process_time()-cpu,wall_s=perf_counter()-wall)
    solved = perf_counter()
    end = max(start[k]+d for k,d in dur.items())
    delta = {k:start[k]-ref[k] for k in ref}
    if end>MAX_STEPS:
        return dict(error='horizon'),None,[],dict(cpu_s=process_time()-cpu,wall_s=perf_counter()-wall)
    new = rt.materialize(row,actor,delta,end,rule)
    t = new['timeline']
    t['time_profile']['magic_supply'] = ('Registered stock. For each requested CX parent, '
        'order at launch or after completion inclusive. H must finish. Offline '+rule+'.')
    t['time_profile']['helper'] = 'Fixed original correction helper and ordering, padded S/Sdg.'
    done = perf_counter()
    timing = dict(cpu_s=process_time()-cpu,wall_s=done-wall,graph_s=built-wall,
                  solve_s=solved-built,materialize_s=done-solved)
    if timing['cpu_s']>CPU:
        return dict(error='CPU'),None,[],timing

    require(sha(binary(edges))==base['launch']['graph_sha256'] and
            sha(binary(rt.certificate(root,edges,dur)))==base['launch']['critical_chain_sha256'],
            'launch mismatch')
    pairs = contacts(edges,dur)
    validate_members(new,case['program']['routed_source_ids'],pairs)
    proof = rt.certificate(start,edges+arcs,dur)
    geo,leads,held,bindings,vectors = rt.check_plan(job,row,new,case,spans,orders,
                                                   c.channel_map(row['timeline']),'launch')
    require(leads[1]==0 and check24.invariant(t)==check24.invariant(row['timeline']), 'assignment')
    mid = [[u,v,root[u],root[v],start[u],start[v]] for u,v in middle(pairs,root)]
    rec = dict(job=job,rule=rule,delta=delta,edges=edges+arcs,proof=proof,bindings=bindings,
               extra_arcs=arcs,tree=tree,original_mid=mid,**new)
    note = dict(time_step=end,geometry=geo,inventory_wait=held,order_lead_0_1_2=leads,
                mid_pairs_before=len(mid),mid_orders_before=len({r[1] for r in mid}),
                cx_pairs=len(pairs),shifted_from_launch=sum(root[k]!=start[k] for k in root),
                selected=dict(Counter(e[-1] for e in arcs)),nodes=len(tree),
                profile_sha256=sha(binary(t['time_profile'])),timeline_sha256=sha(binary(t)),
                graph_sha256=sha(binary(edges+arcs)),tree_sha256=sha(binary(tree)),
                assignment_sha256=signature)
    timing['validation_s'] = perf_counter()-done
    return note,rec,vectors,timing


def analyze():
    rows,ledger,tests,times = [],[],[],[]
    prior = m.read(rt.HERE/'summary.json')
    for i, ((old,row,case,spans),base) in enumerate(zip(c.read_inputs(),prior['jobs'],strict=True)):
        job = old['job']
        require(all(base[k]==old[k] for k in ('job','plan_sha256','trial_sha256','timeline_sha256',
                                              'timing','time_step','profile_sha256')), 'parent')
        info = {k:v for k,v in base.items() if k not in ('saved','verdict')}
        shared = None
        for rule in (RULES if i%2==0 else RULES[::-1]):
            note,rec,vectors,timing = project(old,row,case,spans,base,rule)
            times.append(dict(job=job,rule=rule,**timing))
            info[rule] = note
            if rec:
                key = vectors,rec['bindings']
                if shared!=key:
                    shared = key
                    tests.append(vectors)
                rec['bus_group'] = len(tests)-1
                ledger.append(rec)
        info['vs'] = {}
        if all('time_step' in info[r] for r in RULES):
            z = info['boundary']['time_step']
            require(base['launch']['time_step']<=z<=info['defer']['time_step']
                    <=base['finish']['time_step'], 'containment')
            for control in ('finish','launch','defer'):
                diff = info[control]['time_step']-z
                info['vs'][control] = 'win' if diff>0 else 'loss' if diff<0 else 'tie'
        rows.append(info)
        print(job, [info[r].get('time_step',info[r].get('error')) for r in
                    ('finish','launch','defer','boundary')],flush=True)
    require(len(rows)==28 and all(len(group)==4 for group in tests), 'coverage')
    return rows,ledger,tests,times


def run(out,saved):
    require(FREEZE.read_bytes()==binary(design()) and prev.FREEZE.read_bytes()==binary(prev.design())
            and (c.HERE/'freeze.json').read_bytes()==binary(c.design()),'freeze')
    m.base.WORK = paired.WORK
    m.base.rig()
    t0 = perf_counter()
    rows,ledger,groups,times = analyze()
    elapsed = perf_counter()-t0
    vectors = [v for group in groups for v in group]
    if saved:
        published = m.read(HERE/'summary.json')
        bridge = published['bridge']
        data = lzma.decompress((HERE/'bus.txt.xz').read_bytes())
        require(sha(data)==published['bus_sha256'],'bus')
        replay = {}
    else:
        t0 = perf_counter()
        data = c.capture(vectors)
        monitor = perf_counter()-t0
        bridge,replay = c.parent.simulate(vectors)
        replay['monitor_s'] = monitor
    lines = data.splitlines()
    require(sha(b''.join(r.split()[0]+b'\n' for r in lines))==bridge['output_sha256'],'bus output')
    cursor = 0
    for i,group in enumerate(groups):
        n = sum(len(v[1]) for v in group)
        for rec in (r for r in ledger if r['bus_group']==i):
            stream = iter(lines[cursor:cursor+n])
            stamps = [c.timestamps(stream,v,rec['bindings'],False) for v in group]
            require(all(x==stamps[0] for x in stamps) and next(stream,None) is None,'stamps')
            rec['stamps'] = stamps[0]
        cursor += n
    require(cursor==len(lines)==bridge['boundaries'],'bus coverage')
    raw = b''.join(json.dumps(r,separators=(',',':')).encode()+b'\n' for r in ledger)
    src = m.read(c.SUMMARY)
    totals = {r:dict(Counter(j['vs'].get(r,'incomplete') for j in rows))
              for r in ('finish','launch','defer')}
    result = dict(freeze_sha256=rtl.digest(FREEZE),jobs=rows,vs=totals,source_and_layout=src['unit'],
        clocks=src['clocks'],unit='Joint model step',new_native_compiles=0,bridge=bridge,
        bus_sha256=sha(data),raw_sha256=sha(raw),stamp_columns=c.STAMPS,projections=len(ledger),
        injections=sum(len(r['bindings']) for r in ledger),mu=0,held_out=0,new_shots=0)
    artifacts = {'bus.txt.xz':data,'raw.jsonl.xz':raw}
    if out:
        out.mkdir(exist_ok=True)
        for name,payload in artifacts.items():
            with lzma.open(out/name,'xb') as f:
                f.write(payload)
        result['analysis_timing'] = dict(projections=times,analysis_inclusive_s=elapsed,**replay)
        m.write(out/'summary.json',binary(result))
    else:
        reported = m.read(HERE/'summary.json')
        reported.pop('analysis_timing')
        require(binary(reported)==binary(result),'summary')
        for name,payload in artifacts.items():
            require(lzma.decompress((HERE/name).read_bytes())==payload,name)
    print(totals,len(ledger),result['injections'],bridge['boundaries'],replay)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    args = parser.add_mutually_exclusive_group()
    args.add_argument('--freeze',action='store_true')
    args.add_argument('--publish',type=Path)
    args.add_argument('--saved-bus',action='store_true')
    options = parser.parse_args()
    if options.freeze:
        m.write(FREEZE,binary(design()))
    else:
        run(options.publish,options.saved_bus)
