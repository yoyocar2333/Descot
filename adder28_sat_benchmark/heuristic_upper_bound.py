"""
2-Step Lookahead Heuristic Upper-Bound Solver for adder_n28_clifford_t.qasm.
Strictly obeys all physical hard constraints (1-tick 2x2 CNOT, 2-tick 1x1 CNOT len>=1,
2-tick rotation, H ori flip, tile-disjointness, per-port factory cooldown Tp) and
verifies Viol == 0 via core.auditor.audit_schedule.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from core.auditor import AuditReport, audit_schedule
from core.physical_rules import (
    GateCandidate,
    find_1tick_cnot_candidates,
    find_2tick_cnot_candidates,
    find_t_candidates,
)
from core.qasm_dag import GateOp, parse_qasm_dag
from placements.layouts import (
    Coord,
    PlacementLayout,
    build_corridor_10x10_8668,
    build_corridor_16x7_1aisle,
    build_corridor_18x6,
    build_cross_island_8_25,
)


def _smart_init_oris(ops: List[GateOp], layout: PlacementLayout, gate_cands: Dict[int, List[GateCandidate]], prefer_1tick: bool = True) -> Dict[int, int]:
    """
    Choose each qubit's initial orientation by scoring its first few gates,
    jointly considering 1-tick 2x2 CNOTs, 2-tick corridor CNOTs, and T-port paths.
    """
    score_0: Dict[int, float] = defaultdict(float)
    score_1: Dict[int, float] = defaultdict(float)
    h_parity: Dict[int, int] = defaultdict(int)
    seen_cnt: Dict[int, int] = defaultdict(int)

    for op in ops:
        if op.name == "h":
            h_parity[op.qubits[0]] ^= 1
            continue
        cands = gate_cands[op.gid]
        if not cands:
            continue
        for idx, q in enumerate(op.qubits):
            if seen_cnt[q] >= 3:
                continue
            weight = 1.0 / (1 + seen_cnt[q])
            seen_cnt[q] += 1
            for c in cands:
                req = c.ctrl_ori if idx == 0 else c.tgt_ori
                if req is None:
                    continue
                eff_init = req ^ h_parity[q]
                bonus = (3.0 if (prefer_1tick and c.mode == "1tick_2x2") else 1.0) / max(1, len(c.tiles))
                if eff_init == 0:
                    score_0[q] += weight * bonus
                else:
                    score_1[q] += weight * bonus

    return {
        q: (1 if score_1[q] > score_0[q] else 0)
        for q in layout.qubit_pos
    }


def _lookahead_should_rotate(
    q: int,
    rtile: Coord,
    op: GateOp,
    target_cand: GateCandidate,
    ready: List[GateOp],
    gate_cands: Dict[int, List[GateCandidate]],
    cur_ori: Dict[int, int],
    tile_busy: Set[Tuple[Coord, int]],
    q_busy_until: Dict[int, int],
    layout: PlacementLayout,
    t: int,
) -> bool:
    """
    2-step lookahead autonomous rotation check:
    Evaluate whether rotating q on rtile during [t, t+1] improves 2-step progress
    over waiting (not rotating and keeping rtile free).
    """
    is_center = rtile in layout.rot_center_tiles
    cands = gate_cands[op.gid]

    # Check if op already has an orientation-matching candidate whose tiles are only temporarily busy at t
    has_ori_match_waiting = False
    for c in cands:
        c_ok = (c.ctrl_ori is None) or (cur_ori[op.qubits[0]] == c.ctrl_ori)
        t_ok = (len(op.qubits) < 2) or (c.tgt_ori is None) or (cur_ori[op.qubits[1]] == c.tgt_ori)
        if c_ok and t_ok:
            if not any((tl, t + 1 + dt) in tile_busy for dt in range(c.duration) for tl in c.tiles):
                has_ori_match_waiting = True
                break

    # If an orientation-matching 1-tick/2-tick candidate is free at t+1, waiting (1 tick) beats rotating (2 ticks)!
    if has_ori_match_waiting and not (target_cand.mode == "1tick_2x2" and not is_center and t >= 3):
        return False

    # If rtile is an outer corridor tile, check if another ready gate at t or t+1 could use rtile
    # (if so, rotating here steals corridor parallelism from a ready gate!)
    if not is_center:
        for other in ready:
            if other.gid == op.gid or any(q_busy_until[oq] > t for oq in other.qubits):
                continue
            for oc in gate_cands[other.gid]:
                if rtile not in oc.tiles:
                    continue
                oc_ok = (oc.ctrl_ori is None) or (cur_ori[other.qubits[0]] == oc.ctrl_ori)
                ot_ok = (len(other.qubits) < 2) or (oc.tgt_ori is None) or (cur_ori[other.qubits[1]] == oc.tgt_ori)
                if oc_ok and ot_ok:
                    return False

    return True


def _run_single_schedule(
    ops: List[GateOp],
    layout: PlacementLayout,
    gate_cands: Dict[int, List[GateCandidate]],
    init_oris: Dict[int, int],
    priority: Dict[int, float],
    tp_cooldown: int = 1,
    cold_prep_ticks: int = 0,
    first_attempt_reject: bool = False,
    early_prep_on_cx: bool = False,
) -> Optional[Tuple[int, AuditReport]]:
    cur_ori = dict(init_oris)

    q_busy_until: Dict[int, int] = defaultdict(int)
    tile_busy: Set[Tuple[Coord, int]] = set()
    port_busy: Set[Tuple[Coord, int]] = set()
    port_use_count: Dict[Coord, int] = defaultdict(int)
    rot_finish_at: Dict[int, List[int]] = defaultdict(list)
    h_finish_at: Dict[int, List[int]] = defaultdict(list)

    # Optional cold-port T-factory model (synced from teammate's results/cold_retry_2026-12-20):
    # - Each port starts empty, holds/prepares at most 1 magic state at a time (cold_prep_ticks).
    # - If first_attempt_reject=True, the first prep on each port fails and retries (+cold_prep_ticks).
    # - If early_prep_on_cx=True, a T/Tdg gate may trigger port prep when its sole direct CX pred starts.
    port_first_done: Dict[Coord, bool] = {p: False for p in layout.factory_ports}
    port_reserved_by: Dict[Coord, Optional[int]] = {p: None for p in layout.factory_ports}
    port_ready_at: Dict[Coord, int] = {p: -1 for p in layout.factory_ports}
    t_assigned_port: Dict[int, Coord] = {}

    def _trigger_cold_prep(t_gid: int, now_t: int) -> None:
        if t_gid in t_assigned_port or cold_prep_ticks <= 0:
            return
        reachable = {c.port for c in gate_cands[t_gid] if c.port is not None}
        free_ports = [p for p in layout.factory_ports if port_reserved_by[p] is None and p in reachable]
        if not free_ports:
            return
        p = min(free_ports, key=lambda fp: (port_use_count[fp], fp))
        dur_p = cold_prep_ticks
        if first_attempt_reject and not port_first_done[p]:
            dur_p += cold_prep_ticks
            port_first_done[p] = True
        port_reserved_by[p] = t_gid
        port_ready_at[p] = now_t + dur_p
        t_assigned_port[t_gid] = p

    gate_choice: Dict[int, Tuple[int, GateCandidate]] = {}
    rotations: List[Tuple[int, int, Coord]] = []
    done_at: Dict[int, int] = {}

    t_limit = 500 if cold_prep_ticks == 0 else 2500
    t = 0
    while len(gate_choice) < len(ops):
        if t > t_limit:
            return None

        # Apply orientation flips finishing at tick t
        for q in h_finish_at.get(t, []):
            cur_ori[q] ^= 1
        for q in rot_finish_at.get(t, []):
            cur_ori[q] ^= 1

        ready = [
            op for op in ops
            if op.gid not in gate_choice
            and all(p in done_at and done_at[p] <= t for p in op.preds)
            and all(q_busy_until[q] <= t for q in op.qubits)
        ]
        ready.sort(key=lambda op: (-priority[op.gid], op.gid))

        for op in ready:
            if any(q_busy_until[q] > t for q in op.qubits):
                continue

            if op.name == "h":
                cand = gate_cands[op.gid][0]
                gate_choice[op.gid] = (t, cand)
                done_at[op.gid] = t + cand.duration
                q_busy_until[op.qubits[0]] = t + cand.duration
                h_finish_at[t + cand.duration].append(op.qubits[0])
                continue

            # Trigger cold-port prep on-demand when a T/Tdg gate becomes ready
            if cold_prep_ticks > 0 and op.name in ("t", "tdg"):
                _trigger_cold_prep(op.gid, t)
                assigned_p = t_assigned_port.get(op.gid)
                if assigned_p is None or port_ready_at[assigned_p] > t:
                    continue

            # Try legal candidates matching current orientation and free tiles/ports
            cands = gate_cands[op.gid]
            legal_cands: List[GateCandidate] = []
            for cand in cands:
                if cand.ctrl_ori is not None and cur_ori[op.qubits[0]] != cand.ctrl_ori:
                    continue
                if cand.tgt_ori is not None and len(op.qubits) > 1 and cur_ori[op.qubits[1]] != cand.tgt_ori:
                    continue
                if any((tl, t + dt) in tile_busy for dt in range(cand.duration) for tl in cand.tiles):
                    continue
                if cold_prep_ticks > 0 and op.name in ("t", "tdg"):
                    if cand.port != t_assigned_port.get(op.gid):
                        continue
                elif cand.port is not None and any((cand.port, t + dt) in port_busy for dt in range(tp_cooldown)):
                    continue
                legal_cands.append(cand)
                if cand.port is None:
                    break
            chosen: Optional[GateCandidate] = None
            if legal_cands:
                if legal_cands[0].port is not None:
                    chosen = min(legal_cands, key=lambda c: (port_use_count[c.port], len(c.tiles)))  # type: ignore[index]
                else:
                    chosen = legal_cands[0]

            if chosen is not None:
                gate_choice[op.gid] = (t, chosen)
                done_at[op.gid] = t + chosen.duration
                if cold_prep_ticks > 0 and op.name in ("t", "tdg") and chosen.port is not None:
                    port_reserved_by[chosen.port] = None
                    port_ready_at[chosen.port] = -1
                if cold_prep_ticks > 0 and early_prep_on_cx and op.name == "cx":
                    for sgid in op.succs:
                        sop = ops[sgid]
                        if sop.name in ("t", "tdg") and len(sop.preds) == 1:
                            _trigger_cold_prep(sgid, t)
                for q in op.qubits:
                    q_busy_until[q] = t + chosen.duration
                for dt in range(chosen.duration):
                    for tl in chosen.tiles:
                        tile_busy.add((tl, t + dt))
                if chosen.port is not None:
                    port_use_count[chosen.port] += 1
                    for dt in range(tp_cooldown):
                        port_busy.add((chosen.port, t + dt))
            else:
                # 2-step lookahead autonomous rotation: pick best candidate compatible with any non-rotatable qubits,
                # and let each qubit evaluate via 2-step lookahead whether rotating on rtile helps or hurts!
                target_cand: Optional[GateCandidate] = None
                for c in cands:
                    c_ok = (c.ctrl_ori is None) or (cur_ori[op.qubits[0]] == c.ctrl_ori) or bool(layout.rot_tiles[op.qubits[0]])
                    t_ok = (len(op.qubits) < 2) or (c.tgt_ori is None) or (cur_ori[op.qubits[1]] == c.tgt_ori) or bool(layout.rot_tiles[op.qubits[1]])
                    if c_ok and t_ok:
                        target_cand = c
                        break
                if target_cand is not None:
                    req_list = [(op.qubits[0], target_cand.ctrl_ori)]
                    if len(op.qubits) > 1:
                        req_list.append((op.qubits[1], target_cand.tgt_ori))
                    for q, req_o in req_list:
                        if req_o is None or cur_ori[q] == req_o or q_busy_until[q] > t or not layout.rot_tiles[q]:
                            continue
                        for rtile in layout.rot_tiles[q]:
                            if (rtile, t) not in tile_busy and (rtile, t + 1) not in tile_busy:
                                if _lookahead_should_rotate(
                                    q, rtile, op, target_cand, ready, gate_cands, cur_ori, tile_busy, q_busy_until, layout, t
                                ):
                                    rotations.append((q, t, rtile))
                                    q_busy_until[q] = t + 2
                                    tile_busy.add((rtile, t))
                                    tile_busy.add((rtile, t + 1))
                                    rot_finish_at[t + 2].append(q)
                                    break
        t += 1

    T_heur = max(done_at.values(), default=0)
    rep = audit_schedule(T_heur, ops, layout, gate_choice, rotations, init_oris, tp_cooldown=tp_cooldown)
    if rep.violations != 0:
        return None
    if getattr(_run_single_schedule, "_capture", False):
        _run_single_schedule._last = (gate_choice, rotations, init_oris)  # type: ignore[attr-defined]
    return T_heur, rep


def solve_heuristic_upper_bound(
    ops: List[GateOp],
    layout: PlacementLayout,
    factory_mode: str = "ports",
    tp_cooldown: int = 1,
    max_2tick_paths: int = 8,
    max_t_paths: int = 6,
    n_iters: int = 1,
    seed: int = 42,
    objective: str = "t_heur",
    patience: int = 400,
    render_dir: Optional[Path] = None,
    out_details: Optional[dict] = None,
    cold_prep_ticks: int = 0,
    first_attempt_reject: bool = False,
    early_prep_on_cx: bool = False,
) -> Tuple[int, AuditReport]:
    gate_cands: Dict[int, List[GateCandidate]] = {}
    for op in ops:
        if op.name == "cx":
            cands = find_1tick_cnot_candidates(layout, op.qubits[0], op.qubits[1], start_cid=0)
            cands.extend(find_2tick_cnot_candidates(layout, op.qubits[0], op.qubits[1], max_paths_per_pair=max_2tick_paths, start_cid=len(cands)))
            gate_cands[op.gid] = cands
        elif op.name in ("t", "tdg", "s", "sdg"):
            gate_cands[op.gid] = find_t_candidates(layout, op.qubits[0], factory_mode=factory_mode, max_t_paths=max_t_paths, start_cid=0)
        elif op.name == "h":
            gate_cands[op.gid] = [GateCandidate(0, "h_1", max(1, op.duration), (), None, None)]
        else:
            gate_cands[op.gid] = [GateCandidate(0, "clifford_0", 0, (), None, None)]

    base_priority: Dict[int, float] = {}
    for op in ops:
        succ_boost = max((ops[s].rem_ticks for s in op.succs), default=0)
        base_priority[op.gid] = float(op.rem_ticks * 2 + succ_boost)

    def score_key(T_h: int, rep: AuditReport):
        if objective == "decay_c":
            s0 = (rep.avg_idle_rate + 0.5 * rep.rot_penalty_decay / max(1, T_h)) / max(1e-9, rep.avg_eff_parallelism)
            return (s0, rep.rot_penalty_decay, T_h)
        if objective == "decay_b":
            s0 = rep.idle_to_par_ratio * (1.0 + 0.02 * rep.rot_penalty_decay)
            return (s0, rep.rot_penalty_decay, T_h)
        if objective == "idl_par":
            return (rep.idle_to_par_ratio + 0.001 * rep.rot_penalty_decay, rep.rot_penalty_decay, T_h)
        return (T_h, rep.rot_penalty_decay, -rep.cnot_1tick_count)

    smart_oris = _smart_init_oris(ops, layout, gate_cands, prefer_1tick=True)
    res0 = _run_single_schedule(
        ops, layout, gate_cands, smart_oris, base_priority,
        tp_cooldown=tp_cooldown,
        cold_prep_ticks=cold_prep_ticks,
        first_attempt_reject=first_attempt_reject,
        early_prep_on_cx=early_prep_on_cx,
    )
    if res0 is None:
        raise RuntimeError(f"Heuristic failed on {layout.name}")
    best_T, best_rep = res0
    best_oris = dict(smart_oris)
    best_prio = dict(base_priority)

    if n_iters > 1:
        rng = random.Random(seed)
        qids = list(layout.qubit_pos.keys())
        gids = [op.gid for op in ops]
        no_improve = 0
        for it in range(1, n_iters):
            if no_improve >= patience:
                break
            # Hill-climbing mutation around best_oris & best_prio (with occasional restarts)
            if it % 25 == 0:
                cand_oris = {q: rng.randint(0, 1) for q in qids}
                cand_prio = {g: base_priority[g] + rng.uniform(-3.0, 3.0) for g in gids}
            else:
                cand_oris = dict(best_oris)
                for q in rng.sample(qids, k=rng.randint(1, 3)):
                    cand_oris[q] ^= 1
                cand_prio = dict(best_prio)
                for g in rng.sample(gids, k=min(len(gids), rng.randint(4, 16))):
                    cand_prio[g] += rng.uniform(-2.0, 2.0)

            res = _run_single_schedule(
                ops,
                layout,
                gate_cands,
                cand_oris,
                cand_prio,
                tp_cooldown=tp_cooldown,
                cold_prep_ticks=cold_prep_ticks,
                first_attempt_reject=first_attempt_reject,
                early_prep_on_cx=early_prep_on_cx,
            )
            if res is None:
                no_improve += 1
                continue
            T_h, rep = res
            if score_key(T_h, rep) < score_key(best_T, best_rep):
                best_T, best_rep = T_h, rep
                best_oris = cand_oris
                best_prio = cand_prio
                no_improve = 0
            else:
                no_improve += 1

    if render_dir is not None or out_details is not None:
        _run_single_schedule._capture = True  # type: ignore[attr-defined]
        _run_single_schedule(
            ops, layout, gate_cands, best_oris, best_prio,
            tp_cooldown=tp_cooldown,
            cold_prep_ticks=cold_prep_ticks,
            first_attempt_reject=first_attempt_reject,
            early_prep_on_cx=early_prep_on_cx,
        )
        _run_single_schedule._capture = False  # type: ignore[attr-defined]
        gc, rots, ioris = _run_single_schedule._last  # type: ignore[attr-defined]
        if out_details is not None:
            out_details["gate_choice"] = gc
            out_details["rotations"] = rots
            out_details["init_oris"] = ioris
        if render_dir is not None:
            from core.visualizer import render_schedule_figures
            render_dir.mkdir(parents=True, exist_ok=True)
            render_schedule_figures(best_T, ops, layout, gc, rots, ioris, render_dir, f"{layout.name}_T{best_T}")

    return best_T, best_rep


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--qasm", type=Path, default=Path(__file__).parent / "adder_n28_clifford_t.qasm")
    ap.add_argument("--layout", default="all", choices=["all", "cross_island", "corridor_18x6", "corridor_16x7", "corridor_10x10"])
    ap.add_argument("--iters", type=int, default=2000)
    ap.add_argument("--patience", type=int, default=400)
    ap.add_argument("--objective", default="decay_c", choices=["t_heur", "idl_par", "decay_b", "decay_c"])
    ap.add_argument("--allow-corner-rot", action="store_true", help="Also test cross_island_8_25 with corner rotations enabled")
    ap.add_argument("--render-dir", type=Path, default=None, help="Directory to render per-tick PNGs + zip")
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    qasm_path = args.qasm
    nq, ops = parse_qasm_dag(qasm_path, h_duration=1)
    print(f"Loaded {qasm_path.name}: {nq} qubits, {len(ops)} gates (obj={args.objective}, max_iters={args.iters}, patience={args.patience})")
    print(f"{'Layout':<26} {'T_heur':>6} {'Tiles':>5} {'STV':>7} {'1t-CX':>6} {'2t-CX':>6} {'Rot':>4} {'OutRot':>6} {'RotPen':>6} {'EffPar':>7} {'Idle%':>6} {'Idl/Par':>7} {'Viol':>4} {'Time':>6}  FacUse")
    layouts = [
        build_cross_island_8_25(nq, 4),
        build_corridor_18x6(nq, 4),
        build_corridor_10x10_8668(nq, 4),
    ]
    if args.allow_corner_rot:
        L_rot = build_cross_island_8_25(nq, 4)
        L_rot.name = "cross_island_8_25_rotAll"
        for q, (r, c) in L_rot.qubit_pos.items():
            if L_rot.qubit_role[q] == "corner":
                L_rot.rot_tiles[q] = tuple(
                    (r + dr, c + dc)
                    for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1))
                    if (r + dr, c + dc) in L_rot.corridor_tiles
                )
        layouts.insert(1, L_rot)
    if args.layout == "cross_island":
        layouts = [L for L in layouts if L.name.startswith("cross_island")]
    elif args.layout == "corridor_18x6":
        layouts = [layouts[-2]]
    elif args.layout == "corridor_16x7":
        layouts = [build_corridor_16x7_1aisle(nq, 4)]
    elif args.layout == "corridor_10x10":
        layouts = [layouts[-1]]

    for L in layouts:
        t0 = time.perf_counter()
        T_h, rep = solve_heuristic_upper_bound(
            ops, L, factory_mode="ports", tp_cooldown=1,
            n_iters=args.iters, seed=args.seed,
            objective=args.objective, patience=args.patience,
            render_dir=args.render_dir,
        )
        dt = time.perf_counter() - t0
        print(
            f"{L.name:<26} {T_h:>6} {rep.total_tiles:>5} {rep.stv:>7} "
            f"{rep.cnot_1tick_count:>6} {rep.cnot_2tick_count:>6} {rep.rotation_count:>4} "
            f"{rep.outer_rot_count:>6} {rep.rot_penalty_decay:>6.2f} "
            f"{rep.avg_eff_parallelism:>7.2f} {rep.avg_idle_rate*100:>5.1f}% {rep.idle_to_par_ratio:>7.3f} "
            f"{rep.violations:>4} {dt:>5.2f}s  {list(rep.factory_usage)}"
        )


if __name__ == "__main__":
    main()
