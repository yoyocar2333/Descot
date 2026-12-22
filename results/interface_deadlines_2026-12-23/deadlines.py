"""Latest feasible controller deadlines on immutable native paths and resource orders."""
from collections import defaultdict
from copy import deepcopy
from heapq import heapify, heappop, heappush
from pathlib import Path
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
BASE = HERE.parent/'registered_feedback_2026-12-22'
sys.path.insert(0, str(BASE))
import verify_pair as parent
from verify_pair import ADDER, binary, h, m, require, rtl, sha, vt

MAGIC = ('t', 'tdg')


def latest(bounds, edges):
    """Largest simultaneous nonnegative shifts. Edge a->b means dx[a] <= gap + dx[b]."""
    incoming = defaultdict(list)
    for a, b, gap, _ in edges:
        require(a in bounds and b in bounds and gap >= 0, 'infeasible reference edge')
        incoming[b].append((a, gap))
    dist = dict(bounds)
    require(min(dist.values()) >= 0, 'reference beyond horizon')
    q = [(d, a) for a, d in dist.items()]
    heapify(q)
    # Reversed shortest paths from common deadline. Zero-gap cycles are legal.
    while q:
        d, b = heappop(q)
        if d == dist[b]:
            for a, gap in incoming[b]:
                if d + gap < dist[a]:
                    dist[a] = d + gap
                    heappush(q, (dist[a], a))
    return dist


def verify_maximum(bounds, edges, dx):
    """Independent certificate: every value has a tight path to a terminal bound."""
    require(set(dx) == set(bounds) and all(type(x) is int and 0 <= x <= bounds[a]
                                          for a, x in dx.items()), 'shift range')
    back = defaultdict(set)
    for a, b, gap, _ in edges:
        require(dx[a] <= gap + dx[b], 'collision or violated precedence')
        if dx[a] == gap + dx[b]:
            back[b].add(a)
    reached = {a for a in dx if dx[a] == bounds[a]}
    todo = list(reached)
    while todo:
        for a in back[todo.pop()] - reached:
            reached.add(a)
            todo.append(a)
    require(reached == set(dx), 'not maximal: no tight path')


def macro_pairs(name, spans):
    if name == ADDER:
        ops = parent.a.inspect_qasm(parent.a.SOURCE)['operations']
        ids = [range(lo, hi) for lo, hi in spans]
    elif name == 'simon_n6':
        ops = parent.a.inspect_qasm(m.base.SRC)['operations']
        ids = [r['lowered_ids'] for r in m.base.lower(m.base.SRC)[1]['source_map']]
    else:
        return
    for i, op in enumerate(ops):
        for j in op['predecessors']:
            for u in ids[j]:
                for v in ids[i]:
                    yield u, v


def constraints(job, row, case, spans):
    """One actor per full op and per site order. Rigid internal protocol offsets."""
    delay, name, _, _, mode = job
    t = row['timeline']
    src = t['complete_source_events']
    horizon = t['time_step']
    edges, actor, bounds = [], {}, {}
    pending, per_sid, last = {}, {}, {}

    def link(a, end, b, start, kind):
        edges.append((a, b, start-end, kind))

    def source(i):
        return f'source:{i}'

    def precede(i, j, kind):
        link(source(i), src[i]['end'], source(j), src[j]['start'], kind)

    for s in src:
        i = s['source_id']
        bounds[source(i)] = horizon-s['end']
        for j in s['predecessors']:
            precede(j, i, 'source')
    for i, j in macro_pairs(name, spans):
        precede(i, j, 'macro')

    for e in t['events']:
        k, a = e['action'], e['owner']
        if k in ('initialize', 'release', 'commit'):
            continue
        if k == 'prepare_magic':
            f = e['factory']
            require(f not in pending, 'occupied site')
            pending[f] = e
            bounds[a] = horizon-e['end']-1
            node = a
        elif k == 'register_valid':
            node = pending[e['factory']]['owner']
        elif 'parent' in e:
            node = source(e['parent'])
        else:
            node = source(e['source_id'])
        require(a not in actor and node in bounds, 'actor')
        actor[a] = node
        if k in MAGIC:
            i = e['source_id']
            order = pending.pop(e['magic_factory'])
            per_sid[i] = order
            link(order['owner'], order['end']+1, node, e['start'], 'inventory')
        if e['end'] > e['start']:
            for tile in e['tiles']:
                if tile in last:
                    u, end = last[tile]
                    link(u, end, node, e['start'], 'tile')
                last[tile] = node, e['end']
    require(not pending and len(per_sid) == len(row['supply']), 'site balance')

    # Replay a *static* issue plan. Preserve release conditions, outstanding
    # request membership constraints and simultaneous issue within a batch.
    batches = {}
    for r in row['supply']:
        k, u, phase = r['owner'], r['time'], r['trigger']
        require(phase == 'ready' or (mode == 'overlap' and phase == 'cx_launch'), 'trigger')
        first = batches.setdefault((u, phase), k)
        if first != k:
            edges.extend([(first, k, 0, 'batch'), (k, first, 0, 'batch')])
        for rid in r['requested']:
            i = case['program']['routed_source_ids'][rid]
            j, = src[i]['predecessors']
            p = src[j]
            release = p['start'] if phase == 'cx_launch' and p['name'] == 'cx' else p['end']
            link(source(j), release, k, u, phase)
            link(k, u, source(i), src[i]['start'], 'outstanding')

    lanes = {}
    for lane, s in rtl.assign(rtl.extract(t))[0]:
        if lane in lanes:
            prev = lanes[lane]
            link(source(prev.sid), prev.grant+1, source(s.sid), s.ready, 'feedback_lane')
        lanes[lane] = s
    return bounds, edges, actor, per_sid


def shift(row, actor, dx):
    # Original search fronts remain exclusively in the parent archive.
    t = deepcopy({k:v for k,v in row['timeline'].items() if k != 'fronts'})
    supply = deepcopy(row['supply'])
    for x in supply:
        x['time'] += dx[x['owner']]
    for group in ('events', 'reservations'):
        for e in t[group]:
            if e.get('action') in ('commit','release','initialize'):
                continue
            for field in ('start','end','readout','available','results_at'):
                if field in e:
                    e[field] += dx[actor[e['owner']]]
        t[group].sort(key=lambda e:e['start'])
    for s in t['complete_source_events']:
        delta = dx[f"source:{s['source_id']}"]
        s['start'] += delta
        s['end'] += delta
    busy = defaultdict(set)
    for e in t['events']:
        if 'source_id' in e:
            qs = t['complete_source_events'][e['source_id']]['qubits']
        elif 'parent' in e:
            qs = e['qubits']
        else:
            continue
        for q in qs:
            busy[q].update(range(e['start'],e['end']))
    for life in t['data_lifetimes']:
        used = busy[life['qubit']]
        life.update(busy_steps=sorted(used),
                    protected_idle_steps=sorted(set(range(t['time_step']))-used))
    return dict(timeline=t, supply=sorted(supply, key=lambda x:x['time']))


def check_shift(job, new, case, spans):
    d, name, board, style, mode = job
    t = new['timeline']
    validate = vt.corr.validate_slot

    def slot(i, op, e, ev, legacy, *args):
        require(legacy == 0, 'checker version')
        return validate(i, op, e, ev, d, *args)

    with patch.object(vt.corr, 'validate_slot', slot):
        geo = parent.base.complete(t, case, style, spans, name == ADDER)
    if name != ADDER:
        vt.semantics(name, case, t)
    return geo
