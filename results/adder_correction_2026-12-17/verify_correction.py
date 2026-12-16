"""Independently check physical *tile-model* constraints, then replay every native trial."""
from collections import Counter
import json
import lzma
from pathlib import Path
import sys
from unittest.mock import patch

from correction import (HERE, PARENT, OLD, Corrected, a, binary, m, plan, profile,
                        require, sha, v)

MAGIC = ('t','tdg')


def graph(t, prog, requests, delay):
    """Observed precedence, not an oracle. No Commit chain or observed-start anchors."""
    nodes, edges, last, stock = {}, [], {}, {}

    def edge(u,w,kind,lag=None):
        edges.append({'from':u,'to':w,'kind':kind,
                      'lag':nodes[u]['duration'] if lag is None else lag})

    for e in t['events']:
        k,action = e['owner'],e['action']
        if action in ('commit','initialize','release'):
            continue
        require(k not in nodes,'duplicate actor')
        nodes[k] = dict(action=action,start=e['start'],duration=e['end']-e['start'])
        if action=='prepare_magic':
            stock[e['factory']] = k
        if action in MAGIC:
            edge(stock.pop(e['magic_factory']),k,'stock')
            result = f"result:{e['source_id']}"
            nodes[result] = dict(action='controller',start=e['end'],duration=delay)
            edge(k,result,'measured')
        if 'parent' in e:
            i = e['parent']
            edge(f'result:{i}',k,'feedback')
            if action=='z':
                edge(f'correction:{i}',k,'frame')
        if e['end']>e['start']:
            for tile in e['tiles']:
                if tile in last:
                    edge(last[tile],k,'tile')
                last[tile] = k
    src = t['complete_source_events']
    for s in src:
        for p in s['predecessors']:
            kind = 'frame' if src[p]['name'] in MAGIC else 'source'
            edge(f'{kind}:{p}',f"source:{s['source_id']}",'wire')
    for r in requests:
        require(r['trigger'] in ('ready','cx_launch') and r['requested'],'supply trigger')
        for rid in r['requested']:
            sid = prog['routed_source_ids'][rid]
            p, = src[sid]['predecessors']
            require(src[p]['name']=='cx' and src[sid]['name'] in MAGIC,'CX parent')
            edge(f'source:{p}',r['owner'],r['trigger'],0 if r['trigger']=='cx_launch' else 2)
    proof = m.base.graph.longest(nodes,edges)
    gaps = {k:n['start']-proof['starts'][k] for k,n in nodes.items() if n['start']!=proof['starts'][k]}
    require(not stock and not gaps and proof['makespan']==t['time_step'],f'graph mismatch {list(gaps.items())[:4]}')
    costs = Counter()
    for e in proof['critical_edges']:
        costs[nodes[e['from']]['action']] += e['lag']
    costs[nodes[proof['terminal_node']]['action']] += proof['terminal_duration']
    require(sum(costs.values())==proof['makespan'],'critical chain')
    return dict(actors=len(nodes),edges=len(edges),makespan=proof['makespan'],
                graph_sha256=sha(binary(dict(nodes=nodes,edges=edges))),critical_steps=dict(costs),
                critical_chain_sha256=sha(binary(proof['critical_edges'])))


def footprints(t, pos, sites):
    used, reserved, events = {}, {}, {}
    horizon = t['time_step']
    active = Counter()
    for e in t['events']:
        require(0<=e['start']<=e['end']<=horizon,'time range')
        if e['action']=='commit':
            continue
        require(e['owner'] not in events,'event repeated')
        events[e['owner']] = e
        for u in range(e['start'],e['end']):
            for x in e['tiles']:
                require((u,x) not in used,'occupied twice')
                used[u,x] = e['owner']
                if x not in sites and x not in pos.values():
                    active[u] += 1
    for r in t['reservations']:
        for u in range(r['start'],r['end']):
            for x in r['tiles']:
                require((u,x) not in reserved,'duplicate lease')
                reserved[u,x] = r['owner']
    require(used==reserved and [e['start'] for e in t['events'] if e['action']=='commit']==list(range(horizon)),
            'lease/clock')
    fixed = len(pos)+len(sites)
    return events,dict(leases=len(used),peak_live_tiles=fixed+max(active.values()),
                       live_tile_steps=fixed*horizon+sum(active.values()))


def validate_slot(i, op, e, events, delay, data, empty, port):
    s,z = events[f'correction:{i}'],events[f'frame:{i}']
    ready = e['end']+delay
    name = 's' if op['name']=='t' else 'sdg'
    require(e['outputs']==[f'zz:{i}',f'x:{i}'] and e['readout']==e['end'] and
            e['results_at']==ready==s['available']<=s['start'],'feedback before results')
    require(s['action']==name and e['correction']==('S' if name=='s' else 'Sdg')
            and s['guard']==[e['outputs'][0],1] and s['otherwise']=='pad'
            and s['parent']==i and s['qubits']==op['qubits'],'conditional S')
    require(s['helper'] in empty & port and sorted([data,s['helper']])==s['tiles']
            and s['end']==s['start']+1,'helper footprint')
    require(z['parent']==i and z['qubits']==op['qubits'] and z['action']=='z'
            and z['guard']==[e['outputs'][1],1] and z['otherwise']=='identity'
            and z['tiles']==[data] and z['start']==z['end']==s['end'],'Z correction')
    return s


def validate(row, job, case, spans, router):
    d,b,style,mode = job
    t = row['timeline']
    p,arch,pos = case['program'],case['architecture'],dict(case['mapping'])
    budget,timing = row['budget'],row['timing']
    require(budget['accepted'] and budget['limit_cpu_seconds']==a.CPU and
            budget['consumed_cpu_seconds']==timing['compile_cpu_s']<=a.CPU and
            budget['wall_seconds']==timing['compile_wall_s'],'CPU')
    require(row['mode']==mode and t['time_profile']==profile(b,style,mode,d)
            and t['mu']==t['shots']==0 and not t['physical_coded_circuit'] and
            all(t[k] is None for k in ('qec_rounds','stim_ticks','ls_tau','nanoseconds','template_blocks_z','h_layers')),
            'profile')
    sites,w = set(arch['magic_states']),arch['width']
    require(len(pos)==len(set(pos.values()))==28 and set(pos.values())<=set(arch['alg_qubits'])
            and not sites.intersection(pos.values()),'layout')
    empty = set(range(w*arch['height']))-sites-set(pos.values())
    events,space = footprints(t,pos,sites)
    stats = Counter()
    src = t['complete_source_events']
    ori = a.orientation(pos.items(),w,style)
    adjacent = v.previous.grid.adjacent
    busy = {q:set() for q in pos}
    slot_tally = Counter()
    horizon = t['time_step']
    require(len(src)==501 and max(x['end'] for x in src)==horizon,'completion')
    for i,(s,op) in enumerate(zip(src,p['operations'],strict=True)):
        e = events[f'source:{i}']
        k,qs = op['name'],op['qubits']
        require(s['source_id']==e['source_id']==i and s['start']==e['start'] and e['action']==k
                and all(s[x]==op[x] for x in ('name','predecessors','qubits','clbits'))
                and all(src[x]['end']<=s['start'] for x in op['predecessors'])
                and e['end']==e['start']+m.PROFILE['costs'][k],'source order')
        q = qs[0]
        end = e['end']
        for wire in qs:
            busy[wire].update(range(e['start'],end))
        if k in (*MAGIC,'cx'):
            path = e['native_path']
            middle = path if k=='cx' else path[:-1]
            port = set(adjacent(pos[q],w,ori[q]==0))
            require(middle and set(middle)<=empty and path[0] in port and len(path)==len(set(path))
                    and all(y in adjacent(x,w,None) for x,y in zip(path,path[1:]))
                    and set(e['tiles'])==set(path)|{pos[x] for x in qs},'corridor')
            full = [pos[q],*path]
            if k=='cx':
                full.append(pos[qs[1]])
                require(path[-1] in adjacent(full[-1],w,ori[qs[1]]==1),'target X')
                stats['one_middle_cx'] += int(len(middle)==1)
            else:
                f = path[-1]
                require(f==e['magic_factory'] and f in sites and
                        path[-2] in adjacent(f,w,f in t['time_profile']['factory_Z_vertical']),'factory Z')
                slot = validate_slot(i,op,e,events,d,pos[q],empty,port)
                end = slot['end']
                slot_tally[slot['start']] += 1
                busy[q].add(slot['start'])
                stats['helper_wait'] += slot['start']-slot['available']
                stats['new_helper'] += int(slot['helper']!=path[0])
            label = 'cx' if k=='cx' else 'joint'
            stats[label+'_middle'] += len(middle)
            stats[label+'_bends'] += sum(y-x!=z-y for x,y,z in zip(full,full[1:],full[2:]))
        else:
            if k=='h':
                ori[q] ^= 1
            require(e['clbits']==op['clbits'] and set(e['tiles'])=={pos[x] for x in qs} and
                    e['orientation_after']=={str(x):ori[x] for x in qs},'local action')
        require(s['end']==end,'source released before correction')
    for op,(lo,hi) in zip(a.inspect_qasm(a.SOURCE)['operations'],spans,strict=True):
        require(all(max(x['end'] for x in src[slice(*spans[j])])<=min(x['start'] for x in src[lo:hi])
                    for j in op['predecessors']),'original macro DAG')
    require(len(t['data_lifetimes'])==28 and {r['tile'] for r in t['factory_tiles_live']
            if r['start']==0 and r['end']==horizon}==sites,'lifetime')
    for q,life in enumerate(t['data_lifetimes']):
        idle = sorted(set(range(horizon))-busy[q])
        require(life==dict(qubit=q,start=0,end=horizon,initial_tile=pos[q],final_tile=pos[q],
                           busy_steps=sorted(busy[q]),protected_idle_steps=idle),'protected idle')
        stats['idle_all_active'] += len(idle)
    stats['idle_all_padded'] = stats['idle_all_active']+168
    require(sum(slot_tally.values())==168 and len(events)==501+28*2+168*3,'actor count')
    pairs = v.previous.inventory(row,10,100,0)
    require(len(pairs)==168 and sha(v.previous.reader.producer_bytes(t))==row['raw_timeline_sha256']
            and sha(binary(row['steps']))==row['plan_sha256'],'archive')
    proof = graph(t,p,row['supply'],d)
    def make_clock(*args,mode,**kw):
        return Corrected(*args,board=b,style=style,mode=mode,delay=d)
    with patch.object(a.joint,'Joint',make_clock):
        checked = v.previous.replay(case,row,('adder',10,100,0,mode),router)
    return dict(job=job,time_step=horizon,timing=timing,graph=proof,launch_fronts=len(row['steps']),
                orders=sum(len(x['raw_trials']) for x in row['pools']),checked=checked,
                peak_slots=max(slot_tally.values()),hold=sum(x['take']-x['ready'] for x in pairs),
                schedule_sha256=row['plan_sha256'],timeline_sha256=row['raw_timeline_sha256'],
                profile_sha256=sha(binary(t['time_profile'])),**space,**stats)


def evaluate(path):
    freeze = plan()
    require(binary(freeze)==(HERE/'freeze.json').read_bytes(),'freeze')
    prog,spans,pl,units,_ = v.read(OLD)
    router = m.base.graph.native_router()
    with lzma.open(OLD,'rt') as stream:
        prior = [json.loads(next(stream)) for _ in range(7)]
    with lzma.open(path,'rt') as stream:
        header = json.loads(next(stream))
        require(header['freeze_sha256']==sha(binary(freeze)) and
                list(header['unit'])==[*a.BOARDS,'3_17_13'],'controls')
        for i,(key,pair) in enumerate(header['unit'].items()):
            ref = prior[2*i+2][0] if key in pl else m.reference(m.AUTHOR)
            require(len(pair)==2 and all(x[k]==ref[k] for x in pair for k in m.UNIT),'unit replay')
            units[key] = dict(slots=len(ref['steps']),schedule_sha256=ref['schedule_sha256'])
        result = dict(freeze_sha256=header['freeze_sha256'],raw_sha256=sha(path.read_bytes()),
                      verifier_sha256=sha(Path(__file__).read_bytes()), unit=units,
                      semantics=v.semantics(prog['operations'],spans),instrument_errors=v.previous.injection(),
                      clocks=dict(source_h=48,h_layers=None,ls_tau=None,template_blocks_z=None,
                                  qec_rounds=None,stim_ticks=None,physical_ns=None),
                      jobs=[],contrasts=[],mu=0,new_shots=0)
        scores = {}
        for line,job in zip(stream,freeze['jobs'],strict=True):
            item = json.loads(line)
            require(item['job']==job,'job order')
            row = item['row']
            if 'error' in row:
                require(row['time_step'] is None,'no partial makespan')
                summary = dict(job=job,error=row['error'],time_step=None,budget=row['budget'])
            else:
                summary = validate(row,job,dict(pl[job[1]],program=prog),spans,router)
            result['jobs'].append(summary)
            scores[tuple(job)] = summary['time_step']
    for d,b,s,t in freeze['jobs']:
        for variable,other in [('supply',(s,'overlap')),('orientation',('checker',t))]:
            if other==(s,t):
                continue
            u,w = scores[d,b,s,t],scores[d,b,*other]
            verdict = 'incomplete' if None in (u,w) else 'win' if w<u else 'loss' if w>u else 'tie'
            result['contrasts'].append(dict(delay=d,board=b,variable=variable,fixed=s if variable=='supply' else t,
                                            reference=u,alternative=w,verdict=verdict))
    return result


if __name__=='__main__':
    raw = Path(sys.argv[1]) if len(sys.argv)>1 else HERE/'raw.jsonl.xz'
    result = evaluate(raw)
    if len(sys.argv)>2:
        m.write(Path(sys.argv[2]),binary(result))
    elif raw==HERE/'raw.jsonl.xz':
        require(binary(result)==(HERE/'summary.json').read_bytes(),'published evidence')
    for r in result['jobs']:
        print(*r['job'],r['time_step'],r.get('timing',{}).get('compile_wall_s',r.get('error')))
