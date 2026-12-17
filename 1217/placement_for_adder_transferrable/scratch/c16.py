import json
from pathlib import Path
import shutil
from google.colab import files
import matplotlib.pyplot as plt
import numpy as np

TRACE_JSON = Path("/content/m2_optimal_pack/trace_p1_cd0_48t.json")
if not TRACE_JSON.exists():
    TRACE_JSON = Path("/content/m2_optimal_pack/traces_p1/trace_p1_cd0.json")

trace = json.loads(TRACE_JSON.read_text(encoding="utf-8"))
ticks_map = {rec["tick"]: rec for rec in trace["ticks"]}
magic_coords = [(0, 0), (12, 10), (12, 0), (0, 10), (6, 0), (6, 10), (0, 5), (12, 5)]

# 預先彙整每一拍 tk 時，哪些 >1 tick 的操作正在「新啟動」或「延續中」
# CX 耗時 2 拍：在 tk 啟動 (step 1/2)，在 tk+1 仍鎖定走廊 (step 2/2)
# ROTATE 耗時 3 拍：在 tk 啟動 (step 1/3)，在 tk+1 (step 2/3)、tk+2 (step 3/3) 鎖定緩衝格
active_cx_by_tick: dict[int, list[dict]] = {tk: [] for tk in range(48)}
active_rot_by_tick: dict[int, list[dict]] = {tk: [] for tk in range(48)}

for tk, rec in ticks_map.items():
    if tk >= 48:
        continue
    for ev in rec["events"]:
        if ev["kind"] == "CX":
            for step_i in range(2):
                cur_t = tk + step_i
                if cur_t < 48:
                    active_cx_by_tick[cur_t].append({
                        "gid": ev["gid"],
                        "qubits": ev["qubits"],
                        "path": ev["path"],
                        "step": step_i + 1,
                        "dur": 2,
                        "is_new": (step_i == 0),
                    })
        elif ev["kind"] == "ROTATE_START":
            for step_i in range(3):
                cur_t = tk + step_i
                if cur_t < 48:
                    active_rot_by_tick[cur_t].append({
                        "qubit": ev["qubit"],
                        "buf": ev["buf"],
                        "step": step_i + 1,
                        "dur": 3,
                        "is_new": (step_i == 0),
                    })

out_dir = Path("/content/m2_48t_12_sheets_sustained")
shutil.rmtree(out_dir, ignore_errors=True)
out_dir.mkdir(parents=True, exist_ok=True)

for sheet_idx in range(12):
    t_start = sheet_idx * 4
    t_list = [t_start + i for i in range(4)]

    fig, axes = plt.subplots(2, 2, figsize=(16, 12), dpi=150)
    fig.suptitle(
        f"M2 (p=1, cd=0t, 48t, 0 Violations) Sustained Multi-Tick View — Sheet {sheet_idx + 1}/12 (Ticks {t_list[0]}..{t_list[-1]})",
        fontsize=13.8,
        fontweight="bold",
        y=0.98,
    )

    for ax, tk in zip(axes.flat, t_list):
        rec = ticks_map.get(tk)
        grid_bg = np.ones((11, 13, 3)) * 0.96

        for mx, my in magic_coords:
            grid_bg[my, mx] = [0.80, 0.88, 1.0]
            ax.text(mx, my, "M", ha="center", va="center", color="#0b3d91", fontweight="bold", fontsize=10, zorder=5)

        new_cx, hold_cx, new_t, new_rot, hold_rot = 0, 0, 0, 0, 0

        # 1. 畫出所有正在進行中的 CX（包含新啟動 1/2 與延續鎖定 2/2）
        for cx_item in active_cx_by_tick.get(tk, []):
            pts = np.array(cx_item["path"])
            if cx_item["is_new"]:
                new_cx += 1
                ax.plot(pts[:, 0], pts[:, 1], "-", color="#1f77b4", lw=2.4, alpha=0.90, zorder=3)
                ax.scatter(pts[1:-1, 0], pts[1:-1, 1], s=26, color="#1f77b4", alpha=0.70, zorder=4)
            else:
                hold_cx += 1
                # 延續第 2 拍：半透明虛線保留走廊佔用痕跡，避免誤以為消失
                ax.plot(pts[:, 0], pts[:, 1], ":", color="#5dade2", lw=2.2, alpha=0.85, zorder=2.5)
                for cx_x, cx_y in pts[1:-1]:
                    hold_sq = plt.Rectangle(
                        (cx_x - 0.34, cx_y - 0.34), 0.68, 0.68,
                        fill=True, facecolor="#d6eaf8", edgecolor="#5dade2", lw=0.9, alpha=0.65, zorder=1.8
                    )
                    ax.add_patch(hold_sq)

        # 2. 畫出所有正在進行中的 ROTATE（1/3 新啟動, 2/3, 3/3 延續鎖定緩衝格）
        for rot_item in active_rot_by_tick.get(tk, []):
            bx, by = rot_item["buf"]
            st_num = rot_item["step"]
            if rot_item["is_new"]:
                new_rot += 1
                fc, ec, alpha_v = "#a9dfbf", "#1e8449", 0.92
            else:
                hold_rot += 1
                fc, ec, alpha_v = "#e8f8f5", "#27ae60", 0.80
            rect = plt.Rectangle(
                (bx - 0.42, by - 0.42), 0.84, 0.84,
                fill=True, facecolor=fc, edgecolor=ec, linestyle="-" if rot_item["is_new"] else "--",
                lw=1.7, alpha=alpha_v, zorder=2.2
            )
            ax.add_patch(rect)
            ax.text(
                bx, by, f"R{rot_item['qubit']}\n({st_num}/3)",
                ha="center", va="center", color="#145a32", fontsize=6.5, fontweight="bold", zorder=6
            )

        # 3. 畫出當拍 T / Tdg ancilla 路徑
        if rec is not None:
            for ev in rec["events"]:
                if ev["kind"] in {"T", "TDG"}:
                    new_t += 1
                    pts = np.array(ev["path"])
                    ax.plot(pts[:, 0], pts[:, 1], "--", color="#e67e22", lw=2.0, alpha=0.88, zorder=3.2)
                    ax.scatter(pts[1:-1, 0], pts[1:-1, 1], s=22, marker="^", color="#e67e22", alpha=0.72, zorder=4)

            for q_str, (qx, qy) in rec["positions_before"].items():
                ori = rec["orient_before"][q_str]
                c_box = "#fff3cd" if ori == 1 else "#ffffff"
                c_edge = "#b7791f" if ori == 1 else "#333333"
                sq = plt.Rectangle(
                    (qx - 0.38, qy - 0.38), 0.76, 0.76,
                    fill=True, facecolor=c_box, edgecolor=c_edge, lw=1.1, zorder=4
                )
                ax.add_patch(sq)
                ax.text(qx, qy, f"q{q_str}\n[{ori}]", ha="center", va="center", color="#111111", fontsize=6.3, fontweight="bold", zorder=6)

        ax.imshow(grid_bg, origin="upper", extent=(-0.5, 12.5, 10.5, -0.5))
        ax.set_title(
            f"Tick {tk:02d} | CX:{new_cx}new+{hold_cx}hold | T:{new_t} | Rot:{new_rot}new+{hold_rot}hold",
            fontsize=9.8, fontweight="bold"
        )
        ax.set_xlim(-0.5, 12.5)
        ax.set_ylim(10.5, -0.5)
        ax.set_xticks(range(13))
        ax.set_yticks(range(11))
        ax.set_xlabel("Grid X")
        ax.set_ylabel("Grid Y")
        ax.grid(True, which="both", color="#cccccc", linestyle=":", lw=0.6, zorder=1)

    plt.tight_layout(rect=[0, 0, 1, 0.95])
    sheet_path = out_dir / f"sheet_{sheet_idx + 1:02d}_ticks_{t_list[0]:02d}_{t_list[-1]:02d}_sustained.png"
    plt.savefig(sheet_path, dpi=150)
    plt.close(fig)

zip_file = shutil.make_archive("/content/m2_48t_12_sheets_sustained", "zip", str(out_dir))
print(f"已產生含跨拍延續狀態的 12 張圖並打包：{zip_file}", flush=True)
files.download(zip_file)
