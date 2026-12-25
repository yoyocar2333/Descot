"""Independent batch membership and allocator checks plus full replay of native actions."""
from collections import Counter
from functools import partial
import json
import lzma
from pathlib import Path
import sys
from unittest.mock import patch

from online import (ADDER, FREEZE, HERE, PARENT, POLICIES, a, binary, clock, design, h, m,
                    native_job, profile, require, rtl, sha)
import verify_pair as verify
from handoff import vt


def boundaries(row, policy, case):
    """Recover eligible sets, inventory and free sites from the completed source trace."""
    t = row['timeline']
    src = t['complete_source_events']
    ports = case['architecture']['magic_states']
    width = case['architecture']['width']
    pos = dict(case['mapping'])
    children = {i:src[s] for i,s in enumerate(case['program']['routed_source_ids'])
                if src[s]['name'] in ('t','tdg')}
    parents = {i:src[c['predecessors'][0]] for i,c in children.items()}
    takes = {e['owner']:e for e in t['events'] if e['action'] in ('t','tdg')}
    stats = Counter(dict(mid_orders=0,launch=0,ready=0,members=0,mixed_age=0))
    issued = []
    launches = Counter()
    for order in row['supply']:
        u, ids = order['time'],order['requested']
        early = order['trigger']=='cx_launch'
        stats['launch' if early else 'ready'] += 1
        stats['members'] += len(ids)
        require(ids and len(set(ids))==len(ids), 'duplicates')
        mid = False
        for i in ids:
            par = parents[i]
            require(par['start']<=u<=children[i]['start'],'liveness')
            if par['end']>u:
                require(early and par['name']=='cx','premature request')
                mid |= par['start']<u
        stats['mid_orders'] += mid
        if policy in ('batch','fresh'):
            require(not mid,'mid-CX issue')
        if early:
            active = [i for i,c in children.items() if parents[i]['start']<=u<c['start']]
            new = [i for i in active if parents[i]['name']=='cx' and parents[i]['start']==u]
            require(new and ids==(new if policy=='fresh' else active),'batch membership')
            stats['mixed_age'] += len(new)<len(active)
            # Each completed or still-preparing order counts until consumed. A port
            # consumed on this step is empty but remains locked through step end.
            last = {e['magic_factory']: e['start'] for e in sorted(
                    (e for e in takes.values() if e['start']<=u), key=lambda e:e['start'])}
            busy = {f for f,v in issued if v>last.get(f,-1)}
            require(len(active)>len(busy),'surplus')
            free = [f for f in ports if f not in busy and last.get(f,-1)<u]
            index = launches[u]
            launches[u] += 1
            target = pos[children[ids[index]]['qubits'][0]]
            def distance(f):
                return abs(f%width-target%width)+abs(f//width-target//width), f
            require(order['factory']==min(free,key=distance),'port target')
        issued.append((order['factory'],u))
    return dict(stats)


def validate(job, row, case, spans, router, old):
    d,name,board,style,mode = native_job(job)
    if 'error' in row:
        return dict(job=job,time_step=None,error=row['error'],budget=row['budget']), []
    t,timing,budget = row['timeline'],row['timing'],row['budget']
    limit = a.CPU if name==ADDER else 1
    require(budget['accepted'] and budget['limit_cpu_seconds']==limit and
            budget['consumed_cpu_seconds']==timing['compile_cpu_s']<=limit and
            budget['wall_seconds']==timing['compile_wall_s'], 'CPU')
    require(t['time_profile']==profile(job) and row['mode']==mode and t['shots']==t['mu']==0 and
            not t['physical_coded_circuit'] and all(t[k] is None for k in vt.NULLS), 'profile')
    require(sha(vt.audit.reader.producer_bytes(t))==row['raw_timeline_sha256'] and
            sha(binary(row['steps']))==row['plan_sha256'], 'plan hashes')
    if job[-1] in ('demand','overlap'):
        require(all(row[k]==old[k] for k in ('timeline','steps','supply','pools','trace')), 'parent control')
    # Same validation surface as verify_pair.validate, now on a new policy and profile.
    original = vt.corr.validate_slot
    def slot(i, op, e, events, legacy, *args):
        require(legacy==0,'legacy contract')
        return original(i,op,e,events,d,*args)
    with patch.object(vt.corr,'validate_slot',slot):
        geometry = verify.base.complete(t,case,style,spans,name==ADDER)
    with patch.object(a.joint,'Joint',partial(clock,job)):
        checked = vt.audit.replay(case,row,(name,10,100,0,mode),router)
    graph = vt.certify_graph(t,case['program'],row['supply'],mode,d)
    semantics = (dict(outputs=len(case['program']['terminal_readout']),macros=len(spans))
                 if name==ADDER else vt.semantics(name,case,t))
    trials = [p['raw_trials'] for p in row['pools']]
    require(sum(map(len,trials))==row['tried'],'trials')
    vectors, interface = verify.streams(row,case['architecture']['magic_states'],d)
    return dict(job=job,time_step=t['time_step'],timing=timing,geometry=geometry,graph=graph,
                supply=boundaries(row,job[-1],case),launch_fronts=len(row['steps']),
                interface=interface,semantics=semantics,checked=checked,orders=row['tried'],
                plan_sha256=row['plan_sha256'],trial_sha256=sha(binary(trials)),
                profile_sha256=sha(binary(t['time_profile'])),timeline_sha256=row['raw_timeline_sha256'],
                actions_sha256=sha(binary(t['events']))), vectors


def report(path):
    plan = design()
    require(binary(plan)==FREEZE.read_bytes() and m.base.deps()==plan['inherited']['environment'],'freeze')
    cases, spans = h.inputs()
    router = m.base.graph.native_router()
    result = dict(freeze_sha256=rtl.digest(FREEZE),raw_sha256=rtl.digest(path),unit={},
                  clocks=dict.fromkeys(vt.NULLS),held_out=0,new_shots=0,mu=0)
    rows, tests = {}, []
    with lzma.open(PARENT,'rt') as f:
        for _ in range(6):
            next(f)
        refs = {tuple(i['job']):i['row'] for i in map(json.loads,f)}
    with lzma.open(path,'rt') as f:
        require(json.loads(next(f))==dict(freeze_sha256=rtl.digest(FREEZE)), 'header')
        for name,(source,c,ref) in cases.items():
            unit = json.loads(next(f))
            require(unit['name']==name and len(unit['unit'])==2 and
                    all(x[k]==ref[k] for x in unit['unit'] for k in m.UNIT),'off vs original')
            result['unit'][name] = dict(scmr_time_steps=len(ref['steps']),schedule_sha256=ref['schedule_sha256'],
                source_sha256=rtl.digest(source),layout_sha256=sha(binary([c['architecture'],c['mapping']])),
                full_case_sha256=sha(binary(c)))
        for job,item in zip(plan['jobs'],map(json.loads,f),strict=True):
            require(job==item['job'] and tuple(job) not in rows,'order')
            _,name,board,_,arm = job
            case = cases[board if name==ADDER else name][1]
            try:
                record, bus = validate(job,item['row'],case,spans,router,refs.get(tuple(job)))
            except Exception as exc:
                raise RuntimeError(job) from exc
            rows[tuple(job)] = record
            tests.extend(bus)
            print(*job,record['time_step'],record.get('supply'),flush=True)
    result['jobs'] = list(rows.values())
    pairs = []
    for job in rows:
        if job[-1]!='fresh':
            continue
        panel = {k:rows[(*job[:-1],k)] for k in POLICIES}
        steps = {k:v['time_step'] for k,v in panel.items()}
        def verdict(arm):
            x,y = steps['fresh'],steps[arm]
            if None in (x,y):
                return 'incomplete'
            return 'win' if x<y else 'loss' if x>y else 'tie'
        pairs.append(dict(setting=list(job[:-1]),steps=steps,
                          fresh_vs={k:verdict(k) for k in list(POLICIES)[:-1]}))
    result['pairs'] = pairs
    print(pairs, flush=True)
    result['bridge'],wall = verify.simulate(tests)
    return result,wall


if __name__=='__main__':
    result,wall = report(HERE/'raw.jsonl.xz')
    file = HERE/'summary.json'
    if sys.argv[1:]==['publish']:
        m.write(file,binary(dict(result,replay_wall=wall)))
    else:
        old = m.read(file)
        old.pop('replay_wall')
        require(binary(old)==binary(result),'result drift')
    print(result['bridge'],wall)
