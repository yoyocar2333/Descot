"""Read only. Locate the first ordered site set difference, ignoring batch labels."""
from collections import defaultdict
from hashlib import sha256
from itertools import groupby
from typing import NamedTuple
import json
import lzma
from pathlib import Path

HERE = Path(__file__).resolve().parent


class Trace(NamedTuple):
    sites: dict
    orders: dict
    routes: dict
    same: int
    total: int
    starts: dict
    gates: dict


def first_difference(x, y):
    return next((t for t in sorted(x.keys() | y.keys()) if x.get(t)!=y.get(t)),None)


def extract(row):
    t = row['timeline']
    src = t['complete_source_events']
    routed = [s for s in src if s['name'] in ('cx','t','tdg')]
    uses = defaultdict(list)
    fronts = defaultdict(list)
    for e in t['events']:
        if e['action'] in ('t','tdg'):
            uses[e['magic_factory']].append((e['start'], e['source_id']))
        if 'native_path' in e:
            fronts[e['start']].append((e['source_id'],e['native_path']))
    groups, sites = {}, {}
    same, total = 0, 0
    for u, orders in groupby(row['supply'],key=lambda e:e['time']):
        group = []
        offset = defaultdict(int)
        for order in orders:
            site, phase = order['factory'],order['trigger']
            rid = order['requested'][offset[phase]]
            offset[phase] += 1
            target = routed[rid]
            p, = target['predecessors']
            take, consumer = uses[site].pop(0)
            if take < u + 11:
                raise ValueError('premature consumption')
            group.append(dict(port=site,aim=target['source_id'],q=target['qubits'][0],
                              parent=p,start=src[p]['start'],end=src[p]['end'],
                              take=take,consumer=consumer))
            same += target['source_id']==consumer
            total += 1
        groups[u] = group
        sites[u] = sorted(g['port'] for g in group)
    if any(uses.values()):
        raise ValueError('unmatched consumption')
    # Distinguish a changed path from changed source timing, ignoring in-step order.
    paths = {k:sorted(v) for k,v in fronts.items()}
    starts = defaultdict(list)
    for gate in src:
        starts[gate['start']].append(gate['source_id'])
    return Trace(sites, groups, paths, same, total,
                 {k: sorted(v) for k, v in starts.items()},
                 {g['source_id']: g['start'] for g in src})


def main():
    path = HERE/'raw.jsonl.xz'
    summary = json.loads((HERE/'summary.json').read_bytes())
    if sha256(path.read_bytes()).hexdigest()!=summary['raw_sha256']:
        raise ValueError('archive changed')
    rows = {}
    with lzma.open(path,'rt') as f:
        for _ in range(6):
            next(f)
        for item in map(json.loads,f):
            key,arm = tuple(item['job'][:-1]),item['job'][-1]
            if arm in ('batch','fresh') and 'error' not in item['row']:
                rows[key,arm] = extract(item['row'])
    for panel in summary['pairs']:
        key = tuple(panel['setting'])
        if panel['fresh_vs']['batch']=='incomplete':
            continue
        a,b = (rows[key,arm] for arm in ('batch','fresh'))
        u = first_difference(a.sites,b.sites)
        v = first_difference(a.routes,b.routes)
        w = first_difference(a.starts,b.starts)
        print(*key,'first port',u,'first front with different paths or IDs',v,
              'first source start difference',w,'target used',a.same,b.same,'of',b.total)
        if v is not None:
            paths = [dict(r.routes.get(v, [])) for r in (a, b)]
            ids = sorted(set(paths[0]) | set(paths[1]))
            for sid in ids:
                if paths[0].get(sid) != paths[1].get(sid):
                    print('source', sid, 'paths', *(p.get(sid) for p in paths))
        if w is not None:
            changed = set(a.starts.get(w, [])) ^ set(b.starts.get(w, []))
            for sid in sorted(changed):
                print('source', sid, 'starts', a.gates[sid], b.gates[sid])
        if u is not None:
            print('batch',a.orders.get(u,[]),'fresh',b.orders.get(u,[]))


if __name__=='__main__':
    main()
