"""Offline delivery deadlines on frozen Fresh paths. No native search or scoring."""
from collections import Counter, defaultdict, deque
from pathlib import Path
import json
import lzma
import sys
from time import process_time, perf_counter

HERE = Path(__file__).resolve().parent
PORT = HERE.parent / 'port_target_2026-12-27'
TRACE = HERE.parent / 'joint_trace_2026-12-24'
sys.path[:0] = [str(PORT), str(TRACE)]
import compare_fresh as cf
import verify_target as vt
import retime as rt
from check24 import invariant
from target import binary, m, o, require, rtl, sha

c = rt.c
PARENT = vt.PREV
PIN = HERE / 'freeze.json'
BASE = 'f9c1eb097b119450c282e8ad24e10e34c39a07fb'


def design():
    p = vt.design()
    require(binary(p) == vt.PIN.read_bytes() and m.base.deps() == p['inherited']['environment'],
            'parent contract and dependency lock')
    files = [HERE/'slack.py', HERE/'test_slack.py', TRACE/'retime.py', TRACE/'check24.py',
             c.HERE/'capture.py', c.HERE/'deadlines.py', PORT/'compare_fresh.py', vt.PIN,
             PORT/'raw.jsonl.xz', PORT/'summary.json', m.ROOT/'requirements-lock.txt']
    return dict(base=BASE, files={str(f.relative_to(m.ROOT)): rtl.digest(f) for f in files},
                settings=[j[:-1] for j in p['jobs'] if j[-1] == 'new_first'],
                scope='Development. 14 archived Fresh jobs. New-first is a path and time reference. '
                      'No new compiles, scoring, resource limits, arm selection or trial changes.',
                method='Nonnegative shifts only. Fixed bindings and lane/tile order, rigid offsets. '
                       'Fresh orders synchronized with all listed CX starts. Ready waits for finish. '
                       'Preserve batches and outstanding membership. This is static, not online.',
                focus='Every Fresh cx_launch order while another outstanding CX is mid-flight. '
                      'Flag first divergence from new_first separately. Keep both signs and ties.',
                check='Certify all latest shifts. For every focal state, keep its order fixed and '
                      'delay its actual take to deadline, then deadline+1. Minimize propagation '
                      'by forward closure. Validate every full witness and four sign phases '
                      'on RTL and synthesized bridge. Stop on any mismatch. No stochastic inputs.',
                budgets=p['budgets'], fixed=p['fixed'], new_shots=0, mu=0, held_out=0)


def synchronise(edges):
    """Fresh names only newly launched parents. A one-sided release would allow mid-CX issue."""
    reverse = []
    for a, b, gap, kind in edges:
        if kind == 'cx_launch':
            require(gap == 0, 'not a fresh launch')
            reverse.append((b, a, 0, 'same_launch'))
    return edges + reverse


def force_take(bounds, edges, take, delay):
    """Least downstream shifts for a delayed take, including zero-gap cycles.

    Every increase follows a necessary inequality. Verify all inequalities and
    a tight path from the imposed delay to every positive shift.
    """
    require(type(delay) is int and delay >= 0 and take in bounds, 'delay')
    out = defaultdict(list)
    for a, b, gap, _ in edges:
        require(gap >= 0 and a in bounds and b in bounds, 'edge')
        out[a].append((b, gap))
    dx = dict.fromkeys(bounds, 0)
    dx[take] = delay
    todo = deque([take])
    while todo:
        a = todo.popleft()
        for b, gap in out[a]:
            if dx[b] < dx[a] - gap:
                dx[b] = dx[a] - gap
                todo.append(b)
    reached = {take}
    todo.append(take)
    while todo:
        a = todo.popleft()
        for b, gap in out[a]:
            if b not in reached and dx[b] == dx[a] - gap:
                reached.add(b)
                todo.append(b)
    require(all(dx[a] <= dx[b]+g for a,b,g,_ in edges) and
            all(a in reached or d == 0 for a,d in dx.items()), 'minimal shifts')
    return dx


def witness(bounds, edges, latest, root):
    """One tight suffix to the deadline, with edge IDs for independent inspection."""
    out = defaultdict(list)
    for i, (a,b,g,_) in enumerate(edges):
        if latest[a] == latest[b]+g:
            out[a].append((b,i))
    todo, seen = deque([root]), {root: None}
    while todo:
        a = todo.popleft()
        if latest[a] == bounds[a]:
            terminal, path = a, []
            while seen[a] is not None:
                path.append(seen[a])
                a = edges[path[-1]][0]
            require(sum(edges[i][2] for i in path)+bounds[terminal] == latest[root], 'suffix')
            return dict(edge_ids=path[::-1], terminal=terminal, terminal_gap=bounds[terminal])
        for b,i in out[a]:
            if b not in seen:
                seen[b] = i
                todo.append(b)
    raise ValueError('missing tight suffix')


def mid_parents(src, now):
    return sorted({p['source_id'] for t in src if t['name'] in ('t','tdg') and now < t['start']
                   for p in [src[t['predecessors'][0]]]
                   if p['name'] == 'cx' and p['start'] < now < p['end']})


def check_phase(new, ids):
    src = new['timeline']['complete_source_events']
    for order in new['supply']:
        for i in order['requested']:
            child = src[ids[i]]
            j, = child['predecessors']
            p = src[j]
            u = order['time']
            require(child['name'] in ('t','tdg') and u <= child['start'], 'outstanding')
            if order['parent_trigger'] == 'cx_launch':
                require(p['name'] == 'cx' and u == p['start'], 'launch lost')
            else:
                require(order['parent_trigger'] == 'ready' and u >= p['end'], 'ready')


def ledger(row, other, orders, latest, ids, first):
    """Bind by port and order owner. A target identifies a siting hint, never ownership."""
    src = row['timeline']['complete_source_events']
    alt = other['timeline']['complete_source_events']
    alt_ports = {e['source_id']: e['magic_factory'] for e in other['timeline']['events']
                 if e['action'] in ('t','tdg')}
    consumers = {order['owner']: sid for sid, order in orders.items()}
    require(len(orders) == len(consumers) == len(row['supply']), 'bijection')
    offsets = Counter()
    records = []
    for r in row['supply']:
        u, phase, owner = r['time'], r['trigger'], r['owner']
        index = offsets[u, phase]
        offsets[u, phase] += 1
        target = ids[r['requested'][index]]
        sid = consumers[owner]
        port = r['factory']
        require(orders[sid]['factory'] == port and orders[sid]['start'] == u, 'wrong binding')
        take = src[sid]['start']
        valid = u+11
        require(take >= valid, 'early consumption')
        mid = mid_parents(src,u) if phase == 'cx_launch' else []
        records.append(dict(order=owner, port=port, issued=u, valid=valid, trigger=phase,
                            aim=target, consumer=sid, take=take, wait=take-valid,
                            aim_take=src[target]['start'], order_slack=latest[owner],
                            take_slack=latest[f'source:{sid}'], aim_slack=latest[f'source:{target}'],
                            other_consumer_take=alt[sid]['start'], other_consumer_port=alt_ports[sid],
                            other_aim_take=alt[target]['start'], mid=mid, first=u == first))
    return records


def replay(job, row, case, spans, orders, actor, lanes, dx, horizon):
    """Recreate the whole schedule, not a truncated suffix or a local gate estimate."""
    new = rt.materialize(row, actor, dx, horizon, 'launch')
    t = new['timeline']
    t['time_profile'].update(policy='Static Fresh bindings, synchronous CX issue or ready at completion/later',
                             magic_supply='Registered ten-step production. No change to quality or latency.')
    require(invariant(t) == invariant(row['timeline']), 'tile or action change')
    check_phase(new, case['program']['routed_source_ids'])
    geo, _, held, bindings, vectors = rt.check_plan(job, row, new, case, spans, orders, lanes, 'launch')
    require(all(b['order'] == orders[b['sid']]['start']+dx[orders[b['sid']]['owner']]
                for b in bindings), 'port order')
    return dict(time_step=horizon, geometry=geo, held=held, shifted=sum(x>0 for x in dx.values()),
                profile_sha256=sha(binary(t['time_profile'])), events_sha256=sha(binary(t['events'])),
                timeline_sha256=sha(binary(new))), new, bindings, vectors


def certify(setting, row, other, case, spans):
    job = [*setting, 'overlap']
    t = row['timeline']
    change = cf.diagnose(row, other)
    front = change['first_order_difference']
    count = cf.eligibility(row)
    vt.prior.boundaries(row, 'fresh', case)
    vt.audit(other, 'new_first', case)
    tic, cpu = perf_counter(), process_time()
    bounds, edges, actor, orders = c.constraints(job, row, case, spans)
    edges = synchronise(edges)
    built = perf_counter()
    latest = c.latest(bounds, edges)
    c.verify_maximum(bounds, edges, latest)
    solved = perf_counter()
    timing = dict(build_s=built-tic, latest_s=solved-built, graph_cpu_s=process_time()-cpu)
    entries = ledger(row, other, orders, latest, case['program']['routed_source_ids'], front)
    focus = [e for e in entries if e['mid']]
    require(len(focus) == count['mid_orders'] and
            (front is None or any(e['first'] for e in focus)), 'focal selection')
    horizon = t['time_step']
    lanes = c.channel_map(t)
    trials = [('latest', latest, horizon)]
    for e in focus:
        node = f"source:{e['consumer']}"
        e['proof'] = witness(bounds, edges, latest, node)
        for extra in (0, 1):
            d = e['take_slack']+extra
            dx = force_take(bounds, edges, node, d)
            require(dx[e['order']] == 0 and dx[node] == d, 'focal order or take')
            end = horizon + max(v-bounds[k] for k,v in dx.items())
            require(end == horizon+extra, 'wrong finish')
            trials.append((f"{e['order']}+{d}", dx, end))
    notes, raw, vectors = [], [], []
    timing['binding_and_proof_s'] = perf_counter()-solved
    for label, dx, finish in trials:
        wall, cpu = perf_counter(), process_time()
        note, plan, bindings, bus = replay(job,row,case,spans,orders,actor,lanes,dx,finish)
        elapsed = dict(wall_s=perf_counter()-wall, cpu_s=process_time()-cpu)
        timing[label] = elapsed
        notes.append(dict(label=label, **note))
        raw.append(dict(label=label, shifts=dx, bindings=bindings, **plan))
        vectors.append(bus)
    data = dict(setting=setting, bounds=bounds, edges=edges, ledger=entries, trials=raw)
    return dict(focus=focus, change=change, calls=dict(count), trials=notes,
                graph_sha256=sha(binary([bounds,edges])), ledger_sha256=sha(binary(entries))), data, vectors, timing


def breakdown(entries):
    counts = defaultdict(Counter)
    for e in entries:
        k = 'same' if e['aim'] == e['consumer'] else 'cross'
        counts[k].update(total=1, immediate=int(e['wait']==0), zero_slack=int(e['take_slack']==0),
                         immediate_movable=int(e['wait']==0 and e['take_slack']>0),
                         different_slack=int(e['take_slack']!=e['aim_slack']))
    return {k:dict(v) for k,v in counts.items()}


def monitor(records, groups, data):
    lines = iter(data.splitlines())
    for trial, group in zip((s for r in records for s in r['trials']), groups, strict=True):
        stamps = [c.timestamps(lines, v, trial['bindings'], False) for v in group]
        require(len(stamps)==4 and all(x == stamps[0] for x in stamps), 'phase times')
        trial['stamps'] = stamps[0]
    require(next(lines, None) is None, 'extra bus words')


def analyze(plan):
    old, new = (m.read(folder/'summary.json') for folder in (PARENT,PORT))
    require(old['unit'] == new['unit'] and old['clocks'] == new['clocks'], 'source and clocks')
    fresh, strict = cf.rows(PARENT, 'fresh'), cf.rows(PORT, 'new_first')
    require(fresh.keys() == strict.keys() == set(map(tuple, plan['settings'])) and len(fresh)==14,
            'panel')
    cases, spans = o.h.inputs()
    router = m.base.graph.native_router()
    for name, (path, case, ref) in cases.items():
        unit = old['unit'][name]
        require(unit['full_case_sha256'] == sha(binary(case)) and
                unit['source_sha256'] == rtl.digest(path) and
                unit['schedule_sha256'] == ref['schedule_sha256'], 'input pin')
    notes, records, groups, times = [], [], [], []
    for setting in map(tuple, plan['settings']):
        row, other = fresh[setting], strict[setting]
        _, name, board, _ = setting
        case = cases[board if name == o.ADDER else name][1]
        parents = []
        for report, arm, raw in ((old,'fresh',row),(new,'new_first',other)):
            job = [*setting, arm]
            meta, = (s for s in report['jobs'] if s['job']==job)
            require(meta['timeline_sha256'] == raw['raw_timeline_sha256'] and
                    meta['time_step'] == raw['timeline']['time_step'] and
                    meta['plan_sha256'] == sha(binary(raw['steps'])) and
                    meta['actions_sha256'] == sha(binary(raw['timeline']['events'])), 'native hash')
            if arm == 'fresh':
                original, _ = vt.prior.validate(job,raw,case,spans,router,None)
                require(binary(original)==binary(meta), 'native Fresh replay')
            parents.append({k:meta[k] for k in ('job','time_step','timing','plan_sha256',
                            'timeline_sha256','profile_sha256','trial_sha256','actions_sha256')})
        note, data, tests, clocks = certify(setting,row,other,case,spans)
        notes.append(dict(setting=setting, parents=parents, counts=breakdown(data['ledger']), **note))
        records.append(data)
        times.append(clocks)
        groups.extend(tests)
        print(*setting, *(s['time_step'] for s in note['trials']), flush=True)
    return dict(source_and_layout=old['unit'], clocks=old['clocks'], jobs=notes,
                counts=breakdown(e for rec in records for e in rec['ledger'])), records, groups, times


def run(out, saved):
    plan = design()
    require(PIN.read_bytes() == binary(plan), 'design')
    begin = perf_counter()
    summary, records, groups, times = analyze(plan)
    wall = dict(analysis_validation_s=perf_counter()-begin, offline=times)
    vectors = [v for group in groups for v in group]
    if saved:
        previous = m.read(HERE/'summary.json')
        bridge = previous['bridge']
        data = lzma.decompress((HERE/'bus.txt.xz').read_bytes())
    else:
        begin = perf_counter()
        data = c.capture(vectors)
        wall['monitor_s'] = perf_counter()-begin
        bridge, wall['bridge'] = c.parent.simulate(vectors)
    require(sha(b''.join(x.split()[0]+b'\n' for x in data.splitlines()))==bridge['output_sha256'],
            'bridge outputs')
    monitor(records,groups,data)
    raw = b''.join((json.dumps(r,separators=(',',':'))+'\n').encode() for r in records)
    summary.update(bridge=bridge, freeze_sha256=rtl.digest(PIN), raw_sha256=sha(raw),
                   bus_sha256=sha(data), stamp_columns=c.STAMPS, new_native_compiles=0,
                   unit='Joint steps', new_shots=0, mu=0, held_out=0)
    if out:
        out.mkdir(exist_ok=True)
        for filename,payload in [('raw.jsonl.xz',raw),('bus.txt.xz',data)]:
            with lzma.open(out/filename,'xb') as f:
                f.write(payload)
        m.write(out/'summary.json', binary(dict(summary, replay_timing=wall)))
    else:
        previous = m.read(HERE/'summary.json')
        previous.pop('replay_timing')
        require(previous == json.loads(binary(summary)), 'summary drift')
        require(lzma.decompress((HERE/'raw.jsonl.xz').read_bytes())==raw and
                lzma.decompress((HERE/'bus.txt.xz').read_bytes())==data, 'raw drift')
    print(len(groups), summary['counts'], bridge, wall['analysis_validation_s'])


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    args = parser.add_mutually_exclusive_group()
    args.add_argument('--freeze', action='store_true')
    args.add_argument('--save', type=Path)
    args.add_argument('--saved-bus', action='store_true')
    cli = parser.parse_args()
    if cli.freeze:
        m.write(PIN, binary(design()))
    else:
        run(cli.save, cli.saved_bus)
