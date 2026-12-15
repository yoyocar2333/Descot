"""Read-only verification. Uses the saved paths, never calls the routing search."""
from collections import Counter, defaultdict
from math import ceil
from statistics import mean, median
from itertools import zip_longest
import json
import lzma
import sys
from pathlib import Path
import numpy as np
import joint as j
from joint import HERE, m, sha, binary, require
import validate as v
import reader
import connectivity as grid


def injection():
    # Operator on an arbitrary input, independently conditioned on ZZ and destructive X.
    I, Z = np.eye(2), np.diag([1,-1])
    A = np.array([1,np.exp(1j*np.pi/4)])/np.sqrt(2)
    errors = []
    for sign in (1,-1):
        resource = A if sign==1 else A[::-1]  # X for T dagger
        target = np.diag([1,np.exp(sign*1j*np.pi/4)])
        for parity in (0,1):
            P = (np.eye(4)+(-1)**parity*np.kron(Z,Z))/2
            for x in (0,1):
                bra = np.array([1,(-1)**x])/np.sqrt(2)
                K = np.kron(I,bra) @ P @ np.kron(I,resource[:,None])
                corrected = np.diag([1,(-1)**x*(sign*1j)**parity]) @ K
                errors.append(float(max(abs(abs(corrected[0,0])-.5),
                                    np.max(abs(corrected-corrected[0,0]*target)))))
    require(max(errors)<1e-12, 'corrected instrument')
    return errors


def inventory(row, tau, pct, tape):
    t = row['timeline']
    orders = {o['owner']:o for o in row['supply']}
    attempts, vacant_at = Counter(), Counter()
    ready, retry, pairs = {},{},[]
    for e in t['events']:
        u = e['start']
        if e['action']=='prepare_magic':
            f = e['factory']
            require(f not in ready and vacant_at[f]<=u and e['end']==u+tau
                    and e['tiles']==[f], 'site overlap or period')
            if f in retry:
                require(retry.pop(f)==u,'retry gap')
            else:
                o = orders.pop(e['owner'])
                require(o['time']==u and o['factory']==f, 'order')
            attempts[f] += 1
            require(e['attempt']==attempts[f] and
                    e['success']==j.accepted(tape,f,attempts[f],pct), 'outcome')
            vacant_at[f] = e['end']
            (ready if e['success'] else retry)[f] = e['end']
        if e['action'] in ('t','tdg'):
            f = e['magic_factory']
            require(f in ready and ready[f]<=u and e['magic_consumed'], 'unavailable magic')
            pairs.append(dict(factory=f,ready=ready.pop(f),take=u))
            vacant_at[f] = u+1
    require(not (orders or retry or ready) and len(row['supply'])==len(pairs), 'inventory balance')
    return pairs


def check(c,row,job):
    name,tau,pct,tape,mode = job
    t = row['timeline']
    require(row['mode']==mode and row['budget']['accepted'] and row['timing']['compile_cpu_s']<=1,'CPU')
    require(t['time_profile']==j.profile(tau,pct,mode) and not t['physical_coded_circuit'],'model')
    pairs = inventory(row,tau,pct,tape)
    src, ops = t['complete_source_events'], c['program']['operations']
    pos = dict(c['mapping'])
    board = c['architecture']
    w = board['width']
    sites = set(board['magic_states'])
    empty = set(range(w*board['height']))-sites-set(pos.values())
    horizon = t['time_step']
    actual, leases = {}, {}
    for e in t['events']:
        if 'source_id' in e:
            require(e['source_id'] not in actual,'duplicate')
            actual[e['source_id']] = e
        if e['action']!='commit':
            for u in range(e['start'],e['end']):
                for tile in e['tiles']:
                    require((u,tile) not in leases,'tile collision')
                    leases[u,tile] = e['owner']
    reserved = {}
    for lease in t['reservations']:
        for u in range(lease['start'],lease['end']):
            for tile in lease['tiles']:
                require((u,tile) not in reserved,'duplicate lease')
                reserved[u,tile] = lease['owner']
    require(reserved==leases and all(f in sites for f in (a['factory'] for a in pairs)), 'footprint')
    require(len(actual)==len(src)==len(ops) and horizon==max(e['end'] for e in src),'complete')
    require([e['start'] for e in t['events'] if e['action']=='commit']==list(range(horizon)), 'clock')
    for i,(s,o) in enumerate(zip(src,ops)):
        e = actual[i]
        a,b,k,qs = s['start'],s['end'],o['name'],o['qubits']
        require(s['source_id']==i and all(s[z]==o[z] for z in ('name','qubits','clbits','predecessors'))
                and (e['action'],e['start'],e['end'])==(k,a,b) and b-a==m.PROFILE['costs'][k]
                and all(src[p]['end']<=a for p in o['predecessors']), 'source DAG')
        if k in ('t','tdg'):
            require(e['correction']==('S' if k=='t' else 'Sdg'),'correction')
    require(len(t['data_lifetimes'])==len(pos),'lifetimes')
    for q,life in enumerate(t['data_lifetimes']):
        busy = {u for s in src if q in s['qubits'] for u in range(s['start'],s['end'])}
        require(life==dict(qubit=q,start=0,end=horizon,initial_tile=pos[q],final_tile=pos[q],
                busy_steps=sorted(busy),protected_idle_steps=sorted(set(range(horizon))-busy)), 'idle')
    require({a['tile'] for a in t['factory_tiles_live'] if a['start']==0 and a['end']==horizon}==sites,'sites')
    info = grid.inspect(c,row,{'dag':{'inventory':pairs}})
    ids = c['program']['routed_source_ids']
    for step,front,pool in zip(row['steps'],t['fronts'],row['pools'],strict=True):
        u = front['time']
        require(step==pool['selected'] and step in [r['step'] for r in pool['raw_trials']], 'trial')
        for rid,qs,path in step:
            s,e = src[ids[rid]],actual[ids[rid]]
            magic = len(qs)==1
            corridor = path[:-1] if magic else path
            require(s['start']==u and qs==s['qubits'] and path==e['native_path'] and corridor
                    and set(corridor)<=empty and len(set(path))==len(path)
                    and set(e['tiles'])==set(path)|{pos[q] for q in qs},'path footprint')
            vertical = lambda q: not front['orientations'][str(q)]
            require(path[0] in grid.adjacent(pos[qs[0]],w,vertical(qs[0]))
                    and all(b in grid.adjacent(a,w,None) for a,b in zip(path,path[1:])), 'data Z or route')
            if magic:
                require(path[-1]==e['magic_factory'] and path[-2] in grid.adjacent(path[-1],w,False),'output Z')
            else:
                require(path[-1] in grid.adjacent(pos[qs[1]],w,not vertical(qs[1])),'target X')
    require(sha(reader.producer_bytes(t))==row['raw_timeline_sha256'] and
            sha(binary(row['steps']))==row['plan_sha256'],'hash')
    v.logical(m.CASES[name],c,t)
    return dict(steps=horizon,ms=1000*row['timing']['compile_wall_s'],attempts=t['action_counts']['prepare_magic'],
                holds=sum(p['take']-p['ready'] for p in pairs),probes=info['checked_probes'])


def replay(c,row,job,router):
    """Reconstruct causal requests and recheck all tried paths, without invoking search."""
    _,tau,pct,tape,mode = job
    clock = j.Joint(c['program'],c['architecture'],c['mapping'],router,
                    tau=tau,pct=pct,tape=tape,mode=mode)
    table = dict(enumerate(c['program']['routing_gates']))
    crit = router.build_crit_dict_fast(list(table.values()))
    checked = 0
    for front,pool,step in zip(row['timeline']['fronts'],row['pools'],row['steps'],strict=True):
        executable,remaining = router.executable_subset(table)
        while True:
            clock.settle()
            clock.local()
            ready = {i:g for i,g in executable.items() if
                     set(c['program']['operations'][clock.source_ids[i]]['predecessors'])<=clock.done
                     and not set(g).intersection(clock.busy_qubits())}
            clock.demand_supply(ready)
            if clock.now>=front['time']:
                break
            clock.commit()
        require(clock.now==front['time']==pool['time_step'] and
                m.prev.state(clock,table)==pool['state'] and list(ready)==front['source_ready'],'observed state')
        feasible = front['feasible']
        unique = []
        for r in pool['raw_trials']:
            require(sorted(r['order'])==list(range(len(feasible))) and r['step'],'order')
            if r['step'] in unique:
                continue
            unique.append(r['step'])
            checked += 1
            used,qubits = set(),set()
            for i,qs,path in r['step']:
                require(i in feasible and table[i]==qs and not qubits.intersection(qs)
                        and not used.intersection(path) and len(set(path))==len(path),'trial conflict')
                require(path[0] in clock.ports(qs[0],'Z') and
                        all(b in clock.neighbors(a) for a,b in zip(path,path[1:])), 'trial geometry')
                if len(qs)==1:
                    require(clock.factories[path[-1]]['state']=='ready'
                            and path[-2] in clock.neighbors(path[-1],0),'trial stock')
                    corridor = path[:-1]
                else:
                    require(path[-1] in clock.ports(qs[1],'X'),'trial X')
                    corridor = path
                require(all(clock.free(a,clock.now,clock.now+len(qs),'trial') for a in corridor),'trial lease')
                used.update(path)
                qubits.update(qs)
        require(sha(binary(unique))==pool['pool_sha256'] and len(pool['raw_trials'])==pool['orders_tried']
                and max(unique,key=lambda s:sum(crit[i] for i,_,_ in s))==step,'native winner')
        clock.launch(step)
        clock.commit()
        table = {**{i:table[i] for i in feasible if i not in {x[0] for x in step}},
                 **{i:g for i,g in executable.items() if i not in feasible}, **remaining}
    clock.finish()
    t = clock.record()
    t.update(fronts=row['timeline']['fronts'],scmr_native_launch_fronts=len(row['steps']))
    require(not table and clock.orders==row['supply'] and m.base.graph.normalized(t)==row['timeline'],'replay')
    return checked


def evaluate(raw):
    router = m.base.graph.native_router()
    candidates = 0
    m.frozen(m.HERE)
    require(binary(j.plan())==(HERE/'freeze.json').read_bytes(),'freeze')
    cases = {n:m.case(f)[1] for n,f in m.CASES.items()}
    groups = defaultdict(lambda:defaultdict(dict))
    with lzma.open(raw,'rt') as stream:
        controls = json.loads(next(stream))
        for name,folder in m.CASES.items():
            for mode in ('original','off'):
                require(all(controls[name+'_'+mode][k]==m.reference(folder)[k] for k in m.UNIT),'unit')
        for line,job in zip_longest(stream,j.jobs()):
            data = json.loads(line)
            require(data['job']==list(job),'job order')
            name,tau,pct,tape,mode = job
            groups[f'{name}/{tau}/{pct}'][mode][tape] = check(cases[name],data['row'],job)
            candidates += replay(cases[name],data['row'],job,router)
    out = dict(candidate_checks=candidates,raw_sha256=sha(raw.read_bytes()),freeze_sha256=sha((HERE/'freeze.json').read_bytes()),
               branch_errors=injection(),probes=0,compiles=0,unit_controls=4,profiles={},new_shots=0,mu=0)
    for key,group in groups.items():
        d,o = [group[k] for k in m.MODES]
        delta = [d[i]['steps']-o[i]['steps'] for i in d]
        result = dict(saved=delta,WTL=[sum(x>0 for x in delta),delta.count(0),sum(x<0 for x in delta)])
        for mode,g in group.items():
            steps = sorted(r['steps'] for r in g.values())
            out['probes'] += sum(r['probes'] for r in g.values())
            out['compiles'] += len(g)
            result[mode] = dict(n=len(g),mean=mean(steps),p95=steps[ceil(.95*len(g))-1],
                wall_ms=median(r['ms'] for r in g.values()),attempts=sum(r['attempts'] for r in g.values()),
                hold_steps=sum(r['holds'] for r in g.values()))
        out['profiles'][key] = result
    return binary(out)


if __name__=='__main__':
    data = evaluate(Path(sys.argv[1]) if len(sys.argv)>1 else HERE/'raw.jsonl.xz')
    if len(sys.argv)==1:
        require(data==(HERE/'summary.json').read_bytes(),'summary')
        print('PASS')
    else:
        sys.stdout.buffer.write(data)
