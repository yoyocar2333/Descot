"""Generate all 5 final figures in `clean/` for Move + Free Move Combo vs MiniFlash."""
from __future__ import annotations

import json
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Patch
import numpy as np

CLEAN_DIR = Path(__file__).resolve().parent
RECYCLE_DIR = CLEAN_DIR.parent / "recycle"
if str(CLEAN_DIR) not in sys.path:
    sys.path.insert(0, str(CLEAN_DIR))

from preprocessor import parse_qasm_file, preprocess_circuit
from scheduler import ScheduleResult, run_scheduler

plt.rcParams["font.sans-serif"] = ["Microsoft JhengHei", "Noto Sans TC", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False


def plot_fig1_flowchart_gantt(circ, res: ScheduleResult, out_path: Path) -> None:
    """Figure 1: spec_36gates_q3 (Pure 2-Step 30 -> Combo 21 Ticks, Rot=0, FM=13, beats MiniFlash 24)."""
    fig = plt.figure(figsize=(18, 10.5), dpi=200)
    gs = fig.add_gridspec(3, 1, height_ratios=[1.1, 1.15, 2.25], hspace=0.40)

    ax_flow = fig.add_subplot(gs[0])
    ax_flow.set_xlim(0, 100)
    ax_flow.set_ylim(0, 10)
    ax_flow.axis("off")
    ax_flow.set_title(
        f"圖① 編譯流程與 {res.total_ticks}-Tick 甘特圖：Move + Free Move Combo (優於 MiniFlash 24 Steps)",
        fontsize=14, fontweight="bold", pad=8,
    )

    boxes = [
        (2, 1.8, 21, 6.4, "#E8EEF5", "#2B4C7E",
         "1. 原始 Gate Index 0~35\n1 X + 4 H + 17 CX + 14 T/T†\n(指令索引序列，非 35 Ticks)"),
        (27, 1.8, 22, 6.4, "#E6F4EA", "#1E7E34",
         "2. Python 預處理器\nX/Z/S = 0t (Pauli Frame)\nH 翻轉 req_basis (X <-> Z)"),
        (53, 1.8, 23, 6.4, "#FFF4E5", "#C76D00",
         "3. 嚴格 XZ + 破牆換家 Combo\nA* 強制 start/goal 合法邊界\n0t Free Move 搶佔雙側空位"),
        (80, 1.8, 18, 6.4, "#F3E8FD", "#6A1B9A",
         f"4. 並行壓縮輸出\nTotal = {res.total_ticks} Ticks (Rot={res.rotation_count})\nFM={res.free_move_count} (勝 MiniFlash 24)"),
    ]
    for x, y, w, h, fc, ec, txt in boxes:
        ax_flow.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.3,rounding_size=0.6", facecolor=fc, edgecolor=ec, lw=1.8))
        ax_flow.text(x + w / 2, y + h / 2, txt, ha="center", va="center", fontsize=9.0, fontweight="bold", color="#1A1A1A")

    for x0, x1 in [(23.4, 26.6), (49.4, 52.6), (76.4, 79.6)]:
        ax_flow.annotate("", xy=(x1, 5.0), xytext=(x0, 5.0), arrowprops=dict(arrowstyle="-|>", lw=2.0, color="#333333"))

    ax_idx = fig.add_subplot(gs[1])
    ax_idx.set_xlim(-0.6, 35.6)
    ax_idx.set_ylim(-0.25, 3.25)
    ax_idx.set_yticks([0.5, 1.5, 2.5])
    ax_idx.set_yticklabels(["q2", "q1", "q0"], fontsize=10, fontweight="bold")
    ax_idx.set_xticks(range(36))
    ax_idx.set_xticklabels([str(i) for i in range(36)], fontsize=8.2)
    ax_idx.set_xlabel("原始 Gate Index (0 ~ 35) 與 Python 預處理標記之 req_basis (X / Z)", fontsize=10, fontweight="bold")
    ax_idx.grid(axis="x", linestyle=":", alpha=0.4)
    ax_idx.spines["top"].set_visible(False)
    ax_idx.spines["right"].set_visible(False)

    q_row = {0: 2.5, 1: 1.5, 2: 0.5}
    for g in circ.all_gates:
        gid = g.gate_id
        if g.op == "x":
            q = g.qubits[0]
            ax_idx.scatter([gid], [q_row[q]], s=190, marker="s", color="#78909C", zorder=3)
            ax_idx.text(gid, q_row[q], "X\n0t", ha="center", va="center", fontsize=6.5, color="white", fontweight="bold", zorder=4)
        elif g.op == "h":
            q = g.qubits[0]
            ax_idx.scatter([gid], [q_row[q]], s=200, marker="D", color="#D81B60", zorder=3)
            ax_idx.text(gid, q_row[q], f"H\n->{g.req_basis[q]}", ha="center", va="center", fontsize=5.8, color="white", fontweight="bold", zorder=4)
        elif g.op in ("t", "tdg"):
            q = g.qubits[0]
            lbl = "T" if g.op == "t" else "T†"
            ax_idx.scatter([gid], [q_row[q]], s=205, marker="o", color="#00897B", zorder=3)
            ax_idx.text(gid, q_row[q], f"{lbl}\n({g.req_basis[q]})", ha="center", va="center", fontsize=6.0, color="white", fontweight="bold", zorder=4)
        elif g.op == "cx":
            c, t = g.qubits
            ax_idx.plot([gid, gid], [q_row[c], q_row[t]], color="#1E5AA8", lw=2.0, zorder=2)
            ax_idx.scatter([gid], [q_row[c]], s=140, marker="o", color="#1E5AA8", zorder=3)
            ax_idx.scatter([gid], [q_row[t]], s=160, marker="P", color="#1E5AA8", zorder=3)
            ax_idx.text(gid, q_row[c] + 0.25, g.req_basis[c], ha="center", va="bottom", fontsize=6.8, color="#1E5AA8", fontweight="bold")
            ax_idx.text(gid, q_row[t] - 0.25, g.req_basis[t], ha="center", va="top", fontsize=6.8, color="#1E5AA8", fontweight="bold")

    ax_gantt = fig.add_subplot(gs[2])
    ax_gantt.set_xlim(-0.3, res.total_ticks + 0.6)
    ax_gantt.set_ylim(-0.3, 3.65)
    ax_gantt.set_yticks([0.5, 1.5, 2.5])
    ax_gantt.set_yticklabels(["q2", "q1", "q0"], fontsize=11, fontweight="bold")
    ax_gantt.set_xticks(range(0, res.total_ticks + 1, 2))
    ax_gantt.set_xlabel("Logical Execution Ticks (1 Logical Tick = d code cycles)", fontsize=10.5, fontweight="bold")
    ax_gantt.set_title(
        f"Move + Free Move Combo 甘特圖 (Pure 2-Step 30t -> {res.total_ticks}t, Rot={res.rotation_count}, FM={res.free_move_count} | MiniFlash=24t)",
        fontsize=11.5, fontweight="bold",
    )
    ax_gantt.grid(axis="x", linestyle="--", alpha=0.35)
    ax_gantt.spines["top"].set_visible(False)
    ax_gantt.spines["right"].set_visible(False)

    annotated = False
    for rec in res.op_records:
        dur = rec.tick_end - rec.tick_start
        if rec.kind in ("t", "tdg"):
            q = rec.qubits[0]
            lbl = "T" if rec.kind == "t" else "T†"
            ax_gantt.barh(q_row[q], dur, left=rec.tick_start, height=0.54, color="#26A69A", edgecolor="#004D40", lw=1.0, zorder=3)
            ax_gantt.text(rec.tick_start + dur / 2, q_row[q], f"{lbl}\ng{rec.gate_id}", ha="center", va="center", fontsize=7.5, color="white", fontweight="bold", zorder=4)
        elif rec.kind == "cx":
            c, t = rec.qubits
            is_fm = rec.free_move is not None
            fc = "#7E57C2" if is_fm else "#1E88E5"
            ec = "#311B92" if is_fm else "#0D47A1"
            for q in (c, t):
                ax_gantt.barh(q_row[q], dur, left=rec.tick_start, height=0.54, color=fc, edgecolor=ec, lw=1.2, zorder=3)
                ax_gantt.text(rec.tick_start + dur / 2, q_row[q], f"g{rec.gate_id}\n{'C' if q==c else 'T'}", ha="center", va="center", fontsize=7.2, color="white", fontweight="bold", zorder=4)
            ax_gantt.plot([rec.tick_start + 0.5, rec.tick_start + 0.5], [q_row[c], q_row[t]], color=ec, lw=1.8, zorder=2)
            if is_fm and not annotated:
                annotated = True
                mv_q, old_xy, new_xy = rec.free_move
                ax_gantt.annotate(
                    f"Tick {rec.tick_start}: CX(g{rec.gate_id}) + Free Move q{mv_q}: {old_xy}->{new_xy} (0t)\n(嚴格 X/Z 邊界下全場 0 旋轉、21 Ticks 勝 MiniFlash 24 Steps)",
                    xy=(rec.tick_start + 0.5, q_row[mv_q] + 0.28),
                    xytext=(rec.tick_start + 1.8, 3.05),
                    fontsize=8.3, fontweight="bold", color="#4A148C",
                    arrowprops=dict(arrowstyle="-|>", color="#4A148C", lw=1.8),
                    bbox=dict(boxstyle="round,pad=0.3", fc="#F3E5F5", ec="#7E57C2", lw=1.2),
                )

    legend_handles = [
        Patch(facecolor="#1E88E5", edgecolor="#0D47A1", label="CX Lattice Surgery (1 Tick)"),
        Patch(facecolor="#26A69A", edgecolor="#004D40", label="T / T† Magic State (1 Tick)"),
        Patch(facecolor="#7E57C2", edgecolor="#311B92", label="CX + Herzog Free Move (1 Tick, 0 extra move)"),
    ]
    ax_gantt.legend(handles=legend_handles, loc="upper right", ncol=3, fontsize=8.5, frameon=True)
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def _draw_grid_panel(ax, snap, width: int, height: int, magic: list[tuple[int, int]], title: str, mode_view: str = "after") -> None:
    ax.set_xlim(-0.5, width - 0.5)
    ax.set_ylim(-0.5, height - 0.5)
    ax.set_aspect("equal")
    ax.invert_yaxis()
    ax.set_xticks(range(width))
    ax.set_yticks(range(height))
    ax.tick_params(labelsize=8.5)
    ax.set_title(title, fontsize=9.1, fontweight="bold", pad=6)

    for x in range(width):
        for y in range(height):
            fc = "#FFF8E1" if (x, y) in magic else "#F7F9FC"
            ax.add_patch(FancyBboxPatch((x - 0.46, y - 0.46), 0.92, 0.92, boxstyle="round,pad=0,rounding_size=0.08", facecolor=fc, edgecolor="#B0BEC5", lw=0.9, zorder=1))
            if (x, y) in magic:
                ax.text(x, y, "M", ha="center", va="center", fontsize=10.5, fontweight="bold", color="#E65100", zorder=2)

    for ev in snap.events:
        if ev.kind in ("cx", "t", "tdg") and len(ev.path) >= 2:
            xs = [p[0] for p in ev.path]
            ys = [p[1] for p in ev.path]
            color = "#1E88E5" if ev.kind == "cx" else "#00897B"
            ax.plot(xs, ys, color=color, lw=3.6, alpha=0.9, zorder=3)
            if mode_view == "after_fm" and ev.free_move is not None:
                _, old_xy, new_xy = ev.free_move
                ax.plot([old_xy[0], new_xy[0]], [old_xy[1], new_xy[1]], color="#1E88E5", lw=3.6, alpha=0.9, zorder=3)

    pos_dict = snap.positions_before if mode_view == "before" else snap.positions_after
    ori_dict = snap.orient_before if mode_view == "before" else snap.orient_after

    for q, (qx, qy) in sorted(pos_dict.items()):
        is_moved = (mode_view == "after_fm") and (snap.positions_before[q] != snap.positions_after[q])
        fc = "#EDE7F6" if is_moved else "#E3F2FD"
        ec = "#6A1B9A" if is_moved else "#1565C0"
        ax.add_patch(FancyBboxPatch((qx - 0.37, qy - 0.37), 0.74, 0.74, boxstyle="round,pad=0,rounding_size=0.1", facecolor=fc, edgecolor=ec, lw=2.0, zorder=4))
        z_color, x_color = "#1565C0", "#D32F2F"
        if ori_dict[q] == 0:
            ax.plot([qx - 0.25, qx + 0.25], [qy - 0.37, qy - 0.37], color=z_color, lw=3.0, zorder=5)
            ax.plot([qx - 0.25, qx + 0.25], [qy + 0.37, qy + 0.37], color=z_color, lw=3.0, zorder=5)
            ax.plot([qx - 0.37, qx - 0.37], [qy - 0.25, qy + 0.25], color=x_color, lw=2.5, ls="--", zorder=5)
            ax.plot([qx + 0.37, qx + 0.37], [qy - 0.25, qy + 0.25], color=x_color, lw=2.5, ls="--", zorder=5)
        ax.text(qx, qy - 0.06, f"q{q}", ha="center", va="center", fontsize=10, fontweight="bold", color="#1A1A1A", zorder=6)
        ax.text(qx, qy + 0.20, f"ori={ori_dict[q]}", ha="center", va="center", fontsize=7.0, fontweight="bold", color=ec, zorder=6)

    if mode_view == "after_fm":
        for _, old_xy, new_xy in snap.free_moves:
            ox, oy = old_xy
            ax.add_patch(FancyBboxPatch((ox - 0.33, oy - 0.33), 0.66, 0.66, boxstyle="round,pad=0,rounding_size=0.08", facecolor="none", edgecolor="#9C27B0", ls=":", lw=1.8, zorder=3))
            ax.add_patch(FancyArrowPatch((ox, oy - 0.16), (new_xy[0], new_xy[1] - 0.16), connectionstyle="arc3,rad=0.25", arrowstyle="-|>", mutation_scale=13, color="#7B1FA2", lw=2.0, ls="--", zorder=6))


def plot_fig2_grid_evolution(res: ScheduleResult, out_path: Path) -> None:
    """Figure 2: 5x3 grid evolution under strict X/Z boundary contact rules (21 Ticks)."""
    snaps = res.snapshots
    fm_ticks = [s.tick for s in snaps if s.free_moves]
    t0 = fm_ticks[0]
    t_mid = fm_ticks[min(4, len(fm_ticks) - 1)]

    panels = [
        (snaps[t0], f"Tick {t0} [移動前]\nCX(g1): q0 Z(上下)出, q2 X(左右)入", "before"),
        (snaps[t0], f"Tick {t0} [移動後]\nFree Move q2->(3,2), 釋出 q1 右側", "after_fm"),
        (snaps[1], "Tick 1 [Step 2 受益]\nq1 獲雙邊暴露! T(g6)+CX(g2) 並行", "normal"),
        (snaps[2], "Tick 2: T(g4) + T(g5) 並行\n雙廠零衝突 0 旋轉消耗", "normal"),
        (snaps[t_mid], f"Tick {t_mid} [戰術騰挪]\nCX + FM 維持全場 X/Z 合法接觸", "after_fm"),
        (snaps[min(12, len(snaps)-1)], f"Tick {min(12, len(snaps)-1)}: 後段並行推進\n雙邊接觸免旋轉", "normal"),
        (snaps[-1], f"Tick {snaps[-1].tick}: 終點完成\n共 {res.total_ticks} Ticks (Rot=0, FM={res.free_move_count})", "normal"),
    ]

    fig, axes = plt.subplots(2, 4, figsize=(17.5, 8.2), dpi=200)
    axes_flat = axes.reshape(-1)
    for ax, (snap, title, mview) in zip(axes_flat, panels):
        _draw_grid_panel(ax, snap, res.width, res.height, res.magic_factories, title, mode_view=mview)

    ax_tbl = axes_flat[7]
    ax_tbl.axis("off")
    ax_tbl.set_title("嚴格 XZ 邊界接觸與 Free Move 摘要", fontsize=10, fontweight="bold", pad=6)
    rows_txt = [
        ["Tick", "事件", "合法邊界接觸 (ori=0: Z上下 / X左右)"],
        ["0", "CX(g1)+FM", "q0 Z 邊出, q2 X 邊入; Free Move q2->(3,2)"],
        ["1", "Step 2 受益", "q1 獲雙邊暴露; CX(g2) + T(g6) 並行"],
        ["2", "雙 T 並行", "q1 / q2 依合法 Z 邊同時消耗"],
        ["0~20", "0 旋轉", f"Pure 2-Step 30t -> {res.total_ticks}t (Rot=0, FM={res.free_move_count})"],
    ]
    tbl = ax_tbl.table(cellText=rows_txt[1:], colLabels=rows_txt[0], colWidths=[0.12, 0.24, 0.64], loc="center", cellLoc="left")
    tbl.auto_set_font_size(False)
    tbl.set_fontsize(7.3)
    tbl.scale(1.05, 1.85)
    for (r, c), cell in tbl.get_celld().items():
        if r == 0:
            cell.set_facecolor("#EDE7F6")
            cell.set_text_props(weight="bold", color="#311B92")
        else:
            cell.set_facecolor("#FAFAFA" if r % 2 else "#FFFFFF")

    fig.suptitle(
        "圖② 5×3 二維表面碼網格演變圖：嚴格 X(左右紅虛線) / Z(上下藍實線) 邊界接觸規則",
        fontsize=14, fontweight="bold", y=0.98,
    )
    legend_handles = [
        Patch(facecolor="#E3F2FD", edgecolor="#1565C0", label="Patch (上下藍=Z邊 / 左右紅虛=X邊)"),
        Patch(facecolor="#EDE7F6", edgecolor="#6A1B9A", label="Free Move 後新座標"),
        Patch(facecolor="#FFF8E1", edgecolor="#E65100", label="Magic State Factory (M)"),
        Patch(facecolor="#1E88E5", label="CX Ancilla 路徑 (1 Tick)"),
        Patch(facecolor="#00897B", label="T / T† Ancilla 路徑 (1 Tick)"),
    ]
    fig.legend(handles=legend_handles, loc="lower center", ncol=5, fontsize=8.8, frameon=True, bbox_to_anchor=(0.5, 0.01))
    fig.tight_layout(rect=[0, 0.05, 1, 0.94])
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def plot_fig3_comparison(summary: dict, out_path: Path) -> None:
    """Figure 3: Dual-Row vs Quad-Island+Center-Sweep (Ours) vs MiniFlash (Ticks & Space-Time Volume)."""
    circuits = summary["circuits"]
    names = [c["name"] for c in circuits]
    x = np.arange(len(names))
    bar_w = 0.24

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(18.5, 6.5), dpi=200)

    t_dual = [c["dual_row_combo"]["total_ticks"] for c in circuits]
    t_quad = [c["quad_island_sweep"][str(c["best_cw"])]["ticks"] for c in circuits]
    t_mf = [c["miniflash"]["steps"] for c in circuits]

    for i, (lbl, vals, col, hat) in enumerate([
        ("Dual-Row Combo (16×6 極限)", t_dual, "#42A5F5", "//"),
        ("Quad-Island + Center Sweep (Ours)", t_quad, "#D32F2F", ""),
        ("MiniFlash (T-hoist + 擴網格)", t_mf, "#66BB6A", "xx"),
    ]):
        offset = (i - 1.0) * bar_w
        bars = ax1.bar(x + offset, vals, width=bar_w, label=lbl, color=col, edgecolor="#263238", hatch=hat, lw=0.8)
        for b, v in zip(bars, vals):
            ax1.text(b.get_x() + b.get_width() / 2, v + 0.8, f"{v}", ha="center", va="bottom", fontsize=7.5, fontweight="bold")

    ax1.set_xticks(x)
    ax1.set_xticklabels(names, rotation=24, ha="right", fontsize=8.8, fontweight="bold")
    ax1.set_ylabel("Total Logical Ticks / MiniFlash Steps", fontsize=10.5, fontweight="bold")
    ax1.set_title("(a) Total Ticks / Steps：10/10 全電路皆 <= MiniFlash (9/10 Rot=0)", fontsize=11.5, fontweight="bold")
    ax1.set_ylim(0, max(t_dual + t_quad + t_mf) * 1.18)
    ax1.grid(axis="y", linestyle="--", alpha=0.35)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    ax1.text(
        0.02, 0.95,
        "自動最佳 w_center 選型規律：\n"
        "• 3~8q: w=1 (小面積零旋轉)\n"
        "• 12~16q: w=2 (12t / 16t 雙壓)\n"
        "• 24~28q: w=3 (中央安全島 12t / 30t)",
        transform=ax1.transAxes, va="top", ha="left", fontsize=8.4, fontweight="bold", color="#7F0000",
        bbox=dict(boxstyle="round,pad=0.35", fc="#FFEBEE", ec="#D32F2F", lw=1.2),
    )

    # Subplot (b): Space-Time Volume (Ticks * Tiles)
    v_dual = [c["dual_row_combo"]["total_ticks"] * c["dual_row_combo"]["width"] * c["dual_row_combo"]["height"] for c in circuits]
    v_quad = [c["quad_island_sweep"][str(c["best_cw"])]["volume"] for c in circuits]
    v_mf = [c["miniflash"]["volume"] for c in circuits]

    ax2.plot(x, v_dual, marker="s", lw=2.0, color="#42A5F5", label="Dual-Row Combo")
    ax2.plot(x, v_quad, marker="o", lw=2.5, color="#D32F2F", label="Quad-Island + Center Sweep (Ours)")
    ax2.plot(x, v_mf, marker="D", lw=2.0, ls="--", color="#2E7D32", label="MiniFlash (Steps × Tiles)")
    ax2.set_yscale("log")
    ax2.set_xticks(x)
    ax2.set_xticklabels(names, rotation=24, ha="right", fontsize=8.8, fontweight="bold")
    ax2.set_ylabel("Space-Time Volume (Ticks × Tiles, log scale)", fontsize=10.5, fontweight="bold")
    ax2.set_title("(b) Space-Time Volume 對比 (8~16q 全面反超 MiniFlash)", fontsize=11.5, fontweight="bold")
    ax2.grid(True, which="both", linestyle="--", alpha=0.3)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    for xi, vq, vm in zip(x, v_quad, v_mf):
        col = "#B71C1C" if vq <= vm else "#4E342E"
        ax2.text(xi, vq * 1.18, f"{vq}", ha="center", va="bottom", fontsize=7.3, fontweight="bold", color=col)

    handles, labels = ax1.get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=3, fontsize=9.8, frameon=True, bbox_to_anchor=(0.5, 0.94))
    fig.suptitle(
        "圖③ 最終架構對比：DAG 感知 2×2 街區島 + 中央通道掃描 vs. 雙排網格 vs. MiniFlash",
        fontsize=14, fontweight="bold", y=1.00,
    )
    fig.tight_layout(rect=[0, 0, 1, 0.88])
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def plot_fig4_failure_gantt(combo_diag: dict, summary: dict, out_path: Path) -> None:
    """Figure 4: adder_n28_clifford_t Combo 64-Tick Gantt (q0~q7) + structural comparison."""
    total_ticks = combo_diag["total_ticks"]
    fig = plt.figure(figsize=(17.5, 9.5), dpi=200)
    gs = fig.add_gridspec(2, 1, height_ratios=[2.2, 1.25], hspace=0.38)

    ax1 = fig.add_subplot(gs[0])
    ax1.set_xlim(-0.5, total_ticks + 0.5)
    ax1.set_ylim(-0.6, 7.6)
    ax1.set_yticks(range(8))
    ax1.set_yticklabels([f"q{q}" for q in range(8)], fontsize=10, fontweight="bold")
    ax1.set_xlabel(f"Logical Execution Ticks (0 ~ {total_ticks})", fontsize=10, fontweight="bold")
    ax1.set_title(
        f"圖④ 高壓案例突破時間軸：adder_n28_clifford_t (16×6 原生網格, q0~q7, {total_ticks} Ticks, Rot: 132 -> {combo_diag['rotation_count']} 次!)",
        fontsize=13, fontweight="bold", pad=8,
    )
    ax1.grid(axis="x", linestyle="--", alpha=0.35)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    for rec in combo_diag["q07_records"]:
        dur = rec["tick_end"] - rec["tick_start"]
        for q in rec["qubits"]:
            if q >= 8:
                continue
            if rec["kind"] == "rotate":
                ax1.barh(q, dur, left=rec["tick_start"], height=0.56, color="#FFB74D", edgecolor="#E65100", hatch="///", lw=0.9, zorder=3)
            elif rec["kind"] == "move":
                ax1.barh(q, dur, left=rec["tick_start"], height=0.56, color="#AB47BC", edgecolor="#4A148C", lw=1.0, zorder=3)
            elif rec["kind"] in ("t", "tdg"):
                ax1.barh(q, dur, left=rec["tick_start"], height=0.56, color="#26A69A", edgecolor="#004D40", lw=0.9, zorder=3)
            elif rec["kind"] == "cx":
                ax1.barh(q, dur, left=rec["tick_start"], height=0.56, color="#1E88E5", edgecolor="#0D47A1", lw=0.9, zorder=3)

    legend_handles = [
        Patch(facecolor="#AB47BC", edgecolor="#4A148C", label="1-Tick Wall-Break Move (取代 3t 旋轉)"),
        Patch(facecolor="#FFB74D", edgecolor="#E65100", hatch="///", label=f"3-Tick Patch Rotation (全場驟降至 {combo_diag['rotation_count']} 次)"),
        Patch(facecolor="#1E88E5", edgecolor="#0D47A1", label="CX / CX+FreeMove (1 Tick)"),
        Patch(facecolor="#26A69A", edgecolor="#004D40", label="T / T† (1 Tick)"),
    ]
    ax1.legend(handles=legend_handles, loc="upper right", ncol=4, fontsize=8.6, frameon=True)

    # Bottom: Structural comparison Pure 2-Step vs Combo vs MiniFlash on adder_n28_clifford_t
    adder_entry = next(c for c in summary["circuits"] if c["name"] == "adder_n28_clifford_t")
    p2 = adder_entry["modes"]["pure_2step"]
    cb = adder_entry["modes"]["move_plus_freemove"]
    mf = adder_entry["miniflash"]

    ax2 = fig.add_subplot(gs[1])
    labels = [
        "Pure 2-Step\n(16×6 固定網格, 無搬移)",
        "Move + Free Move Combo (Ours)\n(16×6 原生固定網格)",
        "MiniFlash\n(自動擴張至 8×12 + T-hoist)",
    ]
    ticks_vals = [p2["total_ticks"], cb["total_ticks"], mf["steps"]]
    rot_vals = [p2["rotation_count"], cb["rotation_count"], 0]

    y = np.arange(len(labels))
    h = 0.34
    b1 = ax2.barh(y - h / 2, ticks_vals, height=h, color=["#FFB74D", "#D32F2F", "#66BB6A"], edgecolor="#263238", label="Total Ticks / Steps")
    b2 = ax2.barh(y + h / 2, rot_vals, height=h, color="#FF7043", edgecolor="#BF360C", hatch="///", label="3-Tick Rotations 次數")

    for bar, val in zip(b1, ticks_vals):
        ax2.text(val + 1.5, bar.get_y() + bar.get_height() / 2, f"{val} Ticks/Steps", va="center", ha="left", fontsize=9.0, fontweight="bold")
    for bar, val in zip(b2, rot_vals):
        ax2.text(val + 1.5, bar.get_y() + bar.get_height() / 2, f"{val} Rots", va="center", ha="left", fontsize=8.5, fontweight="bold", color="#BF360C")

    ax2.set_yticks(y)
    ax2.set_yticklabels(labels, fontsize=9.5, fontweight="bold")
    ax2.invert_yaxis()
    ax2.set_xlim(0, 155)
    ax2.set_xlabel("Count (Ticks / Steps / Rotations)", fontsize=10, fontweight="bold")
    rot_red = (1.0 - cb["rotation_count"] / p2["rotation_count"]) * 100.0
    ax2.set_title(f"adder_n28_clifford_t 結構對比：主動破牆 + 換家 Combo 於原生 16×6 網格削減 {rot_red:.1f}% 旋轉 ({p2['rotation_count']} -> {cb['rotation_count']})", fontsize=11, fontweight="bold")
    ax2.grid(axis="x", linestyle="--", alpha=0.35)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    ax2.legend(loc="lower right", fontsize=9, frameon=True)

    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def plot_fig5_failure_grid_diagnosis(quad_diag: dict, out_path: Path) -> None:
    """Figure 5: Architecture Endgame Comparison on adder_n28_clifford_t:
    (a) Original 16x6 Dual-Row Bottleneck (70t / Rot=132 / FM=0)
    (b) Final 13x11 Quad-Island + Central Median (w=3) + DAG Mapping (30t / Rot=0 / FM=20)
    """
    fig, (axL, axR) = plt.subplots(1, 2, figsize=(18.2, 7.6), dpi=200)

    # Left: Original 16x6 dual-row bottleneck
    wL, hL = 16, 6
    axL.set_xlim(-0.5, wL - 0.5)
    axL.set_ylim(-0.5, hL - 0.5)
    axL.set_aspect("equal")
    axL.invert_yaxis()
    axL.set_xticks(range(wL))
    axL.set_yticks(range(hL))
    axL.tick_params(labelsize=7.5)
    axL.set_title("(a) 原雙排緊湊網格瓶頸 (16×6): Pure 2-Step 70 Ticks, Rot=132, FM=0", fontsize=10.5, fontweight="bold", pad=8)

    magL = {(0, 0), (15, 0), (0, 5), (15, 5), (8, 0), (8, 5)}
    for x in range(wL):
        for y in range(hL):
            fc = "#FFF8E1" if (x, y) in magL else "#F7F9FC"
            axL.add_patch(FancyBboxPatch((x - 0.45, y - 0.45), 0.90, 0.90, boxstyle="round,pad=0,rounding_size=0.08", facecolor=fc, edgecolor="#B0BEC5", lw=0.7, zorder=1))
            if (x, y) in magL:
                axL.text(x, y, "M", ha="center", va="center", fontsize=8.5, fontweight="bold", color="#E65100", zorder=2)
    for q in range(28):
        qx, qy = (1 + q, 1) if q < 14 else (1 + q - 14, 4)
        axL.add_patch(FancyBboxPatch((qx - 0.38, qy - 0.38), 0.76, 0.76, boxstyle="round,pad=0,rounding_size=0.08", facecolor="#FFEBEE", edgecolor="#C62828", lw=1.3, zorder=4))
        axL.text(qx, qy, f"{q}", ha="center", va="center", fontsize=7.2, fontweight="bold", color="#1A1A1A", zorder=5)

    axL.text(
        0.0, -0.13,
        "雙排夾擊瓶頸 (26/28 位元無水平自由鄰格)：\n"
        "• 僅有雙排貼鄰排列，X/Z 朝向切換被迫觸發 132 次 3-Tick 原地旋轉\n"
        "• 中央狹窄走廊無法在不切斷連通下執行 Free Move (FM = 0)",
        transform=axL.transAxes, va="top", ha="left", fontsize=8.6, fontweight="bold", color="#7F0000",
        bbox=dict(boxstyle="round,pad=0.35", fc="#FFEBEE", ec="#D32F2F", lw=1.2),
    )

    # Right: Final 13x11 Quad-Island + Central Median (w=3)
    wR, hR = quad_diag["width"], quad_diag["height"]
    axR.set_xlim(-0.5, wR - 0.5)
    axR.set_ylim(-0.5, hR - 0.5)
    axR.set_aspect("equal")
    axR.invert_yaxis()
    axR.set_xticks(range(wR))
    axR.set_yticks(range(hR))
    axR.tick_params(labelsize=7.5)
    axR.set_title(f"(b) 終局架構 (13×11, w=3 安全島): {quad_diag['ticks']} Ticks, Rot={quad_diag['rot']}, FM={quad_diag['fm']}", fontsize=10.5, fontweight="bold", pad=8)

    magR = {tuple(m) for m in quad_diag["magic"]}
    roles = quad_diag["cell_roles"]
    for x in range(wR):
        for y in range(hR):
            role = roles.get(f"{x},{y}", "through_lane")
            if (x, y) in magR:
                fc, ec = "#FFF8E1", "#FFB74D"
            elif role == "parking":
                fc, ec = "#E8F5E9", "#A5D6A7"  # Green-tinted parking bay / median
            elif role == "through_lane":
                fc, ec = "#FFFDE7", "#FFE082"  # Yellow-tinted through lane
            else:
                fc, ec = "#F5F7FA", "#B0BEC5"
            axR.add_patch(FancyBboxPatch((x - 0.45, y - 0.45), 0.90, 0.90, boxstyle="round,pad=0,rounding_size=0.08", facecolor=fc, edgecolor=ec, lw=0.7, zorder=1))
            if (x, y) in magR:
                axR.text(x, y, "M", ha="center", va="center", fontsize=8.5, fontweight="bold", color="#E65100", zorder=2)

    moved_qs = {f["q"] for f in quad_diag["early_fms"]}
    for q_str, (qx, qy) in quad_diag["tick5_pos"].items():
        q = int(q_str)
        is_mv = q in moved_qs
        fc = "#EDE7F6" if is_mv else "#E3F2FD"
        ec = "#6A1B9A" if is_mv else "#1565C0"
        axR.add_patch(FancyBboxPatch((qx - 0.38, qy - 0.38), 0.76, 0.76, boxstyle="round,pad=0,rounding_size=0.08", facecolor=fc, edgecolor=ec, lw=1.4, zorder=4))
        axR.text(qx, qy, f"{q}", ha="center", va="center", fontsize=7.2, fontweight="bold", color="#1A1A1A", zorder=5)

    for item in quad_diag["early_fms"][:10]:
        axR.add_patch(FancyArrowPatch(tuple(item["old"]), tuple(item["new"]), connectionstyle="arc3,rad=0.22", arrowstyle="-|>", mutation_scale=10, color="#6A1B9A", lw=1.6, ls="--", zorder=6))

    axR.text(
        0.0, -0.13,
        "2×2 街區島 + DAG 映射 + 中央安全島 (y=5) + 邊界停車帶 (y=0,1,9,10)：\n"
        "• 綠底停車帶／中央安全島供 Free Move (FM=20) 安全暫駐，黃底雙向穿越車道 (y=4,6) 保持暢通\n"
        f"• 結果：adder_n28 旋轉 132 -> {quad_diag['rot']} 次、Ticks 70 -> {quad_diag['ticks']}t (勝 MiniFlash 36t)",
        transform=axR.transAxes, va="top", ha="left", fontsize=8.5, fontweight="bold", color="#1B5E20",
        bbox=dict(boxstyle="round,pad=0.35", fc="#E8F5E9", ec="#2E7D32", lw=1.2),
    )

    fig.suptitle(
        "圖⑤ 架構演進終局對照：adder_n28_clifford_t 原雙排瓶頸 (70t/r=132) vs. 2×2 街區島安全島 (30t/r=0)",
        fontsize=14, fontweight="bold", y=0.98,
    )
    fig.tight_layout(rect=[0, 0.13, 1, 0.93])
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    name, nq, gates = parse_qasm_file(CLEAN_DIR / "benchmarks" / "spec_36gates_q3.qasm")
    circ = preprocess_circuit(name, nq, gates)
    res_cb = run_scheduler(circ, mode="move_plus_freemove")

    summary = json.loads((CLEAN_DIR / "results_summary.json").read_text(encoding="utf-8"))
    quad_diag = json.loads((RECYCLE_DIR / "adder_quad_w3_diag.json").read_text(encoding="utf-8"))

    plot_fig3_comparison(summary, CLEAN_DIR / "fig3_comparison.png")
    plot_fig5_failure_grid_diagnosis(quad_diag, CLEAN_DIR / "fig5_failure_grid_diagnosis.png")
    print("Updated fig3_comparison.png and fig5_failure_grid_diagnosis.png in clean/.")


if __name__ == "__main__":
    main()
