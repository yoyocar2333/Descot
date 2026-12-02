"""Restricted native-order bridge to pinned TQEC, not arbitrary native-path lowering.

The native driver keeps its fixed ports. Canonical backend paths are recorded
separately and accepted only if their union envelopes preserve the native group.
No new score, search cap, rotation cost, noise model or clock conversion.
"""
from contextlib import contextmanager
from itertools import product
import json

import stim
from tqec.compile.tree.node import LayerNode
from tqec.computation.cube import ZXCube
from tqec.utils.position import Position3D

from native_trace import sha
from public_clifford import (positions_for, cnot_paths, validate_plan, logical_circuit,
                             signed_input, final_fault)
from public_readout import classical_bits
from validation import validate


def native_geometry(program, spacing=3):
    positions = positions_for(program['logical_qubits'], spacing)
    width = max(x for x, _ in positions) + 2
    height = max(y for _, y in positions) + 2
    mapping = [[q, x + width*y] for q, (x, y) in enumerate(positions)]
    architecture = dict(width=width, height=height, alg_qubits=[v for _, v in mapping], magic_states=[])
    return architecture, mapping


def lower_native_order(program, architecture, mapping, steps, spacing=3):
    """Preserve every source operation and exact native CX groups; fail closed."""
    if set(program['operation_counts']) - {'h', 'x', 'cx', 'measure', 'barrier'}:
        raise ValueError('Unsupported source operations retained and rejected')
    if any(k != 'cx' for k in program['routing_operations']):
        raise ValueError('This full-source physical profile does not implement T/TDG')
    validate(program['routing_gates'], architecture, mapping, steps)
    positions = positions_for(program['logical_qubits'], spacing)
    width, height = architecture['width'], architecture['height']
    if dict(mapping) != {q: x+width*y for q, (x, y) in enumerate(positions)}:
        raise ValueError('Fixed native and backend placement differs')
    ops = program['operations']; done = set(); orientation = [0]*len(positions)
    layers = []; certificates = []

    def ready():
        return [o for o in ops if o['id'] not in done and set(o['predecessors']) <= done]

    def append(chosen, kind, slot=None):
        before = orientation.copy()
        for i in chosen:
            if ops[i]['name'] == 'h':
                orientation[ops[i]['qubits'][0]] ^= 1
        layers.append(dict(kind=kind, operation_ids=chosen, orientation_before=before,
                           orientation_after=orientation.copy(), native_slot=slot))
        done.update(chosen)

    def close():
        while True:
            candidates = ready()
            instant = [o['id'] for o in candidates if o['name'] in ('x', 'measure', 'barrier')]
            hs = [o['id'] for o in candidates if o['name'] == 'h']
            if instant:
                append(instant, 'virtual_or_readout')
            elif hs:
                append(hs, 'h')
            else:
                return

    for slot, step in enumerate(steps):
        close()
        available = {o['id'] for o in ready()}
        occupied = set(); chosen = []
        for gid, qs, path in step:
            source_id = program['routed_source_ids'][gid]
            if source_id not in available:
                raise ValueError('Native CX group violates full source DAG')
            first, second, footprint = cnot_paths(*qs, positions, orientation)
            raw_xy = [(p % width, p // width) for p in path]
            envelope = set(raw_xy) | footprint
            if any(not (0 <= x < width and 0 <= y < height) for x, y in envelope):
                raise ValueError('Intermediate envelope outside declared hardware board')
            if envelope & (set(positions)-{positions[q] for q in qs}):
                raise ValueError('Intermediate envelope crosses live spectator')
            if occupied & envelope:
                raise ValueError('Native parallel group has incompatible complete envelopes')
            occupied |= envelope; chosen.append(source_id)
            c, t = qs
            certificates.append(dict(native_slot=slot, routed_id=gid, source_id=source_id,
                qubits=list(qs), orientation_before=orientation.copy(), native_path=list(path),
                native_xy=[list(p) for p in raw_xy], backend_control_arm=[list(p) for p in first],
                backend_target_arm=[list(p) for p in second], union_envelope=[list(p) for p in sorted(envelope)],
                native_control_vector=[raw_xy[0][j]-positions[c][j] for j in (0, 1)],
                native_target_vector=[raw_xy[-1][j]-positions[t][j] for j in (0, 1)],
                backend_control_vector=[first[1][j]-first[0][j] for j in (0, 1)],
                backend_target_vector=[second[-2][j]-second[-1][j] for j in (0, 1)]))
        append(sorted(chosen), 'cx', slot)
    close()
    if done != set(range(len(ops))):
        raise ValueError('Incomplete full source DAG')
    plan = dict(mode='native_groups_h_first_canonical_backend_v2', spacing=spacing, layers=layers,
        scope='Exact native CX groups; separate orientation-correct canonical paths. No serial fallback.')
    validate_plan(program, plan)
    return plan, certificates


@contextmanager
def observe_compiler_slices(tree):
    """Read-only capture at actual top-level z subtrees; restore even on error."""
    index = {node: z for z, node in enumerate(tree._root.children)}
    chunks = {z: [] for z in index.values()}
    original = LayerNode._generate_circuits_with_potential_polygons_stream

    def observed(self, *args, **kwargs):
        for item in original(self, *args, **kwargs):
            if self in index and isinstance(item, stim.Circuit):
                chunks[index[self]].append(item.copy())
            yield item
    LayerNode._generate_circuits_with_potential_polygons_stream = observed
    try:
        yield chunks
    finally:
        LayerNode._generate_circuits_with_potential_polygons_stream = original


def compiler_timeline(program, plan, graph, meta, circuit, chunks):
    """Derive clocks from emitted chunks, check actual walls and all lifetimes."""
    rebuilt = stim.Circuit()
    for instruction in circuit:
        if instruction.name != 'QUBIT_COORDS':
            break
        rebuilt.append(instruction)
    slices = []; start = 0
    for z in sorted(chunks):
        piece = stim.Circuit()
        for chunk in chunks[z]:
            piece += chunk
        if not len(piece):
            raise ValueError('Missing compiler z observation')
        sites = sorted({t.value for inst in piece.flattened() for t in inst.targets_copy() if t.is_qubit_target})
        end = start + piece.num_ticks + 1
        slices.append(dict(z=z, start_moment=start, end_moment=end,
            stim_ticks=piece.num_ticks, physical_sites=sites, circuit_sha256=sha(str(piece).encode())))
        if z:
            rebuilt.append('TICK')
        rebuilt += piece; start = end
    if rebuilt != circuit or start != circuit.num_ticks+1:
        raise ValueError('Observed z slices do not exactly reconstruct full physical circuit')
    positions = [tuple(p) for p in meta['logical_block_xy']]
    events = []; z = 0; wall_changes = []
    for layer in plan['layers']:
        kind = layer['kind']; ids = layer['operation_ids']
        end_z = z + (3 if kind in ('h', 'cx') else 0)
        start_t = slices[z]['start_moment']; end_t = slices[end_z]['start_moment']
        if kind == 'virtual_or_readout':
            # Terminal quantum measurement happens at the common end, not when
            # its source instruction first becomes ready. Retain ready time.
            end_t = start_t
        for i in ids:
            op = program['operations'][i]
            events.append(dict(**op, native_slot=layer['native_slot'],
                orientation_before=layer['orientation_before'], orientation_after=layer['orientation_after'],
                source_ready_moment=start_t, start_moment=start_t, end_moment=end_t,
                start_block_z=z, end_block_z=end_z,
                implementation='logical-H temporal duality' if kind == 'h' else 'TQEC CNOT' if kind == 'cx'
                else 'Pauli frame' if op['name'] == 'x' else 'common terminal readout' if op['name'] == 'measure' else 'barrier'))
            if op['name'] == 'h':
                q = op['qubits'][0]; x, y = positions[q]
                before = graph[Position3D(x, y, z)].kind
                after = graph[Position3D(x, y, end_z)].kind
                walls = [k.x.value+k.y.value for k in (before, after)]
                expected = [('XZ' if layer[o][q] else 'ZX') for o in ('orientation_before', 'orientation_after')]
                if walls != expected:
                    raise ValueError('Logical-H orientation disagrees with actual backend walls')
                pipes = [p for p in graph.pipes if p.u.position.x == x and p.u.position.y == y
                         and p.v.position.x == x and p.v.position.y == y
                         and z <= p.u.position.z < p.v.position.z <= end_z and p.kind.has_hadamard]
                if len(pipes) != 1:
                    raise ValueError('Missing actual temporal-H pipe')
                wall_changes.append(dict(source_id=i, qubit=q, walls_before=walls[0], walls_after=walls[1],
                    pipe=pipes[0].to_dict(), semantic='logical H; NOT identity patch rotation'))
        z = end_z
    for e in events:
        if e['name'] == 'measure':
            e.update(start_moment=slices[z]['start_moment'], end_moment=start,
                     start_block_z=z, end_block_z=z)
    by_id = {e['id']: e for e in events}
    if set(by_id) != set(range(len(program['operations']))):
        raise ValueError('Lost source event')
    for e in events:
        if any(by_id[p]['end_moment'] > e['start_moment'] for p in e['predecessors']):
            raise ValueError('Full quantum/classical event dependency violated')
    # Every data patch persists across all block-z intervals, including waits.
    lifetimes = []
    for q, (x, y) in enumerate(positions):
        if any(not graph.has_pipe_between(Position3D(x, y, iz), Position3D(x, y, iz+1)) for iz in range(z)):
            raise ValueError('Missing data memory interval')
        active = sorted({(e['start_moment'], e['end_moment']) for e in events if q in e['qubits'] and e['end_moment'] > e['start_moment']})
        if any(a[1] > b[0] for a, b in zip(active, active[1:])):
            raise ValueError('Overlapping data operations')
        cursor = 0; waits = []
        for a, b in active:
            if cursor < a: waits.append([cursor, a])
            cursor = b
        if cursor < start: waits.append([cursor, start])
        lifetimes.append(dict(qubit=q, xy=[x, y], start_moment=0, end_moment=start,
            active_intervals=active, protected_idle_intervals=waits,
            protected_idle_moments=sum(b-a for a, b in waits)))
    ancilla = [dict(xy=[c.position.x, c.position.y], block_z=c.position.z, kind=str(c.kind),
        start_moment=slices[c.position.z]['start_moment'], end_moment=slices[c.position.z]['end_moment'])
        for c in graph.cubes if (c.position.x, c.position.y) not in positions]
    result = dict(schema='native_order_ft_timeline_v2', events=sorted(events, key=lambda e:e['id']),
        slices=slices, logical_h_wall_changes=wall_changes, data_lifetimes=lifetimes,
        ancillary_cube_slice_reservations=ancilla, graph=graph.to_dict(),
        all_intermediate_sites=sorted(circuit.get_final_qubit_coordinates()),
        metrics=dict(scmr_routing_time_steps=sum(l['kind']=='cx' for l in plan['layers']),
            h_layers=sum(l['kind']=='h' for l in plan['layers']), template_blocks_z=z,
            stim_ticks=circuit.num_ticks, emitted_moments=start, physical_sites=circuit.num_qubits,
            data_patch_moments=start*len(positions), protected_idle_patch_moments=sum(x['protected_idle_moments'] for x in lifetimes),
            ls_makespan_tau=None, qec_rounds=None, nanoseconds=None, identity_patch_rotations=None, data_movements=None),
        interpretation='Actual pinned-compiler moments; slice ownership is an accounting convention. No universal QEC/tau conversion.')
    return json.loads(json.dumps(result))


def parity_records(circuit):
    obs = [set() for _ in range(circuit.num_observables)]; dets = []; count = 0
    for inst in circuit.flattened():
        if inst.name in ('OBSERVABLE_INCLUDE', 'DETECTOR'):
            row = set()
            for t in inst.targets_copy():
                if not t.is_measurement_record_target:
                    raise ValueError('Non-record annotation')
                row.symmetric_difference_update([count+t.value])
            if inst.name == 'DETECTOR': dets.append(sorted(row))
            else: obs[int(inst.gate_args_copy()[0])] ^= row
        else:
            count += stim.Circuit(str(inst)).num_measurements
    return [sorted(r) for r in obs], dets


def materialize_pauli_fault(circuit):
    """has_flow ignores noise: deterministic faults must be actual Pauli gates."""
    out = stim.Circuit()
    for inst in circuit.flattened():
        if inst.name in ('X_ERROR', 'Y_ERROR', 'Z_ERROR'):
            if inst.gate_args_copy() != [1.0]:
                raise ValueError('Only probability-one Pauli probes are deterministic')
            out.append(inst.name[0], inst.targets_copy())
        elif 'ERROR' in inst.name or 'DEPOLARIZE' in inst.name:
            raise ValueError('No noisy circuit qualification by stabilizer flows')
        else:
            out.append(inst)
    return out


def signed_flow_check(circuit, meta, program):
    obs, dets = parity_records(circuit); n = program['logical_qubits']
    if len(obs) != n or len(meta['external_flows']) != n:
        raise ValueError('Complete output basis required')
    inverse = stim.Tableau.from_circuit(logical_circuit(program)).inverse()

    def check(c, expected):
        flows = [stim.Flow(input=stim.PauliString('-' if bit else '+'), measurements=row)
                 for bit, row in zip(expected, obs)]
        flows += [stim.Flow(measurements=row) for row in dets]
        if not c.has_all_flows(flows, unsigned=False):
            raise ValueError('Signed physical output/detector flow mismatch')
    inputs = []
    for bits in product((0, 1), repeat=n):
        expected = [sum(b for b, p in zip(bits, f[:n]) if p != 'I') % 2 for f in meta['external_flows']]
        check(signed_input(circuit, meta, bits), expected)
        original = [None]*n
        for read in program['terminal_readout']:
            p = inverse.z_output(read['qubit']); axes = str(p)[1:]
            if set(axes)-{'_', 'Z'}: raise ValueError('Non-deterministic Z output outside this qualification')
            original[read['classical_bit']] = (p.sign.real < 0) ^ (sum(b for b, a in zip(bits, axes) if a == 'Z') % 2)
        actual = classical_bits(meta, expected)
        if actual != original: raise ValueError('Original classical outputs or frame sign differs')
        inputs.append(dict(input_bits=list(bits), observable_parities=expected, original_classical_outputs=actual))
    faults = []
    for q in range(n):
        expected = [int(f[n+q] != 'I') for f in meta['external_flows']]
        if not any(expected): raise ValueError('Fault invisible in incomplete output basis')
        check(materialize_pauli_fault(final_fault(circuit, meta, q)), expected)
        faults.append(dict(qubit=q, observable_flips=expected))
    return dict(all_signed_inputs_passed=True, all_original_outputs_passed=True, all_detector_flows_passed=True,
        inputs=inputs, final_physical_faults=faults, new_shots=0,
        scope='Noiseless signed stabilizer-flow checks. Stim unsigned=False uses256 randomized internal tests per call; documented false-accept bound2^-256.20 batched calls, no sampler/noisy shots. Exact old ideal equality checked separately.')
