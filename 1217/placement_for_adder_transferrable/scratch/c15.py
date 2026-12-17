import json
from pathlib import Path
from google.colab import files
import matplotlib.pyplot as plt
import numpy as np

TRACE_JSON = Path("/content/m2_optimal_pack/trace_p1_cd0_48t.json")
if not TRACE_JSON.exists():
    # 若尚未存成單檔，自動從 traces_p1/trace_p1_cd0.json 讀取
    TRACE_JSON = Path("/content/m2_optimal_pack/traces_p1/trace_p1_cd0.json")

trace = json.loads(TRACE_JSON.read_text(encoding="utf-8"))
ticks_map = {rec["tick"]: rec for rec in trace["ticks"]}
magic_coords = [(0, 0), (12, 10), (12, 0), (0, 10), (6, 0), (6, 10), (0, 5), (12, 5)]

key_ticks = [0, 5, 31, 46]
titles = {
    0: "Tick 0: Opening Wave (3 CX + 2 T + 6 Rotations)",
    5: "Tick 5: Dense Burst (2 CX + 7 T + 3 Rotations)",
    31: "Tick 31: Late-Mid Peak (2 CX + 7 T)",
    46: "Tick 46: Final Launch (CX 235 & Final CX 239)",
}

fig, axes = plt.subplots(2, 2, figsize=(16, 12), dpi=160)
fig.suptitle(
    f"M2 (p=1, cd=0t, total={trace['total_ticks']}t, step_moves={trace['step_moves']}, 0 Violations) Key Tick Verification",
    fontsize=14,
    fontweight="bold",
    y=0.98,
)

for ax, tk in zip(axes.flat, key_ticks):
    rec = ticks_map[tk]
    grid_bg = np.ones((11, 13, 3)) * 0.96

    # 標示 8 座 Magic Factory
    for mx, my in magic_coords:
        grid_bg[my, mx] = [0.80, 0.88, 1.0]
        ax.text(mx, my, "M", ha="center", va="center", color="#0b3d91", fontweight="bold", fontsize=10, zorder=5)

    # 畫出當拍發射的 CX / T 走廊與旋轉緩衝格
    cx_cnt, t_cnt, rot_cnt = 0, 0, 0
    for ev in rec["events"]:
        kind = ev["kind"]
        if kind == "CX":
            cx_cnt += 1
            pts = np.array(ev["path"])
            ax.plot(pts[:, 0], pts[:, 1], "-", color="#1f77b4", lw=2.3, alpha=0.85, zorder=3)
            ax.scatter(pts[1:-1, 0], pts[1:-1, 1], s=28, color="#1f77b4", alpha=0.65, zorder=4)
        elif kind in {"T", "TDG"}:
            t_cnt += 1
            pts = np.array(ev["path"])
            ax.plot(pts[:, 0], pts[:, 1], "--", color="#e67e22", lw=2.2, alpha=0.9, zorder=3)
            ax.scatter(pts[1:-1, 0], pts[1:-1, 1], s=26, marker="^", color="#e67e22", alpha=0.75, zorder=4)
        elif kind == "ROTATE_START":
            rot_cnt += 1
            bx, by = ev["buf"]
            rect = plt.Rectangle((bx - 0.42, by - 0.42), 0.84, 0.84, fill=True, facecolor="#b7f0c8", edgecolor="#1e8449", lw=1.8, zorder=2)
            ax.add_patch(rect)
            ax.text(bx, by, f"R{ev['qubit']}", ha="center", va="center", color="#145a32", fontsize=7.5, fontweight="bold", zorder=6)

    # 畫出 28 顆量子位與當前 orient (0/1)
    for q_str, (qx, qy) in rec["positions_before"].items():
        ori = rec["orient_before"][q_str]
        c_box = "#fff3cd" if ori == 1 else "#ffffff"
        c_edge = "#b7791f" if ori == 1 else "#333333"
        sq = plt.Rectangle((qx - 0.38, qy - 0.38), 0.76, 0.76, fill=True, facecolor=c_box, edgecolor=c_edge, lw=1.1, zorder=4)
        ax.add_patch(sq)
        ax.text(qx, qy, f"q{q_str}\n[{ori}]", ha="center", va="center", color="#111111", fontsize=6.4, fontweight="bold", zorder=6)

    ax.imshow(grid_bg, origin="upper", extent=(-0.5, 12.5, 10.5, -0.5))
    ax.set_title(f"{titles[tk]}  |  actual: CX={cx_cnt}, T={t_cnt}, Rot={rot_cnt}", fontsize=10.5, fontweight="bold")
    ax.set_xlim(-0.5, 12.5)
    ax.set_ylim(10.5, -0.5)
    ax.set_xticks(range(13))
    ax.set_yticks(range(11))
    ax.set_xlabel("Grid X")
    ax.set_ylabel("Grid Y")
    ax.grid(True, which="both", color="#cccccc", linestyle=":", lw=0.6, zorder=1)

plt.tight_layout(rect=[0, 0, 1, 0.95])
out_img = Path("/content/verify_48t_key_ticks.png")
plt.savefig(out_img, dpi=200)
plt.show()
files.download(str(out_img))
