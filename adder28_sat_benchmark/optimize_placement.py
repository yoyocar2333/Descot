"""
Routing-Driven Placement Optimizer (2-opt Qubit-to-Slot Swaps).
Optimizes qubit_pos on a fixed physical board (e.g. cross_island_8_25) so that
tick-0 and high-fanout CNOT pairs sit near 2x2 routing aisles instead of outer edges,
minimizing (Idl/Par, T_heur) with Viol == 0.
"""

from __future__ import annotations

import copy
import json
import random
import time
from pathlib import Path
from typing import Dict, List, Tuple

from core.physical_rules import (
    GateCandidate,
    find_1tick_cnot_candidates,
    find_2tick_cnot_candidates,
    find_t_candidates,
)
from core.qasm_dag import GateOp, parse_qasm_dag
from heuristic_upper_bound import _run_single_schedule, _smart_init_oris
from placements.layouts import Coord, PlacementLayout, build_cross_island_8_25


def eval_layout_fast(ops: List[GateOp], L: PlacementLayout, iters: int = 8, seed: int = 42):
    gate_cands: Dict[int, List[GateCandidate]] = {}
    for op in ops:
        if op.name == "cx":
            c1 = find_1tick_cnot_candidates(L, op.qubits[0], op.qubits[1], start_cid=0)
            c2 = find_2tick_cnot_candidates(L, op.qubits[0], op.qubits[1], max_paths_per_pair=8, start_cid=len(c1))
            gate_cands[op.gid] = c1 + c2
        elif op.name in ("t", "tdg", "s", "sdg"):
            gate_cands[op.gid] = find_t_candidates(L, op.qubits[0], factory_mode="ports", max_t_paths=6, start_cid=0)
        elif op.name == "h":
            gate_cands[op.gid] = [GateCandidate(0, "h_1", max(1, op.duration), (), None, None)]
        else:
            gate_cands[op.gid] = [GateCandidate(0, "clifford_0", 0, (), None, None)]

    base_prio = {op.gid: float(op.rem_ticks * 2 + max((ops[s].rem_ticks for s in op.succs), default=0)) for op in ops}
    smart = _smart_init_oris(ops, L, gate_cands, prefer_1tick=True)
    best = _run_single_schedule(ops, L, gate_cands, smart, base_prio, tp_cooldown=1, prefer_wait_1t=False)
    if best is None:
        return None
    rng = random.Random(seed)
    for it in range(1, iters):
        oris = dict(smart) if it % 2 == 0 else {q: rng.randint(0, 1) for q in L.qubit_pos}
        prio = {g: base_prio[g] + rng.uniform(-1.5, 1.5) for g in base_prio}
        res = _run_single_schedule(ops, L, gate_cands, oris, prio, tp_cooldown=1, prefer_wait_1t=(it % 3 == 1))
        if res is not None and (res[1].idle_to_par_ratio, res[0]) < (best[1].idle_to_par_ratio, best[0]):
            best = res
    return best


def swap_qubits(L: PlacementLayout, q1: int, q2: int) -> PlacementLayout:
    L2 = copy.deepcopy(L)
    p1, p2 = L2.qubit_pos[q1], L2.qubit_pos[q2]
    L2.qubit_pos[q1], L2.qubit_pos[q2] = p2, p1
    L2.pos_to_qubit[p1], L2.pos_to_qubit[p2] = q2, q1
    L2.qubit_role[q1], L2.qubit_role[q2] = L2.qubit_role[q2], L2.qubit_role[q1]
    L2.rot_tiles[q1], L2.rot_tiles[q2] = L2.rot_tiles[q2], L2.rot_tiles[q1]
    L2.init_ori[q1], L2.init_ori[q2] = L2.init_ori[q2], L2.init_ori[q1]
    return L2


def main() -> None:
    nq, ops = parse_qasm_dag("adder_n28_clifford_t.qasm", h_duration=1)
    L_best = build_cross_island_8_25(nq, 4, allow_outer_rot=True)
    res0 = eval_layout_fast(ops, L_best, iters=12, seed=42)
    assert res0 is not None
    best_T, best_rep = res0
    print(f"[Init] T={best_T}, 1t-CX={best_rep.cnot_1tick_count}, Rot={best_rep.rotation_count}, EffPar={best_rep.avg_eff_parallelism:.2f}, Idle={best_rep.avg_idle_rate*100:.1f}%, Idl/Par={best_rep.idle_to_par_ratio:.3f}", flush=True)

    # Identify early-tick & high-degree CX qubits to prioritize swapping away from outer corners
    early_cx_qs = [op.qubits for op in ops if op.name == "cx" and op.asap <= 4]
    rng = random.Random(123)
    t0 = time.perf_counter()
    for step in range(1, 121):
        if step <= 40 and early_cx_qs:
            q1, q2 = rng.choice(early_cx_qs)
            qa = q1 if rng.random() < 0.5 else q2
            qb = rng.randrange(nq)
        else:
            qa, qb = rng.sample(range(nq), 2)
        if qa == qb:
            continue
        L_cand = swap_qubits(L_best, qa, qb)
        res = eval_layout_fast(ops, L_cand, iters=8, seed=42)
        if res is None:
            continue
        T_c, rep_c = res
        if (rep_c.idle_to_par_ratio, T_c, -rep_c.cnot_1tick_count) < (best_rep.idle_to_par_ratio, best_T, -best_rep.cnot_1tick_count):
            L_best, best_T, best_rep = L_cand, T_c, rep_c
            print(f"[Step {step:>3}] swap(q{qa},q{qb}) -> T={best_T}, 1t-CX={best_rep.cnot_1tick_count}, Rot={best_rep.rotation_count}, EffPar={best_rep.avg_eff_parallelism:.2f}, Idle={best_rep.avg_idle_rate*100:.1f}%, Idl/Par={best_rep.idle_to_par_ratio:.3f}", flush=True)

    # Final deep polish on best placement
    from heuristic_upper_bound import solve_heuristic_upper_bound
    viz_dir = Path("heuristic_viz_v2")
    L_best.name = "cross_island_8_25_routed"
    T_fin, rep_fin = solve_heuristic_upper_bound(
        ops, L_best, factory_mode="ports", tp_cooldown=1,
        n_iters=1500, seed=42, objective="idl_par", patience=350, render_dir=viz_dir,
    )
    print(f"\n[Final Polished] T={T_fin}, STV={rep_fin.stv}, 1t-CX={rep_fin.cnot_1tick_count}, 2t-CX={rep_fin.cnot_2tick_count}, Rot={rep_fin.rotation_count}, EffPar={rep_fin.avg_eff_parallelism:.2f}, Idle={rep_fin.avg_idle_rate*100:.1f}%, Idl/Par={rep_fin.idle_to_par_ratio:.3f}, Viol={rep_fin.violations} ({time.perf_counter()-t0:.1f}s)")
    out_map = {str(q): list(pos) for q, pos in sorted(L_best.qubit_pos.items())}
    Path("optimized_cross_island_mapping.json").write_text(json.dumps(out_map, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
