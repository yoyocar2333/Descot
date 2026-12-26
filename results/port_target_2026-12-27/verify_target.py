"""Rebuild launch decisions from events, then replay native trials and RTL + netlist."""
from collections import Counter, defaultdict
import json
import lzma
from pathlib import Path
import sys
from unittest.mock import patch

from importlib.util import module_from_spec, spec_from_file_location
from target import ARMS, PREV, HERE, PIN, binary, design, m, o, policies, require, rtl, sha, select


def previous(name):
    # Multiple archived experiments have a file named check.py.
    spec = spec_from_file_location('online26_' + name, PREV / (name + '.py'))
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


prior = previous('check')
first_difference = previous('explain').first_difference


def allocate(targets, positions, free, width):
    """Independent greedy allocator. No access to the driver or to future routes."""
    remaining = set(free)
    picks = []
    for child in targets:
        r, c = divmod(positions[child], width)
        _, site = min((abs(r - p // width) + abs(c - p % width), p) for p in remaining)
        picks.append(site)
        remaining.remove(site)
    return picks


def audit(row, policy, case):
    """Rebuild inventory from empty, checking even the launches that issued nothing."""
    require(policy in ARMS, 'arm')
    t = row['timeline']
    src = t['complete_source_events']
    arch = case['architecture']
    sites = set(arch['magic_states'])
    pos = dict(case['mapping'])
    children = {i: src[s] for i, s in enumerate(case['program']['routed_source_ids'])
                if src[s]['name'] in ('t', 'tdg')}
    parents = {i: src[c['predecessors'][0]] for i, c in children.items()}
    positions = {i: pos[c['qubits'][0]] for i, c in children.items()}
    launches, orders, takes = defaultdict(list), defaultdict(list), defaultdict(list)
    for i, p in parents.items():
        if p['name'] == 'cx':
            launches[p['start']].append(i)
    for e in t['events']:
        if e['action'] in ('t', 'tdg'):
            takes[e['start']].append(e['magic_factory'])
    for e in row['supply']:
        require(e['trigger'] in ('ready', 'cx_launch'), 'phase')
        orders[e['time'], e['trigger']].append(e)
    stock = {}
    log = []
    counts = Counter(dict(launches=0, blocked=0, zero=0, early=0, ready=0, members=0,
                          target_changes=0, site_set_changes=0, fallback=0))
    times = set(launches) | set(takes) | {k for k, _ in orders}
    for u in sorted(times):
        ready = orders[u, 'ready']
        for e in ready:
            site = e['factory']
            require(site in sites and site not in stock and e['requested'] and
                    all(parents[i]['end'] <= u <= children[i]['start'] for i in e['requested']),
                    'ready eligibility')
            stock[site] = u
            counts['ready'] += 1
            counts['members'] += len(e['requested'])
        for f in takes[u]:
            require(f in stock and stock.pop(f) + 11 <= u, 'missing valid')
        group = orders[u, 'cx_launch']
        new = launches[u]
        if not new:
            require(not group, 'spurious launch')
            continue
        active = [i for i, c in children.items() if parents[i]['start'] <= u < c['start']]
        mid = [i for i in active if parents[i]['start'] < u < parents[i]['end']]
        free = sites.difference(stock, takes[u])
        n = 0 if mid else min(len(free), max(0, len(active) - len(stock)))
        require(len(group) == n, 'issue count')
        require(all(e['requested'] == active for e in group), 'membership')
        targets = {'batch': active[:n], 'new_first': (new + [i for i in active if i not in new])[:n]}
        starts = {i: (parents[i]['start'], parents[i]['end']) for i in active}
        for arm in ARMS:
            members, wants = select(arm, u, starts, len(stock))
            require(members == ([] if mid else active) and wants[:len(free)] == targets[arm],
                    'same-state selector')
        picks = {k: allocate(v, positions, free, arch['width']) for k, v in targets.items()}
        require(picks[policy] == [e['factory'] for e in group], 'port choice')
        counts.update(launches=1, blocked=int(bool(mid)), zero=int(n == 0), early=n,
                      members=n * len(active), fallback=max(0, n - len(new)),
                      target_changes=int(targets['batch'] != targets['new_first']),
                      site_set_changes=int(set(picks['batch']) != set(picks['new_first'])))
        log.append(dict(time=u, active=active, mid=mid, stock=sorted(stock), free=sorted(free),
                        n=n, targets=targets, picks=picks))
        stock.update({site: u for site in picks[policy]})
    require(not stock, 'unconsumed')
    first = next((e for e in log if set(e['picks']['batch']) != set(e['picks']['new_first'])), None)
    return dict(counts, decisions_sha256=sha(binary(log)), first_site_change=first)


def site_trace(row):
    orders = defaultdict(list)
    for e in row['supply']:
        orders[e['time']].append((e['trigger'], e['factory']))
    return dict(orders)


def compare(x, y):
    a, b = site_trace(x), site_trace(y)
    counts = lambda t: {u: len(v) for u, v in t.items()}
    return dict(first_order_difference=first_difference(a, b),
                first_count_difference=first_difference(counts(a), counts(b)),
                same_events=x['timeline']['events'] == y['timeline']['events'],
                same_trials=x['pools'] == y['pools'], same_steps=x['steps'] == y['steps'])


def report(path):
    cfg = design()
    require(binary(cfg) == PIN.read_bytes() and m.base.deps() == cfg['inherited']['environment'], 'freeze')
    cases, spans = o.h.inputs()
    router = m.base.graph.native_router()
    result = dict(freeze_sha256=rtl.digest(PIN), raw_sha256=rtl.digest(path), unit={},
                  clocks=dict.fromkeys(prior.vt.NULLS), held_out=0, new_shots=0, mu=0)
    with lzma.open(PREV / 'raw.jsonl.xz', 'rt') as stream:
        for _ in range(6):
            next(stream)
        refs = {tuple(item['job']): item['row'] for item in map(json.loads, stream)
                if item['job'][-1] in ('batch', 'fresh')}
    tests, records, panels = [], {}, []
    with lzma.open(path, 'rt') as stream, policies(), patch.object(prior, 'boundaries', audit):
        require(json.loads(next(stream)) == {'freeze_sha256': rtl.digest(PIN)}, 'header')
        for name, (source, case, ref) in cases.items():
            unit = json.loads(next(stream))
            require(unit['name'] == name and len(unit['unit']) == 2 and
                    all(r[k] == ref[k] for r in unit['unit'] for k in m.UNIT), 'unit/off')
            result['unit'][name] = dict(scmr_time_steps=len(ref['steps']),
                schedule_sha256=ref['schedule_sha256'], source_sha256=rtl.digest(source),
                layout_sha256=sha(binary([case['architecture'], case['mapping']])),
                full_case_sha256=sha(binary(case)))
        require(result['unit'] == m.read(PREV / 'summary.json')['unit'], 'source/layout')
        for job, item in zip(cfg['jobs'], map(json.loads, stream), strict=True):
            key = tuple(job)
            require(item['job'] == job and key not in records, 'job order')
            _, name, board, _, arm = job
            row = item['row']
            case = cases[board if name == o.ADDER else name][1]
            rec, bus = prior.validate(job, row, case, spans, router, None)
            if rec['time_step'] is not None:
                require(rec['interface']['fits'], 'lane overflow: keep row, stop verification')
                require(rec['profile_sha256'] == cfg['profile_sha256'][len(records)], 'time profile')
                if arm == 'batch':
                    require(all(row[k] == refs[key][k] for k in
                                ('timeline', 'supply', 'steps', 'trace', 'pools')), 'batch drift')
                else:
                    rec['vs_previous_fresh'] = compare(refs[(*key[:-1], 'fresh')], row)
            records[key] = rec
            tests.extend(bus)
            print(*job, rec['time_step'], flush=True)
            if arm == 'new_first':
                new_row = row
            if len(records) % 2 == 0:
                a, b = (records[(*key[:-1], k)] for k in ARMS)
                x, y = a['time_step'], b['time_step']
                panel = dict(setting=job[:-1], batch=x, new_first=y, result='incomplete')
                if None not in (x, y):
                    panel.update(delta=y-x, result='win' if y < x else 'loss' if y > x else 'tie',
                                 **compare(refs[(*key[:-1], 'batch')], new_row))
                panels.append(panel)

    result.update(jobs=list(records.values()), pairs=panels)
    result['bridge'], wall = prior.verify.simulate(tests)
    return result, wall


if __name__ == '__main__':
    root = Path(sys.argv[1]) if len(sys.argv) == 2 else HERE
    result, wall = report(root / 'raw.jsonl.xz')
    out = root / 'summary.json'
    if len(sys.argv) == 2:
        m.write(out, binary(dict(result, replay_wall=wall)))
    else:
        expected = m.read(out)
        expected.pop('replay_wall')
        require(binary(result) == binary(expected), 'summary drift')
    print(Counter(p['result'] for p in result['pairs']), result['bridge'], wall)
