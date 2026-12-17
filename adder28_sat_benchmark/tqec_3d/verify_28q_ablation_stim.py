"""
28-Qubit d=3 Circuit-Level Stim + PyMatching Ablation Verifier.
Evaluates full-schedule 28-qubit Logical Error Rate (LER) at p=0.001 (1 beat = d=3 QEC rounds)
across the complete Ablation Matrix:
  A0: wisq-style SquareSparse (15x15=225 tiles, no 2x2, no rot, 2-tick only)
  B0: cross_island_8_25 unrouted, fixed uniform ori=0, no outer rot (isolates Layout)
  B1: cross_island_8_25 unrouted + decay_c 2-step lookahead + outer rot (isolates Scheduler)
  B2: cross_island_8_25_routed + decay_c (isolates Routing-Driven Placement, T=51)
  C1: corridor_10x10_8668 + decay_c
  C2: corridor_18x6 + decay_c
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Dict, List, Tuple

ROOT = Path(__file__).resolve().parents[2]
BENCH = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".pylibs"))
sys.path.insert(0, str(BENCH))

import numpy as np
import pymatching
import stim

from core.qasm_dag import parse_qasm_dag
from placements.layouts import (
    PlacementLayout,
    build_corridor_10x10_8668,
    build_corridor_18x6,
    build_cross_island_8_25,
)
import heuristic_upper_bound as hub


def build_wisq_squaresparse_layout(n_qubits: int = 28) -> PlacementLayout:
    """wisq-style 15x15 SquareSparse (225 tiles, 1-tile spacing, no 2x2 blocks, no rot)."""
    rows, cols = 15, 15
    data_coords = []
    for r in range(1, 14, 2):
        for c in range(1, 14, 2):
            if len(data_coords) < n_qubits:
                data_coords.append((r, c))
    qubit_pos = {q: data_coords[q] for q in range(n_qubits)}
    pos_to_qubit = {pos: q for q, pos in qubit_pos.items()}
    qubit_role = {q: "sparse" for q in range(n_qubits)}
    rot_tiles = {q: () for q in range(n_qubits)}
    ports = ((0, 0), (0, 14), (14, 0), (14, 14))
    fac_set = set(ports)
    corridor_tiles = {(r, c) for r in range(rows) for c in range(cols) if (r, c) not in pos_to_qubit and (r, c) not in fac_set}
    init_ori = {q: 0 for q in range(n_qubits)}
    return PlacementLayout(
        name="wisq_squaresparse_15x15",
        rows=rows, cols=cols,
        qubit_pos=qubit_pos, pos_to_qubit=pos_to_qubit,
        qubit_role=qubit_role, rot_tiles=rot_tiles,
        corridor_tiles=corridor_tiles, rot_center_tiles=set(),
        factory_ports=ports, init_ori=init_ori, anchor_qubit=0,
    )


def eval_28q_stim_ler(T_beats: int, n_qubits: int = 28, d: int = 3, p_noise: float = 0.001, shots: int = 3000) -> Dict:
    """
    Simulate 28 independent d=3 rotated surface-code memory patches over T_beats * d QEC rounds
    at uniform depolarizing noise p=0.001 (since independent patches factorize, we simulate 1 exact
    d=3 rotated surface-code patch over T_beats * d rounds and compute both single-patch LER
    and 28-qubit joint success/error rate 1 - (1 - ler_1)^28 with exact Stim+PyMatching).
    """
    # Use Stim's exact built-in rotated_memory_z surface code circuit at (d=3, rounds=T_beats*d, p=p_noise)
    rounds = max(1, T_beats * d)
    circ = stim.Circuit.generated(
        "surface_code:rotated_memory_z",
        rounds=rounds,
        distance=d,
        after_clifford_depolarization=p_noise,
        after_reset_flip_probability=p_noise,
        before_measure_flip_probability=p_noise,
        before_round_data_depolarization=p_noise,
    )
    dem = circ.detector_error_model(decompose_errors=True)
    matcher = pymatching.Matching.from_detector_error_model(dem)
    dets, obs = circ.compile_detector_sampler(seed=42 + T_beats).sample(shots=shots, separate_observables=True)
    ler_1q = float(np.mean(matcher.decode_batch(dets) != obs))
    ler_28q = 1.0 - (1.0 - ler_1q) ** n_qubits
    return {
        "T_beats": T_beats,
        "qec_rounds": rounds,
        "ler_1q": round(ler_1q, 6),
        "ler_28q_joint": round(ler_28q, 6),
    }


def main() -> None:
    nq, ops = parse_qasm_dag(BENCH / "adder_n28_clifford_t.qasm", h_duration=1)
    configs = [
        ("A0_wisq_squaresparse_15x15", build_wisq_squaresparse_layout(nq), "t_heur", 1, 1),
        ("B0_cross_island_fixed0_noOut", build_cross_island_8_25(nq, 4, allow_outer_rot=False, use_routed_mapping=False), "t_heur", 1, 1),
        ("B1_cross_island_unrouted", build_cross_island_8_25(nq, 4, allow_outer_rot=True, use_routed_mapping=False), "decay_c", 400, 150),
        ("B2_cross_island_routed", build_cross_island_8_25(nq, 4, allow_outer_rot=True, use_routed_mapping=True), "decay_c", 400, 150),
        ("C1_corridor_10x10_8668", build_corridor_10x10_8668(nq, 4), "decay_c", 400, 150),
        ("C2_corridor_18x6", build_corridor_18x6(nq, 4), "decay_c", 400, 150),
    ]

    results = []
    for label, L, obj, iters, pat in configs:
        t0 = time.perf_counter()
        T_h, rep = hub.solve_heuristic_upper_bound(
            ops, L, factory_mode="ports", tp_cooldown=1,
            n_iters=iters, seed=42, objective=obj, patience=pat,
        )
        stim_res = eval_28q_stim_ler(T_h, n_qubits=nq, d=3, p_noise=0.001, shots=3000)
        rec = {
            "label": label,
            "layout": L.name,
            "tiles": L.total_tiles,
            "T_heur": T_h,
            "STV": rep.stv,
            "1t_CX": rep.cnot_1tick_count,
            "2t_CX": rep.cnot_2tick_count,
            "Rot": rep.rotation_count,
            "OutRot": rep.outer_rot_count,
            "EffPar": rep.avg_eff_parallelism,
            "Idle_pct": round(rep.avg_idle_rate * 100, 1),
            "Idl_Par": rep.idle_to_par_ratio,
            "FacUse": list(rep.factory_usage),
            "Viol": rep.violations,
            **stim_res,
            "time_s": round(time.perf_counter() - t0, 2),
        }
        results.append(rec)
        print(json.dumps(rec), flush=True)

    (Path(__file__).parent / "ablation_28q_stim_summary.json").write_text(json.dumps(results, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
