"""
Multi-figure (2x2 four-panel) physical schedule renderer for adder28_sat_benchmark.
Covers Ticks 0 .. T*-1 completely (ceil(T* / 4) figures).
Each qubit is rendered as a square with 4 trapezoidal X(Red)/Z(Blue) boundary wedges
around a white center label.
"""

from __future__ import annotations

import math
import shutil
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Set, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.patches as patches
import matplotlib.pyplot as plt

from core.physical_rules import GateCandidate
from core.qasm_dag import GateOp
from placements.layouts import Coord, PlacementLayout

X_RED = "#ef4444"
X_FILL = "#fca5a5"
Z_BLUE = "#2563eb"
Z_FILL = "#bfdbfe"


def _draw_qubit_square(ax, r: int, c: int, qid: int, ori: int, is_rotating: bool = False) -> None:
    """
    Draw a square qubit at (row=r, col=c) -> matplotlib (x=c, y=r).
    ori == 0: Top/Bottom = X (Red), Left/Right = Z (Blue)
    ori == 1: Top/Bottom = Z (Blue), Left/Right = X (Red)
    """
    x0, x1 = c - 0.42, c + 0.42
    y0, y1 = r - 0.42, r + 0.42
    ix0, ix1 = c - 0.19, c + 0.19
    iy0, iy1 = r - 0.19, r + 0.19

    tb_fill, tb_edge = (X_FILL, X_RED) if ori == 0 else (Z_FILL, Z_BLUE)
    lr_fill, lr_edge = (Z_FILL, Z_BLUE) if ori == 0 else (X_FILL, X_RED)

    # 4 trapezoids: Top, Bottom, Left, Right
    wedges = [
        ([(x0, y0), (x1, y0), (ix1, iy0), (ix0, iy0)], tb_fill),  # Top (y0 is top since ylim inverted)
        ([(x0, y1), (x1, y1), (ix1, iy1), (ix0, iy1)], tb_fill),  # Bottom
        ([(x0, y0), (x0, y1), (ix0, iy1), (ix0, iy0)], lr_fill),  # Left
        ([(x1, y0), (x1, y1), (ix1, iy1), (ix1, iy0)], lr_fill),  # Right
    ]
    for pts, fcol in wedges:
        ax.add_patch(patches.Polygon(pts, closed=True, facecolor=fcol, edgecolor="none", zorder=5))

    # Outer colored boundary strokes
    lw = 2.0
    ax.plot([x0, x1], [y0, y0], color=tb_edge, linewidth=lw, zorder=6)
    ax.plot([x0, x1], [y1, y1], color=tb_edge, linewidth=lw, zorder=6)
    ax.plot([x0, x0], [y0, y1], color=lr_edge, linewidth=lw, zorder=6)
    ax.plot([x1, x1], [y0, y1], color=lr_edge, linewidth=lw, zorder=6)

    # White center box
    ax.add_patch(
        patches.Rectangle(
            (ix0, iy0),
            ix1 - ix0,
            iy1 - iy0,
            facecolor="#fef08a" if is_rotating else "white",
            edgecolor="#64748b" if is_rotating else "#cbd5e1",
            linewidth=0.6,
            zorder=7,
        )
    )
    ax.text(c, r, f"q{qid}", ha="center", va="center", fontsize=5.2, fontweight="bold", color="#0f172a", zorder=8)


def render_schedule_figures(
    T_opt: int,
    ops: List[GateOp],
    layout: PlacementLayout,
    gate_choice: Dict[int, Tuple[int, GateCandidate]],
    rotations: List[Tuple[int, int, Coord]],
    init_oris: Dict[int, int],
    out_dir: Path,
    prefix: str,
) -> Path:
    """Render ceil(T_opt / 4) 4-panel figures and archive them as a .zip."""
    figs_dir = out_dir / f"{prefix}_figs"
    shutil.rmtree(figs_dir, ignore_errors=True)
    figs_dir.mkdir(parents=True, exist_ok=True)

    # Precompute orientation at every tick
    rot_starts: Dict[Tuple[int, int], Coord] = {(q, t): rt for q, t, rt in rotations}
    h_starts: Dict[int, List[int]] = defaultdict(list)
    for op in ops:
        if op.name == "h" and op.gid in gate_choice:
            h_starts[gate_choice[op.gid][0]].append(op.qubits[0])

    ori_by_tick: List[Dict[int, int]] = []
    rot_active_by_tick: List[Set[int]] = []
    cur_ori = dict(init_oris)
    rot_busy_until: Dict[int, int] = {}

    for t in range(T_opt):
        # Record orientation at start of tick t
        ori_by_tick.append(dict(cur_ori))
        r_active = {q for q, end_t in rot_busy_until.items() if t < end_t}
        for (q, rt), _ in rot_starts.items():
            if rt == t:
                r_active.add(q)
                rot_busy_until[q] = t + 2
        rot_active_by_tick.append(r_active)

        # Advance state to t + 1
        for q in h_starts.get(t, []):
            cur_ori[q] ^= 1
        for (q, rt), _ in rot_starts.items():
            if rt + 1 == t:
                cur_ori[q] ^= 1

    fac_set = set(layout.factory_ports)
    n_figs = max(1, math.ceil(T_opt / 4))

    for fig_idx in range(n_figs):
        t0 = fig_idx * 4
        fig, axes = plt.subplots(2, 2, figsize=(11.5, 8.6), dpi=140)
        for sub_i, ax in enumerate(axes.flat):
            tk = t0 + sub_i
            ax.set_xlim(-0.5, layout.cols - 0.5)
            ax.set_ylim(layout.rows - 0.5, -0.5)
            ax.set_xticks(range(layout.cols))
            ax.set_yticks(range(layout.rows))
            ax.tick_params(labelsize=6, length=2)
            ax.set_aspect("equal")

            # Draw board background
            for r in range(layout.rows):
                for c in range(layout.cols):
                    coord = (r, c)
                    if coord in fac_set:
                        fc = "#fde68a"
                    elif coord in layout.rot_center_tiles:
                        fc = "#e0f2fe"
                    elif coord in layout.pos_to_qubit:
                        fc = "#e2e8f0"
                    else:
                        fc = "#f8fafc"
                    ax.add_patch(patches.Rectangle((c - 0.5, r - 0.5), 1, 1, facecolor=fc, edgecolor="#cbd5e1", linewidth=0.5))

            for fr, fc in layout.factory_ports:
                ax.text(fc, fr, "M", ha="center", va="center", fontsize=6.5, fontweight="bold", color="#92400e", zorder=2)

            if tk >= T_opt:
                ax.set_title(f"Tick {tk:02d} (DONE)", fontsize=8, pad=3)
                snap_ori = ori_by_tick[-1]
                r_set = set()
            else:
                snap_ori = ori_by_tick[tk]
                r_set = rot_active_by_tick[tk]
                done_cnt = sum(1 for op in ops if op.gid in gate_choice and gate_choice[op.gid][0] + gate_choice[op.gid][1].duration <= tk)

                # Draw active rotations
                n_rot = 0
                for q, rt, (rr, rc) in rotations:
                    if rt <= tk < rt + 2:
                        n_rot += 1
                        ax.add_patch(patches.Rectangle((rc - 0.42, rr - 0.42), 0.84, 0.84, facecolor="#facc15", alpha=0.45, edgecolor="#ca8a04", linewidth=1.2, zorder=3))

                # Draw active gates
                n_act = 0
                eff_par = 0.0
                act_qs: Set[int] = set()
                for op in ops:
                    if op.gid not in gate_choice:
                        continue
                    ts, cand = gate_choice[op.gid]
                    if cand.duration == 0 or not (ts <= tk < ts + cand.duration):
                        continue
                    n_act += 1
                    eff_par += 1.0 / cand.duration
                    act_qs.update(op.qubits)
                    if op.name == "cx":
                        col = "#9333ea" if cand.mode == "1tick_2x2" else "#dc2626"
                        is_cont = (ts < tk)
                        for tr, tc in cand.tiles:
                            ax.add_patch(patches.Rectangle((tc - 0.40, tr - 0.40), 0.80, 0.80, facecolor=col, alpha=0.28, edgecolor=col, linestyle="--" if is_cont else "-", linewidth=1.2, zorder=3))
                        if cand.mode == "1tick_2x2" and len(cand.tiles) >= 4:
                            blk = cand.tiles[:4]
                            blk_center = (sum(r for r, _ in blk) / 4.0, sum(c for _, c in blk) / 4.0)
                            # Walk clean stepped path from ctrl through any extension tiles to blk_center, then to tgt
                            rem = set(cand.tiles[4:])
                            c_path = [layout.qubit_pos[op.qubits[0]]]
                            while True:
                                cur = c_path[-1]
                                nxts = [t for t in rem if abs(t[0] - cur[0]) + abs(t[1] - cur[1]) == 1]
                                if not nxts:
                                    break
                                rem.remove(nxts[0])
                                c_path.append(nxts[0])
                            t_path = [layout.qubit_pos[op.qubits[1]]]
                            while True:
                                cur = t_path[-1]
                                nxts = [t for t in rem if abs(t[0] - cur[0]) + abs(t[1] - cur[1]) == 1]
                                if not nxts:
                                    break
                                rem.remove(nxts[0])
                                t_path.append(nxts[0])
                            pts = c_path + [blk_center] + list(reversed(t_path))
                        else:
                            pts = [layout.qubit_pos[op.qubits[0]]] + list(cand.tiles) + [layout.qubit_pos[op.qubits[1]]]
                        ax.plot([p[1] for p in pts], [p[0] for p in pts], color=col, linewidth=1.8, linestyle="--" if is_cont else "-", alpha=0.85, zorder=4)
                    elif op.name in ("t", "tdg"):
                        col = "#0d9488"
                        for tr, tc in cand.tiles:
                            ax.add_patch(patches.Rectangle((tc - 0.36, tr - 0.36), 0.72, 0.72, facecolor=col, alpha=0.28, edgecolor=col, linewidth=1.0, zorder=3))
                        pts = [layout.qubit_pos[op.qubits[0]]] + list(cand.tiles)
                        ax.plot([p[1] for p in pts], [p[0] for p in pts], color=col, linewidth=1.8, alpha=0.85, zorder=4)

                h_cnt = len(h_starts.get(tk, []))
                idle_pct = 100.0 * (len(layout.qubit_pos) - len(act_qs)) / max(1, len(layout.qubit_pos))
                ax.set_title(
                    f"T{tk:02d} | done={done_cnt}/{len(ops)} | par={eff_par:.1f} | idle={idle_pct:.0f}% | rot={n_rot}" + (f" +{h_cnt}H" if h_cnt else ""),
                    fontsize=7.0,
                    pad=3,
                )

            for q, (qr, qc) in layout.qubit_pos.items():
                _draw_qubit_square(ax, qr, qc, q, snap_ori[q], is_rotating=(q in r_set))

        fig.suptitle(
            f"{layout.name} | Exact SAT T*={T_opt}t (STV={layout.total_tiles * T_opt}) [{fig_idx + 1:02d}/{n_figs:02d}] — Ticks {t0:02d}~{t0 + 3:02d}\n"
            "Square Wedge: Red=X, Blue=Z | Purple=1-tick 2x2 CX, Red=2-tick Corridor CX, Teal=T-port, Yellow=2-tick Rot",
            fontsize=8.6,
            fontweight="bold",
        )
        plt.tight_layout(rect=[0, 0, 1, 0.93])
        fig.savefig(figs_dir / f"{prefix}_{fig_idx + 1:02d}_t{t0:02d}_t{t0 + 3:02d}.png", dpi=140)
        plt.close(fig)

    zip_path = Path(shutil.make_archive(str(out_dir / f"{prefix}_figs"), "zip", figs_dir))
    return zip_path
