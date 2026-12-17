import json
import numpy as np
import matplotlib.pyplot as plt
from pathlib import Path
from google.colab import files

PACK_DIR = Path("/content/verified_t_cycle_scan_pack")
summary = json.loads((PACK_DIR / "t_cycle_scan_summary_all.json").read_text(encoding="utf-8"))

plt.rcParams["axes.unicode_minus"] = False
fig, axes = plt.subplots(2, 2, figsize=(16, 11), dpi=150)
fig.suptitle("DeSCoT (13x11 Adder-n28) Strict 8-Rule Audited Trace Behavior Analysis", fontsize=15, fontweight="bold", y=0.98)

# --- Panel A: Total Ticks & T-Stall vs prep_ticks ---
ax1 = axes[0, 0]
colors = {5: "#1f77b4", 2: "#ff7f0e", 1: "#d62728"}
markers = {5: "o", 2: "s", 1: "^"}
for p in (5, 2, 1):
    rows = summary[f"pipes_{p}"]
    xs = [r["prep_ticks"] for r in rows]
    ys = [r["total_ticks"] for r in rows]
    stalls = [r["t_stall_ticks"] for r in rows]
    ax1.plot(xs, ys, marker=markers[p], lw=2.2, color=colors[p], label=f"Total Ticks (pipes={p})")
    ax1.plot(xs, stalls, marker=markers[p], lw=1.4, ls="--", alpha=0.7, color=colors[p], label=f"T-Stall Ticks (pipes={p})")

ax1.axvline(2, color="gray", ls=":", lw=1.2)
ax1.text(2.2, 185, "Knee Point (pipes=1)\nRouting -> Factory Bound", fontsize=9, color="#444444")
ax1.set_title("A. Total Latency & T-Factory Starvation vs. Cooldown (prep_ticks)", fontsize=11, fontweight="bold")
ax1.set_xlabel("T-Factory Cooldown (prep_ticks)")
ax1.set_ylabel("Ticks")
ax1.grid(True, alpha=0.3)
ax1.legend(fontsize=8.5, ncol=2, loc="upper left")

# --- Panel B: Starvation-Induced Rotation Thrashing & T-Path Detour ---
ax2 = axes[0, 1]
ax2_t = ax2.twinx()
for p in (5, 2, 1):
    rows = summary[f"pipes_{p}"]
    xs = [r["prep_ticks"] for r in rows]
    rots = [r["rotations"] for r in rows]
    ax2.plot(xs, rots, marker=markers[p], lw=2.2, color=colors[p], label=f"Rotations (pipes={p})")

    # 計算平均 T 走廊長度
    avg_t_lens = []
    for r in rows:
        tr = json.loads((PACK_DIR / f"traces_p{p}" / f"trace_p{p}_cd{r['prep_ticks']}.json").read_text(encoding="utf-8"))
        tl = [len(ev["path"]) - 1 for tk in tr["ticks"] for ev in tk["events"] if ev["kind"] in {"T", "TDG"}]
        avg_t_lens.append(sum(tl) / max(1, len(tl)))
    ax2_t.plot(xs, avg_t_lens, marker="x", lw=1.5, ls="--", color=colors[p], alpha=0.75, label=f"Avg T-Len (pipes={p})")

ax2.set_title("B. Starvation-Induced Rotation Thrashing & T-Path Detour", fontsize=11, fontweight="bold")
ax2.set_xlabel("T-Factory Cooldown (prep_ticks)")
ax2.set_ylabel("Total Rotations (3-tick each)")
ax2_t.set_ylabel("Avg T-Gate Corridor Steps")
ax2.grid(True, alpha=0.3)
lines1, labels1 = ax2.get_legend_handles_labels()
lines2, labels2 = ax2_t.get_legend_handles_labels()
ax2.legend(lines1 + lines2, labels1 + labels2, fontsize=8, ncol=2, loc="upper right")

# --- Panel C: Tick-by-Tick Concurrency Timeline (cd=10t across p=5, 2, 1) ---
ax3 = axes[1, 0]
cases_c = [(5, 10, "p=5, cd=10t (60t, Ideal)"), (2, 10, "p=2, cd=10t (72t, Moderate)"), (1, 10, "p=1, cd=10t (134t, Starved)")]
for idx, (p, cd, title_lbl) in enumerate(cases_c):
    tr = json.loads((PACK_DIR / f"traces_p{p}" / f"trace_p{p}_cd{cd}.json").read_text(encoding="utf-8"))
    tks = [r["tick"] for r in tr["ticks"][:-1]]
    cx_cnt = [sum(1 for ev in r["events"] if ev["kind"] == "CX") for r in tr["ticks"][:-1]]
    t_cnt = [sum(1 for ev in r["events"] if ev["kind"] in {"T", "TDG"}) for r in tr["ticks"][:-1]]
    rot_cnt = [sum(1 for ev in r["events"] if ev["kind"] == "ROTATE_START") for r in tr["ticks"][:-1]]
    offset = (2 - idx) * 10.5
    ax3.bar(tks, cx_cnt, bottom=offset, width=0.85, color="#2b5c8f", label="CX Start" if idx == 0 else "")
    ax3.bar(tks, t_cnt, bottom=np.array(cx_cnt) + offset, width=0.85, color="#e67e22", label="T/Tdg Start" if idx == 0 else "")
    ax3.bar(tks, rot_cnt, bottom=np.array(cx_cnt) + np.array(t_cnt) + offset, width=0.85, color="#27ae60", label="Rotate Start" if idx == 0 else "")
    ax3.text(1, offset + 7.8, title_lbl, fontsize=9.5, fontweight="bold", color="#222222")
    ax3.axhline(offset, color="#888888", lw=0.8)

ax3.set_title("C. Tick-by-Tick Gate Launch Timeline (prep_ticks=10t)", fontsize=11, fontweight="bold")
ax3.set_xlabel("Simulation Tick")
ax3.set_ylabel("Launched Ops per Tick (Stacked by Regime)")
ax3.set_yticks([])
ax3.set_xlim(-1, 136)
ax3.legend(loc="upper right", fontsize=8.5)

# --- Panel D: 13x11 Spatial Corridor & Buffer Occupancy Heatmap (p=1, cd=4t) ---
ax4 = axes[1, 1]
tr_hot = json.loads((PACK_DIR / "traces_p1" / "trace_p1_cd4.json").read_text(encoding="utf-8"))
heat = np.zeros((11, 13), dtype=int)
for rec in tr_hot["ticks"]:
    for ev in rec["events"]:
        k = ev["kind"]
        if k == "CX":
            for x, y in ev["path"][1:-1]:
                heat[y, x] += 2
        elif k in {"T", "TDG"}:
            for x, y in ev["path"][1:-1]:
                heat[y, x] += 1
        elif k == "ROTATE_START":
            bx, by = ev["buf"]
            heat[by, bx] += 3

im = ax4.imshow(heat, cmap="YlOrRd", aspect="auto")
cbar = plt.colorbar(im, ax=ax4, fraction=0.046, pad=0.04)
cbar.set_label("Locked Tile-Ticks")

# 標示 Magic Factories 與 Qubits 初始位置
magic_coords = [(0, 0), (12, 10), (12, 0), (0, 10), (6, 0), (6, 10), (0, 5), (12, 5)]
for mx, my in magic_coords:
    ax4.text(mx, my, "M", ha="center", va="center", color="blue", fontweight="bold", fontsize=10)
q_init = tr_hot["ticks"][0]["positions_before"]
for q_str, (qx, qy) in q_init.items():
    ax4.text(qx, qy, f"q{q_str}", ha="center", va="center", color="black", fontsize=6.8, fontweight="bold")

ax4.set_title("D. 13x11 Spatial Corridor & Rotation Buffer Heatmap (p=1, cd=4t)", fontsize=11, fontweight="bold")
ax4.set_xticks(range(13))
ax4.set_yticks(range(11))
ax4.set_xlabel("Grid X")
ax4.set_ylabel("Grid Y")

plt.tight_layout(rect=[0, 0, 1, 0.96])
out_png = Path("/content/trace_behavior_analysis.png")
plt.savefig(out_png, dpi=200)
plt.show()
files.download(str(out_png))
