"""Resource-checked event clock for the TA-specified costs.

Only endpoint sets / occupancy / launch times extend native DASCOT. Native
Dijkstra, enumeration/SA and criticality remain upstream. This is an abstract
tile model, with cold magic supply, not a physical injection implementation.
"""
from collections import Counter
from itertools import combinations
import json
from pathlib import Path
import time


PROFILE = json.loads(Path(__file__).with_name('profile.json').read_text())
ROUTED = {'cx', 't', 'tdg'}
ALLOWED = ROUTED | {'h', 'x', 'y', 'z', 's', 'sdg', 'id', 'measure', 'barrier', 'reset'}


def admit(program):
    """No gate erasure, approximation, kernel extraction, or feedback lowering."""
    ops = program['operations']
    if [op['id'] for op in ops] != list(range(len(ops))):
        raise ValueError('Contiguous complete source IDs required')
    measured = set()
    for op in ops:
        if op['name'] not in ALLOWED or op['params']:
            raise ValueError('Unsupported full-source operation: ' + op['name'])
        if any(p >= op['id'] or p < 0 for p in op['predecessors']):
            raise ValueError('Source DAG must be topological')
        if op['name'] != 'barrier' and measured.intersection(op['qubits']):
            raise ValueError('Only terminal readout supported; retain/reject later operations')
        if op['name'] == 'measure':
            measured.update(op['qubits'])
    return [op['id'] for op in ops if op['name'] in ROUTED]


class TileMapping(dict):
    def __init__(self, mapping, clock, orientations=None):
        super().__init__(mapping)
        self.tile_clock = clock
        self.orientations = dict(clock.orientation if orientations is None else orientations)
        self.trial_used = set()
        self.factory_choices = {}


class TileClock:
    def __init__(self, program, architecture, mapping, router, max_steps=10000):
        self.program = program
        self.source_ids = admit(program)
        self.arch = architecture
        self.mapping = dict(mapping)
        self.initial_mapping = dict(mapping)
        if set(self.mapping) != set(range(program['logical_qubits'])):
            raise ValueError('Every declared qubit needs a live patch, including inactive qubits')
        self.width, self.height = architecture['width'], architecture['height']
        self.factories = {f: {'state': 'empty', 'ready_at': None} for f in architecture['magic_states']}
        if len(set(self.mapping.values())) != len(self.mapping) or set(self.mapping.values()) & self.factories.keys():
            raise ValueError('Data/factory collision')
        if any(not 0 <= p < self.width * self.height for p in [*self.mapping.values(), *self.factories]):
            raise ValueError('Off-board initial patch')
        self.orientation = {q: 0 for q in self.mapping}
        self.router = router
        self.now = 0
        self.max_steps = max_steps
        self.events, self.reservations, self.source_events, self.fronts = [], [], {}, []
        self.pending, self.done, self.started = [], set(), set()
        self.probe_calls = 0
        self.seconds = 0.0
        for q in self.mapping:
            self.event('initialize', 0, 0, [self.mapping[q]], f'init:{q}', qubits=[q], orientation_after=0)

    def neighbors(self, tile, axis=None):
        w, h = self.width, self.height
        vertical = self.router.vertical_neighbors(tile, w, h, omitted_edges=[])
        horizontal = self.router.horizontal_neighbors(tile, w, h, omitted_edges=[])
        return vertical if axis == 1 else horizontal if axis == 0 else vertical + horizontal

    def ports(self, q, basis, mapping=None):
        m = self.mapping if mapping is None else mapping
        o = self.orientation if mapping is None else mapping.orientations
        return self.neighbors(m[q], (1 if basis == 'Z' else 0) ^ o[q])

    def active_tiles(self):
        return {t for r in self.reservations if r['start'] <= self.now < r['end'] for t in r['tiles']}

    def free(self, tile, start, end, owner, ignore_qubits=(), allow_factory=False):
        if not 0 <= tile < self.width * self.height:
            return False
        if tile in {p for q, p in self.mapping.items() if q not in ignore_qubits}:
            return False
        if tile in self.factories and not allow_factory:
            return False
        return not any(r['owner'] != owner and start < r['end'] and r['start'] < end and tile in r['tiles']
                       for r in self.reservations)

    def reserve(self, tiles, start, end, owner, ignore_qubits=(), allow_factory=False, kind='action'):
        tiles = sorted(set(tiles))
        if end < start or start < self.now:
            raise ValueError('Backward reservation')
        if not all(self.free(t, start, end, owner, ignore_qubits, allow_factory) for t in tiles):
            raise ValueError('Occupied footprint')
        if end > start:
            self.reservations.append(dict(start=start, end=end, tiles=tiles, owner=owner, kind=kind))

    def event(self, action, start, end, tiles, owner, **details):
        expected = PROFILE['costs'][action]
        if end - start != expected:
            raise ValueError('Wrong TA duration for ' + action)
        self.events.append(dict(action=action, start=start, end=end, tiles=sorted(set(tiles)), owner=owner, **details))

    def settle(self):
        waiting = []
        for end, sid, effect in self.pending:
            if end > self.now:
                waiting.append((end, sid, effect))
                continue
            if sid is not None:
                self.done.add(sid)
            if effect:
                kind, q, value = effect
                if kind == 'orientation':
                    self.orientation[q] = value
                elif kind == 'position':
                    self.mapping[q] = value
        self.pending = waiting
        for state in self.factories.values():
            if state['state'] == 'preparing' and state['ready_at'] <= self.now:
                state['state'] = 'ready'

    def commit(self):
        if self.now >= self.max_steps:
            raise RuntimeError('Frozen model time-step limit reached; reject incomplete result')
        self.event('commit', self.now, self.now + 1, [], 'clock')
        self.now += 1
        self.settle()

    def source(self, op, end):
        sid = op['id']
        if sid in self.started or not set(op['predecessors']) <= self.done:
            raise ValueError('Duplicate source action or unfinished source/classical predecessor')
        self.started.add(sid)
        self.source_events[sid] = dict(source_id=sid, name=op['name'], qubits=op['qubits'],
            clbits=op['clbits'], predecessors=op['predecessors'], start=self.now, end=end)
        if end == self.now:
            self.done.add(sid)
        else:
            self.pending.append((end, sid, None))

    def busy_qubits(self):
        return {q for sid in self.started - self.done for q in self.program['operations'][sid]['qubits']} | {
            q for end, _, effect in self.pending if end > self.now and effect for q in [effect[1]]}

    def local(self):
        """ASAP complete local source actions, including original classical outputs."""
        changed = True
        while changed:
            changed = False
            for op in self.program['operations']:
                sid, name, qs = op['id'], op['name'], op['qubits']
                if sid in self.started or name in ROUTED or not set(op['predecessors']) <= self.done:
                    continue
                if set(qs) & self.busy_qubits():
                    continue
                action = 'initialize' if name == 'reset' else name
                cost = PROFILE['costs'][action]
                owner = f'source:{sid}'
                tiles = [self.mapping[q] for q in qs]
                if name in {'s', 'sdg'}:
                    helper = next((p for p in self.ports(qs[0], 'Z') if self.free(p, self.now, self.now + 1, owner)), None)
                    if helper is None:
                        continue
                    tiles.append(helper)
                self.reserve(tiles, self.now, self.now + cost, owner, qs)
                before = {q: self.orientation[q] for q in qs}
                if name == 'h':
                    self.orientation[qs[0]] ^= 1
                if name == 'reset':
                    self.orientation[qs[0]] = 0
                self.event(action, self.now, self.now + cost, tiles, owner, source_id=sid,
                           orientation_before=before, orientation_after={q: self.orientation[q] for q in qs}, clbits=op['clbits'])
                self.source(op, self.now + cost)
                changed = True

    def prepare(self, factory):
        state = self.factories[factory]
        if state['state'] != 'empty':
            raise ValueError('Factory occupied by preparation or held state')
        end = self.now + PROFILE['costs']['prepare_magic']
        owner = f'factory:{factory}:{self.now}'
        self.reserve([factory], self.now, end, owner, allow_factory=True)
        self.event('prepare_magic', self.now, end, [factory], owner, factory=factory)
        state.update(state='preparing', ready_at=end)

    def demand_supply(self, ready):
        ts = [i for i in ready if self.program['operations'][self.source_ids[i]]['name'] in {'t', 'tdg'}]
        supply = sum(s['state'] in {'preparing', 'ready'} for s in self.factories.values())
        if ts and not self.factories:
            raise ValueError('T/TDG requires declared factory resources')
        for i in ts[:max(0, len(ts) - supply)]:
            q = self.program['operations'][self.source_ids[i]]['qubits'][0]
            free = [f for f, s in self.factories.items() if s['state'] == 'empty' and self.free(f, self.now, self.now + 10, 'new', allow_factory=True)]
            if free:
                p = self.mapping[q]
                self.prepare(min(free, key=lambda f: (abs(f % self.width - p % self.width) + abs(f // self.width - p // self.width), f)))

    def trial_mapping(self, mapping):
        return TileMapping(mapping, self, mapping.orientations)

    def pairs(self, indexed_gate, mapping, to_remove):
        """Replace only endpoint sets; native graph and Dijkstra stay upstream."""
        _, qs = indexed_gate
        if len(qs) == 2:
            return [(a, b) for a in self.ports(qs[0], 'Z', mapping) for b in self.ports(qs[1], 'X', mapping)]
        p = mapping[qs[0]]
        fs = sorted((f for f, s in self.factories.items() if s['state'] == 'ready' and f not in mapping.trial_used),
                    key=lambda f: (abs(f % self.width - p % self.width) + abs(f // self.width - p // self.width), f))
        pairs = []
        mapping.factory_choices = {}
        for f in fs:
            for a in self.ports(qs[0], 'Z', mapping):
                for b in self.neighbors(f, 0):  # native factory's horizontal port
                    if (a, b) not in mapping.factory_choices:
                        pairs.append((a, b))
                        mapping.factory_choices[a, b] = f
        return pairs

    def accepted(self, indexed_gate, path, mapping):
        if len(indexed_gate[1]) == 1:
            f = mapping.factory_choices[path[0], path[-1]]
            mapping.trial_used.add(f)
            return path + [f]
        return path

    def move(self, q, destination):
        """Explicit neighboring data Move, not an automatically added heuristic."""
        if destination not in self.neighbors(self.mapping[q]) or q in self.busy_qubits():
            raise ValueError('Move requires adjacent empty destination and idle data')
        start = self.mapping[q]
        owner = f'move:{q}:{self.now}'
        self.reserve([start, destination], self.now, self.now + 1, owner, [q])
        self.event('move', self.now, self.now + 1, [start, destination], owner, qubits=[q], from_tile=start, to_tile=destination)
        self.pending.append((self.now + 1, None, ('position', q, destination)))

    def rotate(self, q, helper):
        if helper not in self.neighbors(self.mapping[q]) or q in self.busy_qubits():
            raise ValueError('Rotate requires idle data and one empty adjacent tile')
        owner = f'rotate:{q}:{self.now}'
        self.reserve([self.mapping[q], helper], self.now, self.now + 3, owner, [q])
        self.event('rotate', self.now, self.now + 3, [self.mapping[q], helper], owner, qubits=[q],
                   orientation_before=self.orientation[q], orientation_after=self.orientation[q] ^ 1)
        self.pending.append((self.now + 3, None, ('orientation', q, self.orientation[q] ^ 1)))

    def probe(self, i, gate, mapping):
        self.probe_calls += 1
        trial = self.trial_mapping(mapping)
        blocked = self.router.initialize_to_remove(list(self.factories), trial)
        return self.router.route_gate((i, gate), self.width, self.height, list(self.factories), trial, blocked, False)[0]

    def recover_orientation(self, ready):
        """Feasibility fallback, not a claimed time-aware reward/search improvement."""
        for i, gate in ready.items():
            for count in range(1, len(gate) + 1):
                for qs in combinations(gate, count):
                    orientation = dict(self.orientation)
                    for q in qs:
                        orientation[q] ^= 1
                    if not self.probe(i, gate, TileMapping(self.mapping, self, orientation)):
                        continue
                    helpers, used = {}, set()
                    for q in qs:
                        helper = next((p for p in self.neighbors(self.mapping[q])
                            if p not in used and self.free(p, self.now, self.now + 3, f'rotate:{q}:{self.now}')), None)
                        if helper is None:
                            break
                        helpers[q] = helper
                        used.add(helper)
                    if len(helpers) == len(qs):
                        for q, helper in helpers.items():
                            self.rotate(q, helper)
                        return True
        return False

    def recover_local(self):
        for op in self.program['operations']:
            if op['name'] not in {'s', 'sdg'} or op['id'] in self.started or not set(op['predecessors']) <= self.done:
                continue
            q = op['qubits'][0]
            if q in self.busy_qubits():
                continue
            helper = next((p for p in self.ports(q, 'X')
                           if self.free(p, self.now, self.now + 3, f'rotate:{q}:{self.now}')), None)
            if helper is not None:
                self.rotate(q, helper)
                return True
        return False

    def future(self):
        return bool(self.pending or any(s['state'] == 'preparing' for s in self.factories.values()))

    def front(self, gates, executable, remaining, mapping):
        began = time.perf_counter()
        try:
            while True:
                self.settle()
                self.local()
                ready = {i: g for i, g in executable.items()
                         if set(self.program['operations'][self.source_ids[i]]['predecessors']) <= self.done
                         and not set(g) & self.busy_qubits()}
                self.demand_supply(ready)
                m = TileMapping(self.mapping, self)
                feasible = {i: g for i, g in ready.items() if self.probe(i, g, m)}
                if feasible:
                    retained = {**{i: g for i, g in executable.items() if i not in feasible}, **remaining}
                    self.fronts.append(dict(time=self.now, source_ready=list(ready), feasible=list(feasible),
                        orientations=dict(self.orientation), positions=dict(self.mapping), occupied=sorted(self.active_tiles())))
                    return feasible, retained, m
                if not self.future() and not (self.recover_local() or self.recover_orientation(ready)):
                    raise RuntimeError('No complete legal native route under fixed TA resources')
                self.commit()
        finally:
            self.seconds += time.perf_counter() - began

    def launch(self, step):
        for rid, qs, path in step:
            op = self.program['operations'][self.source_ids[rid]]
            sid, owner = op['id'], f"source:{op['id']}"
            if list(qs) != op['qubits']:
                raise ValueError('Native route does not match full source qubits')
            if not path or len(set(path)) != len(path):
                raise ValueError('Empty or self-intersecting native path')
            if any(b not in self.neighbors(a) for a, b in zip(path, path[1:])):
                raise ValueError('Nonlocal path')
            if path[0] not in self.ports(qs[0], 'Z'):
                raise ValueError('Invalid data Z endpoint')
            if op['name'] == 'cx':
                if set(path) & set(self.mapping.values()):
                    raise ValueError('CNOT path must contain empty intermediate tiles')
                if path[-1] not in self.ports(qs[1], 'X'):
                    raise ValueError('Invalid target X endpoint')
                tiles = [*(self.mapping[q] for q in qs), *path]
                self.reserve(tiles, self.now, self.now + 2, owner, qs)
                self.event('cx', self.now, self.now + 2, tiles, owner, source_id=sid, native_path=path)
                self.source(op, self.now + 2)
            else:
                f = path[-1]
                if len(path) < 2 or f not in self.factories or self.factories[f]['state'] != 'ready':
                    raise ValueError('T/TDG requires a prepared state and a nonempty transport path')
                corridor = path[:-1]
                if set(corridor) & set(self.mapping.values()):
                    raise ValueError('Magic transport crosses live data')
                end = self.now + len(corridor) + 1
                self.reserve([self.mapping[qs[0]], *corridor], self.now, end, owner, qs, kind='transport_corridor')
                self.reserve([f], self.now, self.now + 1, owner, allow_factory=True)
                self.factories[f].update(state='empty', ready_at=None)
                transport = list(reversed(path))
                for offset, (a, b) in enumerate(zip(transport, transport[1:])):
                    self.event('move', self.now + offset, self.now + offset + 1, [a, b], owner,
                               source_id=sid, magic_factory=f, from_tile=a, to_tile=b)
                self.event(op['name'], end - 1, end, [self.mapping[qs[0]], path[0]], owner,
                           source_id=sid, magic_factory=f, magic_consumed=True, native_path=path)
                self.source(op, end)

    def after(self, step):
        began = time.perf_counter()
        try:
            self.launch(step)
            if not step:
                raise RuntimeError('Native front unexpectedly empty')
            self.commit()
        finally:
            self.seconds += time.perf_counter() - began

    def finish(self):
        began = time.perf_counter()
        try:
            while len(self.done) < len(self.program['operations']):
                self.settle()
                self.local()
                if len(self.done) == len(self.program['operations']):
                    break
                if not self.future() and not self.recover_local():
                    raise RuntimeError('Incomplete full source after native routing')
                self.commit()
            for q in self.mapping:
                self.event('release', self.now, self.now, [self.mapping[q]], f'release:{q}', qubits=[q])
        finally:
            self.seconds += time.perf_counter() - began

    def record(self):
        if len(self.done) != len(self.program['operations']):
            raise ValueError('Cannot report incomplete makespan')
        lifetimes = []
        for q in sorted(self.mapping):
            busy = set()
            for e in self.events:
                if e['action'] in {'initialize', 'release', 'commit'}:
                    continue
                qs = e.get('qubits', [])
                if 'source_id' in e:
                    qs = self.program['operations'][e['source_id']]['qubits']
                if q in qs:
                    busy.update(range(e['start'], e['end']))
            idle = sorted(set(range(self.now)) - busy)
            lifetimes.append(dict(qubit=q, start=0, end=self.now, initial_tile=self.initial_mapping[q],
                final_tile=self.mapping[q], busy_steps=sorted(busy), protected_idle_steps=idle))
        return dict(time_step=self.now, profile=PROFILE['id'], complete_source_events=[self.source_events[i] for i in sorted(self.done)],
            action_counts=dict(Counter(e['action'] for e in self.events)), events=self.events, reservations=self.reservations,
            data_lifetimes=lifetimes, factory_states=self.factories, fronts=self.fronts,
            physical_coded_circuit=False, ideal_hash=None, noisy_hash=None, dem_hash=None, shots=0, mu=0,
            qec_rounds=None, stim_ticks=None, template_blocks_z=None, h_layers=None,
            scmr_native_launch_fronts=len(self.fronts), time_profile=PROFILE,
            factory_tiles_live=[dict(tile=f, start=0, end=self.now) for f in self.factories])
