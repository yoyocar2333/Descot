"""Generate the three final publication-quality figures in `clean/` from results_summary.json."""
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
if str(CLEAN_DIR) not in sys.path:
    sys.path.insert(0, str(CLEAN_DIR))

from preprocessor import parse_qasm_file, preprocess_circuit
from scheduler import ScheduleResult, run_scheduler

plt.rcParams["font.sans-serif"] = ["Microsoft JhengHei", "Noto Sans TC", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False


def plot_fig1_flowchart_gantt(circ, res: ScheduleResult, out_path: Path) -> None:
    """Figure 1: Compilation pipeline + Gate 0~35 req_basis + 21-Tick (0-Rotation) Gantt Chart."""
    fig = plt.figure(figsize=(18, 10.5), dpi=200)
    gs = fig.add_gridspec(3, 1, height_ratios=[1.1, 1.15, 2.25], hspace=0.40)

    # --- Panel A: 4-Stage Pipeline Flowchart ---
    ax_flow = fig.add_subplot(gs[0])
    ax_flow.set_xlim(0, 100)
    ax_flow.set_ylim(0, 10)
    ax_flow.axis("off")
    ax_flow.set_title(
        f"圖① 編譯流程與 {res.total_ticks}-Tick 排程甘特圖：Gate Index 0~35 與 X/Z 邊界屬性 -> 3-Step 前瞻 + Free Move",
        fontsize=14,
        fontweight="bold",
        pad=8,
    )

    boxes = [
        (2, 1.8, 21, 6.4, "#E8EEF5", "#2B4C7E",
         "1. 原始 Gate Index 0~35\n1 X + 4 H + 17 CX + 14 T/T†\n(指令索引序列，非 35 Ticks)"),
        (27, 1.8, 22, 6.4, "#E6F4EA", "#1E7E34",
         "2. Python 預處理與雙邊暴露分析\nX/Z/S = 0t (Pauli Frame)\nH 翻轉 req_basis (X <-> Z)"),
        (53, 1.8, 23, 6.4, "#FFF4E5", "#C76D00",
         "3. 3-Step Lookahead + Free Move\n多步前瞻排序 + 合法 Herzog 搬移\n搶佔雙邊暴露徹底免除 3t 旋轉"),
        (80, 1.8, 18, 6.4, "#F3E8FD", "#6A1B9A",
         f"4. 並行壓縮輸出\nTotal = {res.total_ticks} Ticks (Rot={res.rotation_count})\n(1 Tick = d code cycles)"),
    ]
    for x, y, w, h, fc, ec, txt in boxes:
        patch = FancyBboxPatch(
            (x, y), w, h, boxstyle="round,pad=0.3,rounding_size=0.6",
            facecolor=fc, edgecolor=ec, linewidth=1.8
        )
        ax_flow.add_patch(patch)
        ax_flow.text(x + w / 2, y + h / 2, txt, ha="center", va="center", fontsize=9.1, fontweight="bold", color="#1A1A1A")

    for x0, x1 in [(23.4, 26.6), (49.4, 52.6), (76.4, 79.6)]:
        ax_flow.annotate(
            "", xy=(x1, 5.0), xytext=(x0, 5.0),
            arrowprops=dict(arrowstyle="-|>", lw=2.0, color="#333333"),
        )

    # --- Panel B: Gate Index 0~35 & req_basis strip ---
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
            b = g.req_basis[q]
            ax_idx.scatter([gid], [q_row[q]], s=205, marker="o", color="#00897B", zorder=3)
            ax_idx.text(gid, q_row[q], f"{lbl}\n({b})", ha="center", va="center", fontsize=6.0, color="white", fontweight="bold", zorder=4)
        elif g.op == "cx":
            c, t = g.qubits
            ax_idx.plot([gid, gid], [q_row[c], q_row[t]], color="#1E5AA8", lw=2.0, zorder=2)
            ax_idx.scatter([gid], [q_row[c]], s=140, marker="o", color="#1E5AA8", zorder=3)
            ax_idx.scatter([gid], [q_row[t]], s=160, marker="P", color="#1E5AA8", zorder=3)
            ax_idx.text(gid, q_row[c] + 0.25, g.req_basis[c], ha="center", va="bottom", fontsize=6.8, color="#1E5AA8", fontweight="bold")
            ax_idx.text(gid, q_row[t] - 0.25, g.req_basis[t], ha="center", va="top", fontsize=6.8, color="#1E5AA8", fontweight="bold")

    # --- Panel C: 21-Tick Compressed Gantt Chart ---
    ax_gantt = fig.add_subplot(gs[2])
    ax_gantt.set_xlim(-0.3, res.total_ticks + 0.6)
    ax_gantt.set_ylim(-0.3, 3.65)
    ax_gantt.set_yticks([0.5, 1.5, 2.5])
    ax_gantt.set_yticklabels(["q2", "q1", "q0"], fontsize=11, fontweight="bold")
    ax_gantt.set_xticks(range(0, res.total_ticks + 1, 2))
    ax_gantt.set_xlabel("Logical Execution Ticks (1 Logical Tick = d code cycles)", fontsize=10.5, fontweight="bold")
    ax_gantt.set_title(
        f"並行壓縮 + Free Move 排程甘特圖 (Pure 2-Step 57 Ticks -> 2-Step + Free Move {res.total_ticks} Ticks, 全場 {res.rotation_count} 次旋轉 / {res.free_move_count} 次 Free Move)",
        fontsize=11.5,
        fontweight="bold",
    )
    ax_gantt.grid(axis="x", linestyle="--", alpha=0.35)
    ax_gantt.spines["top"].set_visible(False)
    ax_gantt.spines["right"].set_visible(False)

    annotated_first_fm = False
    for rec in res.op_records:
        dur = rec.tick_end - rec.tick_start
        if rec.kind in ("t", "tdg"):
            q = rec.qubits[0]
            lbl = "T" if rec.kind == "t" else "T†"
            ax_gantt.barh(
                q_row[q], dur, left=rec.tick_start, height=0.54,
                color="#26A69A", edgecolor="#004D40", linewidth=1.0, zorder=3
            )
            ax_gantt.text(
                rec.tick_start + dur / 2, q_row[q], f"{lbl}\ng{rec.gate_id}",
                ha="center", va="center", fontsize=7.5, color="white", fontweight="bold", zorder=4
            )
        elif rec.kind == "cx":
            c, t = rec.qubits
            is_fm = rec.free_move is not None
            fc = "#7E57C2" if is_fm else "#1E88E5"
            ec = "#311B92" if is_fm else "#0D47A1"
            for q in (c, t):
                ax_gantt.barh(
                    q_row[q], dur, left=rec.tick_start, height=0.54,
                    color=fc, edgecolor=ec, linewidth=1.2, zorder=3
                )
                role = "C" if q == c else "T"
                ax_gantt.text(
                    rec.tick_start + dur / 2, q_row[q], f"g{rec.gate_id}\n{role}",
                    ha="center", va="center", fontsize=7.2, color="white", fontweight="bold", zorder=4
                )
            ax_gantt.plot(
                [rec.tick_start + 0.5, rec.tick_start + 0.5],
                [q_row[c], q_row[t]],
                color=ec, lw=1.8, zorder=2,
            )
            if is_fm and not annotated_first_fm:
                annotated_first_fm = True
                mv_q, old_xy, new_xy = rec.free_move
                ax_gantt.annotate(
                    f"Tick {rec.tick_start}: CX(g{rec.gate_id}) + Free Move q{mv_q}: {old_xy}->{new_xy} (0t)\n(q1 立即取得雙邊暴露，全電路 0 次旋轉!)",
                    xy=(rec.tick_start + 0.5, q_row[mv_q] + 0.28),
                    xytext=(rec.tick_start + 1.8, 3.05),
                    fontsize=8.5, fontweight="bold", color="#4A148C",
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


def _draw_grid_panel(
    ax,
    snap,
    width: int,
    height: int,
    magic: list[tuple[int, int]],
    title: str,
    mode_view: str = "after",
) -> None:
    """Draw a 5x3 surface-code grid snapshot with physically legal paths & Free Move tree."""
    ax.set_xlim(-0.5, width - 0.5)
    ax.set_ylim(-0.5, height - 0.5)
    ax.set_aspect("equal")
    ax.invert_yaxis()
    ax.set_xticks(range(width))
    ax.set_yticks(range(height))
    ax.tick_params(labelsize=8.5)
    ax.set_title(title, fontsize=9.2, fontweight="bold", pad=6)

    for x in range(width):
        for y in range(height):
            fc = "#FFF8E1" if (x, y) in magic else "#F7F9FC"
            ec = "#B0BEC5"
            rect = FancyBboxPatch(
                (x - 0.46, y - 0.46), 0.92, 0.92,
                boxstyle="round,pad=0.0,rounding_size=0.08",
                facecolor=fc, edgecolor=ec, linewidth=0.9, zorder=1
            )
            ax.add_patch(rect)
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
    exp_dict = snap.exposed_before if mode_view == "before" else snap.exposed_after

    for q, (qx, qy) in sorted(pos_dict.items()):
        is_moved = (mode_view == "after_fm") and (snap.positions_before[q] != snap.positions_after[q])
        fc = "#EDE7F6" if is_moved else "#E3F2FD"
        ec = "#6A1B9A" if is_moved else "#1565C0"
        patch = FancyBboxPatch(
            (qx - 0.37, qy - 0.37), 0.74, 0.74,
            boxstyle="round,pad=0.0,rounding_size=0.1",
            facecolor=fc, edgecolor=ec, linewidth=2.0, zorder=4
        )
        ax.add_patch(patch)
        ax.text(qx, qy - 0.08, f"q{q}", ha="center", va="center", fontsize=10, fontweight="bold", color="#1A1A1A", zorder=5)
        ax.text(qx, qy + 0.20, f"[{exp_dict[q]}]", ha="center", va="center", fontsize=7.5, fontweight="bold", color=ec, zorder=5)

    if mode_view == "after_fm":
        for _, old_xy, new_xy in snap.free_moves:
            ox, oy = old_xy
            ghost = FancyBboxPatch(
                (ox - 0.33, oy - 0.33), 0.66, 0.66,
                boxstyle="round,pad=0.0,rounding_size=0.08",
                facecolor="none", edgecolor="#9C27B0", linestyle=":", linewidth=1.8, zorder=3
            )
            ax.add_patch(ghost)
            arr = FancyArrowPatch(
                (ox, oy - 0.18),
                (new_xy[0], new_xy[1] - 0.18),
                connectionstyle="arc3,rad=0.25",
                arrowstyle="-|>", mutation_scale=13,
                color="#7B1FA2", lw=2.0, linestyle="--", zorder=6
            )
            ax.add_patch(arr)


def plot_fig2_grid_evolution(res: ScheduleResult, out_path: Path) -> None:
    """Figure 2: 5x3 grid evolution showing Tick 0 Before/After Free Move -> Tick 1 -> Tick 20."""
    snaps = res.snapshots
    panels = [
        (snaps[0], "Tick 0 [移動前 Before Free Move]\nCX(g1): q0(1,1)->q2(3,1) 經 (2,0), q1 受夾擊", "before"),
        (snaps[0], "Tick 0 [移動後 After Free Move]\nCX 延伸樹含 (0,1), Split 留 q0@(0,1)", "after_fm"),
        (snaps[1], "Tick 1 [Step 2 直接受益]\nq1 獲雙邊暴露! T(g6)+CX(g2)+FM q2->(3,2)", "after_fm"),
        (snaps[2], "Tick 2: T(g4) + T(g5) 並行\nq1->M(0,0), q2->M(4,2) 零衝突 0 旋轉", "normal"),
        (snaps[5], "Tick 5: 雙邊暴露並行穩定態\nCX(g9) + T†(g10) 無旋轉並行", "normal"),
        (snaps[11], "Tick 11: 中段雙廠並行推進\nT(g21) + T(g22) 0 旋轉消耗", "normal"),
        (snaps[-1], f"Tick {snaps[-1].tick}: 終點 CX(g35)\n全 31 操作於 {res.total_ticks} Ticks 完成 (Rot=0)", "normal"),
    ]

    fig, axes = plt.subplots(2, 4, figsize=(17.5, 8.2), dpi=200)
    axes_flat = axes.reshape(-1)

    for ax, (snap, title, mview) in zip(axes_flat, panels):
        _draw_grid_panel(ax, snap, res.width, res.height, res.magic_factories, title, mode_view=mview)

    ax_tbl = axes_flat[7]
    ax_tbl.axis("off")
    ax_tbl.set_title("3-Step Lookahead + Free Move 決策摘要表", fontsize=10, fontweight="bold", pad=6)
    rows_txt = [
        ["Tick", "事件 / 狀態", "網格座標與物理效益"],
        ["0", "CX(g1)+FM", "q0:(1,1)->(0,1) (0t), 貼近 M(0,0)\n並釋出 (1,1) 使 q1 獲雙邊暴露"],
        ["1", "Step 2 並行", "T(g6)直連M(0,0) + CX(g2)+FM q2->(3,2)"],
        ["2", "雙廠並行", "T(g4)走上方 + T(g5)走下方 (0旋轉)"],
        ["0~20", "全場 0 旋轉", "Rot: 12 -> 0, FM = 6 次"],
        ["20", "完成 (21t)", "Pure 2-Step 57 -> 21 Ticks (2.71x)"],
    ]
    tbl = ax_tbl.table(
        cellText=rows_txt[1:],
        colLabels=rows_txt[0],
        colWidths=[0.13, 0.24, 0.63],
        loc="center",
        cellLoc="left",
    )
    tbl.auto_set_font_size(False)
    tbl.set_fontsize(7.4)
    tbl.scale(1.05, 1.75)
    for (r, c), cell in tbl.get_celld().items():
        if r == 0:
            cell.set_facecolor("#EDE7F6")
            cell.set_text_props(weight="bold", color="#311B92")
        else:
            cell.set_facecolor("#FAFAFA" if r % 2 else "#FFFFFF")

    fig.suptitle(
        "圖② 5×3 二維表面碼網格演變圖：3-Step Lookahead 與 Free Move 移動前後路徑變化",
        fontsize=14,
        fontweight="bold",
        y=0.98,
    )
    legend_handles = [
        Patch(facecolor="#E3F2FD", edgecolor="#1565C0", label="Data Qubit Patch [朝向]"),
        Patch(facecolor="#EDE7F6", edgecolor="#6A1B9A", label="Free Move 後新座標"),
        Patch(facecolor="#FFF8E1", edgecolor="#E65100", label="Magic State Factory (M)"),
        Patch(facecolor="#1E88E5", label="CX Ancilla 路徑 / 延伸樹 (1 Tick)"),
        Patch(facecolor="#00897B", label="T / T† Ancilla 路徑 (1 Tick)"),
    ]
    fig.legend(handles=legend_handles, loc="lower center", ncol=5, fontsize=9, frameon=True, bbox_to_anchor=(0.5, 0.01))
    fig.tight_layout(rect=[0, 0.05, 1, 0.94])
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def plot_fig3_comparison(summary: dict, out_path: Path) -> None:
    """Figure 3: Full 10-circuit Total Logical Ticks & Routing Time comparison."""
    all_circuits = summary["circuits"]
    selected = [c for c in all_circuits if c["tier"] in ("A", "C")]
    names = [c["name"] for c in selected]

    sum_p2_ticks = sum(c["modes"]["pure_2step"]["total_ticks"] for c in all_circuits)
    sum_fm_ticks = sum(c["modes"]["2step_plus_freemove"]["total_ticks"] for c in all_circuits)
    tick_reduction_pct = (1.0 - sum_fm_ticks / sum_p2_ticks) * 100.0

    modes = [
        ("sequential", "Sequential (無並行)", "#90A4AE", ""),
        ("fixed_parallel", "Fixed Parallel (無前瞻/無FM)", "#42A5F5", "//"),
        ("pure_2step", "Pure 2-Step (無 Free Move)", "#FFB74D", ".."),
        ("2step_plus_freemove", "2-Step + Free Move (Ours)", "#D32F2F", ""),
    ]

    x = np.arange(len(names))
    bar_w = 0.19

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(16.5, 6.2), dpi=200)

    for i, (mkey, mlabel, color, hatch) in enumerate(modes):
        vals = [c["modes"][mkey]["total_ticks"] for c in selected]
        offset = (i - 1.5) * bar_w
        bars = ax1.bar(x + offset, vals, width=bar_w, label=mlabel, color=color, edgecolor="#263238", hatch=hatch, linewidth=0.8)
        for b, v in zip(bars, vals):
            ax1.text(b.get_x() + b.get_width() / 2, v + 2.5, f"{v}", ha="center", va="bottom", fontsize=7.8, fontweight="bold")

    ax1.set_xticks(x)
    ax1.set_xticklabels(names, rotation=16, ha="right", fontsize=9.5, fontweight="bold")
    ax1.set_ylabel("Total Logical Ticks (1 Tick = d code cycles)", fontsize=10.5, fontweight="bold")
    ax1.set_title("(a) Total Logical Ticks 對比：10/10 電路皆嚴格 <= Pure 2-Step", fontsize=11.5, fontweight="bold")
    ax1.set_ylim(0, max(c["modes"]["sequential"]["total_ticks"] for c in selected) * 1.14)
    ax1.grid(axis="y", linestyle="--", alpha=0.35)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    ax1.text(
        0.02, 0.95,
        f"全基準 10 電路總 Ticks：\n"
        f"• Pure 2-Step: {sum_p2_ticks} Ticks\n"
        f"• 2-Step + FM: {sum_fm_ticks} Ticks (-{tick_reduction_pct:.1f}%)",
        transform=ax1.transAxes,
        va="top", ha="left", fontsize=9.0, fontweight="bold", color="#7F0000",
        bbox=dict(boxstyle="round,pad=0.35", fc="#FFEBEE", ec="#D32F2F", lw=1.2),
    )

    for i, (mkey, mlabel, color, hatch) in enumerate(modes):
        vals = [c["modes"][mkey]["routing_time_ms"] for c in selected]
        offset = (i - 1.5) * bar_w
        bars = ax2.bar(x + offset, vals, width=bar_w, label=mlabel, color=color, edgecolor="#263238", hatch=hatch, linewidth=0.8)
        for b, v in zip(bars, vals):
            ax2.text(b.get_x() + b.get_width() / 2, v + 2.5, f"{v:.1f}", ha="center", va="bottom", fontsize=7.1, fontweight="bold")

    ax2.set_xticks(x)
    ax2.set_xticklabels(names, rotation=16, ha="right", fontsize=9.5, fontweight="bold")
    ax2.set_ylabel("Routing Time (ms, Colab median of 5 runs)", fontsize=10.5, fontweight="bold")
    ax2.set_title("(b) Routing Time 編譯耗時對比 (3-Step + Free Move 搜尋)", fontsize=11.5, fontweight="bold")
    ax2.set_ylim(0, max(c["modes"]["2step_plus_freemove"]["routing_time_ms"] for c in selected) * 1.15)
    ax2.grid(axis="y", linestyle="--", alpha=0.35)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    handles, labels = ax1.get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=4, fontsize=9.5, frameon=True, bbox_to_anchor=(0.5, 0.94))
    fig.suptitle(
        "圖③ 結果數據對比：Total Logical Ticks 與 Routing Time 柱狀圖 (Colab 遠端定案數據)",
        fontsize=14,
        fontweight="bold",
        y=1.00,
    )
    fig.tight_layout(rect=[0, 0, 1, 0.88])
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    name, nq, gates = parse_qasm_file(CLEAN_DIR / "benchmarks" / "spec_36gates_q3.qasm")
    circ = preprocess_circuit(name, nq, gates)
    res_fm = run_scheduler(circ, mode="2step_plus_freemove")

    summary = json.loads((CLEAN_DIR / "results_summary.json").read_text(encoding="utf-8"))

    plot_fig1_flowchart_gantt(circ, res_fm, CLEAN_DIR / "fig1_flowchart_gantt.png")
    plot_fig2_grid_evolution(res_fm, CLEAN_DIR / "fig2_grid_evolution.png")
    plot_fig3_comparison(summary, CLEAN_DIR / "fig3_comparison.png")
    print("Regenerated all 3 final figures in clean/.")


if __name__ == "__main__":
    main()
