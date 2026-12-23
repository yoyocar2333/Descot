"""
Multi-Paper LER Benchmark comparing Exact SAT (T*=40, T*=46) & Optimal Heuristic (T=46, T=58)
against SquareSparse wisq (15x15) and 18x6 corridor across 3 peer-reviewed models:
  1. O3LS Layer-Wise Rare-Failure Accumulation (arXiv:2604.15099v1, Stim+PyMatching d=3,5,7,9, p=0.001)
  2. Full 28-Qubit Joint Stim + PyMatching Circuit-Level Memory Simulation (d=3, d=5, p=0.001)
  3. RushHour / FLASQ First-Order Exposure Budget (arXiv:2608.18985v2, d=9, 13, 15)
"""

from __future__ import annotations

import json
import math
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Dict, List, Tuple

ROOT = Path(__file__).resolve().parents[2]
BENCH = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".pylibs"))
sys.path.insert(0, str(BENCH))

from core.qasm_dag import parse_qasm_dag
from placements.layouts import (
    PlacementLayout,
    build_corridor_10x10_8668,
    build_corridor_18x6,
    build_cross_island_8_25,
)
import heuristic_upper_bound as hub
from tqec_3d.verify_28q_ablation_stim import build_wisq_squaresparse_layout, eval_28q_stim_ler
from tqec_3d.verify_o3ls_ler_benchmark import calibrate_atomic_tile_ler, compute_o3ls_metrics


def load_sat_schedule(sched_path: Path) -> Tuple[int, Dict, List[Tuple[int, int, Tuple[int, int]]]]:
    data = json.loads(sched_path.read_text(encoding="utf-8"))
    T = int(data["T"])
    gc = {}
    for g in data["gates"]:
        dur = int(g["t_end"]) - int(g["t_start"])
        cand = SimpleNamespace(
            mode=g["mode"],
            duration=dur,
            tiles=tuple(tuple(x) for x in g["tiles"]),
        )
        gc[int(g["gid"])] = (int(g["t_start"]), cand)
    rots = [(int(r["q"]), int(r["t"]), tuple(r["tile"])) for r in data["rotations"]]
    return T, gc, rots


def compute_rushhour_flasq_budget(
    T: int,
    ppm_tile_ticks: int,
    pr_tile_ticks: int,
    idle_tile_ticks: int,
    m_magic: int = 98,
    distances: Tuple[int, ...] = (9, 13, 15),
) -> Dict[str, Dict]:
    """
    RushHour / FLASQ first-order budget (arXiv:2608.18985v2, Sec. 7):
      p_cyc(d) = 0.03 * (1e-2 / 1e-3)^(-(d+1)/2)
      eps(d) = d * p_cyc(d) * (V_exposed + M * t_r(d)) + p_mag * M
      P_succ(d) = exp(-eps(d)), LER_shot = 1 - P_succ(d)
    """
    v_exposed = ppm_tile_ticks + pr_tile_ticks + idle_tile_ticks
    p_th, p_phys, c_cyc = 1e-2, 1e-3, 0.03
    p_mag = 9.7e-7
    t_cyc_us, t_react_us = 1.0, 10.0

    out: Dict[str, Dict] = {}
    for d in distances:
        p_cyc = c_cyc * (p_th / p_phys) ** (-(d + 1) / 2.0)
        t_r = t_react_us / (d * t_cyc_us)
        eps = d * p_cyc * (v_exposed + m_magic * t_r) + p_mag * m_magic
        p_succ = math.exp(-eps)
        out[f"d{d}"] = {
            "V_exposed": v_exposed,
            "eps": round(eps, 8),
            "P_succ": round(p_succ, 8),
            "ler_flasq": round(1.0 - p_succ, 8),
        }
    return out


def main() -> None:
    print("[1/3] Calibrating Stim+PyMatching atomic tile LER (d=3,5,7,9, p=0.001)...", flush=True)
    cal = calibrate_atomic_tile_ler((3, 5, 7, 9), p_noise=0.001)
    for d, c in cal.items():
        print(f"  d={d}: p_tile={c['p_tile']:.6e} ({c['errors']}/{c['shots']})", flush=True)

    nq, ops = parse_qasm_dag(BENCH / "adder_n28_clifford_t.qasm", h_duration=1)
    v3_dir = BENCH / "adder28_sat_tight_v3"

    from optimize_routed_placement import (
        analyze_circuit,
        apply_mapping_to_layout,
        precompute_topology,
        spectral_cluster_and_assign,
    )
    opt_raw = json.loads((BENCH / "optimized_cross_island_mapping.json").read_text(encoding="utf-8"))
    opt_src = opt_raw.get("mapping", opt_raw)
    base_8_25 = build_cross_island_8_25(nq, 4, True, True)
    pi_order = list(spectral_cluster_and_assign(nq, precompute_topology(base_8_25), analyze_circuit(ops, nq, decay=0.94)).keys())
    opt_map = {q: tuple(opt_src[str(q)]) for q in pi_order}
    heur_8_25_opt = apply_mapping_to_layout(base_8_25, opt_map)

    entries = [
        ("SAT_cross_island_8_25_T40", "sat", build_cross_island_8_25(nq, 4, True, True), v3_dir / "cross_island_8_25_T40_phaseB_ports_fc4_tp1_schedule.json"),
        ("Heur_cross_island_8_25_T46", "heur", heur_8_25_opt, ("decay_c", 120, 50)),
        ("SAT_corridor_10x10_T46", "sat", build_corridor_10x10_8668(nq, 4, True), v3_dir / "corridor_10x10_8668_T46_phaseB_ports_fc4_tp1_schedule.json"),
        ("Heur_corridor_10x10_T58", "heur", build_corridor_10x10_8668(nq, 4, True), ("decay_c", 200, 80)),
        ("Base_wisq_squaresparse_15x15", "heur", build_wisq_squaresparse_layout(nq), ("t_heur", 1, 1)),
        ("Base_corridor_18x6", "heur", build_corridor_18x6(nq, 4), ("decay_c", 200, 80)),
    ]

    print("[2/3] Evaluating all 6 schedules across O3LS, 28q Stim (d=3,5), and RushHour/FLASQ...", flush=True)
    rows = []
    for label, kind, L, param in entries:
        if kind == "sat":
            T, gc, rots = load_sat_schedule(param)
            c1 = sum(1 for g in gc.values() if g[1].mode == "1tick_2x2")
            c2 = sum(1 for g in gc.values() if g[1].mode == "2tick_corridor")
            n_rot = len(rots)
        else:
            obj, iters, pat = param
            det: Dict = {}
            T, rep = hub.solve_heuristic_upper_bound(
                ops, L, factory_mode="ports", tp_cooldown=1,
                n_iters=iters, seed=42, objective=obj, patience=pat, out_details=det,
            )
            gc, rots = det["gate_choice"], det["rotations"]
            c1, c2, n_rot = rep.cnot_1tick_count, rep.cnot_2tick_count, rep.rotation_count

        o3ls_m = compute_o3ls_metrics(T, ops, L, gc, rots, cal)
        stim_d3 = eval_28q_stim_ler(T, n_qubits=nq, d=3, p_noise=0.001, shots=3000)
        stim_d5 = eval_28q_stim_ler(T, n_qubits=nq, d=5, p_noise=0.001, shots=3000)
        flasq = compute_rushhour_flasq_budget(
            T,
            o3ls_m["total_ppm_tile_ticks"],
            o3ls_m["total_pr_tile_ticks"],
            o3ls_m["total_idle_tile_ticks"],
        )
        rows.append({
            "label": label,
            "tiles": L.total_tiles,
            "T": T,
            "STV": L.total_tiles * T,
            "1t_CX": c1,
            "2t_CX": c2,
            "Rot": n_rot,
            **o3ls_m,
            "stim_28q_d3": stim_d3,
            "stim_28q_d5": stim_d5,
            "rushhour_flasq": flasq,
        })

    base_d9 = next(r["o3ls_ler"]["d9"]["p_total"] for r in rows if r["label"].startswith("Base_wisq"))
    for r in rows:
        r["o3ls_vs_wisq_d9"] = round(r["o3ls_ler"]["d9"]["p_total"] / base_d9, 4)

    out_path = BENCH / "tqec_3d" / "sat_vs_heur_multi_ler.json"
    out_path.write_text(json.dumps({"calibration": cal, "results": rows}, indent=2), encoding="utf-8")

    print("\n[3/3] === MULTI-PAPER LER BENCHMARK (adder_n28_clifford_t, p=0.001) ===")
    print(f"{'Config':<30} {'Tiles':>5} {'T':>3} {'STV':>6} {'AncLen':>6} {'O3LS_d9':>10} {'vs_wisq':>8} {'Stim_d3_1q':>10} {'Stim_d5_1q':>10} {'FLASQ_d13':>10}")
    for r in rows:
        print(
            f"{r['label']:<30} {r['tiles']:>5} {r['T']:>3} {r['STV']:>6} {r['avg_ancilla_path_len']:>6.2f} "
            f"{r['o3ls_ler']['d9']['p_total']:>10.4e} {r['o3ls_vs_wisq_d9']:>8.4f} "
            f"{r['stim_28q_d3']['ler_1q']:>10.6f} {r['stim_28q_d5']['ler_1q']:>10.6f} "
            f"{r['rushhour_flasq']['d13']['ler_flasq']:>10.4e}"
        )
    print(f"\nSaved -> {out_path}")


if __name__ == "__main__":
    main()
