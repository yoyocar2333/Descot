from collections import defaultdict
import importlib
import inspect
import json
from pathlib import Path
import shutil
import sys
from google.colab import files
import matplotlib.patches as patches
import matplotlib.pyplot as plt
import numpy as np

# 1. 載入純淨電路
pkg_dir = Path("/content/clean_pure/clean")
if str(pkg_dir) not in sys.path:
    sys.path.insert(0, str(pkg_dir))

import preprocessor
importlib.reload(preprocessor)

qasm_path = Path("/content/adder_n28_clifford_t.qasm")
raw_out = preprocessor.parse_qasm_file(str(qasm_path))
if isinstance(raw_out, preprocessor.PreprocessedCircuit):
    circuit = raw_out
elif isinstance(raw_out, tuple) and any(isinstance(x, preprocessor.PreprocessedCircuit) for x in raw_out):
    circuit = next(x for x in raw_out if isinstance(x, preprocessor.PreprocessedCircuit))
else:
    circuit = None
    for name, fn in inspect.getmembers(preprocessor, inspect.isfunction):
        if fn.__module__ != preprocessor.__name__ or name == "parse_qasm_file":
            continue
        for args in [(raw_out,), raw_out if isinstance(raw_out, tuple) else (), (qasm_path.stem, *raw_out) if isinstance(raw_out, tuple) else ()]:
            try:
                cand = fn(*args)
                if isinstance(cand, preprocessor.PreprocessedCircuit):
                    circuit = cand
                    break
            except Exception:
                pass
        if circuit is not None:
            break

assert isinstance(circuit, preprocessor.PreprocessedCircuit)
n_q = circuit.num_qubits
ops = circuit.routable_ops

# 2. 計算 DAG 拓撲層級 (ASAP level)、剩餘關鍵深度 (rem_depth)、後繼節點 (successors)
successors: dict[int, list[int]] = defaultdict(list)
asap_level: dict[int, int] = {}
for gid in sorted(ops):
    op = ops[gid]
    for p in op.predecessors:
        successors[p].append(gid)
    asap_level[gid] = 0 if not op.predecessors else 1 + max(asap_level[p] for p in op.predecessors)

rem_depth: dict[int, int] = {}
for gid in sorted(ops, reverse=True):
    op = ops[gid]
    dur = 2 if op.op == "cx" else (1 if op.op in {"t", "tdg", "s", "sdg"} else 0)
    succs = successors.get(gid, [])
    rem_depth[gid] = dur if not succs else dur + max(rem_depth[s] for s in succs)

# 3. 統計 Qubit 層級的 CX 對應關係、早期 (Pre-H) 邊界朝向需求、以及 T 閘密度
first_h_gid: dict[int, int] = {}
for gid in sorted(ops):
    if ops[gid].op == "h":
        first_h_gid.setdefault(ops[gid].qubits[0], gid)

cx_list = []
pair_stats = defaultdict(lambda: {"count": 0, "c_to_t": 0, "t_to_c": 0, "pre_h_count": 0, "weight_sum": 0.0, "gids": []})
qubit_stats = {
    q: {
        "qubit": q,
        "first_h_gid": first_h_gid.get(q, None),
        "first_h_level": asap_level[first_h_gid[q]] if q in first_h_gid else None,
        "t_gate_count": 0,
        "s_gate_count": 0,
        "h_gate_count": 0,
        "cx_as_ctrl": 0,
        "cx_as_targ": 0,
        "cx_partners": defaultdict(int),
        "early_cx_partners": [],
    }
    for q in range(n_q)
}

for gid in sorted(ops):
    op = ops[gid]
    if op.op == "h":
        qubit_stats[op.qubits[0]]["h_gate_count"] += 1
    elif op.op in {"t", "tdg"}:
        qubit_stats[op.qubits[0]]["t_gate_count"] += 1
    elif op.op in {"s", "sdg"}:
        qubit_stats[op.qubits[0]]["s_gate_count"] += 1
    elif op.op == "cx":
        c, t = op.qubits
        is_pre_h = (gid < first_h_gid.get(c, 10**9)) and (gid < first_h_gid.get(t, 10**9))
        w_val = float(rem_depth[gid])
        cx_rec = {
            "gid": gid,
            "level": asap_level[gid],
            "control_z": c,
            "target_x": t,
            "rem_depth": rem_depth[gid],
            "is_pre_h_initial_orient": is_pre_h,
            "predecessors": list(op.predecessors),
            "successors": list(successors.get(gid, [])),
        }
        cx_list.append(cx_rec)

        qubit_stats[c]["cx_as_ctrl"] += 1
        qubit_stats[t]["cx_as_targ"] += 1
        qubit_stats[c]["cx_partners"][t] += 1
        qubit_stats[t]["cx_partners"][c] += 1
        if is_pre_h:
            qubit_stats[c]["early_cx_partners"].append({"gid": gid, "role": "CTRL_Z", "partner": t})
            qubit_stats[t]["early_cx_partners"].append({"gid": gid, "role": "TARG_X", "partner": c})

        u, v = min(c, t), max(c, t)
        ps = pair_stats[(u, v)]
        ps["count"] += 1
        if c == u:
            ps["c_to_t"] += 1
        else:
            ps["t_to_c"] += 1
        if is_pre_h:
            ps["pre_h_count"] += 1
        ps["weight_sum"] += w_val
        ps["gids"].append(gid)

# 整理輸出目錄
out_dir = Path("/content/adder_n28_dag_pack")
shutil.rmtree(out_dir, ignore_errors=True)
out_dir.mkdir(parents=True, exist_ok=True)

# 4. 匯出結構化 JSON (adder_n28_dag_spec.json)
sorted_pairs = sorted(pair_stats.items(), key=lambda kv: (-kv[1]["pre_h_count"], -kv[1]["count"], -kv[1]["weight_sum"]))
dag_json = {
    "circuit_name": "adder_n28_clifford_t",
    "num_qubits": n_q,
    "total_routable_ops": len(ops),
    "gate_breakdown": {
        "cx": sum(1 for o in ops.values() if o.op == "cx"),
        "t_tdg": sum(1 for o in ops.values() if o.op in {"t", "tdg"}),
        "s_sdg": sum(1 for o in ops.values() if o.op in {"s", "sdg"}),
        "h": sum(1 for o in ops.values() if o.op == "h"),
    },
    "max_asap_level": max(asap_level.values()),
    "critical_path_weighted_depth": max(rem_depth.values()),
    "physical_placement_rules": {
        "board_shape": "13x11",
        "magic_factories": [(0, 0), (6, 0), (12, 0), (0, 5), (12, 5), (0, 10), (6, 10), (12, 10)],
        "checkerboard_parity": "0-anc-1 alternating orientation (O=0: Z-vert/X-horiz, O=1: Z-horiz/X-vert)",
        "cx_boundary_rule": "Control exits via Z boundary, Target enters via X boundary. Adjacent (d=1) or d=2 same-side aligned pairs achieve zero-detour CX when O(ctrl) != O(targ) along the connecting axis.",
        "reconfigurable_modes": [
            "Mode A: 2x2 Compact Quad Islands (dense local 0-ancilla pairs)",
            "Mode B: 6x5 Distributed Lattice (4-way open ports, d=2 aligned CX)",
            "Mode C: 8x(2x1) Elastic Pairs + Yellow 1-tick Move/Return Columns (x=2,4,8,10)",
        ],
    },
    "cx_weighted_edges": [
        {
            "q1": u,
            "q2": v,
            "total_cx": info["count"],
            "q1_ctrl_to_q2_targ": info["c_to_t"],
            "q2_ctrl_to_q1_targ": info["t_to_c"],
            "pre_h_cx_count": info["pre_h_count"],
            "critical_weight_sum": round(info["weight_sum"], 1),
            "gate_ids": info["gids"],
        }
        for (u, v), info in sorted_pairs
    ],
    "qubit_profiles": [
        {
            **{k: v for k, v in qubit_stats[q].items() if k != "cx_partners"},
            "cx_partners": dict(sorted(qubit_stats[q]["cx_partners"].items(), key=lambda x: -x[1])),
        }
        for q in range(n_q)
    ],
    "all_cx_operations_in_dag_order": cx_list,
    "full_dag_nodes": [
        {
            "gid": gid,
            "op": ops[gid].op,
            "qubits": list(ops[gid].qubits),
            "asap_level": asap_level[gid],
            "rem_depth": rem_depth[gid],
            "predecessors": list(ops[gid].predecessors),
            "successors": list(successors.get(gid, [])),
        }
        for gid in sorted(ops)
    ],
}
(out_dir / "adder_n28_dag_spec.json").write_text(json.dumps(dag_json, indent=2, ensure_ascii=False), encoding="utf-8")

# 5. 匯出專供貼給另一個 AI 的 Markdown 摘要與 CX 對應表 (adder_n28_dag_prompt_summary.md)
md_lines = [
    "# `adder_n28_clifford_t` 完整 DAG 與 CX 對應規格書（Placement 最佳化專用）",
    "",
    "## 1. 電路統計與物理規則摘要",
    f"- **邏輯位元數**: `{n_q}` (`q0` ~ `q27`) | **總可路由閘數**: `{len(ops)}` (`CX={dag_json['gate_breakdown']['cx']}`, `T/Tdg={dag_json['gate_breakdown']['t_tdg']}`, `S/Sdg={dag_json['gate_breakdown']['s_sdg']}`, `H={dag_json['gate_breakdown']['h']}`)",
    f"- **DAG 最大層級 (ASAP Levels)**: `0 .. {dag_json['max_asap_level']}` | **關鍵路徑加權深度**: `{dag_json['critical_path_weighted_depth']}`",
    "- **盤面與工廠**: `13×11` 網格，8 座 `M` 工廠位於 `(0,0), (6,0), (12,0), (0,5), (12,5), (0,10), (6,10), (12,10)`。",
    "- **方向與 `0 - anc - 1` 規則**:",
    "  - `O=0`（圓形）：`Z` 邊在上下（Control 出口 / T 門出口），`X` 邊在左右（Target 入口）。",
    "  - `O=1`（方形）：`Z` 邊在左右，`X` 邊在上下（每次執行 `H` 門會翻轉 `O ^= 1`）。",
    "  - 所有相鄰（`gap=0`）或隔空白走廊直視（`gap=1, 3`）的位元必須保持 `0 - anc - 1` 異色交錯。",
    "  - **高效率 `CX` 對齊條件**：在首次 `H` 門翻轉之前（`Pre-H` 階段），若 `CX(c, t)` 的兩端放置於相鄰格（或 `d=2` 同列／同行）且 `c` 的 `Z` 邊正對 `t` 的 `X` 邊，即可達成**零繞路 `0-ancilla` 直連**。",
    "",
    "## 2. Qubit-to-Qubit `CX` 互動對應總表（依早期 Pre-H 與總次數排序）",
    "| Qubit Pair `(u, v)` | 總 `CX` 次數 | `u→v` (`u`控`v`受) | `v→u` (`v`控`u`受) | 早期 `Pre-H` 次數 | 關鍵深度權重總和 | 閘門 ID 列表 |",
    "| :---: | :---: | :---: | :---: | :---: | :---: | :--- |",
]
for (u, v), info in sorted_pairs:
    md_lines.append(
        f"| `(q{u}, q{v})` | {info['count']} | {info['c_to_t']} | {info['t_to_c']} | **{info['pre_h_count']}** | {info['weight_sum']:.0f} | `{info['gids']}` |"
    )

md_lines.extend([
    "",
    "## 3. 各 Qubit 早期 (`Pre-H`) 方向性需求與 `T` 閘負載",
    "| Qubit | 首次 `H` 門 (`gid` / `level`) | `T/Tdg` 總數 | 早期 `Pre-H` 的 `CX` 角色與對象 | 全部 `CX` 互動夥伴 (次數) |",
    "| :---: | :---: | :---: | :--- | :--- |",
])
for q in range(n_q):
    qs_info = qubit_stats[q]
    fh = f"`g{qs_info['first_h_gid']}` (L{qs_info['first_h_level']})" if qs_info["first_h_gid"] is not None else "無 H 門"
    early_str = ", ".join(f"`g{e['gid']}`:{e['role']}↔`q{e['partner']}`" for e in qs_info["early_cx_partners"]) or "-"
    part_str = ", ".join(f"`q{p}`({cnt})" for p, cnt in sorted(qs_info["cx_partners"].items(), key=lambda x: -x[1]))
    md_lines.append(f"| `q{q}` | {fh} | {qs_info['t_gate_count']} | {early_str} | {part_str} |")

md_lines.extend([
    "",
    "## 4. 完整 `CX` 序列（依 DAG 拓撲順序與剩餘關鍵深度列出）",
    "| `gid` | ASAP Level | Control (`Z`出) | Target (`X`入) | `rem_depth` | `Pre-H` 初始朝向有效? | 直接前驅 `predecessors` |",
    "| :---: | :---: | :---: | :---: | :---: | :---: | :--- |",
])
for cx in cx_list:
    md_lines.append(
        f"| `g{cx['gid']}` | L{cx['level']} | `q{cx['control_z']}` | `q{cx['target_x']}` | {cx['rem_depth']} | {'YES' if cx['is_pre_h_initial_orient'] else 'no (after H)'} | `{cx['predecessors']}` |"
    )

(out_dir / "adder_n28_dag_prompt_summary.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")

# 6. 繪製高解析度雙圖組合：
#    左圖：28 Qubits CX 互動加權網路圖 + 早期 Pre-H 方向性有向邊 (紅箭頭=Pre-H Z->X, 藍線=全電路 CX 頻率, 節點大小/顏色=T 閘負載)
#    右圖：完整 DAG 拓撲流程圖 (X 軸 = Qubit 0..27 軌道, Y 軸 = ASAP Level 0..max_level, 顯示所有 CX 跨軌連線、T/S/H 門節點)
fig, (ax_net, ax_dag) = plt.subplots(1, 2, figsize=(20, 12), dpi=160, gridspec_kw={"width_ratios": [1.0, 1.35]})

# --- 左圖：Qubit CX 互動加權網路圖（依互動聚類分群環形/分層排列）---
angles = np.linspace(0, 2 * np.pi, n_q, endpoint=False)
# 依主要 CX 鏈順序排列圓環，讓相鄰頻繁互動的位元靠在一起
visited = []
adj_w = defaultdict(lambda: defaultdict(float))
for (u, v), info in sorted_pairs:
    adj_w[u][v] = info["weight_sum"] + 20.0 * info["pre_h_count"]
    adj_w[v][u] = info["weight_sum"] + 20.0 * info["pre_h_count"]
cur_q = 0
while len(visited) < n_q:
    visited.append(cur_q)
    nxts = [nb for nb in adj_w[cur_q] if nb not in visited]
    if nxts:
        cur_q = max(nxts, key=lambda nb: adj_w[cur_q][nb])
    else:
        rem = [q for q in range(n_q) if q not in visited]
        if rem:
            cur_q = rem[0]

pos_circle = {visited[i]: (np.cos(angles[i]), np.sin(angles[i])) for i in range(n_q)}

for (u, v), info in sorted_pairs:
    x0, y0 = pos_circle[u]
    x1, y1 = pos_circle[v]
    is_pre = info["pre_h_count"] > 0
    lw = 0.8 + 0.9 * info["count"]
    ax_net.plot(
        [x0, x1], [y0, y1],
        color="#e63946" if is_pre else "#8d99ae",
        linewidth=lw,
        alpha=0.82 if is_pre else 0.42,
        zorder=2 if is_pre else 1,
    )
    mx, my = (x0 + x1) * 0.5, (y0 + y1) * 0.5
    if info["count"] >= 2 or is_pre:
        lbl = f"{info['count']}x" + (f"({info['pre_h_count']}pre)" if is_pre else "")
        ax_net.text(mx, my, lbl, fontsize=6.5, color="#9b2226" if is_pre else "#495057", ha="center", va="center",
                    bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.75), zorder=3)

max_t = max(1, max(qubit_stats[q]["t_gate_count"] for q in range(n_q)))
for q in range(n_q):
    qx, qy = pos_circle[q]
    t_cnt = qubit_stats[q]["t_gate_count"]
    sz = 380 + 420 * (t_cnt / max_t)
    col = plt.cm.YlGnBu(0.35 + 0.6 * (t_cnt / max_t))
    ax_net.scatter([qx], [qy], s=sz, color=col, edgecolors="#1d3557", linewidth=1.4, zorder=4)
    ax_net.text(qx, qy + 0.015, f"q{q}", fontsize=8.0, fontweight="bold", color="#0b132b" if t_cnt / max_t < 0.55 else "white", ha="center", va="center", zorder=5)
    ax_net.text(qx, qy - 0.055, f"T:{t_cnt}", fontsize=6.2, color="#1d3557" if t_cnt / max_t < 0.55 else "#ffd166", ha="center", va="center", zorder=5)

ax_net.set_xlim(-1.22, 1.22)
ax_net.set_ylim(-1.22, 1.22)
ax_net.set_aspect("equal")
ax_net.axis("off")
ax_net.set_title(
    "A. Qubit-to-Qubit CX Interaction & T-Load Graph\n"
    "(Red Edge: Pre-H Initial-Orient CX | Gray Edge: Post-H CX | Node Size/Darkness: T-Gate Count)",
    fontsize=10.5,
    fontweight="bold",
    pad=10,
)

# --- 右圖：完整 DAG 軌道流程圖 (X = Qubit 0..27, Y = ASAP Level Top-Down) ---
max_lvl = max(asap_level.values())
ax_dag.set_xlim(-1, n_q)
ax_dag.set_ylim(max_lvl + 1.5, -1.5)
ax_dag.set_xticks(range(n_q))
ax_dag.set_xticklabels([f"q{q}" for q in range(n_q)], fontsize=7, rotation=45)
ax_dag.set_yticks(range(0, max_lvl + 1, 2))
ax_dag.tick_params(axis="y", labelsize=7.5)
ax_dag.grid(axis="x", color="#e9ecef", linestyle="-", linewidth=0.6, zorder=0)
ax_dag.grid(axis="y", color="#f1f3f5", linestyle=":", linewidth=0.6, zorder=0)

# 畫出每顆 qubit 第一次 H 門翻轉水平線標記
for q, h_gid in first_h_gid.items():
    lv = asap_level[h_gid]
    ax_dag.plot([q - 0.35, q + 0.35], [lv, lv], color="#7209b7", linewidth=2.2, zorder=3)

# 畫所有門節點與 CX 控制->目標有向箭頭
for gid in sorted(ops):
    op = ops[gid]
    lv = asap_level[gid]
    if op.op == "cx":
        c, t = op.qubits
        is_pre = (gid < first_h_gid.get(c, 10**9)) and (gid < first_h_gid.get(t, 10**9))
        col = "#e63946" if is_pre else "#457b9d"
        ax_dag.annotate(
            "",
            xy=(t, lv),
            xytext=(c, lv),
            arrowprops=dict(arrowstyle="-|>", color=col, lw=1.5 if is_pre else 1.1, mutation_scale=9, alpha=0.9),
            zorder=4,
        )
        ax_dag.scatter([c], [lv], s=26, color=col, zorder=5)
        ax_dag.scatter([t], [lv], s=32, facecolors="white", edgecolors=col, linewidth=1.4, zorder=5)
    elif op.op in {"t", "tdg"}:
        q = op.qubits[0]
        ax_dag.scatter([q], [lv], s=34, marker="s", color="#2a9d8f", zorder=5)
    elif op.op in {"s", "sdg"}:
        q = op.qubits[0]
        ax_dag.scatter([q], [lv], s=28, marker="D", color="#f4a261", zorder=5)
    elif op.op == "h":
        q = op.qubits[0]
        ax_dag.scatter([q], [lv], s=30, marker="^", color="#7209b7", zorder=5)

ax_dag.set_xlabel("Logical Qubits (q0 ~ q27)", fontsize=9, fontweight="bold")
ax_dag.set_ylabel("DAG Topological ASAP Level (0 = Start -> Bottom = End)", fontsize=9, fontweight="bold")
ax_dag.set_title(
    f"B. Complete Circuit DAG Flowchart ({len(ops)} Gates, {len(cx_list)} CXs, Levels 0..{max_lvl})\n"
    "(Red Arrow: Pre-H CX [Ctrl● -> Targ○] | Blue Arrow: Post-H CX | Green ■: T/Tdg | Purple ▲: H Orient Flip)",
    fontsize=10.5,
    fontweight="bold",
    pad=10,
)

plt.tight_layout()
fig_path = out_dir / "adder_n28_dag_flowchart.png"
fig.savefig(fig_path, dpi=160)
plt.show()
plt.close(fig)

zip_path = shutil.make_archive("/content/adder_n28_dag_for_placement_ai", "zip", out_dir)
print(f"[已產出完整 DAG 流程圖與 Placement AI 資料包] 下載檔案: {zip_path}")
print(f"  1) 完整 DAG 流程圖: {fig_path}")
print(f"  2) AI 專用摘要與 CX 對應表: {out_dir / 'adder_n28_dag_prompt_summary.md'}")
print(f"  3) 完整結構化 DAG JSON: {out_dir / 'adder_n28_dag_spec.json'}")
files.download(zip_path)
