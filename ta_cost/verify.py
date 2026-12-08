"""Independent checks of saved full-source DAG, action durations and leases."""
from collections import Counter

from .model import PROFILE


def verify(program, architecture, mapping, record):
    n, end = program['logical_qubits'], record['time_step']
    events, leases = record['events'], record['reservations']
    sources = record['complete_source_events']
    if [s['source_id'] for s in sources] != list(range(len(program['operations']))):
        raise ValueError('Missing or duplicated full-source operations')
    for op, s in zip(program['operations'], sources):
        if any(s[k] != op[k] for k in ['name', 'qubits', 'clbits', 'predecessors']):
            raise ValueError('Source semantics/dependencies changed')
        if not 0 <= s['start'] <= s['end'] <= end:
            raise ValueError('Source outside complete makespan')
        if any(sources[p]['end'] > s['start'] for p in s['predecessors']):
            raise ValueError('Quantum/classical dependency violated')
    for e in events:
        if e['end'] - e['start'] != PROFILE['costs'][e['action']] or not 0 <= e['start'] <= e['end'] <= end:
            raise ValueError('Invalid action duration')
        if e['action'] != 'commit' and e['end'] > e['start']:
            for tile in e['tiles']:
                if not any(r['owner'] == e['owner'] and r['start'] <= e['start'] and r['end'] >= e['end'] and tile in r['tiles'] for r in leases):
                    raise ValueError('Action footprint not reserved for full duration')
    if [(e['start'], e['end']) for e in events if e['action'] == 'commit'] != [(i, i + 1) for i in range(end)]:
        raise ValueError('Commit must advance exactly one common time step')
    for i, a in enumerate(leases):
        if not 0 <= a['start'] < a['end'] <= end or any(t < 0 or t >= architecture['width'] * architecture['height'] for t in a['tiles']):
            raise ValueError('Off-board or invalid lease')
        for b in leases[i + 1:]:
            if a['owner'] != b['owner'] and a['start'] < b['end'] and b['start'] < a['end'] and set(a['tiles']) & set(b['tiles']):
                raise ValueError('Overlapping footprints')
    pos, orient = dict(mapping), {q: 0 for q in range(n)}
    effects = []
    consumed = set()
    ordered = sorted(enumerate(events), key=lambda item: (item[1]['start'], item[0]))
    w = architecture['width']
    def neighbors(tile, axis=None):
        x, y = tile % w, tile // w
        return [yy * w + xx for xx, yy in [(x, y - 1), (x, y + 1), (x - 1, y), (x + 1, y)]
                if 0 <= xx < w and 0 <= yy < architecture['height'] and (axis is None or int(yy != y) == axis)]
    for _, e in ordered:
        for at, kind, q, value in effects[:]:
            if at <= e['start']:
                (pos if kind == 'position' else orient)[q] = value
                effects.remove((at, kind, q, value))
        name, qs = e['action'], e.get('qubits', [])
        sid = e.get('source_id')
        if sid is not None:
            qs = sources[sid]['qubits']
        owner_qs = set(qs)
        if name not in {'initialize', 'release', 'commit', 'prepare_magic'}:
            if any(tile in {p for q, p in pos.items() if q not in owner_qs} for tile in e['tiles']):
                raise ValueError('Action crosses another live data patch')
        if name == 'h':
            orient[qs[0]] ^= 1
        elif name == 'initialize' and qs:
            orient[qs[0]] = 0
        elif name == 'rotate':
            if len(e['tiles']) != 2 or not any(p in neighbors(pos[qs[0]]) for p in e['tiles'] if p != pos[qs[0]]):
                raise ValueError('Rotation missing adjacent helper')
            effects.append((e['end'], 'orientation', qs[0], orient[qs[0]] ^ 1))
        elif name == 'move':
            if e['to_tile'] not in neighbors(e['from_tile']) or set(e['tiles']) != {e['from_tile'], e['to_tile']}:
                raise ValueError('Move not neighboring')
            if 'magic_factory' not in e:
                effects.append((e['end'], 'position', qs[0], e['to_tile']))
        elif name in {'s', 'sdg'}:
            helper = set(e['tiles']) - {pos[qs[0]]}
            if len(helper) != 1 or not helper <= set(neighbors(pos[qs[0]], 1 ^ orient[qs[0]])):
                raise ValueError('S lacks empty Z-side tile')
        elif name in {'cx', 't', 'tdg'}:
            path = e['native_path']
            if len(set(path)) != len(path) or any(b not in neighbors(a) for a, b in zip(path, path[1:])):
                raise ValueError('Nonlocal/self-intersecting native path')
            if not path or path[0] not in neighbors(pos[qs[0]], 1 ^ orient[qs[0]]):
                raise ValueError('Invalid control/data Z boundary')
            if name == 'cx':
                if set(path) & (set(pos.values()) | set(architecture['magic_states'])):
                    raise ValueError('CNOT path requires empty intermediate tiles')
                if path[-1] not in neighbors(pos[qs[1]], orient[qs[1]]):
                    raise ValueError('Invalid target X boundary')
                if set(e['tiles']) != {pos[qs[0]], pos[qs[1]], *path}:
                    raise ValueError('CNOT footprint incomplete')
            else:
                f = e['magic_factory']
                moves = sorted((m for m in events if m['action'] == 'move' and m.get('source_id') == sid), key=lambda m: m['start'])
                if not moves or moves[0]['from_tile'] != f or moves[-1]['to_tile'] != path[0]:
                    raise ValueError('Missing magic transport')
                if len(moves) != len(path) - 1 or [m['from_tile'] for m in moves] + [moves[-1]['to_tile']] != list(reversed(path)):
                    raise ValueError('Magic path changed')
                if moves[0]['start'] != sources[sid]['start'] or moves[-1]['end'] != e['start'] or any(a['end'] != b['start'] for a, b in zip(moves, moves[1:])):
                    raise ValueError('Non-contiguous magic transport/injection')
                prep = next((i for i, p in enumerate(events) if p['action'] == 'prepare_magic' and p['factory'] == f
                             and p['end'] <= moves[0]['start'] and i not in consumed), None)
                if prep is None:
                    raise ValueError('Unprepared or double-consumed magic state')
                consumed.add(prep)
        if name in {'cx', 't', 'tdg', 'h', 'x', 'y', 'z', 'id', 's', 'sdg', 'measure', 'barrier'}:
            if sid is None or e['end'] != sources[sid]['end']:
                raise ValueError('Source action completion missing')
    if [life['qubit'] for life in record['data_lifetimes']] != list(range(n)):
        raise ValueError('Inactive declared data lost')
    for life in record['data_lifetimes']:
        busy, idle = set(life['busy_steps']), set(life['protected_idle_steps'])
        if life['start'] != 0 or life['end'] != end or busy & idle or busy | idle != set(range(end)):
            raise ValueError('Incomplete data lifetime/wait accounting')
        expected_busy = set()
        for e in events:
            if e['action'] in {'initialize', 'release', 'commit', 'prepare_magic'}:
                continue
            qs = sources[e['source_id']]['qubits'] if 'source_id' in e else e.get('qubits', [])
            if life['qubit'] in qs:
                expected_busy.update(range(e['start'], e['end']))
        if busy != expected_busy:
            raise ValueError('Busy/wait ledger differs from actual actions')
    if record['action_counts'] != dict(Counter(e['action'] for e in events)):
        raise ValueError('Action count mismatch')
    return dict(complete_source_operations=len(sources), outputs=sum(op['name'] == 'measure' for op in program['operations']),
                resource_reservations=len(leases), checked_actions=len(events), time_step=end, valid=True)
