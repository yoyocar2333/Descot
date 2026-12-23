"""Read-only independent comparison of the crossed records with native assignments."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
import lzma
from pathlib import Path

HERE = Path(__file__).resolve().parent
PARENT = HERE.parent / 'registered_feedback_2026-12-22'


def require(ok, what):
    if not ok:
        raise ValueError(what)


def invariant(t):
    """Compare action identities, durations, relative offsets and per-tile sequences."""
    actions = {}
    order = defaultdict(list)
    stamp = ('start','end','available','results_at','readout')
    for e in t['events']:
        if e['action'] == 'commit':
            continue
        key = e['owner']
        require(key not in actions, 'duplicate event')
        actions[key] = {k:(v-e['start'] if k in stamp else v) for k,v in e.items()}
        if e['end']>e['start']:
            for tile in e['tiles']:
                order[tile].append(key)
    return actions, order


def audit(rec, native, job, meta):
    t = rec['timeline']
    require(invariant(t)==invariant(native['timeline']), 'changed assignment')
    def orders(row):
        return {r['owner']:(r['factory'],r['requested']) for r in row['supply']}
    require(orders(rec)==orders(native), 'changed requests')
    require(t['time_step']==meta[rec['rule']]['time_step'], 'horizon')
    starts = {e['owner']:e['start'] for e in t['events']}
    native_starts = {e["owner"]:e["start"] for e in native["timeline"]["events"]}
    for key, change in rec['delta'].items():
        require(starts[key]==native_starts[key]+change, 'start shift')
    for u,v,lag,_ in rec['edges']:
        require(starts[v]>=starts[u]+lag,'edge')
    p = rec['proof']
    tail = p['last']
    require(starts[tail]+p['tail']==p['time_step']==t['time_step'],'finish')
    for u,v,lag,k in reversed(p['chain']):
        require(v==tail and starts[v]==starts[u]+lag and [u,v,lag,k] in rec['edges'],'lower bound')
        tail = u
    require(starts[tail]==0,'unanchored chain')
    grants = {}
    for b, times in zip(rec['bindings'],rec['stamps'],strict=True):
        sid = b['sid']
        op = t['complete_source_events'][sid]
        u = op['start']
        require(times[:4]==[b['order'],b['order']+10,b['order']+11,u] and
                times[4:]==[u+1,u+1,u+1+job[0],b['grant'],op['end']], 'timestamps')
        grants[sid] = (b['lane'],b['channel'],b['tag'],b['dagger'])
    require(len(grants)==sum(e['name'] in ('t','tdg') for e in t['complete_source_events']), 'tags')
    return grants


def compare():
    report = json.loads((HERE/'summary.json').read_bytes())
    raw = lzma.decompress((HERE/'raw.jsonl.xz').read_bytes())
    require(sha256(raw).hexdigest()==report['raw_sha256'], 'record hash')
    records = iter(map(json.loads,raw.splitlines()))
    counts = defaultdict(Counter)
    with lzma.open(PARENT/'raw.jsonl.xz') as f:
        for _ in range(len(report['source_and_layout'])+1):
            next(f)
        for meta,old in zip(report['jobs'],map(json.loads,f),strict=True):
            job = old['job']
            require(job==meta['job'],'job')
            native = old['row']
            pair = {}
            for _ in range(2):
                rec = next(records)
                require(rec['job']==job,'paired record')
                pair[rec['rule']] = rec
            a,b = pair['finish'],pair['launch']
            require(audit(a,native,job,meta)==audit(b,native,job,meta),'changed port or lane')
            for left,right in zip(a['edges'],b['edges'],strict=True):
                if left!=right:
                    require(left[3]=='release_cx' and left[2]==2 and
                            right==[left[0],left[1],0,'release_cx'],'non-release change')
            require(all(b['delta'][k]<=v for k,v in a['delta'].items()),'monotonicity')
            actual = pair['finish' if job[-1]=='demand' else 'launch']
            require(not any(actual['delta'].values()), 'native start mismatch')
            require(meta['saved']==a['timeline']['time_step']-b['timeline']['time_step'], 'difference')
            if job==[1,'adder_n28','square','uniform','demand']:
                left,right = a['proof']['chain'],b['proof']['chain']
                require([(u,v,k) for u,v,w,k in left]==[(u,v,k) for u,v,w,k in right], 'chain order')
                changed = sum(x!=y for x,y in zip(left,right,strict=True))
                require(changed==64 and 2*changed==meta['saved'], 'critical CX overlaps')
                print('Critical CX releases on same chain:', changed)
            counts[job[0],job[-1]][meta['verdict']] += 1
            print(*job,'saved',meta['saved'],'native starts changed',sum(v!=0 for v in actual['delta'].values()))
    require(next(records,None) is None,'extra data')
    for k,values in counts.items():
        print(k,dict(values))


if __name__=='__main__':
    compare()
