"""Read-only source, geometry, capacity and native trial audit. No routing."""
from collections import Counter
from math import ceil
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json
import lzma
import sys

import adder as a
from adder import HERE, binary, joint, m, peer, require, sha
import audit as old


def verify(c, row, job, router):
    ports, style, mode = job
    t = row['timeline']
    require(row['budget']['accepted'] and row['timing']['compile_cpu_s']<=a.LIMIT and
            t['time_profile']==a.profile(*job) and not t['physical_coded_circuit'], 'profile')
    src, ops = t['complete_source_events'], c['program']['operations']
    pos = dict(c['mapping'])
    sites = set(c['architecture']['magic_states'])
    empty = set(range(143))-sites-set(pos.values())
    ori = a.initial(c['mapping'],style)
    actual, leases, reserved = {}, {}, {}
    horizon = t['time_step']
    for e in t['events']:
        if 'source_id' in e:
            i = e['source_id']
            require(i not in actual and set(ops[i]['predecessors'])<=actual.keys(), 'wire order')
            actual[i] = e
        if e['action']!='commit':
            for u in range(e['start'],e['end']):
                for tile in e['tiles']:
                    require((u,tile) not in leases,'collision')
                    leases[u,tile] = e['owner']
    for r in t['reservations']:
        for u in range(r['start'],r['end']):
            for tile in r['tiles']:
                require((u,tile) not in reserved,'duplicate lease')
                reserved[u,tile] = r['owner']
    require(leases==reserved and len(actual)==len(src)==len(ops)==243 and
            max(s['end'] for s in src)==horizon, 'coverage')
    singles = []
    adjacent = old.grid.adjacent
    for i,(s,o) in enumerate(zip(src,ops,strict=True)):
        e = actual[i]
        k,qs = o['name'],o['qubits']
        u,v = s['start'],s['end']
        require(s['source_id']==i and all(s[z]==o[z] for z in ('name','qubits','clbits','predecessors'))
                and (e['action'],e['start'],e['end'])==(k,u,v) and v-u==dict(cx=2,t=1,h=0)[k]
                and all(src[p]['end']<=u for p in o['predecessors']), 'source')
        q = qs[0]
        if k=='h':
            ori[q] ^= 1
            require(e['orientation_after']=={str(q):ori[q]}, 'H transition')
            continue
        path = e['native_path']
        corridor = path if k=='cx' else path[:-1]
        require(corridor and set(corridor)<=empty and len(set(path))==len(path)
                and set(e['tiles'])==set(path)|{pos[b] for b in qs}
                and path[0] in adjacent(pos[q],13,ori[q]==0)
                and all(y in adjacent(x,13,None) for x,y in zip(path,path[1:])), 'Z or footprint')
        if k=='cx':
            require(path[-1] in adjacent(pos[qs[1]],13,ori[qs[1]]==1), 'X')
            if len(path)==1:
                singles.append(i)
        else:
            f = e['magic_factory']
            require(f in sites and path[-1]==f and e['correction']=='S'
                    and path[-2] in adjacent(f,13,ports=='edge' and f in a.SIDE), 'factory Z')
    require(len(t['data_lifetimes'])==28,'lifetimes')
    for q,life in enumerate(t['data_lifetimes']):
        busy = {u for s in src if q in s['qubits'] for u in range(s['start'],s['end'])}
        require(life==dict(qubit=q,start=0,end=horizon,initial_tile=pos[q],final_tile=pos[q],
                busy_steps=sorted(busy),protected_idle_steps=sorted(set(range(horizon))-busy)), 'idle')
    pairs = old.inventory(row,10,100,0)
    counts = Counter(p['factory'] for p in pairs)
    bound = ceil(98/len(sites))*(10+1)
    require(len(pairs)==98 and horizon>=bound and max(counts.values())*11<=horizon, 'capacity')
    require(sha(old.reader.producer_bytes(t))==row['raw_timeline_sha256'] and
            sha(binary(row['steps']))==row['plan_sha256'],'hash')
    def clock(*args,mode,**kw):
        return a.Static(*args,mode=mode,ports=ports,style=style)
    with patch.object(joint,'Joint',clock):
        checked = old.replay(c,row,('peer',10,100,0,mode),router)
    return dict(job=job,time_step=horizon,lower_bound=bound,per_port=counts,
                single_cx=len(singles),single_ids=singles,trials_checked=checked,
                cx_intermediate_sum=sum(len(e['native_path']) for e in actual.values() if e['action']=='cx'),
                compile_s=row['timing']['compile_wall_s'],plan=row['plan_sha256'],
                profile=sha(binary(t['time_profile'])))


def audit(raw):
    require(binary(a.plan())==(HERE/'freeze.json').read_bytes(), 'freeze')
    data = peer.read()
    with TemporaryDirectory() as tmp:
        c = a.case(data,Path(tmp)/peer.QASM)
    router = m.base.graph.native_router()
    with lzma.open(raw,'rt') as f:
        x,y = json.loads(next(f))
        require(all(x[k]==y[k] for k in m.UNIT) and
                sha(json.dumps(x['steps']).encode())==x['schedule_sha256'],'native control')
        results = []
        for item,job in zip(map(json.loads,f),a.JOBS,strict=True):
            require(tuple(item['job'])==job,'order')
            r = item['row']
            if 'error' in r:
                require(r['time_step'] is None,'partial')
                results.append(dict(job=job,time_step=None,error=r['error'],done=len(r['done']),
                                    stock=[int(f) for f,s in r['stock'].items() if s['state']=='ready']))
            else:
                results.append(verify(c,r,job,router))
    return dict(raw_sha256=sha(raw.read_bytes()),native_slots=len(x['steps']),native_hash=x['schedule_sha256'],
                original={tp:peer.inspect(data,c['program'],tp) for tp in (1,3)},jobs=results)


if __name__=='__main__':
    print(json.dumps(audit(Path(sys.argv[1]) if len(sys.argv)>1 else HERE/'raw.jsonl.xz'),indent=2))
