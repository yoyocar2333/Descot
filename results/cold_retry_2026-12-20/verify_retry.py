"""Independent port handshake, path/clock replay and complete-plan comparisons."""
from collections import Counter
from functools import partial
import json
import lzma
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

from retry import (ADDER, HERE, FROZEN, a, accepted, binary, design, inputs, make_clock,
                   m, prior, profile, require, rtl, sha, tr, vt)

MAGIC = ('t', 'tdg')


def references():
    for archive, _, skip, _ in rtl.PARENTS:
        with lzma.open(HERE.parent / archive / 'raw.jsonl.xz', 'rt') as f:
            for _ in range(skip):
                next(f)
            for item in map(json.loads, f):
                if skip == 4:
                    n, d, rep, mode = item['job']
                    if d or rep:
                        continue
                    key = n, 'square', 'uniform', mode
                else:
                    d, b, s, mode = item['job']
                    if d:
                        continue
                    key = ADDER, b, s, mode
                yield key, item['row']


def check_prefix(row, original):
    # All actions decided strictly before the first result, including preparations,
    # must match. Remove only the hindsight field recorded upon completion.
    boundary = min(e['end'] for e in original['timeline']['events'] if e['action'] == 'prepare_magic')

    def prefix(r):
        events = [{k: v for k, v in e.items() if k != 'success'}
                  for e in r['timeline']['events'] if e['start'] < boundary]
        return (events, [x for x in r['supply'] if x['time'] < boundary],
                [p for p in r['pools'] if p['time_step'] < boundary])
    require(prefix(row) == prefix(original), 'changed before first completion')
    return boundary


def port_stream(row, sites, stress=True):
    """Derive stimuli only from original orders, physical site flags and T launches.
    Expected pulses include retries; retries are never driven as new orders."""
    t = row['timeline']
    require(len(sites) <= 28, 'unsupported interface width')
    lane = {f: 1 << i for i, f in enumerate(sorted(sites))}
    req, expected = [[0] * (t['time_step'] + 2) for _ in range(2)]
    counts, busy, pending, ledger = Counter(), Counter(), {}, []
    for order in row['supply']:
        req[order['time']] |= lane[order['factory']]
    for e in t['events']:
        start, end = e['start'], e['end']
        if e['action'] == 'prepare_magic':
            f = e['factory']
            counts[f] += 1
            ok = not stress or counts[f] > 1
            require(e['success'] is ok and e['attempt'] == counts[f] and f not in pending
                    and end - start == 10 and e['tiles'] == [f], 'completion contract')
            busy.update(range(start, end))
            expected[start] |= lane[f]
            req[end] |= lane[f] << 28
            if ok:
                req[end] |= lane[f] << 56
                pending[f] = (end, counts[f])
        elif e['action'] in MAGIC:
            f = e['magic_factory']
            require(f in pending and pending[f][0] <= start and end == start+1, 'unavailable output')
            ready, ordinal = pending.pop(f)
            for u in range(ready, start+1):
                expected[u] |= lane[f] << 28
            req[start] |= lane[f] << 84
            expected[start] |= lane[f] << 56
            ledger.append((f, ordinal, ready, start, e['source_id']))
    require(not pending and len(ledger) == len(row['supply']) and
            sum(counts.values()) == len(ledger) + (len(counts) if stress else 0), 'unbalanced stock')
    return (req, expected), dict(active_ports=len(counts), attempts=sum(counts.values()),
        accepted=len(ledger), rejected=sum(counts.values())-len(ledger),
        held_steps=sum(x[3]-x[2] for x in ledger), ledger_sha256=sha(binary(ledger)),
        peak_preparing=max(busy.values()), per_port_attempts=dict(sorted(counts.items())))


def simulate_ports(cases):
    iv = Path(os.getenv('IVROOT', '/usr')).resolve()
    lib = iv / 'lib/x86_64-linux-gnu/ivl'
    require(all(rtl.digest(iv / 'bin' / k) == v for k, v in rtl.TOOLS.items()), 'Icarus pin')
    with TemporaryDirectory() as wd:
        with (Path(wd) / 'ports.hex').open('w') as f:
            for requests, expected in cases:
                require(len(requests) == len(expected), 'truncated case')
                f.write('1 0\n')
                f.writelines(f'0 {r:x}\n' for r in requests)
        start = perf_counter()
        subprocess.run([iv / 'bin/iverilog', '-B', lib, '-g2012', '-DCHECK_PORTS',
                        '-s', 'bench', '-o', 'sim', HERE / 'ports.v'], cwd=wd, check=True)
        compiled = perf_counter()
        raw = subprocess.check_output([iv / 'bin/vvp', '-M', lib, 'sim'], cwd=wd)
        end = perf_counter()
    outputs = iter(raw.splitlines())
    for i, (_, expected) in enumerate(cases):
        for u, word in enumerate(expected):
            require(next(outputs, None) == f'{word:028x}'.encode(), f'port trace {i} boundary {u}')
    require(next(outputs, None) is None, 'extra port results')
    return raw, dict(iverilog_wall_s=compiled-start, vvp_wall_s=end-compiled)


def complete(t, case, style, spans, is_adder):
    """Extend the parent slot and footprint checks to explicit unsuccessful attempts."""
    p, pos, arch = case['program'], dict(case['mapping']), case['architecture']
    w, sites = arch['width'], set(arch['magic_states'])
    horizon = t['time_step']
    empty = set(range(w*arch['height'])) - sites - set(pos.values())
    events, space = vt.corr.footprints(t, pos, sites)
    ops = t['complete_source_events']
    ori = a.orientation(pos.items(), w, style)
    adj = vt.audit.grid.adjacent
    busy = {q:set() for q in pos}
    stats = Counter()
    require(len(ops) == len(p['operations']) and max(e['end'] for e in ops) == horizon, 'source')
    for i, (s, op) in enumerate(zip(ops, p['operations'], strict=True)):
        e = events[f'source:{i}']
        k, qs = op['name'], op['qubits']
        require(s['source_id'] == i == e['source_id'] == op['id'] and e['action'] == k
                and all(s[x] == op[x] for x in ('name','predecessors','qubits','clbits'))
                and e['start'] == s['start'] and all(ops[j]['end'] <= s['start'] for j in s['predecessors'])
                and e['end']-e['start'] == m.PROFILE['costs'][k], 'complete DAG')
        for q in qs:
            busy[q].update(range(e['start'], e['end']))
        q = qs[0]
        end = e['end']
        if k in (*MAGIC, 'cx'):
            path = e['native_path']
            z = set(adj(pos[q], w, ori[q] == 0))
            middle = path if k == 'cx' else path[:-1]
            require(middle and set(middle) <= empty and path[0] in z and len(set(path)) == len(path)
                    and all(y in adj(x, w, None) for x, y in zip(path, path[1:]))
                    and set(e['tiles']) == set(path) | {pos[x] for x in qs}, 'path')
            full = [pos[q], *path]
            if k == 'cx':
                full.append(pos[qs[1]])
                require(path[-1] in adj(full[-1], w, ori[qs[1]] == 1), 'target')
            else:
                f = path[-1]
                require(f in sites and f == e['magic_factory'] and path[-2] in
                        adj(f, w, f in t['time_profile']['factory_Z_vertical']), 'port orientation')
                slot = vt.corr.validate_slot(i, op, e, events, 0, pos[q], empty, z)
                end = slot['end']
                busy[q].add(slot['start'])
                stats['helper_wait'] += slot['start'] - slot['available']
            label = 'cx' if k == 'cx' else 'joint'
            stats[label+'_middle'] += len(middle)
            stats[label+'_bends'] += sum(y-x != z-y for x, y, z in zip(full, full[1:], full[2:]))
        else:
            require(e['orientation_before'] == {str(j):ori[j] for j in qs}, 'orientation in')
            if k == 'h':
                ori[q] ^= 1
            require(e['orientation_after'] == {str(j):ori[j] for j in qs}
                    and e['clbits'] == op['clbits'] and set(e['tiles']) == {pos[j] for j in qs},
                    'local operation')
        require(s['end'] == end, 'premature release')
    if is_adder:
        for op, (lo, hi) in zip(a.inspect_qasm(a.SOURCE)['operations'], spans, strict=True):
            require(all(max(s['end'] for s in ops[slice(*spans[j])]) <= min(s['start'] for s in ops[lo:hi])
                        for j in op['predecessors']), 'macro order')
    require(len(t['data_lifetimes']) == len(pos) and len(t['factory_tiles_live']) == len(sites)
            and {e['tile'] for e in t['factory_tiles_live'] if e['start']==0 and e['end']==horizon} == sites,
            'lifetime')
    for q, life in enumerate(t['data_lifetimes']):
        idle = sorted(set(range(horizon))-busy[q])
        require(life == dict(qubit=q, start=0, end=horizon, initial_tile=pos[q], final_tile=pos[q],
                             protected_idle_steps=idle, busy_steps=sorted(busy[q])), 'idle')
        stats['idle_active'] += len(idle)
    return dict(**space, **stats)


def validate(job, row, case, spans, router, old):
    name, board, style, mode = job
    if 'error' in row:
        return dict(job=job, error=row['error'], time_step=None, budget=row['budget'])
    t, cost, timing = row['timeline'], row['budget'], row['timing']
    limit = a.CPU if name == ADDER else 1
    require(cost['accepted'] and cost['limit_cpu_seconds'] == limit and
            timing['compile_cpu_s'] == cost['consumed_cpu_seconds'] <= limit and
            timing['compile_wall_s'] == cost['wall_seconds'], 'CPU budget')
    require(t['time_profile'] == profile(job) and row['mode'] == mode and
            all(t[k] is None for k in vt.NULLS) and t['shots'] == t['mu'] == 0
            and not t['physical_coded_circuit'], 'profile')
    require(sha(vt.audit.reader.producer_bytes(t)) == row['raw_timeline_sha256']
            and sha(binary(row['steps'])) == row['plan_sha256'], 'hash')
    boundary = check_prefix(row, old)
    geom = complete(t, case, style, spans, name == ADDER)
    with patch.object(a.joint, 'accepted', accepted):
        pairs = vt.audit.inventory(row, 10, 100, 0)
        with patch.object(a.joint, 'Joint', partial(make_clock, job)):
            checked = vt.audit.replay(case, row, (name,10,100,0,mode), router)
    require(len(pairs) == len(rtl.extract(t)), 'results')
    graph = vt.certify_graph(t, case['program'], row['supply'], mode, 0)
    trials = [x['raw_trials'] for x in row['pools']]
    require(sum(map(len,trials)) == row['tried'], 'orders')
    semantics = (dict(outputs=len(case['program']['terminal_readout']), macros=len(spans))
                 if name == ADDER else vt.semantics(name,case,t))
    return dict(job=job, time_step=t['time_step'], timing=timing, graph=graph, semantics=semantics,
                first_result=boundary, orders=row['tried'], checked=checked, geometry=geom,
                launch_fronts=len(row['steps']), trial_sha256=sha(binary(trials)),
                plan_sha256=row['plan_sha256'], profile_sha256=sha(binary(t['time_profile'])),
                timeline_sha256=row['raw_timeline_sha256'], control_steps=old['timeline']['time_step'],
                control_timeline_sha256=old['raw_timeline_sha256'], idle_pad=geom['idle_active']+len(pairs))


def evaluate(path):
    plan = design()
    require(binary(plan) == FROZEN.read_bytes(), 'freeze')
    data, spans = inputs()
    router = m.base.graph.native_router()
    summary = dict(freeze_sha256=rtl.digest(FROZEN), raw_sha256=rtl.digest(path), unit={}, jobs=[],
                   clocks=dict.fromkeys(vt.NULLS), pairs=[], new_shots=0, mu=0)
    ports, feedback, matched = [], [], {}
    with lzma.open(path, 'rt') as stream:
        require(json.loads(next(stream)) == dict(freeze_sha256=rtl.digest(FROZEN)), 'header')
        for name, (src, case, ref) in data.items():
            pair = json.loads(next(stream))
            require(pair['name'] == name and len(pair['unit']) == 2 and
                    all(x[k] == ref[k] for x in pair['unit'] for k in m.UNIT), 'unit')
            summary['unit'][name] = dict(scmr_time_steps=len(ref['steps']),
                schedule_sha256=ref['schedule_sha256'], source_sha256=rtl.digest(src),
                layout_sha256=sha(binary([case['architecture'], case['mapping']])))
        for job, line, (key, old) in zip(plan['jobs'], stream, references(), strict=True):
            saved = json.loads(line)
            require(list(key) == job == saved['job'], 'order')
            name, board, style, mode = job
            case = data[board if name == ADDER else name][1]
            row = saved['row']
            record = validate(job, row, case, spans, router, old)
            summary['jobs'].append(record)
            matched[key] = record
            if 'error' in record:
                continue
            for field, r, stress in [('control_supply',old,False),('supply',row,True)]:
                io, record[field] = port_stream(r, case['architecture']['magic_states'], stress)
                ports.append(io)
            t = row['timeline']
            slots = rtl.extract(t)
            live = Counter(u for s in slots for u in range(s.ready, s.grant+1))
            record['peak_feedback'] = max(live.values())
            record['controller_fits'] = record['peak_feedback'] <= rtl.LANES
            if record['controller_fits']:
                bindings, _, _ = rtl.assign(slots)
                feedback.extend(rtl.packs(bindings, t['time_step']))
            if name == 'qec_en_n5':
                record['actions_sha256'] = sha(binary(t['events']))
    for key in matched:
        if key[-1] != 'demand':
            continue
        arm = key[:-1]
        left, right = matched[key], matched[(*arm, 'overlap')]
        steps = [x['time_step'] for x in (left, right)]
        pair = dict(setting=list(arm), steps=steps, verdict='incomplete')
        if None not in steps:
            u,v = steps
            pair.update(verdict='win' if v<u else 'tie' if u==v else 'loss', delta=v-u,
                        control_steps=[left['control_steps'],right['control_steps']],
                        same_trials=left['trial_sha256']==right['trial_sha256'],
                        same_paths=left['plan_sha256']==right['plan_sha256'])
            if arm[0] == 'qec_en_n5':
                require(left['actions_sha256'] == right['actions_sha256'], 'negative control')
        summary['pairs'].append(pair)
    wall = {}
    for name, cases, runner in [('ports', ports, simulate_ports), ('feedback', feedback, rtl.simulate)]:
        if cases:
            raw, wall[name] = runner(cases)
            summary[name] = dict(cases=len(cases), boundaries=len(raw.splitlines()), output_sha256=sha(raw))
    return summary, wall


if __name__ == '__main__':
    summary, wall = evaluate(Path(sys.argv[1]) if len(sys.argv)>1 else HERE/'raw.jsonl.xz')
    if len(sys.argv) == 3:
        m.write(Path(sys.argv[2]), binary(dict(summary, replay_wall=wall)))
    else:
        published = m.read(HERE/'summary.json')
        published.pop('replay_wall')
        require(summary == published, 'deterministic replay')
    for row in summary['pairs']:
        print(row)
    print(wall)
