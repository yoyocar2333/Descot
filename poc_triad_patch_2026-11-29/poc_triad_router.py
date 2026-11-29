"""Independent guarded lookahead and abstract geometric-adapter POC.

The explicit XY checks are not a calibrated mapping to CircLS coarse cells or
a proof of CNOT/joint-Pauli physical equivalence.
"""
from __future__ import annotations

import argparse
import hashlib
from importlib.metadata import PackageNotFoundError, version
from importlib.util import find_spec
import json
import platform
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable

from collections import Counter
import re
from lookahead import candidate_orders, state_seed
try:
    from run_public_audit import inspect_qasm
except ModuleNotFoundError:
    inspect_qasm = None


def _fallback_inspect_qasm(path: Path) -> dict[str, Any]:
    """Lightweight OpenQASM 2.0 DAG parser when qiskit/stim are unavailable."""
    raw = Path(path).read_text(encoding="utf-8")
    # Strip // comments
    lines = [re.sub(r"//.*", "", line).strip() for line in raw.splitlines()]
    text = " ".join(line for line in lines if line)
    if re.search(r"\bgate\s+\w+", text):
        raise ValueError("Custom gate definitions require qiskit fallback-unsupported")
    qreg_offsets: dict[str, tuple[int, int]] = {}
    total_qubits = 0
    operations: list[dict[str, Any]] = []
    last_on_qubit: dict[int, int] = {}

    def resolve_arg(token: str) -> list[int]:
        token = token.strip()
        m = re.match(r"^(\w+)\[(\d+)\]$", token)
        if m:
            reg, idx = m.group(1), int(m.group(2))
            base, size = qreg_offsets[reg]
            if idx >= size:
                raise ValueError(f"Qubit index out of range: {token}")
            return [base + idx]
        if token in qreg_offsets:
            base, size = qreg_offsets[token]
            return list(range(base, base + size))
        raise ValueError(f"Unknown qubit argument: {token}")

    for stmt in [s.strip() for s in text.split(";") if s.strip()]:
        if stmt.startswith(("OPENQASM", "include", "creg")):
            continue
        m_qreg = re.match(r"^qreg\s+(\w+)\[(\d+)\]$", stmt)
        if m_qreg:
            name, size = m_qreg.group(1), int(m_qreg.group(2))
            qreg_offsets[name] = (total_qubits, size)
            total_qubits += size
            continue
        m_meas = re.match(r"^measure\s+(.+?)\s*->\s*(.+)$", stmt)
        if m_meas:
            q_list = resolve_arg(m_meas.group(1))
            for q in q_list:
                op_id = len(operations)
                preds = [last_on_qubit[q]] if q in last_on_qubit else []
                operations.append({"id": op_id, "name": "measure", "qubits": [q], "predecessors": preds})
                last_on_qubit[q] = op_id
            continue
        m_gate = re.match(r"^(\w+)(?:\([^)]*\))?\s+(.+)$", stmt)
        if not m_gate:
            raise ValueError(f"Unsupported QASM statement: {stmt}")
        gname = m_gate.group(1).lower()
        if gname not in SUPPORTED_GATES:
            raise ValueError(f"Unsupported gate in fallback parser: {gname}")
        args = [resolve_arg(arg) for arg in m_gate.group(2).split(",")]
        if gname == "barrier":
            q_list = [q for sub in args for q in sub]
            op_id = len(operations)
            preds = sorted({last_on_qubit[q] for q in q_list if q in last_on_qubit})
            operations.append({"id": op_id, "name": "barrier", "qubits": q_list, "predecessors": preds})
            for q in q_list:
                last_on_qubit[q] = op_id
        else:
            # Broadcast if register-level, else single tuple
            length = max(len(a) for a in args)
            for idx in range(length):
                q_tuple = [a[idx] if len(a) > 1 else a[0] for a in args]
                op_id = len(operations)
                preds = sorted({last_on_qubit[q] for q in q_tuple if q in last_on_qubit})
                operations.append({"id": op_id, "name": gname, "qubits": q_tuple, "predecessors": preds})
                for q in q_tuple:
                    last_on_qubit[q] = op_id
    counts = dict(sorted(Counter(op["name"] for op in operations).items()))
    return {
        "name": Path(path).stem,
        "logical_qubits": total_qubits,
        "operation_counts": counts,
        "operations": operations,
    }

ROOT = Path(__file__).resolve().parent
DEFAULT_QASM = ROOT / "benchmarks" / "public_2026-11-02" / "qasmbench" / "hs4_n4.qasm"
DEFAULT_OUTPUT = ROOT / "results" / "poc_triad_2026-11-28"
TIME_PER_PHYSICAL_LAYER_BLOCK_Z = 3
MAX_DYNAMIC_CANDIDATES = 8
SUPPORTED_GATES = {
    "h",
    "x",
    "cx",
    "measure",
    "barrier",
    "t",
    "tdg",
    "s",
    "sdg",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_program(path: Path) -> dict[str, Any]:
    audit = inspect_qasm(path) if inspect_qasm is not None else _fallback_inspect_qasm(path)
    unsupported = sorted(set(audit["operation_counts"]) - SUPPORTED_GATES)
    if unsupported:
        raise ValueError(f"POC does not support source operations: {unsupported}")
    if not audit["operations"]:
        raise ValueError("Source circuit has no operations")
    for operation in audit["operations"]:
        if operation["name"] == "cx" and operation["qubits"][0] >= operation["qubits"][1]:
            raise ValueError("The fixed-footprint adapter requires forward CNOTs")
    return audit


def criticality(program: dict[str, Any]) -> dict[int, int]:
    successors = {operation["id"]: [] for operation in program["operations"]}
    for operation in program["operations"]:
        for parent in operation["predecessors"]:
            successors[parent].append(operation["id"])
    values: dict[int, int] = {}
    for operation in reversed(program["operations"]):
        values[operation["id"]] = int(operation["name"] == "cx") + max(
            (values[successor] for successor in successors[operation["id"]]),
            default=0,
        )
    return values


def positions_for(qubit_count: int, spacing: int) -> list[tuple[int, int]]:
    if spacing < 3 or spacing > 5:
        raise ValueError("The pinned diagonal layout supports spacing 3..5")
    return [(spacing * qubit, spacing * qubit) for qubit in range(qubit_count)]


def _arm(
    start: tuple[int, int], end: tuple[int, int], first_axis: int
) -> list[tuple[int, int]]:
    path = [start]
    for axis in (first_axis, 1 - first_axis):
        while path[-1][axis] != end[axis]:
            point = list(path[-1])
            point[axis] += 1 if end[axis] > point[axis] else -1
            path.append(tuple(point))
    return path


def fixed_cnot_footprint(
    control: int,
    target: int,
    positions: list[tuple[int, int]],
    orientations: list[int],
) -> set[tuple[int, int]]:
    """Mirror the fixed L-footprint in public_clifford.cnot_paths."""
    cx, cy = positions[control]
    tx, ty = positions[target]
    control_orientation, target_orientation = orientations[control], orientations[target]
    if not (cx < tx and cy < ty):
        raise ValueError(f"Unsupported CNOT direction {control}->{target}")
    pivot = (
        ((cx if not control_orientation else cx + 1), ty)
        if not target_orientation
        else ((tx, cy) if control_orientation else (cx, cy + 1))
    )
    control_arm = _arm((cx, cy), pivot, 0 if control_orientation else 1)
    target_arm = _arm(pivot, (tx, ty), 0)
    footprint = set(control_arm + target_arm)
    if footprint & set(positions) != {positions[control], positions[target]}:
        raise ValueError("Fixed CNOT footprint crosses another live patch")
    return footprint


def ready_operations(program: dict[str, Any], done: set[int]) -> list[dict[str, Any]]:
    return [
        operation
        for operation in program["operations"]
        if operation["id"] not in done and set(operation["predecessors"]) <= done
    ]


def close_zero_time_and_h(
    program: dict[str, Any], done: set[int], orientation: list[int]
) -> tuple[set[int], list[int], list[dict[str, Any]]]:
    done = set(done)
    orientation = list(orientation)
    layers: list[dict[str, Any]] = []
    while len(done) < len(program["operations"]):
        front = ready_operations(program, done)
        if not front:
            raise ValueError("Invalid source dependency DAG")
        instant = [
            operation
            for operation in front
            if operation["name"]
            in ("x", "measure", "barrier", "t", "tdg", "s", "sdg")
        ]
        hadamards = [operation for operation in front if operation["name"] == "h"]
        if not instant and not hadamards:
            break
        chosen = instant or hadamards
        kind = "virtual_or_readout" if instant else "h"
        before = list(orientation)
        for operation in chosen:
            if operation["name"] == "h":
                orientation[operation["qubits"][0]] ^= 1
        ids = sorted(operation["id"] for operation in chosen)
        layers.append(
            {
                "operation_ids": ids,
                "kind": kind,
                "orientation_before": before,
                "orientation_after": list(orientation),
            }
        )
        done.update(ids)
    return done, orientation, layers


def _route_fixed_order(
    front: list[dict[str, Any]],
    order: tuple[int, ...] | list[int],
    positions: list[tuple[int, int]],
    orientation: list[int],
) -> tuple[list[dict[str, Any]], dict[int, set[tuple[int, int]]]]:
    reserved: set[tuple[int, int]] = set()
    chosen: list[dict[str, Any]] = []
    paths: dict[int, set[tuple[int, int]]] = {}
    for index in order:
        operation = front[index]
        footprint = fixed_cnot_footprint(
            *operation["qubits"], positions, orientation
        )
        paths[operation["id"]] = footprint
        if footprint.isdisjoint(reserved):
            chosen.append(operation)
            reserved.update(footprint)
    return chosen, paths


def _two_step_fixed(
    program: dict[str, Any],
    spacing: int,
    seed: int,
    budget: int,
    candidate_cap: int | None,
) -> dict[str, Any]:
    if budget < 2:
        raise ValueError("Two-step lookahead requires a budget of at least two")
    positions = positions_for(program["logical_qubits"], spacing)
    width = positions[-1][0] + 2
    mapping = {qubit: x + width * y for qubit, (x, y) in enumerate(positions)}
    crit = criticality(program)
    done: set[int] = set()
    orientation = [0] * program["logical_qubits"]
    layers: list[dict[str, Any]] = []
    fronts: list[dict[str, Any]] = []
    done, orientation, closure = close_zero_time_and_h(program, done, orientation)
    layers.extend(closure)

    while len(done) < len(program["operations"]):
        front = ready_operations(program, done)
        if any(operation["name"] != "cx" for operation in front):
            raise ValueError("A non-routing operation remained after closure")
        remaining = {
            operation["id"]: operation["qubits"]
            for operation in program["operations"]
            if operation["id"] not in done and operation["name"] == "cx"
        }
        if not front or not remaining:
            raise ValueError("No CNOT-ready front makes progress")
        cap = min(budget // 2, candidate_cap) if candidate_cap is not None else budget // 2
        local_seed = state_seed(seed, remaining)
        orders = candidate_orders(
            {operation["id"]: operation["qubits"] for operation in front},
            crit,
            mapping,
            width,
            cap,
            local_seed,
        )
        if not orders:
            raise ValueError("Candidate generator returned no orders")
        candidate_records = []
        best_key: tuple[int, int, int] | None = None
        chosen: list[dict[str, Any]] = []
        for order in orders:
            current, _ = _route_fixed_order(front, order, positions, orientation)
            current_ids = {operation["id"] for operation in current}
            now = sum(crit[operation["id"]] for operation in current)
            after, next_orientation, _ = close_zero_time_and_h(
                program, done | current_ids, orientation
            )
            following = ready_operations(program, after)
            future = 0
            next_order_ids: list[int] = []
            if following:
                priority = sorted(
                    range(len(following)),
                    key=lambda index: (
                        -crit[following[index]["id"]],
                        following[index]["id"],
                    ),
                )
                rollout, _ = _route_fixed_order(
                    following, priority, positions, next_orientation
                )
                future = sum(crit[operation["id"]] for operation in rollout)
                next_order_ids = [following[index]["id"] for index in priority]
            record = {
                "order_ids": [front[index]["id"] for index in order],
                "chosen_ids": sorted(current_ids),
                "R1": now,
                "R_next_fixed": future,
                "R2_fixed": now + future,
                "rollout_order_ids": next_order_ids,
            }
            candidate_records.append(record)
            key = (now + future, now, len(current))
            if best_key is None or key > best_key:
                best_key = key
                chosen = current
        chosen_ids = sorted(operation["id"] for operation in chosen)
        if not chosen_ids:
            raise ValueError("Fixed-footprint lookahead selected no routing progress")
        before = list(orientation)
        layers.append(
            {
                "operation_ids": chosen_ids,
                "kind": "cx",
                "orientation_before": before,
                "orientation_after": list(orientation),
            }
        )
        fronts.append(
            {
                "ready_ids": [operation["id"] for operation in front],
                "fixed_collision_pairs": _front_fixed_collisions(
                    front, positions, orientation
                ),
                "candidate_orders": [
                    record["order_ids"] for record in candidate_records
                ],
                "candidate_records": candidate_records,
                "chosen_ids": chosen_ids,
                "gated_triggered": False,
                "collision_wait_count": len(front) - len(chosen_ids),
                "l_turn_used_count": 0,
            }
        )
        done.update(chosen_ids)
        done, orientation, closure = close_zero_time_and_h(
            program, done, orientation
        )
        layers.extend(closure)

    _validate_schedule(program, layers, positions)
    return {
        "complete": True,
        "layers": layers,
        "fronts": fronts,
        "criticality": crit,
        "positions": [list(position) for position in positions],
        "dynamic_route_calls": 0,
        "method": "fixed_footprint_two_step",
    }


def _front_fixed_collisions(
    front: list[dict[str, Any]],
    positions: list[tuple[int, int]],
    orientation: list[int],
) -> list[list[int]]:
    footprints = {
        operation["id"]: fixed_cnot_footprint(
            *operation["qubits"], positions, orientation
        )
        for operation in front
    }
    ids = list(footprints)
    collisions = []
    for index, first in enumerate(ids):
        for second in ids[index + 1 :]:
            if not footprints[first].isdisjoint(footprints[second]):
                collisions.append([first, second])
    return collisions


def gated_trigger_decision(
    collisions: list[list[int]],
    fixed_score_tie: bool,
    dependency_lb_reached: bool,
) -> tuple[bool, bool]:
    fast_path = not collisions or dependency_lb_reached
    triggered = not fast_path and bool(collisions or fixed_score_tie)
    return fast_path, triggered


def explicit_geometric_adapter(
    path_xyz: list[tuple[int, int, int]],
    expected_start: tuple[int, int],
    expected_end: tuple[int, int],
    live_patch_sites: set[tuple[int, int]],
    reserved_cells: set[tuple[int, int]],
    width: int,
    height: int,
) -> dict[str, Any]:
    projection = project_xyz_to_xy(path_xyz)
    cells = [tuple(cell) for cell in projection["coarse_xy_candidate"]]
    turns = 0
    previous_direction: tuple[int, int] | None = None
    for first, second in zip(cells, cells[1:]):
        direction = (second[0] - first[0], second[1] - first[1])
        if previous_direction is not None and direction != previous_direction:
            turns += 1
        previous_direction = direction
    reasons = []
    if not cells or cells[0] != expected_start or cells[-1] != expected_end:
        reasons.append("wrong_endpoints")
    if not projection["four_connected_polyline"]:
        reasons.append("not_four_connected")
    if any(not (0 <= x < width and 0 <= y < height) for x, y in cells):
        reasons.append("outside_grid")
    allowed_endpoints = {expected_start, expected_end}
    if (set(cells) & live_patch_sites) - allowed_endpoints:
        reasons.append("crosses_live_data_patch")
    if set(cells) & reserved_cells:
        reasons.append("overlaps_reserved_route")
    if len(cells) != len(set(cells)):
        reasons.append("repeated_xy_vertex")
    if cells and (len(cells) - 1) % 2 != (
        expected_start[0]
        + expected_start[1]
        + expected_end[0]
        + expected_end[1]
    ) % 2:
        reasons.append("checkerboard_boundary_parity_mismatch")
    return {
        "accepted": not reasons,
        "rejection_reasons": reasons,
        "xy_cells": [list(cell) for cell in cells],
        "xy_turns": turns,
        "abstract_boundary_parity_ok": (
            not cells
            or (len(cells) - 1)
            % 2
            == (
                expected_start[0]
                + expected_start[1]
                + expected_end[0]
                + expected_end[1]
            )
            % 2
        ),
        "rule_scope": (
            "Explicit 2D abstract geometric/turn adapter; checkerboard "
            "bipartite parity and simple orthogonal-polyline check, not native "
            "CircLS routing or a physical boundary-orientation equivalence."
        ),
    }


def _route_dynamic_order(
    order_ids: list[int],
    operations: dict[int, dict[str, Any]],
    positions: list[tuple[int, int]],
    orientations: list[int],
    oracle: HamadaOracle,
    width: int,
    height: int,
) -> dict[str, Any]:
    live_patch_sites = set(positions)
    reserved: set[tuple[int, int]] = set()
    chosen_ids: list[int] = []
    route_xy_by_operation: dict[int, list[list[int]]] = {}
    records = []
    kernel_seconds = 0.0
    route_calls = 0
    l_turn_used_count = 0
    for operation_id in order_ids:
        operation = operations[operation_id]
        control, target = operation["qubits"]
        endpoints = {positions[control], positions[target]}
        blocked = (live_patch_sites - endpoints) | reserved
        route_calls += 1
        result = oracle.route(
            width,
            height,
            positions,
            orientations,
            control,
            target,
            blocked,
        )
        kernel_seconds += result["setup_seconds"] + result["find_path_seconds"]
        geometry = explicit_geometric_adapter(
            result["path"],
            positions[control],
            positions[target],
            live_patch_sites,
            reserved,
            width,
            height,
        )
        accepted = bool(result["path"]) and geometry["accepted"]
        records.append(
            {
                "operation_id": operation_id,
                "hamada_kinks": result["kinks"],
                "hamada_setup_seconds": result["setup_seconds"],
                "hamada_find_path_seconds": result["find_path_seconds"],
                "geometry": geometry,
                "accepted": accepted,
            }
        )
        if not accepted:
            continue
        route_cells = [tuple(cell) for cell in geometry["xy_cells"]]
        reserved.update(route_cells)
        route_xy_by_operation[operation_id] = [
            list(cell) for cell in route_cells
        ]
        chosen_ids.append(operation_id)
        l_turn_used_count += int(geometry["xy_turns"] > 0)
    return {
        "chosen_ids": chosen_ids,
        "route_xy_by_operation": route_xy_by_operation,
        "route_records": records,
        "route_calls": route_calls,
        "kernel_seconds": kernel_seconds,
        "l_turn_used_count": l_turn_used_count,
    }


def _gated_adapter(
    program: dict[str, Any],
    baseline: dict[str, Any],
    spacing: int,
    seed: int,
    budget: int,
    top_k: int,
    oracle: HamadaOracle | None = None,
) -> dict[str, Any]:
    if top_k < 1 or top_k > MAX_DYNAMIC_CANDIDATES:
        raise ValueError(f"top_k must be in [1, {MAX_DYNAMIC_CANDIDATES}]")
    positions = positions_for(program["logical_qubits"], spacing)
    width = positions[-1][0] + 2
    mapping = {qubit: x + width * y for qubit, (x, y) in enumerate(positions)}
    crit = criticality(program)
    done: set[int] = set()
    orientation = [0] * program["logical_qubits"]
    layers: list[dict[str, Any]] = []
    fronts: list[dict[str, Any]] = []
    dynamic_route_calls = 0
    done, orientation, closure = close_zero_time_and_h(program, done, orientation)
    layers.extend(closure)
    baseline_fronts = {
        tuple(front_record["ready_ids"]): front_record
        for front_record in baseline["fronts"]
    }

    while len(done) < len(program["operations"]):
        front = ready_operations(program, done)
        if any(operation["name"] != "cx" for operation in front):
            raise ValueError("A non-routing operation remained after closure")
        remaining_ids = {
            operation["id"]
            for operation in program["operations"]
            if operation["id"] not in done and operation["name"] == "cx"
        }
        collisions = _front_fixed_collisions(front, positions, orientation)
        baseline_front = baseline_fronts.get(
            tuple(operation["id"] for operation in front), {}
        )
        scores = [candidate["R2_fixed"] for candidate in baseline_front.get(
            "candidate_records", []
        )]
        fixed_score_tie = len(scores) != len(set(scores))
        dependency_lb_fast = (
            set(operation["id"] for operation in front) == remaining_ids
            and not collisions
        )
        fast_path, gated_triggered = gated_trigger_decision(
            collisions, fixed_score_tie, dependency_lb_fast
        )
        if fast_path:
            chosen = sorted(operation["id"] for operation in front)
            candidate_order_ids = [
                [
                    operation["id"]
                    for operation in sorted(
                        front,
                        key=lambda item: (-crit[item["id"]], item["id"]),
                    )
                ]
            ]
            integration_status = "fast_path_fixed_footprints_disjoint"
            fast_path_reason = (
                "remaining_dependency_depth_lower_bound"
                if dependency_lb_fast
                else "fixed_footprints_pairwise_disjoint"
            )
            collision_wait_count = 0
            l_turn_used_count = 0
            route_xy_by_operation: dict[int, list[list[int]]] = {}
            route_records: list[dict[str, Any]] = []
            selected_r2_dynamic = None
        else:
            if oracle is None:
                raise RuntimeError(
                    "A HamadaOracle is required when the congestion gate triggers"
                )
            cap = min(top_k, budget // 2)
            orders = candidate_orders(
                {operation["id"]: operation["qubits"] for operation in front},
                crit,
                mapping,
                width,
                cap,
                state_seed(
                    seed,
                    {
                        gid: program["operations"][gid]["qubits"]
                        for gid in sorted(remaining_ids)
                    },
                ),
            )
            ranked_orders = sorted(
                orders,
                key=lambda order: (
                    tuple(-crit[front[index]["id"]] for index in order),
                    tuple(front[index]["id"] for index in order),
                ),
            )
            candidate_order_ids = [
                [front[index]["id"] for index in order]
                for order in ranked_orders
            ]
            integration_status = "explicit_abstract_geometry_adapter"
            fast_path_reason = None
            operations = {operation["id"]: operation for operation in front}
            candidates = []
            for order in ranked_orders:
                current_ids = [front[index]["id"] for index in order]
                current = _route_dynamic_order(
                    current_ids,
                    operations,
                    positions,
                    orientation,
                    oracle,
                    width,
                    width,
                )
                current_set = set(current["chosen_ids"])
                after, next_orientation, _ = close_zero_time_and_h(
                    program, done | current_set, orientation
                )
                following = ready_operations(program, after)
                next_ids = [
                    operation["id"]
                    for operation in sorted(
                        following,
                        key=lambda item: (-crit[item["id"]], item["id"]),
                    )
                    if operation["name"] == "cx"
                ]
                future = _route_dynamic_order(
                    next_ids,
                    {operation["id"]: operation for operation in following},
                    positions,
                    next_orientation,
                    oracle,
                    width,
                    width,
                ) if next_ids else {
                    "chosen_ids": [],
                    "route_xy_by_operation": {},
                    "route_records": [],
                    "route_calls": 0,
                    "kernel_seconds": 0.0,
                    "l_turn_used_count": 0,
                }
                now_score = sum(crit[operation_id] for operation_id in current_set)
                next_score = sum(crit[operation_id] for operation_id in future["chosen_ids"])
                record = {
                    "order_ids": current_ids,
                    "chosen_ids": current["chosen_ids"],
                    "R1_dynamic": now_score,
                    "R_next_dynamic": next_score,
                    "R2_dynamic": now_score + next_score,
                    "route_records": current["route_records"],
                    "rollout_order_ids": next_ids,
                    "rollout_route_records": future["route_records"],
                    "dynamic_route_calls": (
                        current["route_calls"] + future["route_calls"]
                    ),
                    "dynamic_kernel_seconds": (
                        current["kernel_seconds"] + future["kernel_seconds"]
                    ),
                }
                total_xy_turns = sum(
                    route_record["geometry"]["xy_turns"]
                    for route_record in current["route_records"]
                    if route_record["accepted"]
                )
                candidates.append(
                    (
                        (
                            record["R2_dynamic"],
                            now_score,
                            len(current["chosen_ids"]),
                            -total_xy_turns,
                            tuple(-operation_id for operation_id in current["chosen_ids"]),
                        ),
                        current,
                        record,
                    )
                )
            if not candidates:
                raise ValueError("Dynamic candidate generator returned no orders")
            _, selected, selected_r2_dynamic_record = max(
                candidates, key=lambda item: item[0]
            )
            chosen = selected["chosen_ids"]
            route_xy_by_operation = selected["route_xy_by_operation"]
            route_records = selected["route_records"]
            selected_r2_dynamic = selected_r2_dynamic_record["R2_dynamic"]
            dynamic_route_calls += sum(
                candidate[2]["dynamic_route_calls"] for candidate in candidates
            )
            collision_wait_count = len(front) - len(chosen)
            l_turn_used_count = selected["l_turn_used_count"]
            if not chosen:
                raise ValueError(
                    "Hamada plus the explicit geometric adapter could not route "
                    "any gate in a congested front"
                )
        record = {
            "ready_ids": [operation["id"] for operation in front],
            "gated_triggered": gated_triggered,
            "fixed_R2_tie_observed": fixed_score_tie,
            "dependency_depth_lower_bound_fast_path": dependency_lb_fast,
            "fast_path_reason": fast_path_reason,
            "trigger_reasons": (
                (["fixed_footprint_collision"] if collisions else [])
                + (["fixed_R2_tie"] if fixed_score_tie and not fast_path else [])
            ),
            "fixed_collision_pairs": collisions,
            "candidate_orders": candidate_order_ids,
            "dynamic_candidate_records": (
                [candidate[2] for candidate in candidates]
                if not fast_path
                else []
            ),
            "chosen_ids": chosen or None,
            "collision_wait_count": collision_wait_count,
            "l_turn_used_count": l_turn_used_count,
            "dynamic_route_calls": (
                0 if fast_path else dynamic_route_calls
            ),
            "dynamic_kernel_seconds": (
                0.0
                if fast_path
                else sum(
                    candidate[2]["dynamic_kernel_seconds"]
                    for candidate in candidates
                )
            ),
            "selected_R2_dynamic": selected_r2_dynamic,
            "route_records": route_records,
            "integration_status": integration_status,
        }
        fronts.append(record)
        before = list(orientation)
        layers.append(
            {
                "operation_ids": chosen,
                "kind": "cx",
                "orientation_before": before,
                "orientation_after": list(orientation),
                "dynamic_route_xy_by_operation": route_xy_by_operation,
            }
        )
        done.update(chosen)
        done, orientation, closure = close_zero_time_and_h(
            program, done, orientation
        )
        layers.extend(closure)

    _validate_schedule(program, layers, positions)
    return {
        "complete": True,
        "layers": layers,
        "fronts": fronts,
        "criticality": crit,
        "positions": [list(position) for position in positions],
        "dynamic_route_calls": dynamic_route_calls,
        "dynamic_kernel_seconds": sum(
            front_record["dynamic_kernel_seconds"] for front_record in fronts
        ),
        "method": "gated_independent_triad_adapter",
    }


def _validate_schedule(
    program: dict[str, Any],
    layers: list[dict[str, Any]],
    positions: list[tuple[int, int]],
) -> None:
    done: set[int] = set()
    orientation = [0] * program["logical_qubits"]
    for layer in layers:
        if layer["orientation_before"] != orientation:
            raise ValueError("Invalid orientation trace")
        reserved: set[tuple[int, int]] = set()
        dynamic_routes = layer.get("dynamic_route_xy_by_operation", {})
        for operation_id in layer["operation_ids"]:
            if operation_id in done:
                raise ValueError("Source operation was scheduled more than once")
            operation = program["operations"][operation_id]
            if not set(operation["predecessors"]) <= done:
                raise ValueError("Source dependency was not preserved")
            if operation["name"] == "cx":
                if operation_id in dynamic_routes:
                    footprint = {
                        tuple(point)
                        for point in dynamic_routes[operation_id]
                    }
                    control, target = operation["qubits"]
                    if (
                        not footprint
                        or tuple(dynamic_routes[operation_id][0])
                        != positions[control]
                        or tuple(dynamic_routes[operation_id][-1])
                        != positions[target]
                    ):
                        raise ValueError("Dynamic route has incorrect endpoints")
                    if any(
                        abs(first[0] - second[0])
                        + abs(first[1] - second[1])
                        != 1
                        for first, second in zip(
                            dynamic_routes[operation_id],
                            dynamic_routes[operation_id][1:],
                        )
                    ):
                        raise ValueError("Dynamic route is not four-connected")
                    other_live_sites = set(positions) - {
                        positions[control],
                        positions[target],
                    }
                    if footprint & other_live_sites:
                        raise ValueError("Dynamic route crosses a live data patch")
                else:
                    footprint = fixed_cnot_footprint(
                        *operation["qubits"], positions, orientation
                    )
            else:
                footprint = {positions[qubit] for qubit in operation["qubits"]}
            if reserved & footprint:
                raise ValueError("Layer contains overlapping fixed footprints")
            reserved.update(footprint)
            if operation["name"] == "h":
                orientation[operation["qubits"][0]] ^= 1
        if layer["orientation_after"] != orientation:
            raise ValueError("Incorrect orientation update")
        done.update(layer["operation_ids"])
    if done != set(range(len(program["operations"]))):
        raise ValueError("Schedule did not retain every source operation")


def schedule_metrics(
    program: dict[str, Any], schedule: dict[str, Any]
) -> dict[str, Any] | None:
    if not schedule["complete"]:
        return None
    active: list[list[tuple[int, int]]] = [
        [] for _ in range(program["logical_qubits"])
    ]
    block_z = 0
    h_layers = cx_steps = 0
    for layer in schedule["layers"]:
        if layer["kind"] not in ("h", "cx"):
            continue
        h_layers += int(layer["kind"] == "h")
        cx_steps += int(layer["kind"] == "cx")
        for operation_id in layer["operation_ids"]:
            operation = program["operations"][operation_id]
            for qubit in operation["qubits"]:
                active[qubit].append(
                    (
                        block_z,
                        block_z + TIME_PER_PHYSICAL_LAYER_BLOCK_Z,
                    )
                )
        block_z += TIME_PER_PHYSICAL_LAYER_BLOCK_Z
    idle_intervals: list[list[int]] = []
    for intervals in active:
        end = 0
        gaps: list[int] = []
        for start, stop in intervals:
            if start > end:
                gaps.append(start - end)
            end = stop
        if block_z > end:
            gaps.append(block_z - end)
        idle_intervals.append(gaps)
    cx_ids = [
        operation["id"]
        for operation in program["operations"]
        if operation["name"] == "cx"
    ]
    dependency_depth_lower_bound = max(
        (schedule["criticality"][operation_id] for operation_id in cx_ids),
        default=0,
    )
    return {
        "cx_routing_steps": cx_steps,
        "logical_h_layers": h_layers,
        "dependency_depth_lower_bound_steps": dependency_depth_lower_bound,
        "dependency_lower_bound_met": cx_steps == dependency_depth_lower_bound,
        "scheduled_physical_layers": h_layers + cx_steps,
        "template_block_z": block_z,
        "qec_rounds": None,
        "stim_ticks": None,
        "protected_idle_intervals_block_z": idle_intervals,
        "protected_idle_volume_block_z": sum(
            gap for gaps in idle_intervals for gap in gaps
        ),
        "metric_scope": (
            "Declared H/CX=3 block-z profile over logical data patches; "
            "not a compiled TQEC circuit or physical-qubit volume."
        ),
        "compiled_circuit_depth": None,
        "compiled_circuit_depth_reason": (
            "No route-to-BlockGraph composition was run because the "
            "CNOT-to-CircLS-Pauli semantic adapter is unvalidated."
        ),
    }


def _benchmark(
    callback: Callable[[], Any], warmups: int = 3, repetitions: int = 25
) -> dict[str, Any]:
    for _ in range(warmups):
        callback()
    samples = []
    for _ in range(repetitions):
        start = time.perf_counter()
        callback()
        samples.append(time.perf_counter() - start)
    return {
        "scope": (
            "Scheduler-only wall time: includes fixed route/lookahead evaluation; "
            "excludes QASM parsing, CircLS smoke checks, compilation, and subprocess startup."
        ),
        "warmups": warmups,
        "repetitions": repetitions,
        "seconds": samples,
        "median_seconds": statistics.median(samples),
    }


def run_circls_corridor_smoke() -> dict[str, Any]:
    circls_root = ROOT / "CircLS-main"
    if str(circls_root) not in sys.path:
        sys.path.insert(0, str(circls_root))
    import circls
    from circls.core.multi_patch_coupler import (
        PatchSpec,
        origin_of,
        route_and_build,
    )

    distance = 3

    def patch(name: str, a: int, b: int) -> Any:
        return PatchSpec(
            name,
            origin_of(a, b, distance, seam=True),
            distance,
            "X_horizontal",
        )

    cases = [
        {
            "case": "straight_two_patch_joint",
            "patches": [patch("A", 0, 0), patch("B", 2, 0)],
            "target": [("A", "Z"), ("B", "Z")],
            "route": [(1, 0)],
            "bus": "Z",
        },
        {
            "case": "one_bend_two_patch_joint",
            "patches": [patch("A", 0, 0), patch("B", 2, 2)],
            "target": [("A", "Z"), ("B", "X")],
            "route": [(1, 0), (1, 1), (2, 1)],
            "bus": "Z",
        },
    ]
    records = []
    for case in cases:
        result = route_and_build(
            case["patches"],
            case["target"],
            seam=True,
            route=case["route"],
            bus=case["bus"],
            conj_names=frozenset(),
        )
        verification = result.layout.verify() if result.layout is not None else {}
        records.append(
            {
                "case": case["case"],
                "coarse_route": [list(cell) for cell in case["route"]],
                "target": [list(pair) for pair in case["target"]],
                "status": result.status,
                "how": result.how,
                "layout_checks": verification,
                "layout_verified": bool(verification) and all(verification.values()),
                "verified_corridor_cells": [
                    list(cell) for cell in sorted(result.tree)
                ],
                "corner_cut_cells": [list(cell) for cell in result.cut],
            }
        )
        if result.status != "ok" or not verification or not all(verification.values()):
            raise AssertionError(
                f"CircLS corridor smoke failed for {case['case']}: "
                f"{result.status}; {verification}"
            )
    return {
        "circls_version": getattr(circls, "__version__", "unknown"),
        "cases": records,
        "scope": (
            "Standalone CircLS joint-Pauli corridor checks only. These "
            "accepted corridors do not validate a Hamada CNOT path."
        ),
        "used_to_filter_cnot_paths": False,
    }


class HamadaOracle:
    def __init__(self, binary: Path):
        self.process = subprocess.Popen(
            [str(binary)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )

    def __enter__(self) -> "HamadaOracle":
        return self

    def __exit__(self, exc_type: Any, exc_value: Any, traceback: Any) -> None:
        self.close()

    def route(
        self,
        width: int,
        height: int,
        positions: list[tuple[int, int]],
        orientations: list[int],
        control: int,
        target: int,
        blocked: set[tuple[int, int]],
    ) -> dict[str, Any]:
        if self.process.stdin is None or self.process.stdout is None:
            raise RuntimeError("Hamada oracle pipes are unavailable")
        lines = [
            f"{width} {height} {len(positions)} {control} {target} {len(blocked)}"
        ]
        lines.extend(
            f"{x} {y} {orientation}"
            for (x, y), orientation in zip(positions, orientations)
        )
        lines.extend(f"{x} {y}" for x, y in sorted(blocked))
        self.process.stdin.write("\n".join(lines) + "\n")
        self.process.stdin.flush()
        header = self.process.stdout.readline().strip()
        try:
            length, kinks, setup_ns, search_ns = map(int, header.split())
        except ValueError as error:
            raise RuntimeError(f"Hamada oracle returned invalid header: {header!r}") from error
        path = [
            tuple(map(int, self.process.stdout.readline().split()))
            for _ in range(length)
        ]
        if any(len(point) != 3 for point in path):
            raise RuntimeError("Hamada oracle returned an invalid XYZ vertex")
        return {
            "path": path,
            "kinks": kinks,
            "setup_seconds": setup_ns / 1_000_000_000,
            "find_path_seconds": search_ns / 1_000_000_000,
        }

    def close(self) -> None:
        if self.process.stdin is not None:
            self.process.stdin.close()
        return_code = self.process.wait(timeout=30)
        if return_code != 0:
            raise RuntimeError(f"Hamada oracle exited with status {return_code}")


def project_xyz_to_xy(path: list[tuple[int, int, int]]) -> dict[str, Any]:
    cells: list[tuple[int, int]] = []
    for x, y, _ in path:
        point = (x, y)
        if not cells or cells[-1] != point:
            cells.append(point)
    adjacent = all(
        abs(first[0] - second[0]) + abs(first[1] - second[1]) == 1
        for first, second in zip(cells, cells[1:])
    )
    return {
        "coarse_xy_candidate": [list(cell) for cell in cells],
        "four_connected_polyline": adjacent,
        "projection_rule": "drop z and collapse consecutive duplicate XY vertices",
        "coordinate_scale_calibrated": False,
        "semantic_equivalence_to_joint_pauli": False,
        "eligible_for_circls_cnot_validation": False,
    }


def run_hamada_kernel_smoke(output_dir: Path) -> dict[str, Any]:
    source = ROOT / "poc_triad_path_oracle.cpp"
    output_dir.mkdir(parents=True, exist_ok=True)
    binary = output_dir / "poc_triad_path_oracle.exe"
    compiler = "g++"
    build = subprocess.run(
        [
            compiler,
            "-std=c++17",
            "-O2",
            "-Wall",
            "-Wextra",
            str(source),
            "-o",
            str(binary),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    positions = [(0, 0), (3, 3), (6, 6), (9, 9)]
    oracle = HamadaOracle(binary)
    route = oracle.route(10, 10, positions, [0, 0, 0, 0], 0, 1, set())
    blocked_site = (2, 1)
    detour = oracle.route(
        10, 10, positions, [0, 0, 0, 0], 0, 1, {blocked_site}
    )
    oracle.close()
    path = route["path"]
    if len(path) < 4 or route["kinks"] != 1:
        raise AssertionError("Hamada path-kernel smoke did not return a one-kink path")
    if path[0] != (0, 0, 0) or path[-1] != (3, 3, 1):
        raise AssertionError("Hamada path-kernel smoke returned wrong endpoints")
    detour_path = detour["path"]
    detour_xy = {(x, y) for x, y, _ in detour_path}
    if not detour_path or blocked_site in detour_xy:
        raise AssertionError("Hamada path-kernel smoke did not avoid the reserved XY site")
    return {
        "scope": (
            "One isolated Hamada kernel smoke call; not part of scheduler "
            "routing_only_seconds and not admitted by the POC guard."
        ),
        "build_stdout": build.stdout,
        "build_stderr": build.stderr,
        "path_vertices": len(path),
        "kinks": route["kinks"],
        "path_xyz": [list(point) for point in path],
        "setup_seconds_inside_cpp": route["setup_seconds"],
        "find_path_seconds_inside_cpp": route["find_path_seconds"],
        "total_routing_kernel_seconds_inside_cpp": (
            route["setup_seconds"] + route["find_path_seconds"]
        ),
        "subprocess_startup_included_in_kernel_seconds": False,
        "xy_projection": project_xyz_to_xy(path),
        "blocked_site": list(blocked_site),
        "detour_path_xyz": [list(point) for point in detour_path],
        "detour_avoided_reserved_xy": True,
        "detour_setup_seconds_inside_cpp": detour["setup_seconds"],
        "detour_find_path_seconds_inside_cpp": detour["find_path_seconds"],
    }


def _ratio(numerator: float, denominator: float) -> float | None:
    return numerator / denominator if denominator else None


def build_report(
    qasm_path: Path,
    output_dir: Path,
    spacing: int = 3,
    seed: int = 1,
    budget: int = 48,
    top_k: int = 8,
    kernel_smoke: bool = False,
) -> dict[str, Any]:
    program = load_program(qasm_path)
    fixed = _two_step_fixed(program, spacing, seed, budget, candidate_cap=None)
    gated = _gated_adapter(program, fixed, spacing, seed, budget, top_k)
    fixed_metrics = schedule_metrics(program, fixed)
    gated_metrics = schedule_metrics(program, gated)
    fixed_timing = _benchmark(
        lambda: _two_step_fixed(program, spacing, seed, budget, candidate_cap=None)
    )
    gated_timing = _benchmark(
        lambda: _gated_adapter(program, fixed, spacing, seed, budget, top_k)
    )
    circls_smoke = run_circls_corridor_smoke()
    dynamic_triggers = sum(
        int(front["gated_triggered"]) for front in gated["fronts"]
    )
    fixed_features = fixed_metrics or {}
    gated_features = gated_metrics or {}
    result: dict[str, Any] = {
        "poc_name": "Independent Triad Adapter POC",
        "poc_status": (
            "guard_fast_path_only_no_dynamic_trigger"
            if dynamic_triggers == 0
            else "explicit_2d_geometry_adapter_exercised_not_circls_equivalence"
        ),
        "baseline_scope": (
            "Independent reproduction of fixed-footprint two-step order scoring "
            "on the complete supported source DAG; not a frozen One48/Two48 result."
        ),
        "triad_scope": (
            "Guarded Hamada routing with an explicit abstract XY geometry "
            "adapter. CircLS native corridor verification is standalone and "
            "is not used as a Hamada CNOT path validator."
        ),
        "source": {
            "path": str(qasm_path.resolve()),
            "sha256": sha256_file(qasm_path),
            "logical_qubits": program["logical_qubits"],
            "operation_count": len(program["operations"]),
            "operation_counts": program["operation_counts"],
            "operation_ids_retained": [
                operation["id"] for operation in program["operations"]
            ],
        },
        "configuration": {
            "spacing": spacing,
            "seed": seed,
            "fixed_lookahead_budget": budget,
            "gated_top_k_cap": top_k,
            "time_policy": (
                "H/CX layer = 3 block-z; X/T/Tdg/S/Sdg and terminal readout "
                "= zero routing-time"
            ),
        },
        "results": {
            "fixed_footprint_two_step": {
                "complete": fixed["complete"],
                "metrics": fixed_metrics,
                "fronts": fixed["fronts"],
                "routing_only_timing": fixed_timing,
            },
            "gated_triad_adapter": {
                "complete": gated["complete"],
                "metrics": gated_metrics,
                "fronts": gated["fronts"],
                "dynamic_route_calls": gated["dynamic_route_calls"],
                "routing_only_timing": gated_timing,
            },
            "relative_to_fixed_baseline": {
                "cx_routing_steps_ratio": _ratio(
                    gated_features["cx_routing_steps"],
                    fixed_features["cx_routing_steps"],
                )
                if gated_metrics is not None and fixed_metrics is not None
                else None,
                "template_block_z_ratio": (
                    _ratio(
                        gated_features["template_block_z"],
                        fixed_features["template_block_z"],
                    )
                    if gated_metrics is not None and fixed_metrics is not None
                    else None
                ),
                "protected_idle_volume_ratio": (
                    _ratio(
                        gated_features["protected_idle_volume_block_z"],
                        fixed_features["protected_idle_volume_block_z"],
                    )
                    if gated_metrics is not None and fixed_metrics is not None
                    else None
                ),
                "physical_circuit_depth_ratio": None,
            },
        },
        "guardrail": {
            "triggered_fronts": dynamic_triggers,
            "fixed_R2_tie_fronts": sum(
                int(front["fixed_R2_tie_observed"]) for front in gated["fronts"]
            ),
            "fixed_R2_tie_fronts_suppressed_by_disjoint_fast_path": sum(
                int(
                    front["fixed_R2_tie_observed"]
                    and not front["gated_triggered"]
                    and not front["fixed_collision_pairs"]
                )
                for front in gated["fronts"]
            ),
            "fixed_collision_fronts": sum(
                bool(front["fixed_collision_pairs"]) for front in gated["fronts"]
            ),
            "dynamic_hamada_scheduler_calls": gated["dynamic_route_calls"],
            "l_turns_used_by_scheduler": sum(
                front["l_turn_used_count"] or 0 for front in gated["fronts"]
            ),
            "circLS_native_corridor_smoke": circls_smoke,
        },
        "compatibility_boundary": {
            "hamada_xy_to_circls_coarse_cell_scale_calibrated": False,
            "cnot_to_joint_pauli_semantics_validated": False,
            "route_and_build_used_to_filter_cnot_paths": False,
            "finding": (
                "Hamada returns a spacetime CNOT path in XYZ. The POC applies "
                "an explicitly declared identity-scale XY geometric test, but "
                "that scale is not calibrated to CircLS coarse cells and does "
                "not establish CNOT/joint-Pauli equivalence. Native CircLS "
                "verification remains separate."
            ),
        },
        "environment": {
            "python": sys.version,
            "platform": platform.platform(),
            "pinned_runtime_lock_path": str((ROOT / "requirements-lock.txt").resolve()),
            "tqec_available": importlib_util_available("tqec"),
            "package_versions": {
                name: package_version(name)
                for name in ("numpy", "qiskit", "stim", "networkx", "pytest", "tqec")
            },
            "physical_compile_performed": False,
            "new_research_shots": 0,
        },
        "source_manifest": {
            str(path.relative_to(ROOT)): sha256_file(path)
            for path in (
                ROOT / "poc_triad_router.py",
                ROOT / "poc_triad_path_oracle.cpp",
                ROOT / "lookahead.py",
                ROOT / "public_lookahead.py",
                ROOT / "public_clifford.py",
                ROOT / "hamada_path_control.py",
                ROOT / "hamada_path_oracle.cpp",
                ROOT / "CircLS-main" / "circls" / "core" / "multi_patch_coupler.py",
                ROOT / "CircLS-main" / "circls" / "compiler" / "routing.py",
            )
        },
        "frozen_result_boundary": {
            "frozen_slide_results_modified": False,
            "historical_results_overwritten": False,
            "used_as_poc_baseline": False,
        },
    }
    if kernel_smoke:
        result["guardrail"]["hamada_kernel_smoke"] = run_hamada_kernel_smoke(
            output_dir
        )
    return result


def package_version(distribution: str) -> str | None:
    try:
        return version(distribution)
    except PackageNotFoundError:
        return None


def importlib_util_available(module_name: str) -> bool:
    return find_spec(module_name) is not None


def write_outputs(report: dict[str, Any], output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "summary.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    protocol = {
        "id": "independent_triad_adapter_poc_20261128_v1",
        "poc_name": report["poc_name"],
        "source": report["source"],
        "configuration": report["configuration"],
        "guardrail": (
            "Skip dynamic routing when fixed footprints are pairwise disjoint "
            "or the remaining CNOT dependency depth is one and is achievable. "
            "Otherwise inspect at most top_k<=8; the current CNOT/CircLS semantic "
            "adapter is not certified, so do not score or accept those candidates."
        ),
        "scoring": {
            "fixed_control": "R2_fixed = R1 + R_next_fixed",
            "triad_dynamic": "not evaluated unless a compatible CNOT adapter exists",
            "protected_idle_volume": (
                "Sum of data-patch idle gaps in the declared H/CX=3 block-z profile"
            ),
        },
        "report_boundary": report["compatibility_boundary"],
        "new_shots": 0,
    }
    (output_dir / "protocol.json").write_text(
        json.dumps(protocol, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    fixed = report["results"]["fixed_footprint_two_step"]["metrics"]
    gated = report["results"]["gated_triad_adapter"]["metrics"]
    lines = [
        "# Independent Triad Adapter POC",
        "",
        f"- Status: `{report['poc_status']}`",
        f"- Source: `{Path(report['source']['path']).name}` "
        f"(SHA-256 `{report['source']['sha256']}`)",
        f"- Operations retained: {report['source']['operation_count']} "
        f"({report['source']['operation_counts']})",
        "- This is an isolated POC result, not a revision of frozen slide results.",
        "",
        "## Comparable scheduler metrics",
        "",
        "| Metric | Fixed-footprint two-step | Gated adapter POC |",
        "|---|---:|---:|",
        f"| CX routing steps | {metric(fixed, 'cx_routing_steps')} | {metric(gated, 'cx_routing_steps')} |",
        f"| Scheduled physical layers (profile) | {metric(fixed, 'scheduled_physical_layers')} | {metric(gated, 'scheduled_physical_layers')} |",
        f"| Template block-z | {metric(fixed, 'template_block_z')} | {metric(gated, 'template_block_z')} |",
        f"| Protected data idle volume (block-z) | {metric(fixed, 'protected_idle_volume_block_z')} | {metric(gated, 'protected_idle_volume_block_z')} |",
        f"| Compiled circuit depth / Stim TICKs | {metric(fixed, 'compiled_circuit_depth')} / {metric(fixed, 'stim_ticks')} | {metric(gated, 'compiled_circuit_depth')} / {metric(gated, 'stim_ticks')} |",
        f"| CX-step ratio vs fixed control | — | {report['results']['relative_to_fixed_baseline']['cx_routing_steps_ratio']} |",
        f"| Protected-idle ratio vs fixed control | — | {report['results']['relative_to_fixed_baseline']['protected_idle_volume_ratio']} |",
        f"| Scheduler-only median seconds | {report['results']['fixed_footprint_two_step']['routing_only_timing']['median_seconds']:.9g} | {report['results']['gated_triad_adapter']['routing_only_timing']['median_seconds']:.9g} |",
        "",
        "## Trigger and adapter evidence",
        "",
        f"- Congestion-triggered fronts: {report['guardrail']['triggered_fronts']}.",
        f"- Fixed `R2` tie fronts (handled by fast-path precedence): "
        f"{report['guardrail']['fixed_R2_tie_fronts']} "
        f"({report['guardrail']['fixed_R2_tie_fronts_suppressed_by_disjoint_fast_path']} "
        "kept on the conflict-free fast path).",
        f"- Hamada dynamic calls inside the scheduler: {report['guardrail']['dynamic_hamada_scheduler_calls']}.",
        f"- L-turns used by the scheduler: {report['guardrail']['l_turns_used_by_scheduler']}.",
        f"- CircLS standalone straight and one-bend corridors: "
        f"{', '.join(case['status'] for case in report['guardrail']['circLS_native_corridor_smoke']['cases'])}; "
        "these are joint-Pauli corridor checks, not CNOT validation.",
        "- The Hamada XYZ to CircLS coarse-XY projection has no calibrated scale, "
        "and CNOT-to-joint-Pauli semantic equivalence is unvalidated. "
        "`route_and_build` therefore does not filter or score any CNOT candidate.",
        "- A separately timed Hamada kernel smoke test routed around one reserved "
        "XY site; it is excluded from the scheduler timings and benchmark metrics.",
        "",
        "## Interpretation",
        "",
        "The selected public workload took the fast path because its ready CNOT "
        "footprints were conflict-free. Thus the run verifies complete-DAG "
        "preservation, the deterministic guard, and standalone native CircLS "
        "corridor checks, but it does not demonstrate a dynamic-routing gain or "
        "a successful three-way fusion. Compiled depth, physical footprint, "
        "and physical-circuit protected idle are not inferred from this profile.",
        "",
        "All `R2_fixed` values, front records, exact timings, and environment facts "
        "are in `summary.json`; the predeclared protocol is in `protocol.json`.",
        "",
    ]
    (output_dir / "report.md").write_text("\n".join(lines), encoding="utf-8")


def metric(metrics: dict[str, Any] | None, key: str) -> str:
    if metrics is None or metrics.get(key) is None:
        return "null"
    return str(metrics[key])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_QASM)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--spacing", type=int, default=3)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--budget", type=int, default=48)
    parser.add_argument("--top-k", type=int, default=8)
    parser.add_argument(
        "--kernel-smoke",
        action="store_true",
        help="Run one separately reported Hamada kernel smoke call.",
    )
    args = parser.parse_args()
    report = build_report(
        args.input.resolve(),
        args.output_dir.resolve(),
        args.spacing,
        args.seed,
        args.budget,
        args.top_k,
        args.kernel_smoke,
    )
    write_outputs(report, args.output_dir.resolve())
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
