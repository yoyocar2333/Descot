"""
O3LS-Aligned Layer-Wise LER Benchmark (Stim + PyMatching2, d=3,5,7,9, p=0.001).

Implements the O3LS (arXiv:2604.15099v1, Sec. IV-A) layer-wise rare-failure
accumulation formula:
  p_total ~= sum_{t=1..T} [1 - (1 - P_PPM^(t))(1 - P_PR^(t))(1 - P_idle^(t))]

Calibrates atomic surface-code tile-round error rates via Stim + PyMatching at
d in {3, 5, 7, 9} with p=0.001, then replays the exact per-tick schedules of our
6 ablation configurations on adder_n28_clifford_t.qasm.
"""

from __future__ import annotations

import json
import math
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
from tqec_3d.verify_28q_ablation_stim import build_wisq_squaresparse_layout


def calibrate_atomic_tile_ler(distances: Tuple[int, ...] = (3, 5, 7, 9), p_noise: float = 0.001) -> Dict[int, Dict]:
    """Calibrate per-tile 1-beat (d QEC rounds) LER via Stim + PyMatching."""
    cal: Dict[int, Dict] = {}
    for d in distances:
        t0 = time.perf_counter()
        circ = stim.Circuit.generated(
            "surface_code:rotated_memory_z",
            rounds=d,
            distance=d,
            after_clifford_depolarization=p_noise,
            after_reset_flip_probability=p_noise,
            before_measure_flip_probability=p_noise,
            before_round_data_depolarization=p_noise,
        )
        dem = circ.detector_error_model(decompose_errors=True)
        matcher = pymatching.Matching.from_detector_error_model(dem)
        shots = 200_000 if d <= 7 else 1_000_000
        dets, obs = circ.compile_detector_sampler(seed=100 + d).sample(shots=shots, separate_observables=True)
        errs = int(np.sum(matcher.decode_batch(dets) != obs))
        ler = errs / shots
        cal[d] = {
            "d": d,
            "rounds": d,
            "shots": shots,
            "errors": errs,
            "p_tile_raw": ler,
            "time_s": round(time.perf_counter() - t0, 2),
        }

    # Exponential fit log(p_tile) = a + b * ((d+1)/2) from nonzero distances for d=9 fallback if 0 errs
    pts = [( (d + 1) / 2.0, math.log(cal[d]["p_tile_raw"]) ) for d in distances if cal[d]["errors"] > 0]
    if len(pts) >= 2:
        xs = np.array([x for x, _ in pts])
        ys = np.array([y for _, y in pts])
        b, a = np.polyfit(xs, ys, 1)
    else:
        a, b = -5.0, -1.0

    for d in distances:
        if cal[d]["errors"] > 0:
            cal[d]["p_tile"] = cal[d]["p_tile_raw"]
            cal[d]["source"] = "stim_mc"
        else:
            cal[d]["p_tile"] = float(math.exp(a + b * ((d + 1) / 2.0)))
            cal[d]["source"] = "exp_fit_from_d3_d7"
    return cal


def compute_o3ls_metrics(
    T: int,
    ops: List,
    layout: PlacementLayout,
    gate_choice: Dict,
    rotations: List[Tuple[int, int, Tuple[int, int]]],
    cal: Dict[int, Dict],
) -> Dict:
    """Replay per-tick schedule and compute O3LS ancilla path length & layer-wise LER."""
    ppm_tiles_per_t = [0] * T
    pr_tiles_per_t = [0] * T
    idle_tiles_per_t = [0] * T

    active_qubits_per_t = [set() for _ in range(T)]
    ancilla_lengths: List[int] = []

    for gid, (t_start, cand) in gate_choice.items():
        op = ops[gid]
        dur = cand.duration
        if dur <= 0:
            continue
        if op.name in ("cx", "t", "tdg", "s", "sdg"):
            anc_cnt = len(cand.tiles)
            ancilla_lengths.append(anc_cnt)
            for dt in range(dur):
                if 0 <= t_start + dt < T:
                    ppm_tiles_per_t[t_start + dt] += anc_cnt
                    for q in op.qubits:
                        active_qubits_per_t[t_start + dt].add(q)
        elif op.name == "h":
            for dt in range(dur):
                if 0 <= t_start + dt < T:
                    for q in op.qubits:
                        active_qubits_per_t[t_start + dt].add(q)

    for q, t_rot, _buf in rotations:
        for dt in range(2):
            if 0 <= t_rot + dt < T:
                pr_tiles_per_t[t_rot + dt] += 2  # data tile + 1 rot buffer tile
                active_qubits_per_t[t_rot + dt].add(q)

    n_qubits = len(layout.qubit_pos)
    for t in range(T):
        idle_tiles_per_t[t] = max(0, n_qubits - len(active_qubits_per_t[t]))

    avg_anc_len = sum(ancilla_lengths) / max(1, len(ancilla_lengths))

    ler_by_d: Dict[str, Dict] = {}
    for d, info in sorted(cal.items()):
        pt = info["p_tile"]
        p_tot = 0.0
        sum_ppm = 0.0
        sum_pr = 0.0
        sum_idle = 0.0
        for t in range(T):
            p_ppm = 1.0 - (1.0 - pt) ** ppm_tiles_per_t[t]
            p_pr = 1.0 - (1.0 - pt) ** pr_tiles_per_t[t]
            p_idle = 1.0 - (1.0 - pt) ** idle_tiles_per_t[t]
            p_layer = 1.0 - (1.0 - p_ppm) * (1.0 - p_pr) * (1.0 - p_idle)
            p_tot += p_layer
            sum_ppm += p_ppm
            sum_pr += p_pr
            sum_idle += p_idle
        ler_by_d[f"d{d}"] = {
            "p_total": round(p_tot, 8),
            "p_ppm_sum": round(sum_ppm, 8),
            "p_pr_sum": round(sum_pr, 8),
            "p_idle_sum": round(sum_idle, 8),
        }

    return {
        "avg_ancilla_path_len": round(avg_anc_len, 4),
        "total_ppm_tile_ticks": sum(ppm_tiles_per_t),
        "total_pr_tile_ticks": sum(pr_tiles_per_t),
        "total_idle_tile_ticks": sum(idle_tiles_per_t),
        "o3ls_ler": ler_by_d,
    }


def main() -> None:
    print("[1/3] Calibrating atomic surface-code tile LER (Stim + PyMatching, p=0.001)...", flush=True)
    cal = calibrate_atomic_tile_ler((3, 5, 7, 9), p_noise=0.001)
    for d, c in cal.items():
        print(f"  d={d}: p_tile={c['p_tile']:.6e} ({c['source']}, errs={c['errors']}/{c['shots']}, {c['time_s']}s)", flush=True)

    nq, ops = parse_qasm_dag(BENCH / "adder_n28_clifford_t.qasm", h_duration=1)
    configs = [
        ("A0_wisq_squaresparse_15x15", build_wisq_squaresparse_layout(nq), "t_heur", 1, 1),
        ("B0_cross_island_fixed0_noOut", build_cross_island_8_25(nq, 4, allow_outer_rot=False, use_routed_mapping=False), "t_heur", 1, 1),
        ("B1_cross_island_unrouted", build_cross_island_8_25(nq, 4, allow_outer_rot=True, use_routed_mapping=False), "decay_c", 400, 150),
        ("B2_cross_island_routed", build_cross_island_8_25(nq, 4, allow_outer_rot=True, use_routed_mapping=True), "decay_c", 400, 150),
        ("C1_corridor_10x10_8668", build_corridor_10x10_8668(nq, 4), "decay_c", 400, 150),
        ("C2_corridor_18x6", build_corridor_18x6(nq, 4), "decay_c", 400, 150),
    ]

    print("[2/3] Replaying schedules under O3LS layer-wise LER model...", flush=True)
    rows = []
    for label, L, obj, iters, pat in configs:
        details: Dict = {}
        T_h, rep = hub.solve_heuristic_upper_bound(
            ops, L, factory_mode="ports", tp_cooldown=1,
            n_iters=iters, seed=42, objective=obj, patience=pat,
            out_details=details,
        )
        o3ls_m = compute_o3ls_metrics(T_h, ops, L, details["gate_choice"], details["rotations"], cal)
        rows.append({
            "label": label,
            "tiles": L.total_tiles,
            "T_heur": T_h,
            "STV": rep.stv,
            "1t_CX": rep.cnot_1tick_count,
            "2t_CX": rep.cnot_2tick_count,
            "Rot": rep.rotation_count,
            "Viol": rep.violations,
            **o3ls_m,
        })

    # Compute RLER relative to worst row and relative to A0_wisq at d=9
    max_d9 = max(r["o3ls_ler"]["d9"]["p_total"] for r in rows)
    a0_d9 = next(r["o3ls_ler"]["d9"]["p_total"] for r in rows if r["label"].startswith("A0_"))
    for r in rows:
        d9_val = r["o3ls_ler"]["d9"]["p_total"]
        r["RLER_vs_worst_d9"] = round(d9_val / max_d9, 4)
        r["RLER_vs_wisq_d9"] = round(d9_val / a0_d9, 4)

    out_path = BENCH / "tqec_3d" / "o3ls_ler_comparison.json"
    out_path.write_text(json.dumps({"calibration": cal, "results": rows}, indent=2), encoding="utf-8")

    print("\n[3/3] === O3LS-ALIGNED LAYER-WISE LER COMPARISON (adder_n28_clifford_t, p=0.001) ===")
    hdr = f"{'Config':<30} {'Tiles':>5} {'T':>4} {'STV':>6} {'AncLen':>6} {'d3_p_tot':>10} {'d5_p_tot':>10} {'d7_p_tot':>10} {'d9_p_tot':>10} {'vs_wisq':>8}"
    print(hdr)
    for r in rows:
        print(
            f"{r['label']:<30} {r['tiles']:>5} {r['T_heur']:>4} {r['STV']:>6} {r['avg_ancilla_path_len']:>6.2f} "
            f"{r['o3ls_ler']['d3']['p_total']:>10.6f} {r['o3ls_ler']['d5']['p_total']:>10.6f} "
            f"{r['o3ls_ler']['d7']['p_total']:>10.6f} {r['o3ls_ler']['d9']['p_total']:>10.4e} "
            f"{r['RLER_vs_wisq_d9']:>8.4f}"
        )
    print(f"\nSaved to {out_path}")


if __name__ == "__main__":
    main()
