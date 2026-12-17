"""Independent physical-constraint auditor (viol = 0) and metrics extractor."""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, List, Set, Tuple

from core.physical_rules import GateCandidate
from core.qasm_dag import GateOp
from placements.layouts import Coord, PlacementLayout


@dataclass
class AuditReport:
    violations: int
    violation_reasons: List[str]
    t_horizon: int
    total_tiles: int
    stv: int
    cnot_1tick_count: int
    cnot_2tick_count: int
    t_gate_count: int
    h_gate_count: int
    rotation_count: int
    rotation_blocking_ticks: int
    init_oris: Dict[int, int]
    avg_eff_parallelism: float = 0.0
    avg_idle_rate: float = 1.0
    idle_to_par_ratio: float = 1.0
    rot_penalty: float = 0.0
    rot_penalty_decay: float = 0.0
    outer_rot_count: int = 0
    center_rot_count: int = 0
    factory_usage: Tuple[int, ...] = ()
    factory_imbalance: int = 0


def audit_schedule(
    T: int,
    ops: List[GateOp],
    layout: PlacementLayout,
    gate_choice: Dict[int, Tuple[int, GateCandidate]],
    rotations: List[Tuple[int, int, Coord]],
    init_oris: Dict[int, int],
    tp_cooldown: int = 1,
) -> AuditReport:
    reasons: List[str] = []

    # 1. All gates scheduled within [0, T]
    if set(gate_choice.keys()) != {op.gid for op in ops}:
        missing = sorted({op.gid for op in ops} - set(gate_choice.keys()))
        reasons.append(f"Missing scheduled gates: {missing[:10]}")

    for op in ops:
        if op.gid not in gate_choice:
            continue
        t_s, cand = gate_choice[op.gid]
        if t_s < 0 or t_s + cand.duration > T:
            reasons.append(f"Gate {op.gid} out of bounds: t={t_s}, dur={cand.duration}, T={T}")
        if op.name == "cx":
            if cand.mode == "1tick_2x2":
                if cand.duration != 1 or len(cand.tiles) < 4:
                    reasons.append(f"CX {op.gid} invalid 1tick_2x2 footprint")
            elif cand.mode == "2tick_corridor":
                if cand.duration != 2 or len(cand.tiles) < 1:
                    reasons.append(f"CX {op.gid} violates len>=1 corridor rule: {cand.tiles}")
            else:
                reasons.append(f"CX {op.gid} unknown mode {cand.mode}")

    # 2. DAG causality
    for op in ops:
        if op.gid not in gate_choice:
            continue
        t_s, _ = gate_choice[op.gid]
        for p in op.preds:
            if p not in gate_choice:
                continue
            pt_s, pcand = gate_choice[p]
            if t_s < pt_s + pcand.duration:
                reasons.append(f"DAG violation: gate {op.gid}@{t_s} < pred {p}@{pt_s}+{pcand.duration}")

    # 3. Single-qubit exclusivity, strict tile-disjointness, and per-port cooldown
    q_busy: Dict[Tuple[int, int], List[str]] = defaultdict(list)
    tile_busy: Dict[Tuple[Coord, int], List[str]] = defaultdict(list)
    port_busy: Dict[Tuple[Coord, int], List[str]] = defaultdict(list)

    rot_starts: Dict[Tuple[int, int], Coord] = {}
    for qid, t_r, rtile in rotations:
        if t_r < 0 or t_r + 2 > T:
            reasons.append(f"Rotation q{qid}@{t_r} out of bounds T={T}")
        if rtile not in layout.rot_tiles[qid]:
            reasons.append(f"Rotation q{qid}@{t_r} uses illegal tile {rtile}")
        rot_starts[(qid, t_r)] = rtile
        for dt in range(2):
            q_busy[(qid, t_r + dt)].append(f"rot@{t_r}")
            tile_busy[(rtile, t_r + dt)].append(f"rot_q{qid}@{t_r}")

    h_starts: Set[Tuple[int, int]] = set()
    for op in ops:
        if op.gid not in gate_choice:
            continue
        t_s, cand = gate_choice[op.gid]
        if op.name == "h":
            h_starts.add((op.qubits[0], t_s))
        if cand.duration == 0:
            continue
        for dt in range(cand.duration):
            for q in op.qubits:
                q_busy[(q, t_s + dt)].append(f"g{op.gid}({op.name})@{t_s}")
            for tile in cand.tiles:
                tile_busy[(tile, t_s + dt)].append(f"g{op.gid}({op.name})@{t_s}")
        if cand.port is not None:
            for dt in range(tp_cooldown):
                if t_s + dt < T:
                    port_busy[(cand.port, t_s + dt)].append(f"g{op.gid}@{t_s}")

    for k, users in q_busy.items():
        if len(users) > 1:
            reasons.append(f"Qubit conflict {k}: {users}")
    for k, users in tile_busy.items():
        if len(users) > 1:
            reasons.append(f"Tile conflict {k}: {users}")
    for k, users in port_busy.items():
        if len(users) > 1:
            reasons.append(f"Factory port conflict {k}: {users}")

    # 4. Orientation tracking (2-tick rotation AND H-gate both flip ori 0 <-> 1)
    ori_at: Dict[Tuple[int, int], int] = {}
    for q in layout.qubit_pos:
        cur = init_oris[q]
        t = 0
        while t <= T:
            ori_at[(q, t)] = cur
            if (q, t) in rot_starts:
                cur = 1 - cur
                ori_at[(q, t + 1)] = -1  # rotating
                t += 2
            elif (q, t) in h_starts:
                cur = 1 - cur
                t += 1
            else:
                t += 1

    for op in ops:
        if op.gid not in gate_choice:
            continue
        t_s, cand = gate_choice[op.gid]
        if cand.ctrl_ori is not None:
            actual = ori_at.get((op.qubits[0], t_s), -1)
            if actual != cand.ctrl_ori:
                reasons.append(f"Ori mismatch ctrl q{op.qubits[0]}@{t_s} for g{op.gid}: {actual} != {cand.ctrl_ori}")
        if cand.tgt_ori is not None and len(op.qubits) > 1:
            actual = ori_at.get((op.qubits[1], t_s), -1)
            if actual != cand.tgt_ori:
                reasons.append(f"Ori mismatch tgt q{op.qubits[1]}@{t_s} for g{op.gid}: {actual} != {cand.tgt_ori}")

    c1 = sum(1 for op in ops if op.name == "cx" and op.gid in gate_choice and gate_choice[op.gid][1].mode == "1tick_2x2")
    c2 = sum(1 for op in ops if op.name == "cx" and op.gid in gate_choice and gate_choice[op.gid][1].mode == "2tick_corridor")
    tc = sum(1 for op in ops if op.name in ("t", "tdg"))
    hc = sum(1 for op in ops if op.name == "h")

    # Per-tick effective parallelism (1-tick op = 1.0, 2-tick op = 0.5/tick, rotation = 0.0)
    # and qubit idle rate (fraction of qubits NOT executing a logical gate; rotating qubits count as idle).
    n_q = max(1, len(layout.qubit_pos))
    if T > 0:
        par_sum = 0.0
        idle_sum = 0.0
        for tk in range(T):
            act_qs: Set[int] = set()
            for op in ops:
                if op.gid not in gate_choice:
                    continue
                t_s, cand = gate_choice[op.gid]
                if cand.duration > 0 and t_s <= tk < t_s + cand.duration:
                    par_sum += 1.0 / cand.duration
                    act_qs.update(op.qubits)
            idle_sum += (n_q - len(act_qs)) / n_q
        avg_par = par_sum / T
        avg_idle = idle_sum / T
    else:
        avg_par = 0.0
        avg_idle = 1.0
    idle_par_ratio = avg_idle / max(avg_par, 1e-9)

    # Diminishing outer-corridor rotation penalty:
    # - Internal island center rotation (tile in layout.rot_center_tiles) -> 0 cost
    # - Outer corridor rotation -> 1/N for qubit's N-th outer rotation (1st=1.0, 2nd=0.5, ...)
    outer_rot_per_q: Dict[int, int] = defaultdict(int)
    rot_penalty = 0.0
    rot_penalty_decay = 0.0
    center_rot_cnt = 0
    outer_rot_cnt = 0
    for qid, tr, rtile in sorted(rotations, key=lambda x: (x[1], x[0])):
        if rtile in layout.rot_center_tiles:
            center_rot_cnt += 1
        else:
            outer_rot_cnt += 1
            outer_rot_per_q[qid] += 1
            base_p = 1.0 / outer_rot_per_q[qid]
            rot_penalty += base_p
            rot_penalty_decay += base_p / (1.0 + math.log1p(tr))

    port_counts = {p: 0 for p in layout.factory_ports}
    for op in ops:
        if op.name in ("t", "tdg") and op.gid in gate_choice:
            p = gate_choice[op.gid][1].port
            if p is not None and p in port_counts:
                port_counts[p] += 1
    f_usage = tuple(port_counts[p] for p in layout.factory_ports)
    f_imb = (max(f_usage) - min(f_usage)) if f_usage else 0

    return AuditReport(
        violations=len(reasons),
        violation_reasons=reasons[:20],
        t_horizon=T,
        total_tiles=layout.total_tiles,
        stv=layout.total_tiles * T,
        cnot_1tick_count=c1,
        cnot_2tick_count=c2,
        t_gate_count=tc,
        h_gate_count=hc,
        rotation_count=len(rotations),
        rotation_blocking_ticks=2 * len(rotations),
        init_oris=dict(init_oris),
        avg_eff_parallelism=round(avg_par, 4),
        avg_idle_rate=round(avg_idle, 4),
        idle_to_par_ratio=round(idle_par_ratio, 4),
        rot_penalty=round(rot_penalty, 4),
        rot_penalty_decay=round(rot_penalty_decay, 4),
        outer_rot_count=outer_rot_cnt,
        center_rot_count=center_rot_cnt,
        factory_usage=f_usage,
        factory_imbalance=f_imb,
    )
