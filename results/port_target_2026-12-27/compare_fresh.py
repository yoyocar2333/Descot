"""Post hoc only. Locate the first order divergence from the 12/26 Fresh trajectory."""
from collections import Counter
import json
import lzma

from target import original_select, select
from verify_target import HERE, PREV, compare, require, rtl, site_trace


def rows(folder, arm):
    path = folder / 'raw.jsonl.xz'
    if folder == PREV:
        expected = json.loads((HERE / 'freeze.json').read_bytes())['files']
        require(rtl.digest(path) == expected[f'results/{folder.name}/raw.jsonl.xz'], 'old raw')
    else:
        require(rtl.digest(path) == json.loads((folder / 'summary.json').read_bytes())['raw_sha256'],
                'raw')
    with lzma.open(path, 'rt') as stream:
        for _ in range(6):
            next(stream)
        return {tuple(j['job'][:-1]): j['row'] for j in map(json.loads, stream) if j['job'][-1] == arm}


def eligibility(row):
    """Check both selectors on every old Fresh launch, including zero-order calls."""
    t = row['timeline']
    src = t['complete_source_events']
    routed = [c for c in src if c['name'] in ('cx', 't', 'tdg')]
    children = {i: c for i, c in enumerate(routed) if c['name'] in ('t', 'tdg')}
    parents = {i: src[c['predecessors'][0]] for i, c in children.items()}
    sites = {f['tile'] for f in t['factory_tiles_live']}
    counts = Counter()
    for u in sorted({p['start'] for p in parents.values() if p['name'] == 'cx'}):
        starts = {i: (p['start'], p['end']) for i, p in parents.items()
                  if p['start'] <= u < children[i]['start']}
        issued = sum(e['time'] < u or (e['time'] == u and e['trigger'] == 'ready')
                     for e in row['supply'])
        stock = issued - sum(c['start'] <= u for c in children.values())
        free = len(sites) - stock - sum(c['start'] == u for c in children.values())
        require(free >= 0, 'negative free sites')
        ids, fresh = original_select('fresh', u, starts, stock)
        _, strict = select('new_first', u, starts, stock)
        observed = [e for e in row['supply'] if e['time'] == u and e['trigger'] == 'cx_launch']
        require(all(e['requested'] == ids for e in observed)
                and len(observed) == min(len(fresh), free), 'observed Fresh orders')
        mid = any(a < u < b for a, b in starts.values())
        counts.update(calls=1, mid=int(mid), mid_orders=len(observed) if mid else 0,
                      excess_demand=int(len(starts) - stock > len(ids)),
                      different_targets=int(fresh[:free] != strict[:free]))
    return counts


def diagnose(old, new):
    delta = compare(old, new)
    u = delta['first_order_difference']
    if u is None:
        return delta
    a, b = (r['timeline'] for r in (old, new))
    # Match native choices up to and including this launch. Ignore batch annotations.
    for key, pred in [('events', lambda e: e['start'] < u),
                      ('complete_source_events', lambda e: e['start'] <= u)]:
        require([e for e in a[key] if pred(e)] == [e for e in b[key] if pred(e)], key)
    require([p for p in old['pools'] if p['time_step'] <= u] ==
            [p for p in new['pools'] if p['time_step'] <= u], 'trials through trigger')
    src = a['complete_source_events']
    live = [src[c['predecessors'][0]] for c in src if c['name'] in ('t', 'tdg')
            and src[c['predecessors'][0]]['start'] <= u < c['start']]
    cx = {p['source_id']: [p['start'], p['end']] for p in live
          if p['name'] == 'cx' and u < p['end']}
    issue = site_trace(old)[u]
    routed = [c for c in src if c['name'] in ('cx', 't', 'tdg')]
    requested = [[routed[i]['source_id'] for i in order['requested']]
                 for order in old['supply'] if order['time'] == u and order['trigger'] == 'cx_launch']
    consumers = {}
    for phase, port in issue:
        if phase == 'cx_launch':
            take = min((e['start'], e['source_id']) for e in a['events']
                       if e.get('magic_factory') == port and e['start'] > u)
            consumers[port] = take
    return dict(delta, live_cx=cx, fresh=issue, new_first=site_trace(new).get(u, []),
                requested=requested, first_take_and_source=consumers)


if __name__ == '__main__':
    fresh, new = rows(PREV, 'fresh'), rows(HERE, 'new_first')
    require(fresh.keys() == new.keys() and len(new) == 14, 'panel')
    total = Counter()
    for setting, current in new.items():
        counts = eligibility(fresh[setting])
        total.update(counts)
        print(*setting, dict(counts), diagnose(fresh[setting], current))
    print('Fresh launch totals', dict(total))
