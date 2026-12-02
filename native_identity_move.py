"""Restricted backend identity transfer after a complete native-routed program.

One positive, orientation-compatible block-neighbour transfer. No identity
rotation, CNOT+free-move, online movement selector, clock conversion or noise.
TQEC provides the block primitives/composition/compiler; this module binds
position state, complete source/output dependencies and emitted time slices.
"""
from contextlib import contextmanager
from copy import deepcopy

import stim
from tqec.computation.block_graph import BlockGraph
from tqec.computation.cube import ZXCube
from tqec.utils.position import Position3D

from native_port_state import graph_native
import native_port_validation as static_validation
from public_clifford import component_correlation_surfaces, patch_data
from native_ft_timeline import parity_records
from native_trace import sha


def transfer_piece(positions, orientations, board, *, move_qubit=None):
    """All data persist for3 block-z; optional degree2 identity wire changes XY."""
    positions = [tuple(p) for p in positions]
    if len(positions) != len(orientations) or len(set(positions)) != len(positions):
        raise ValueError("Invalid complete position/orientation state")
    output = positions.copy()
    if move_qubit is not None:
        if not 0 <= move_qubit < len(positions):
            raise ValueError("Invalid moved qubit")
        x, y = positions[move_qubit]
        # A spatial pipe needs unlike walls perpendicular to its axis.
        # ZXZ permits +X, XZZ permits +Y; no unimplemented rotation is inserted.
        output[move_qubit] = (x + int(not orientations[move_qubit]), y + int(bool(orientations[move_qubit])))
        if output[move_qubit] in positions:
            raise ValueError("Transfer destination overlaps live data")
    if any(not (0 <= x < board[0] and 0 <= y < board[1]) for x, y in positions + output):
        raise ValueError("Transfer footprint exceeds fixed board")
    graph = BlockGraph("Declared identity transfer" if move_qubit is not None else "Matched memory hold")
    trajectories = []
    for q, ((x, y), (ox, oy), orientation) in enumerate(zip(positions, output, orientations)):
        path = [(x, y, 0), (x, y, 1)]
        if q == move_qubit:
            path.append((ox, oy, 1))
        path.extend([(ox, oy, 2), (ox, oy, 3)])
        for i, point in enumerate(path):
            graph.add_cube(Position3D(*point), "P" if i in (0, len(path) - 1) else "XZZ" if orientation else "ZXZ",
                           f"in_q{q}" if i == 0 else f"out_q{q}" if i == len(path) - 1 else "")
        for a, b in zip(path, path[1:]):
            graph.add_pipe(Position3D(*a), Position3D(*b))
        trajectories.append([list(p) for p in path])
    graph.validate()
    if any(pipe.kind.has_hadamard for pipe in graph.pipes):
        raise ValueError("Identity transfer introduced a Hadamard")
    ports = [graph.ports[f"{side}_q{q}"] for side in ("in", "out") for q in range(len(positions))]
    flows = sorted(surface.external_stabilizer(ports) for surface in component_correlation_surfaces(graph))
    expected = []
    n = len(positions)
    for q in range(n):
        for basis in "XZ":
            chars = ["I"] * (2 * n); chars[q] = chars[n + q] = basis
            expected.append("".join(chars))
    if flows != sorted(expected):
        raise ValueError("Transfer piece does not preserve every X/Z generator")
    return graph, dict(input_xy=[list(p) for p in positions], output_xy=[list(p) for p in output],
                       orientation_before=list(orientations), orientation_after=list(orientations),
                       move_qubit=move_qubit, trajectories=trajectories, identity_generators=flows,
                       protocol_blocks_z=3, protocol_tau=None, qec_rounds=None, nanoseconds=None,
                       scope="One orientation-compatible degree2 identity transfer, not Herzog CNOT+teleportation")


def graph_transfer(program, plan, routes, architecture, input_bases, output_bases, *, move_qubit=None):
    if set(program["operation_counts"]) - {"h", "x", "cx", "measure", "barrier"}:
        raise ValueError("Unsupported complete source retained and rejected")
    graph, ports, meta = graph_native(program, plan, routes, input_bases, output_bases)
    n = program["logical_qubits"]
    before = meta["output_z"]
    # Reopen exactly the four terminal readout boundaries, retaining all pipes.
    for q, position in enumerate(ports[n:]):
        pipes = graph.pipes_at(position)
        if len(pipes) != 1:
            raise ValueError("Terminal readout is not a leaf boundary")
        pipe = pipes[0]
        neighbor = pipe.v.position if pipe.u.position == position else pipe.u.position
        graph.remove_cube(position)
        graph.add_cube(position, "P", f"out_q{q}")
        graph.add_pipe(neighbor, position, pipe.kind)
    piece, transfer = transfer_piece(meta["logical_block_xy"], meta["final_orientations"],
                                     (architecture["width"], architecture["height"]), move_qubit=move_qubit)
    graph = graph.compose(piece, "out_q0", "in_q0")
    output_ports = [graph.ports[f"out_q{q}"] for q in range(n)]
    graph.fill_ports({f"out_q{q}": ZXCube.from_str(("XZ" if meta["final_orientations"][q] else "ZX") + output_bases[q].upper()) for q in range(n)})
    graph.validate()
    if sum(pipe.kind.has_hadamard for pipe in graph.pipes) != program["operation_counts"].get("h", 0):
        raise ValueError("Transfer changed source logical-H composition")
    if any(not (0 <= cube.position.x < architecture["width"] and 0 <= cube.position.y < architecture["height"]) for cube in graph.cubes):
        raise ValueError("Intermediate graph outside declared hardware board")
    meta.update(input_block_xy=transfer["input_xy"], output_block_xy=transfer["output_xy"],
                source_output_z=before, output_z=before + 3, compiler_transfer=transfer,
                profile_id="complete_native_terminal_identity_transfer_v1",
                verified_fault_distance=None, ls_makespan_tau=None, qec_rounds=None)
    return graph, ports[:n] + output_ports, meta


def boundary_signatures(circuit, meta):
    """Known forward Pauli propagation with separate input/output patch sets."""
    n = meta["logical_qubits"]
    initial = [set(patch_data(circuit, {**meta, "logical_block_xy": meta["input_block_xy"]}, q)) for q in range(n)]
    final = [set(patch_data(circuit, {**meta, "logical_block_xy": meta["output_block_xy"]}, q)) for q in range(n)]
    # Restricted terminal-readout profile: data are read in the final emitted
    # moment. The destination may have been a measured ANCILLA earlier; XY
    # alone does not identify a logical output measurement.
    final_epoch = circuit.num_ticks
    x = [0] * circuit.num_qubits; z = x.copy(); records = []; inserted = False; final_counts = [0] * n; moment = 0
    for inst in circuit.flattened():
        name = inst.name; targets = inst.targets_copy()
        if name in ("QUBIT_COORDS", "DETECTOR", "OBSERVABLE_INCLUDE", "SHIFT_COORDS"):
            continue
        if name == "TICK":
            moment += 1
            if not inserted:
                for q, sites in enumerate(initial):
                    array = x if meta["input_bases"][q] == "z" else z
                    for site in sites:
                        array[site] ^= 1 << q
                inserted = True
            continue
        if inst.gate_args_copy() or any(not t.is_qubit_target for t in targets):
            raise ValueError("No noisy/adaptive transfer qualification")
        qs = [t.value for t in targets]
        if name in ("R", "RX"):
            for q in qs:
                x[q] = z[q] = 0
        elif name == "H":
            for q in qs:
                x[q], z[q] = z[q], x[q]
        elif name in ("CX", "CZ"):
            for c, t in zip(qs[::2], qs[1::2]):
                if name == "CX":
                    x[t] ^= x[c]; z[c] ^= z[t]
                else:
                    z[t] ^= x[c]; z[c] ^= x[t]
        elif name in ("M", "MX"):
            for q, sites in enumerate(final):
                if moment == final_epoch and name == ("M" if meta["output_bases"][q] == "z" else "MX") and sites <= set(qs):
                    final_counts[q] += 1
                    array = x if meta["output_bases"][q] == "z" else z
                    for site in sites:
                        array[site] ^= 1 << (n + q)
            records.extend(x[q] if name == "M" else z[q] for q in qs)
        else:
            raise ValueError("Unsupported physical transfer instruction: " + name)
    if not inserted or final_counts != [1] * n:
        raise ValueError("Input/output position state lacks a unique physical boundary")
    return records


@contextmanager
def boundary_validator():
    """Reuse the frozen full-source validator; restore its hook on every exit."""
    original = static_validation.signatures
    static_validation.signatures = boundary_signatures
    try:
        yield
    finally:
        static_validation.signatures = original


def qualify_transfer(circuit, meta, program, target_generator):
    with boundary_validator():
        result = static_validation.qualify(circuit, meta, program, target_generator)
    result.update(input_block_xy=meta["input_block_xy"], output_block_xy=meta["output_block_xy"],
                  boundary_position_state_checked=True, terminal_readout_moment=circuit.num_ticks)
    return result


def transfer_timeline(program, plan, graph, meta, circuit, chunks):
    """Full-source event graph and actual compiler slices with a moving worldline."""
    rebuilt = stim.Circuit()
    for inst in circuit:
        if inst.name != "QUBIT_COORDS":
            break
        rebuilt.append(inst)
    slices = []; moment = 0
    for z in sorted(chunks):
        piece = stim.Circuit()
        for item in chunks[z]:
            piece += item
        if not len(piece):
            raise ValueError("Missing complete compiler slice")
        end = moment + piece.num_ticks + 1
        sites = sorted({t.value for inst in piece.flattened() for t in inst.targets_copy() if t.is_qubit_target})
        slices.append(dict(z=z, start_moment=moment, end_moment=end, stim_ticks=piece.num_ticks,
                           physical_sites=sites, circuit_sha256=sha(str(piece).encode())))
        if z:
            rebuilt.append("TICK")
        rebuilt += piece; moment = end
    if rebuilt != circuit or moment != circuit.num_ticks + 1 or len(slices) != meta["output_z"] + 1:
        raise ValueError("Slices do not reconstruct full transferred physical circuit")
    events = []
    for entry in meta["instruction_trace"]:
        row = deepcopy(entry)
        start, end = row["start_block_z"], row["end_block_z"]
        row["source_ready_moment"] = slices[row.get("source_ready_block_z", start)]["start_moment"]
        if row["name"] == "measure":
            start = end = meta["output_z"]
        row.update(start_block_z=start, end_block_z=end, start_moment=slices[start]["start_moment"],
                   end_moment=moment if row["name"] == "measure" else slices[end]["start_moment"])
        events.append(row)
    by_id = {e["id"]: e for e in events}
    if set(by_id) != set(range(len(program["operations"]))) or len(events) != len(by_id):
        raise ValueError("Lost or duplicated complete source operation")
    if any(by_id[p]["end_moment"] > e["start_moment"] for e in events for p in e["predecessors"]):
        raise ValueError("Full quantum/classical dependency violation")
    transfer = meta["compiler_transfer"]; before = meta["source_output_z"]; after = meta["output_z"]
    compiler_event = dict(kind="identity_transfer" if transfer["move_qubit"] is not None else "memory_hold",
                          source_ids=[], move_qubit=transfer["move_qubit"], start_block_z=before, end_block_z=after,
                          start_moment=slices[before]["start_moment"], end_moment=slices[after]["start_moment"],
                          input_xy=transfer["input_xy"], output_xy=transfer["output_xy"],
                          orientation_before=transfer["orientation_before"], orientation_after=transfer["orientation_after"])
    lifetimes = []; trajectory_points = set()
    for q, ((x, y), path) in enumerate(zip(meta["input_block_xy"], transfer["trajectories"])):
        trajectory = [[x, y, iz] for iz in range(before + 1)] + [[a, b, before + z] for a, b, z in path[1:]]
        for a, b in zip(trajectory, trajectory[1:]):
            if not graph.has_pipe_between(Position3D(*a), Position3D(*b)):
                raise ValueError("Missing complete data lifetime or transfer pipe")
        trajectory_points.update(map(tuple, trajectory))
        active = sorted({(e["start_moment"], e["end_moment"]) for e in events if q in e["qubits"] and e["end_moment"] > e["start_moment"]})
        if q == transfer["move_qubit"]:
            active.append((compiler_event["start_moment"], compiler_event["end_moment"]))
            active.sort()
        if any(a[1] > b[0] for a, b in zip(active, active[1:])):
            raise ValueError("Data operation overlaps a transfer dependency")
        cursor = 0; idle = []
        for start, end in active:
            if cursor < start:
                idle.append([cursor, start])
            cursor = end
        if cursor < moment:
            idle.append([cursor, moment])
        lifetimes.append(dict(qubit=q, start_moment=0, end_moment=moment, trajectory=trajectory,
                              active_intervals=[list(x) for x in active], protected_idle_intervals=idle,
                              protected_idle_moments=sum(b - a for a, b in idle)))
    reservations = [dict(cube=cube.to_dict(), role="logical-worldline/support" if tuple(cube.position.as_tuple()) in trajectory_points else "ancillary",
                         start_moment=slices[cube.position.z]["start_moment"], end_moment=slices[cube.position.z]["end_moment"])
                    for cube in graph.cubes]
    obs, dets = parity_records(circuit)
    result = dict(schema="position_state_terminal_transfer_v1", source_events=events, compiler_events=[compiler_event],
                   slices=slices, data_lifetimes=lifetimes, all_cube_slice_reservations=reservations,
                   graph=graph.to_dict(), observable_record_dependencies=obs,
                   original_output_mapping=program["terminal_readout"], frame_x=meta["frame_x"], frame_z=meta["frame_z"],
                   all_physical_sites=sorted(circuit.get_final_qubit_coordinates()),
                   metrics=dict(scmr_routing_time_steps=sum(l["kind"] == "cx" for l in plan["layers"]),
                                h_layers=sum(l["kind"] == "h" for l in plan["layers"]), template_blocks_z=after,
                                stim_ticks=circuit.num_ticks, emitted_moments=moment, physical_sites=circuit.num_qubits,
                                data_patch_moments=moment * program["logical_qubits"],
                                protected_idle_patch_moments=sum(l["protected_idle_moments"] for l in lifetimes),
                                identity_transfers=int(transfer["move_qubit"] is not None), identity_rotations=None,
                                ls_makespan_tau=None, qec_rounds=None, nanoseconds=None))
    return result
