"""Read-only cross-check. Re-solve each logged branch from zero without tighten()."""
from collections import Counter
from hashlib import sha256
import json
import lzma
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent/'joint_trace_2026-12-24'
sys.path.insert(0,str(PRIOR))
import check24
from retime import earliest, require, c
from capture import binary, m, rtl, sha
import paired


def unit_control():
    m.base.WORK = paired.WORK
    m.base.rig()
    routers = (m.load_router(paired.a.UP,'unit_original'),m.load_router(paired.WORK,'unit_off'))
    for name,(_,case,ref) in paired.h.inputs()[0].items():
        for router in routers:
            row = m.route(router,case,paired.design()['inherited']['seed'],False)
            require(all(m.base.graph.normalized(row[k])==ref[k] for k in m.UNIT),'unit mismatch')
        print('original = off = reference',name,ref['schedule_sha256'],flush=True)


def verify_tree(rec, base, dur, final):
    # Check the chosen schedule and prove all competing subtrees cannot improve it.
    nodes = iter(rec['tree'])
    best = float('inf')
    winner = None
    pairs = {(u,v) for u,v,w,k in base if k=='release_cx'}
    require(all(w==0 and dur[u]==2 for u,v,w,k in base if k=='release_cx'),'CX duration')

    def branch(extra):
        nonlocal best,winner
        record = next(nodes)
        try:
            s = earliest(dur,base+extra)
        except ValueError as err:
            require('positive cycle' in str(err) and record==['cycle'],'bad cycle')
            return
        horizon = max(s[k]+d for k,d in dur.items())
        if horizon>=best:
            require(record==['bound',horizon],'bad cutoff')
            return
        bad = [(s[v],u,v) for u,v in pairs if s[v]==s[u]+1]
        if not bad:
            require(record==['leaf',horizon],'bad leaf')
            best,winner = horizon,(extra,s)
            return
        _,u,v = min(bad)
        require(record==['split',horizon,u,v],'wrong split')
        if rec['rule']=='boundary':
            branch(extra+[[v,u,0,'sync']])
        branch(extra+[[u,v,2,'wait']])

    branch([])
    require(next(nodes,None) is None and winner==(rec['extra_arcs'],final)
            and best==rec['timeline']['time_step'],'missing branch or wrong incumbent')


def records(directory):
    report = m.read(directory/'summary.json')
    raw = lzma.decompress((directory/'raw.jsonl.xz').read_bytes())
    require(sha256(raw).hexdigest()==report['raw_sha256'],'raw hash')
    return report,iter(map(json.loads,raw.splitlines()))


def verify():
    unit_control()
    report,rows = records(HERE)
    previous,paired_rows = records(PRIOR)
    require(report['freeze_sha256']==rtl.digest(HERE/'freeze.json'),'freeze')
    total = Counter()
    for (old,native,case,_),meta,prior in zip(c.read_inputs(),report['jobs'],previous['jobs'],strict=True):
        job = old['job']
        pair = [next(paired_rows),next(paired_rows)]
        require(all(r['job']==job for r in pair) and job==meta['job']==prior['job'],'job')
        launch, = (r for r in pair if r['rule']=='launch')
        grants = check24.audit(launch,native,job,prior)
        base = launch['edges']
        t = native['timeline']
        ops = t['complete_source_events']
        dur = {f'source:{i}':op['end']-op['start'] for i,op in enumerate(ops)}
        dur.update({o['owner']:11 for o in native['supply']})
        ids = case['program']['routed_source_ids']
        require(sha(binary(base))==prior['launch']['graph_sha256'],'parent edges')
        # The last-parent statistic misses earlier, still running CXs in a batch.
        original = launch['timeline']['complete_source_events']
        mid = set()
        for o in launch['supply']:
            for rid in o['requested']:
                parent, = original[ids[rid]]['predecessors']
                op = original[parent]
                if op['start'] < o['time'] < op['end']:
                    require(op['name']=='cx','unexpected interior')
                    mid.add((f'source:{parent}',o['owner']))
        total.update(mid_orders=len({v for _,v in mid}),mid_pairs=len(mid),
                     last_parent_only=prior['launch']['order_lead_0_1_2'][1])
        active = {r for r in ('defer','boundary') if 'time_step' in meta[r]}
        for _ in range(len(active)):
            rec = next(rows)
            rule = rec['rule']
            active.remove(rule)
            note = meta[rule]
            require(rec['job']==job and rec['edges']==base+rec['extra_arcs'],'graph drift')
            require(check24.audit(rec,native,job,meta)==grants,'lane/tag')
            tt = rec['timeline']
            require(sha(binary(tt))==note['timeline_sha256'] and
                    sha(binary(rec['tree']))==note['tree_sha256'],'record digest')
            now = {e['owner']:e['start'] for e in tt['events'] if e['owner'] in dur}
            for order in rec['supply']:
                issue = now[order['owner']]
                require(issue==order['time'],'order time')
                for rid in order['requested']:
                    sid = ids[rid]
                    p, = ops[sid]['predecessors']
                    parent = f'source:{p}'
                    gap = issue-now[parent]
                    require((gap>=dur[parent] or (ops[p]['name']=='cx' and gap==0)) and
                            issue<=now[f'source:{sid}'],'inside a parent or stale request')
                    total['members'] += 1
            observed = {tuple(item) for item in rec['original_mid']}
            root = {e['owner']:e['start'] for e in launch['timeline']['events']}
            require(observed=={(u,v,root[u],root[v],now[u],now[v]) for u,v in mid}
                    and note['mid_pairs_before']==len(mid)
                    and note['mid_orders_before']==len({v for _,v in mid}), 'midpoint count')
            verify_tree(rec,base,dur,now)
            total.update(dict(trees=1,nodes=len(rec['tree']),tags=len(rec['bindings'])))
        print(job,meta['vs'],flush=True)
    require(next(rows,None) is None and next(paired_rows,None) is None,'trailing rows')
    print(dict(total))


if __name__=='__main__':
    verify()
