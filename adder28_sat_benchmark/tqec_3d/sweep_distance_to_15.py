"""
TQEC 3D Code-Distance Scaling Sweep (d = 3, 5, 7, 9, 11, 13, 15) at fixed temporal length (z = 0..4).
Compares 4 progressive configurations:
  1. 1x1_straight_wire   : 1x1 straight routing wire (z=0..4)
  2. 2x2_cnot_core       : standard 3D CNOT core (z=0..4)
  3. 2x2_plus_1x1_ext    : CNOT + 1x1 straight extensions (z=0..4)
  4. 2x2_1x1_Lturn_idle  : CNOT + 1x1 + LturnOverIdle (z=0..4)
Generates JSON results and log-scale LER vs. Distance line chart.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Dict, List, Tuple

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / ".pylibs"))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pymatching
from tqec import BlockGraph, NoiseModel, compile_block_graph
from tqec.utils.position import Position3D


def build_1x1_straight_wire() -> BlockGraph:
    """Group 1: 1x1 straight wire across z=0..4 (fixed length = 5)."""
    g = BlockGraph("1x1_straight_wire")
    p0 = g.add_cube(Position3D(0, 0, 0), "PORT", label="in")
    p1 = g.add_cube(Position3D(0, 0, 1), "ZXX")
    p2 = g.add_cube(Position3D(0, 0, 2), "ZXX")
    p3 = g.add_cube(Position3D(0, 0, 3), "ZXX")
    p4 = g.add_cube(Position3D(0, 0, 4), "PORT", label="out")
    g.add_pipe(p0, p1); g.add_pipe(p1, p2); g.add_pipe(p2, p3); g.add_pipe(p3, p4)
    return g


def build_2x2_cnot_core() -> BlockGraph:
    """Group 2: CNOT core padded to z=0..4 (fixed length = 5)."""
    g = BlockGraph("2x2_cnot_core")
    c0 = g.add_cube(Position3D(0, 0, 0), "PORT", label="c_in")
    c1 = g.add_cube(Position3D(0, 0, 1), "ZXX")
    c2 = g.add_cube(Position3D(0, 0, 2), "ZXZ")
    c3 = g.add_cube(Position3D(0, 0, 3), "ZXZ")
    c4 = g.add_cube(Position3D(0, 0, 4), "PORT", label="c_out")
    g.add_pipe(c0, c1); g.add_pipe(c1, c2); g.add_pipe(c2, c3); g.add_pipe(c3, c4)

    j1 = g.add_cube(Position3D(0, 1, 1), "ZXX")
    j2 = g.add_cube(Position3D(0, 1, 2), "ZXZ")
    g.add_pipe(c1, j1); g.add_pipe(j1, j2)

    t0 = g.add_cube(Position3D(1, 1, 0), "PORT", label="t_in")
    t1 = g.add_cube(Position3D(1, 1, 1), "ZXZ")
    t2 = g.add_cube(Position3D(1, 1, 2), "ZXZ")
    t3 = g.add_cube(Position3D(1, 1, 3), "ZXZ")
    t4 = g.add_cube(Position3D(1, 1, 4), "PORT", label="t_out")
    g.add_pipe(t0, t1); g.add_pipe(t1, t2); g.add_pipe(t2, t3); g.add_pipe(t3, t4)
    g.add_pipe(j2, t2)
    return g


def build_2x2_plus_1x1_ext() -> BlockGraph:
    """Group 3: CNOT + 1x1 straight extensions on both ends (z=0..4)."""
    g = BlockGraph("2x2_plus_1x1_ext")
    c0 = g.add_cube(Position3D(0, -1, 0), "PORT", label="c_in")
    c1 = g.add_cube(Position3D(0, -1, 1), "ZXX")
    c2 = g.add_cube(Position3D(0, -1, 2), "ZXX")
    c3 = g.add_cube(Position3D(0, -1, 3), "ZXX")
    c4 = g.add_cube(Position3D(0, -1, 4), "PORT", label="c_out")
    g.add_pipe(c0, c1); g.add_pipe(c1, c2); g.add_pipe(c2, c3); g.add_pipe(c3, c4)

    c_mid = g.add_cube(Position3D(0, 0, 1), "ZXX")
    j1 = g.add_cube(Position3D(0, 1, 1), "ZXX")
    j2 = g.add_cube(Position3D(0, 1, 2), "ZXZ")
    g.add_pipe(c1, c_mid); g.add_pipe(c_mid, j1); g.add_pipe(j1, j2)

    t_mid = g.add_cube(Position3D(1, 1, 2), "ZXZ")
    t0 = g.add_cube(Position3D(2, 1, 0), "PORT", label="t_in")
    t1 = g.add_cube(Position3D(2, 1, 1), "ZXZ")
    t2 = g.add_cube(Position3D(2, 1, 2), "ZXZ")
    t3 = g.add_cube(Position3D(2, 1, 3), "ZXZ")
    t4 = g.add_cube(Position3D(2, 1, 4), "PORT", label="t_out")
    g.add_pipe(j2, t_mid); g.add_pipe(t_mid, t2)
    g.add_pipe(t0, t1); g.add_pipe(t1, t2); g.add_pipe(t2, t3); g.add_pipe(t3, t4)
    return g


def build_2x2_1x1_lturn_idle() -> BlockGraph:
    """Group 4: CNOT + 1x1 + LturnOverIdle at z=0..4 (fixed length = 5)."""
    g = BlockGraph("2x2_1x1_Lturn_idle")
    c_in = g.add_cube(Position3D(1, -1, 0), "PORT", label="c_in")
    c_0 = g.add_cube(Position3D(1, -1, 1), "ZXZ")
    c_b1 = g.add_cube(Position3D(0, -1, 1), "ZXZ")
    c_b2 = g.add_cube(Position3D(0, -1, 2), "ZXX")
    c_b3 = g.add_cube(Position3D(0, -1, 3), "ZXX")
    c_out = g.add_cube(Position3D(0, -1, 4), "PORT", label="c_out")
    g.add_pipe(c_in, c_0); g.add_pipe(c_0, c_b1); g.add_pipe(c_b1, c_b2); g.add_pipe(c_b2, c_b3); g.add_pipe(c_b3, c_out)

    c_mid = g.add_cube(Position3D(0, 0, 2), "ZXX")
    j1 = g.add_cube(Position3D(0, 1, 2), "ZXX")
    j2 = g.add_cube(Position3D(0, 1, 3), "ZXZ")
    g.add_pipe(c_b2, c_mid); g.add_pipe(c_mid, j1); g.add_pipe(j1, j2)

    # Idle qubit at inner corner (1, 0, 0..4)
    i0 = g.add_cube(Position3D(1, 0, 0), "PORT", label="idle_in")
    i1 = g.add_cube(Position3D(1, 0, 1), "ZXX")
    i2 = g.add_cube(Position3D(1, 0, 2), "ZXX")
    i3 = g.add_cube(Position3D(1, 0, 3), "ZXX")
    i4 = g.add_cube(Position3D(1, 0, 4), "PORT", label="idle_out")
    g.add_pipe(i0, i1); g.add_pipe(i1, i2); g.add_pipe(i2, i3); g.add_pipe(i3, i4)

    t_mid = g.add_cube(Position3D(1, 1, 3), "ZXZ")
    t0 = g.add_cube(Position3D(2, 1, 0), "PORT", label="t_in")
    t1 = g.add_cube(Position3D(2, 1, 1), "ZXZ")
    t2 = g.add_cube(Position3D(2, 1, 2), "ZXZ")
    t3 = g.add_cube(Position3D(2, 1, 3), "ZXZ")
    t4 = g.add_cube(Position3D(2, 1, 4), "PORT", label="t_out")
    g.add_pipe(j2, t_mid); g.add_pipe(t_mid, t3)
    g.add_pipe(t0, t1); g.add_pipe(t1, t2); g.add_pipe(t2, t3); g.add_pipe(t3, t4)
    return g


def main() -> None:
    p_noise = 0.004  # sub-threshold noise so d=3..15 shows clear exponential suppression
    ks = [1, 2, 3, 4, 5, 6, 7]  # d = 3, 5, 7, 9, 11, 13, 15
    groups = [
        ("1x1_straight_wire", "1×1 Straight Wire (z=0..4)", build_1x1_straight_wire),
        ("2x2_cnot_core", "2×2 / 3D CNOT Core (z=0..4)", build_2x2_cnot_core),
        ("2x2_plus_1x1_ext", "2×2 CNOT + 1×1 Straight Ext (z=0..4)", build_2x2_plus_1x1_ext),
        ("2x2_1x1_Lturn_idle", "2×2 CNOT + 1×1 + LturnOverIdle (z=0..4)", build_2x2_1x1_lturn_idle),
    ]

    all_results: Dict[str, List[Dict]] = {}
    for gkey, glabel, builder in groups:
        g = builder().fill_ports_for_minimal_simulation()[0].graph
        compiled = compile_block_graph(g)
        rows = []
        for k in ks:
            d = 2 * k + 1
            shots = 10000 if d <= 9 else 25000
            t0 = time.perf_counter()
            circ = compiled.generate_stim_circuit(k=k, noise_model=NoiseModel.uniform_depolarizing(p_noise))
            dem = circ.detector_error_model(decompose_errors=True)
            matcher = pymatching.Matching.from_detector_error_model(dem)
            dets, obs = circ.compile_detector_sampler(seed=42 + d).sample(shots=shots, separate_observables=True)
            n_err = int(np.sum(np.any(matcher.decode_batch(dets) != obs, axis=1)))
            ler = n_err / shots
            dt = time.perf_counter() - t0
            rec = {
                "d": d,
                "k": k,
                "shots": shots,
                "errors": n_err,
                "ler": ler,
                "ler_plot": max(ler, 0.5 / shots),  # floor for log-scale when 0 errors observed
                "qubits": circ.num_qubits,
                "time_s": round(dt, 2),
            }
            rows.append(rec)
            print(f"[{gkey:<20}] d={d:>2} | qubits={circ.num_qubits:>4} | errs={n_err:>4}/{shots} | LER={ler:.6f} ({dt:.2f}s)", flush=True)
        all_results[gkey] = rows

    out_dir = Path(__file__).parent
    (out_dir / "distance_sweep_d3_to_d15.json").write_text(json.dumps(all_results, indent=2), encoding="utf-8")

    # Plot LER vs Code Distance (log scale)
    fig, ax = plt.subplots(figsize=(8.6, 5.4), dpi=150)
    colors = ["#2563eb", "#0d9488", "#9333ea", "#dc2626"]
    markers = ["o", "s", "^", "D"]
    for (gkey, glabel, _), col, mk in zip(groups, colors, markers):
        rows = all_results[gkey]
        ds = [r["d"] for r in rows]
        lers = [r["ler_plot"] for r in rows]
        ax.plot(ds, lers, marker=mk, color=col, linewidth=2.2, markersize=6.5, label=glabel)
        for r in rows:
            if r["errors"] == 0:
                ax.annotate(f"0/{r['shots']//1000}k", (r["d"], r["ler_plot"]), textcoords="offset points", xytext=(0, 6), ha="center", fontsize=7, color=col)

    ax.set_yscale("log")
    ax.set_xticks([2 * k + 1 for k in ks])
    ax.set_xlabel("Code Distance d", fontsize=11, fontweight="bold")
    ax.set_ylabel("Logical Error Rate (LER, log scale)", fontsize=11, fontweight="bold")
    ax.set_title(f"TQEC 3D Spacetime LER Scaling (d=3..15, fixed z=0..4, p={p_noise})", fontsize=12, fontweight="bold")
    ax.grid(True, which="both", linestyle="--", alpha=0.35)
    ax.legend(fontsize=9, loc="lower left")
    plt.tight_layout()
    fig_path = out_dir / "ler_vs_distance_d3_to_d15.png"
    fig.savefig(fig_path, dpi=150)
    plt.close(fig)
    print(f"Saved plot -> {fig_path}", flush=True)


if __name__ == "__main__":
    main()
