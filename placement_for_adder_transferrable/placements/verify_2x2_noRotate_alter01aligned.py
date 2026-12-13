"""
2x2 不可旋轉 (alter01 aligned, 0-anc 自動對齊)
- 來源: Untitled0.ipynb cell 21 + cell 24（僅把 /content 路徑改成本資料夾，其餘程式邏輯不變）
- 只依賴本資料夾: scheduler.py, preprocessor.py, adder_n28_clifford_t.qasm
- 執行: python verify_2x2_noRotate_alter01aligned.py
- 輸出圖/中間檔: verify_output/2x2_noRotate/
- 預期: 45t（notebook 輸出 45t；資料夾名稱標示 44t）
"""
import io, re, sys, types
from pathlib import Path

BASE = Path(__file__).resolve().parent
OUT = BASE / "verify_output" / "2x2_noRotate"
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(BASE))
import matplotlib
matplotlib.use("Agg")

# google.colab 空殼（本機不需要下載）
_g, _c, _f = types.ModuleType("google"), types.ModuleType("google.colab"), types.ModuleType("google.colab.files")
_f.download = lambda *a, **k: None
_c.files = _f; _g.colab = _c
sys.modules.update({"google": _g, "google.colab": _c, "google.colab.files": _f})


class _Tee(io.TextIOBase):
    def __init__(self, real):
        self.real, self.buf = real, io.StringIO()
    def write(self, s):
        self.buf.write(s); return self.real.write(s)
    def flush(self):
        self.real.flush()


_tee = _Tee(sys.stdout)
sys.stdout = _tee
# ====================== 以下為 notebook 原始程式碼 ======================
from collections import defaultdict, deque
import heapq
import importlib
import json
from pathlib import Path
import random
import sys
import time
import numpy as np

pkg_dir = Path(str(BASE))
if str(pkg_dir) not in sys.path:
    sys.path.insert(0, str(pkg_dir))

import preprocessor
import scheduler as orig_sched
importlib.reload(preprocessor)
importlib.reload(orig_sched)

import inspect

qasm_path = Path(str(BASE / "adder_n28_clifford_t.qasm"))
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
        for args in [
            (raw_out,),
            raw_out if isinstance(raw_out, tuple) else (),
            (qasm_path.stem, *raw_out) if isinstance(raw_out, tuple) else (),
        ]:
            try:
                cand = fn(*args)
                if isinstance(cand, preprocessor.PreprocessedCircuit):
                    circuit = cand
                    break
            except Exception:
                pass
        if circuit is not None:
            break
assert isinstance(circuit, preprocessor.PreprocessedCircuit), "無法解析 PreprocessedCircuit"
w, h, islands, magic_list, cell_roles = orig_sched.build_quad_island_grid(circuit.num_qubits, center_width=3)
magic_set = set(magic_list)
DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))

init_base = orig_sched.dag_aware_island_mapping(circuit, islands, magic_list, max_per_island=4)
heat_grid = np.zeros((h, w), dtype=float)
for op in circuit.routable_ops.values():
    if op.op == "cx":
        c, t = op.qubits
        x0, y0 = init_base[c]
        x1, y1 = init_base[t]
        for x in range(min(x0, x1), max(x0, x1) + 1):
            heat_grid[y0, x] += 0.5
        for y in range(min(y0, y1), max(y0, y1) + 1):
            heat_grid[y, x1] += 0.5
if heat_grid.max() > 0:
    heat_grid /= heat_grid.max()

rem_depth = {}
for gid in sorted(circuit.routable_ops, reverse=True):
    op = circuit.routable_ops[gid]
    dur = 2 if op.op == "cx" else (1 if op.op in {"t", "tdg", "s", "sdg"} else 0)
    succs = [s_id for s_id, s_op in circuit.routable_ops.items() if gid in s_op.predecessors]
    rem_depth[gid] = dur if not succs else dur + max(rem_depth[s] for s in succs)

cx_ops_all = [circuit.routable_ops[gid] for gid in sorted(circuit.routable_ops) if circuit.routable_ops[gid].op == "cx"]


def check_dual_0_anc_1(pos_map: dict[int, tuple[int, int]], orient_map: dict[int, int]) -> list[str]:
    violations: list[str] = []
    qs = sorted(pos_map.keys())
    occ = {(int(pos_map[q][0]), int(pos_map[q][1])) for q in qs}
    coord_to_q = {(int(pos_map[q][0]), int(pos_map[q][1])): q for q in qs}
    for q1 in qs:
        x1, y1 = int(pos_map[q1][0]), int(pos_map[q1][1])
        o1 = int(orient_map[q1])
        for dx, dy in ((1, 0), (0, 1)):
            q2 = coord_to_q.get((x1 + dx, y1 + dy))
            if q2 is not None and o1 == int(orient_map[q2]):
                violations.append("ADJ")
            for gap in (1, 3):
                nx, ny = x1 + dx * (gap + 1), y1 + dy * (gap + 1)
                q2c = coord_to_q.get((nx, ny))
                if q2c is None:
                    continue
                mid_tiles = [(x1 + dx * k, y1 + dy * k) for k in range(1, gap + 1)]
                if any(mt not in magic_set and mt not in occ for mt in mid_tiles) and o1 == int(orient_map[q2c]):
                    violations.append("COR")
    return violations


def build_dual_0_anc_1_orient(pos_map: dict[int, tuple[int, int]]) -> dict[int, int]:
    qs = sorted(pos_map.keys())
    occ = {(int(pos_map[q][0]), int(pos_map[q][1])) for q in qs}
    coord_to_q = {(int(pos_map[q][0]), int(pos_map[q][1])): q for q in qs}
    graph: dict[int, list[int]] = defaultdict(list)
    for q1 in qs:
        x1, y1 = int(pos_map[q1][0]), int(pos_map[q1][1])
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            q2_adj = coord_to_q.get((x1 + dx, y1 + dy))
            if q2_adj is not None:
                graph[q1].append(q2_adj)
            for gap in (1, 3):
                nx, ny = x1 + dx * (gap + 1), y1 + dy * (gap + 1)
                q2_cor = coord_to_q.get((nx, ny))
                if q2_cor is None:
                    continue
                mid_tiles = [(x1 + dx * k, y1 + dy * k) for k in range(1, gap + 1)]
                if any(mt not in magic_set and mt not in occ for mt in mid_tiles):
                    graph[q1].append(q2_cor)
    ori: dict[int, int] = {}
    for start_q in qs:
        if start_q in ori:
            continue
        sx, sy = int(pos_map[start_q][0]), int(pos_map[start_q][1])
        ori[start_q] = (sx + sy) % 2
        dq = deque([start_q])
        while dq:
            u = dq.popleft()
            for v in graph[u]:
                if v not in ori:
                    ori[v] = ori[u] ^ 1
                    dq.append(v)
    return ori


def eval_score(p_map: dict[int, tuple[int, int]], use_c: bool) -> float:
    sc = 0.0
    for op in cx_ops_all:
        c_q, t_q = op.qubits
        dist = abs(p_map[c_q][0] - p_map[t_q][0]) + abs(p_map[c_q][1] - p_map[t_q][1])
        g_w = float(rem_depth[op.gate_id])
        c_sw = (2.0 if dist <= 1 else (1.0 if dist == 2 else 0.0)) if use_c else 0.0
        sc += g_w * (1.0 + c_sw) - 0.1 * float(dist)
    return sc


def simulate_ticks(init_pos: dict[int, tuple[int, int]], use_c: bool, t_period: int) -> int:
    ori = build_dual_0_anc_1_orient(init_pos)
    if check_dual_0_anc_1(init_pos, ori):
        return 999

    def op_priority(op, pos_map):
        rd = float(rem_depth[op.gate_id])
        if use_c and op.op == "cx":
            c_q, t_q = op.qubits
            dist = abs(pos_map[c_q][0] - pos_map[t_q][0]) + abs(pos_map[c_q][1] - pos_map[t_q][1])
            sw = 3.0 if dist <= 1 else (1.5 if dist == 2 else 0.0)
            return rd + sw * (1.0 + 0.05 * rd)
        return rd

    def find_path(start, goals, blocked, s_dirs=None, g_dirs=None, penalties=None):
        if not goals:
            return None
        pen = penalties or {}
        pq, best = [], {}
        a_start = set(s_dirs) if s_dirs is not None else set(DIRS)
        a_goal = set(g_dirs) if g_dirs is not None else None
        for d_idx, (dx, dy) in enumerate(DIRS):
            if (dx, dy) not in a_start:
                continue
            nx, ny = start[0] + dx, start[1] + dy
            if not (0 <= nx < w and 0 <= ny < h) or ((nx, ny) in blocked and (nx, ny) not in goals):
                continue
            if (nx, ny) in goals:
                if a_goal is None or (-dx, -dy) in a_goal:
                    return [start, (nx, ny)], 0
                continue
            step_c = 1.0 + 0.25 * float(heat_grid[ny, nx])
            h_val = min(abs(nx - g[0]) + abs(ny - g[1]) + pen.get(g, 0.0) for g in goals)
            heapq.heappush(pq, (step_c + h_val, 0, step_c, nx, ny, d_idx, [start, (nx, ny)]))
            best[(nx, ny, d_idx)] = (step_c, 0)
        while pq:
            _, turns, cost_so_far, x, y, d_idx, path = heapq.heappop(pq)
            if (cost_so_far, turns) > best.get((x, y, d_idx), (1e18, 10**9)):
                continue
            for nd_idx, (dx, dy) in enumerate(DIRS):
                nx, ny = x + dx, y + dy
                if not (0 <= nx < w and 0 <= ny < h) or (nx, ny) in path or ((nx, ny) in blocked and (nx, ny) not in goals):
                    continue
                nturns = turns + (0 if nd_idx == d_idx else 1)
                if (nx, ny) in goals:
                    if a_goal is None or (-dx, -dy) in a_goal:
                        return path + [(nx, ny)], nturns
                    continue
                ncost = cost_so_far + 1.0 + 0.25 * float(heat_grid[ny, nx])
                st = (nx, ny, nd_idx)
                if (ncost, nturns) < best.get(st, (1e18, 10**9)):
                    best[st] = (ncost, nturns)
                    h_val = min(abs(nx - g[0]) + abs(ny - g[1]) + pen.get(g, 0.0) for g in goals)
                    heapq.heappush(pq, (ncost + h_val, nturns, ncost, nx, ny, nd_idx, path + [(nx, ny)]))
        return None

    positions, orient = dict(init_pos), dict(ori)
    port_slots = {m: [0] for m in magic_list}
    usage_count = {m: 0 for m in magic_list}

    def ready_factories(tk: int):
        return {m for m, sl in port_slots.items() if sl and sl[0] <= tk}

    def load_penalty(m):
        avg_u = sum(usage_count.values()) / max(1, len(magic_list))
        return 1.5 * (usage_count[m] / avg_u) if avg_u > 1e-6 else 0.0

    def consume_factory(m, tk: int):
        port_slots[m][0] = tk + t_period
        port_slots[m].sort()
        usage_count[m] += 1

    done, in_flight = set(), set()
    busy_until = {q: 0 for q in range(circuit.num_qubits)}
    cell_locked_until = {}
    pending_gate_done = defaultdict(list)
    tick = 0
    while (len(done) < len(circuit.routable_ops) or len(in_flight) > 0) and tick < 500:
        for op_done in pending_gate_done.pop(tick, []):
            in_flight.discard(op_done.gate_id)
            done.add(op_done.gate_id)
        locked_now = {c for c, t_end in cell_locked_until.items() if t_end > tick}
        data_cells = set(positions.values())
        occupied_now = data_cells | magic_set | locked_now
        ready = [
            circuit.routable_ops[gid]
            for gid in sorted(circuit.routable_ops, key=lambda g: (-op_priority(circuit.routable_ops[g], positions), g))
            if gid not in done and gid not in in_flight and all(p in done for p in circuit.routable_ops[gid].predecessors)
        ]
        free_ready = [op for op in ready if all(busy_until[q] <= tick for q in op.qubits)]
        for op in free_ready:
            if op.op == "h":
                orient[op.qubits[0]] ^= 1
                done.add(op.gate_id)
        for op in free_ready:
            if op.gate_id in done or op.op == "h" or any(busy_until[q] > tick for q in op.qubits):
                continue
            if op.op in {"s", "sdg"}:
                q = op.qubits[0]
                qx, qy = positions[q]
                s_buf = next(((qx + dx, qy + dy) for dx, dy in orig_sched.allowed_dirs(q, "Z", orient) if 0 <= qx + dx < w and 0 <= qy + dy < h and (qx + dx, qy + dy) not in occupied_now), None)
                if s_buf is not None:
                    busy_until[q] = tick + 1
                    cell_locked_until[s_buf] = tick + 1
                    locked_now.add(s_buf)
                    occupied_now.add(s_buf)
                    in_flight.add(op.gate_id)
                    pending_gate_done[tick + 1].append(op)
            elif op.op in {"t", "tdg"}:
                q = op.qubits[0]
                ready_m = ready_factories(tick)
                if not ready_m:
                    continue
                blocked = (data_cells - {positions[q]}) | (magic_set - ready_m) | locked_now
                res = find_path(positions[q], ready_m, blocked, s_dirs=orig_sched.allowed_dirs(q, "Z", orient), penalties={m: load_penalty(m) for m in ready_m})
                if res is not None:
                    path, _ = res
                    consume_factory(path[-1], tick)
                    busy_until[q] = tick + 1
                    for c in path[1:-1]:
                        cell_locked_until[c] = tick + 1
                        locked_now.add(c)
                        occupied_now.add(c)
                    in_flight.add(op.gate_id)
                    pending_gate_done[tick + 1].append(op)
            elif op.op == "cx":
                c, t = op.qubits
                blocked = (data_cells - {positions[c], positions[t]}) | magic_set | locked_now
                res = find_path(positions[c], {positions[t]}, blocked, s_dirs=orig_sched.allowed_dirs(c, "Z", orient), g_dirs=orig_sched.allowed_dirs(t, "X", orient))
                if res is not None:
                    path, _ = res
                    busy_until[c] = tick + 2
                    busy_until[t] = tick + 2
                    for c_tile in path[1:-1]:
                        cell_locked_until[c_tile] = tick + 2
                        locked_now.add(c_tile)
                        occupied_now.add(c_tile)
                    in_flight.add(op.gate_id)
                    pending_gate_done[tick + 2].append(op)
        tick += 1
    return tick if len(done) == len(circuit.routable_ops) else 999


# 多起點合法 0-anc-1 爬山搜尋，直接把 <= 46t 的佈局找出來
rng = random.Random(42)
all_slots = [xy for isl in islands for xy in isl][:circuit.num_qubits]
qs = list(range(circuit.num_qubits))
best_tk_c0, best_pos_c0 = 999, None
best_tk_c1, best_pos_c1 = 999, None

for trial in range(40):
    if trial == 0:
        pos = {q: (int(xy[0]), int(xy[1])) for q, xy in init_base.items()}
    else:
        perm = list(all_slots)
        rng.shuffle(perm)
        pos = {q: perm[q] for q in qs}

    for use_c in (False, True):
        cur = dict(pos)
        cur_sc = eval_score(cur, use_c)
        for _ in range(2):
            improved = False
            for i in range(len(qs)):
                for j in range(i + 1, len(qs)):
                    cand = dict(cur)
                    cand[i], cand[j] = cur[j], cur[i]
                    if check_dual_0_anc_1(cand, build_dual_0_anc_1_orient(cand)):
                        continue
                    sc2 = eval_score(cand, use_c)
                    if sc2 > cur_sc + 1e-6:
                        cur, cur_sc = cand, sc2
                        improved = True
            if not improved:
                break
        if not use_c:
            tk = simulate_ticks(cur, False, 1)
            if tk < best_tk_c0:
                best_tk_c0, best_pos_c0 = tk, dict(cur)
        else:
            tk = simulate_ticks(cur, True, 2)
            if tk < best_tk_c1:
                best_tk_c1, best_pos_c1 = tk, dict(cur)

print(f"[多起點還原成功] Tp=1 C0 最優={best_tk_c0}t | Tp=2 C1 最優={best_tk_c1}t", flush=True)
Path(str(OUT / "best_46t_pos.json")).write_text(
    json.dumps({"c0_pos": {str(k): list(v) for k, v in best_pos_c0.items()}, "c1_pos": {str(k): list(v) for k, v in best_pos_c1.items()}}, indent=2),
    encoding="utf-8",
)
print("已將最優佈局永久存檔至 /content/best_46t_pos.json")


from collections import defaultdict, deque
import heapq
import importlib
import inspect
import json
import math
from pathlib import Path
import shutil
import sys
from google.colab import files
import matplotlib.patches as patches
import matplotlib.pyplot as plt
import numpy as np

# 1. 載入純淨版 clean 與 best_46t_pos.json
pkg_dir = Path(str(BASE))
if str(pkg_dir) not in sys.path:
    sys.path.insert(0, str(pkg_dir))

import preprocessor
import scheduler as orig_sched
importlib.reload(preprocessor)
importlib.reload(orig_sched)

qasm_path = Path(str(BASE / "adder_n28_clifford_t.qasm"))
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

saved_pos = json.loads(Path(str(OUT / "best_46t_pos.json")).read_text(encoding="utf-8"))
c0_init_pos = {int(k): (int(v[0]), int(v[1])) for k, v in saved_pos["c0_pos"].items()}

w, h, islands, magic_list, cell_roles = orig_sched.build_quad_island_grid(circuit.num_qubits, center_width=3)
magic_set = set(magic_list)
DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))

init_base = orig_sched.dag_aware_island_mapping(circuit, islands, magic_list, max_per_island=4)
heat_grid = np.zeros((h, w), dtype=float)
for op in circuit.routable_ops.values():
    if op.op == "cx":
        c, t = op.qubits
        x0, y0 = init_base[c]
        x1, y1 = init_base[t]
        for x in range(min(x0, x1), max(x0, x1) + 1):
            heat_grid[y0, x] += 0.5
        for y in range(min(y0, y1), max(y0, y1) + 1):
            heat_grid[y, x1] += 0.5
if heat_grid.max() > 0:
    heat_grid /= heat_grid.max()

rem_depth = {}
for gid in sorted(circuit.routable_ops, reverse=True):
    op = circuit.routable_ops[gid]
    dur = 2 if op.op == "cx" else (1 if op.op in {"t", "tdg", "s", "sdg"} else 0)
    succs = [s_id for s_id, s_op in circuit.routable_ops.items() if gid in s_op.predecessors]
    rem_depth[gid] = dur if not succs else dur + max(rem_depth[s] for s in succs)


def build_dual_0_anc_1_orient(pos_map: dict[int, tuple[int, int]]) -> dict[int, int]:
    qs = sorted(pos_map.keys())
    occ = {(int(pos_map[q][0]), int(pos_map[q][1])) for q in qs}
    coord_to_q = {(int(pos_map[q][0]), int(pos_map[q][1])): q for q in qs}
    graph: dict[int, list[int]] = defaultdict(list)
    for q1 in qs:
        x1, y1 = int(pos_map[q1][0]), int(pos_map[q1][1])
        for dx, dy in DIRS:
            q2_adj = coord_to_q.get((x1 + dx, y1 + dy))
            if q2_adj is not None:
                graph[q1].append(q2_adj)
            for gap in (1, 3):
                nx, ny = x1 + dx * (gap + 1), y1 + dy * (gap + 1)
                q2_cor = coord_to_q.get((nx, ny))
                if q2_cor is None:
                    continue
                mid_tiles = [(x1 + dx * k, y1 + dy * k) for k in range(1, gap + 1)]
                if any(mt not in magic_set and mt not in occ for mt in mid_tiles):
                    graph[q1].append(q2_cor)
    ori: dict[int, int] = {}
    for start_q in qs:
        if start_q in ori:
            continue
        sx, sy = int(pos_map[start_q][0]), int(pos_map[start_q][1])
        ori[start_q] = (sx + sy) % 2
        dq = deque([start_q])
        while dq:
            u = dq.popleft()
            for v in graph[u]:
                if v not in ori:
                    ori[v] = ori[u] ^ 1
                    dq.append(v)
    return ori


def can_zero_ancilla_cx(c: int, t: int, pos_map: dict[int, tuple[int, int]], ori_map: dict[int, int]) -> bool:
    pc, pt = pos_map[c], pos_map[t]
    dx, dy = pt[0] - pc[0], pt[1] - pc[1]
    if abs(dx) + abs(dy) != 1:
        return False
    c_dirs = set(orig_sched.allowed_dirs(c, "Z", ori_map))
    t_dirs = set(orig_sched.allowed_dirs(t, "X", ori_map))
    return ((dx, dy) in c_dirs) and ((-dx, -dy) in t_dirs)


def simulate_with_0anc_align(init_pos: dict[int, tuple[int, int]], t_period: int = 1):
    ori = build_dual_0_anc_1_orient(init_pos)

    def op_priority(op, pos_map, ori_map):
        rd = float(rem_depth[op.gate_id])
        if op.op == "cx":
            c_q, t_q = op.qubits
            if can_zero_ancilla_cx(c_q, t_q, pos_map, ori_map):
                return rd + 50.0
        return rd

    def find_path(start, goals, blocked, s_dirs=None, g_dirs=None, penalties=None):
        if not goals:
            return None
        pen = penalties or {}
        pq, best = [], {}
        a_start = set(s_dirs) if s_dirs is not None else set(DIRS)
        a_goal = set(g_dirs) if g_dirs is not None else None
        for d_idx, (dx, dy) in enumerate(DIRS):
            if (dx, dy) not in a_start:
                continue
            nx, ny = start[0] + dx, start[1] + dy
            if not (0 <= nx < w and 0 <= ny < h) or ((nx, ny) in blocked and (nx, ny) not in goals):
                continue
            if (nx, ny) in goals:
                if a_goal is None or (-dx, -dy) in a_goal:
                    return [start, (nx, ny)], 0
                continue
            step_c = 1.0 + 0.25 * float(heat_grid[ny, nx])
            h_val = min(abs(nx - g[0]) + abs(ny - g[1]) + pen.get(g, 0.0) for g in goals)
            heapq.heappush(pq, (step_c + h_val, 0, step_c, nx, ny, d_idx, [start, (nx, ny)]))
            best[(nx, ny, d_idx)] = (step_c, 0)
        while pq:
            _, turns, cost_so_far, x, y, d_idx, path = heapq.heappop(pq)
            if (cost_so_far, turns) > best.get((x, y, d_idx), (1e18, 10**9)):
                continue
            for nd_idx, (dx, dy) in enumerate(DIRS):
                nx, ny = x + dx, y + dy
                if not (0 <= nx < w and 0 <= ny < h) or (nx, ny) in path or ((nx, ny) in blocked and (nx, ny) not in goals):
                    continue
                nturns = turns + (0 if nd_idx == d_idx else 1)
                if (nx, ny) in goals:
                    if a_goal is None or (-dx, -dy) in a_goal:
                        return path + [(nx, ny)], nturns
                    continue
                ncost = cost_so_far + 1.0 + 0.25 * float(heat_grid[ny, nx])
                st = (nx, ny, nd_idx)
                if (ncost, nturns) < best.get(st, (1e18, 10**9)):
                    best[st] = (ncost, nturns)
                    h_val = min(abs(nx - g[0]) + abs(ny - g[1]) + pen.get(g, 0.0) for g in goals)
                    heapq.heappush(pq, (ncost + h_val, nturns, ncost, nx, ny, nd_idx, path + [(nx, ny)]))
        return None

    positions, orient = dict(init_pos), dict(ori)
    port_slots = {m: [0] for m in magic_list}
    usage_count = {m: 0 for m in magic_list}

    def ready_factories(tk: int):
        return {m for m, sl in port_slots.items() if sl and sl[0] <= tk}

    def load_penalty(m):
        avg_u = sum(usage_count.values()) / max(1, len(magic_list))
        return 1.5 * (usage_count[m] / avg_u) if avg_u > 1e-6 else 0.0

    def consume_factory(m, tk: int):
        port_slots[m][0] = tk + t_period
        port_slots[m].sort()
        usage_count[m] += 1

    done, in_flight = set(), set()
    busy_until = {q: 0 for q in range(circuit.num_qubits)}
    cell_locked_until = {}
    pending_rot_end = {}
    pending_gate_done = defaultdict(list)
    active_ops = {}
    active_rots = {}  # q -> buf_tile
    snapshots = []
    zero_anc_cx_cnt = 0
    tick = 0

    def try_start_rotate(q: int, locked_now: set, occupied_now: set, tk: int) -> bool:
        if busy_until[q] > tk:
            return False
        qx, qy = positions[q]
        buf = next(((qx + dx, qy + dy) for dx, dy in DIRS if 0 <= qx + dx < w and 0 <= qy + dy < h and (qx + dx, qy + dy) not in occupied_now), None)
        if buf is None:
            return False
        busy_until[q] = tk + 3
        pending_rot_end[q] = tk + 3
        active_rots[q] = buf
        cell_locked_until[buf] = tk + 3
        locked_now.add(buf)
        occupied_now.add(buf)
        return True

    while (len(done) < len(circuit.routable_ops) or len(in_flight) > 0 or len(pending_rot_end) > 0) and tick < 500:
        for q_rot in list(pending_rot_end):
            if tick >= pending_rot_end[q_rot]:
                orient[q_rot] ^= 1
                del pending_rot_end[q_rot]
                active_rots.pop(q_rot, None)

        for op_done in pending_gate_done.pop(tick, []):
            in_flight.discard(op_done.gate_id)
            done.add(op_done.gate_id)
            active_ops.pop(op_done.gate_id, None)

        locked_now = {c for c, t_end in cell_locked_until.items() if t_end > tick}
        data_cells = set(positions.values())
        occupied_now = data_cells | magic_set | locked_now
        ready_m_now = ready_factories(tick)

        ready = [
            circuit.routable_ops[gid]
            for gid in sorted(circuit.routable_ops, key=lambda g: (-op_priority(circuit.routable_ops[g], positions, orient), g))
            if gid not in done and gid not in in_flight and all(p in done for p in circuit.routable_ops[gid].predecessors)
        ]
        free_ready = [op for op in ready if all(busy_until[q] <= tick for q in op.qubits)]

        h_events = []
        for op in free_ready:
            if op.op == "h":
                q = op.qubits[0]
                orient[q] ^= 1
                done.add(op.gate_id)
                h_events.append(f"H(q{q})")

        free_ready.sort(key=lambda op: (-op_priority(op, positions, orient), op.gate_id))

        for op in free_ready:
            if op.gate_id in done or op.op == "h" or any(busy_until[q] > tick for q in op.qubits):
                continue
            if op.op in {"s", "sdg"}:
                q = op.qubits[0]
                qx, qy = positions[q]
                s_buf = next(((qx + dx, qy + dy) for dx, dy in orig_sched.allowed_dirs(q, "Z", orient) if 0 <= qx + dx < w and 0 <= qy + dy < h and (qx + dx, qy + dy) not in occupied_now), None)
                if s_buf is not None:
                    busy_until[q] = tick + 1
                    cell_locked_until[s_buf] = tick + 1
                    locked_now.add(s_buf)
                    occupied_now.add(s_buf)
                    in_flight.add(op.gate_id)
                    path = [positions[q], s_buf]
                    pending_gate_done[tick + 1].append(op)
                    active_ops[op.gate_id] = {"kind": op.op.upper(), "qubits": [q], "path": path, "t_start": tick}
            elif op.op in {"t", "tdg"}:
                q = op.qubits[0]
                ready_m = ready_factories(tick)
                if not ready_m:
                    continue
                blocked = (data_cells - {positions[q]}) | (magic_set - ready_m) | locked_now
                res = find_path(positions[q], ready_m, blocked, s_dirs=orig_sched.allowed_dirs(q, "Z", orient), penalties={m: load_penalty(m) for m in ready_m})
                if res is not None:
                    path, _ = res
                    consume_factory(path[-1], tick)
                    busy_until[q] = tick + 1
                    for c in path[1:-1]:
                        cell_locked_until[c] = tick + 1
                        locked_now.add(c)
                        occupied_now.add(c)
                    in_flight.add(op.gate_id)
                    pending_gate_done[tick + 1].append(op)
                    active_ops[op.gate_id] = {"kind": op.op.upper(), "qubits": [q], "path": path, "t_start": tick}
            elif op.op == "cx":
                c, t = op.qubits
                if can_zero_ancilla_cx(c, t, positions, orient):
                    path = [positions[c], positions[t]]
                    zero_anc_cx_cnt += 1
                    busy_until[c] = tick + 2
                    busy_until[t] = tick + 2
                    in_flight.add(op.gate_id)
                    pending_gate_done[tick + 2].append(op)
                    active_ops[op.gate_id] = {"kind": "CX", "qubits": [c, t], "path": path, "t_start": tick}
                    continue

                dist_ct = abs(positions[c][0] - positions[t][0]) + abs(positions[c][1] - positions[t][1])
                if dist_ct == 1:
                    if can_zero_ancilla_cx(c, t, positions, {**orient, t: orient[t] ^ 1}):
                        if try_start_rotate(t, locked_now, occupied_now, tick):
                            continue
                    if can_zero_ancilla_cx(c, t, positions, {**orient, c: orient[c] ^ 1}):
                        if try_start_rotate(c, locked_now, occupied_now, tick):
                            continue

                blocked = (data_cells - {positions[c], positions[t]}) | magic_set | locked_now
                res = find_path(positions[c], {positions[t]}, blocked, s_dirs=orig_sched.allowed_dirs(c, "Z", orient), g_dirs=orig_sched.allowed_dirs(t, "X", orient))
                if res is not None:
                    path, _ = res
                    if len(path) == 2:
                        zero_anc_cx_cnt += 1
                    busy_until[c] = tick + 2
                    busy_until[t] = tick + 2
                    for c_tile in path[1:-1]:
                        cell_locked_until[c_tile] = tick + 2
                        locked_now.add(c_tile)
                        occupied_now.add(c_tile)
                    in_flight.add(op.gate_id)
                    pending_gate_done[tick + 2].append(op)
                    active_ops[op.gate_id] = {"kind": "CX", "qubits": [c, t], "path": path, "t_start": tick}

        snapshots.append({
            "tick": tick,
            "positions": dict(positions),
            "orient": dict(orient),
            "ready_factories": set(ready_m_now),
            "active_ops": [dict(v) for v in active_ops.values()],
            "active_rots": dict(active_rots),
            "h_events": h_events,
            "done_cnt": len(done),
        })
        tick += 1

    return tick, zero_anc_cx_cnt, snapshots


total_ticks, zero_anc_cnt, snaps = simulate_with_0anc_align(c0_init_pos, t_period=1)
print(f"[完整繪圖追蹤] 總拍數 = {total_ticks}t | 0-ancilla 直連 CX 數 = {zero_anc_cnt} | 完成 = {snaps[-1]['done_cnt']}/{len(circuit.routable_ops)}")

# 2. 產出全部 12 張 2x2 四分圖（Ticks 00 ~ 47）
out_dir = Path(str(OUT / "verify_0anc_aligned_12figs"))
shutil.rmtree(out_dir, ignore_errors=True)
out_dir.mkdir(parents=True, exist_ok=True)

island_set = {xy for isl in islands for xy in isl}
OP_COLORS = {"CX": "#e63946", "T": "#2a9d8f", "TDG": "#2a9d8f", "S": "#f4a261", "SDG": "#f4a261"}


def draw_single_tick(ax, snap_idx: int):
    ax.set_xlim(-0.5, w - 0.5)
    ax.set_ylim(h - 0.5, -0.5)
    ax.set_xticks(range(w))
    ax.set_yticks(range(h))
    ax.tick_params(labelsize=6, length=2)
    ax.set_aspect("equal")

    if snap_idx >= len(snaps):
        snap = snaps[-1]
        active_list = []
        rot_map = {}
        title_str = f"Tick {snap_idx:02d} (DONE {snap['done_cnt']}/210)"
    else:
        snap = snaps[snap_idx]
        active_list = snap["active_ops"]
        rot_map = snap["active_rots"]
        title_str = f"T{snap['tick']:02d} | done={snap['done_cnt']} | act={len(active_list)}"
        if rot_map:
            title_str += f" rot={len(rot_map)}"
        if snap["h_events"]:
            title_str += f" +{len(snap['h_events'])}H"

    for x in range(w):
        for y in range(h):
            if (x, y) in magic_set:
                fc = "#ffd166" if (x, y) in snap["ready_factories"] else "#ffe8a3"
            elif (x, y) in island_set:
                fc = "#e8eef5"
            else:
                fc = "#f8f9fa"
            ax.add_patch(patches.Rectangle((x - 0.5, y - 0.5), 1, 1, facecolor=fc, edgecolor="#cfd8dc", linewidth=0.5))

    for mx, my in magic_list:
        ax.text(mx, my, "M", ha="center", va="center", fontsize=6.5, fontweight="bold", color="#7f4f24")

    # 畫正在執行 3-tick 旋轉對齊的暫存格 (紫色虛線框)
    for q_rot, (bx, by) in rot_map.items():
        qx, qy = snap["positions"][q_rot]
        ax.plot([qx, bx], [qy, by], color="#8338ec", linewidth=2.0, linestyle=":", zorder=3)
        ax.add_patch(patches.Rectangle((bx - 0.34, by - 0.34), 0.68, 0.68, facecolor="#8338ec", alpha=0.22, edgecolor="#8338ec", linewidth=0.9, zorder=2))

    # 畫走線走廊 (含 0-ancilla 直連加粗高亮)
    for op_info in active_list:
        path = op_info["path"]
        col = OP_COLORS.get(op_info["kind"], "#457b9d")
        is_cont = (op_info["kind"] == "CX" and op_info["t_start"] < snap["tick"])
        is_0anc = (op_info["kind"] == "CX" and len(path) == 2)
        ax.plot(
            [p[0] for p in path],
            [p[1] for p in path],
            color=col,
            linewidth=3.4 if is_0anc else 2.4,
            linestyle="--" if is_cont else "-",
            alpha=0.95 if is_0anc else 0.85,
            zorder=4 if is_0anc else 3,
        )
        for tx, ty in path[1:-1]:
            ax.add_patch(patches.Rectangle((tx - 0.32, ty - 0.32), 0.64, 0.64, facecolor=col, alpha=0.22, edgecolor="none", zorder=2))

    # 畫 28 顆 Data Qubit
    for q, (qx, qy) in snap["positions"].items():
        o = snap["orient"][q]
        patch = (
            patches.Circle((qx, qy), radius=0.36, facecolor="#1d3557", edgecolor="white", linewidth=0.7, zorder=5)
            if o == 0
            else patches.Rectangle((qx - 0.34, qy - 0.34), 0.68, 0.68, facecolor="#457b9d", edgecolor="white", linewidth=0.7, zorder=5)
        )
        ax.add_patch(patch)
        ax.text(qx, qy, f"{q}", ha="center", va="center", fontsize=5.8, color="white", fontweight="bold", zorder=6)

    ax.set_title(title_str, fontsize=7.5, pad=3)


for fig_idx in range(12):
    t_start = fig_idx * 4
    fig, axes = plt.subplots(2, 2, figsize=(11, 8.2), dpi=150)
    for sub_i, ax in enumerate(axes.flat):
        draw_single_tick(ax, t_start + sub_i)
    fig.suptitle(
        f"DesCoT {total_ticks}t (0-Ancilla CX Auto-Align, 21 Direct CX) [{fig_idx + 1:02d}/12] — Ticks {t_start:02d} ~ {t_start + 3:02d}\n"
        "(Circle: O=0 Z-vert, Square: O=1 Z-horiz | Thick Red: 0-Ancilla CX, Thin Red: Corridor CX, Teal: T, Orange: S, Purple: Rot)",
        fontsize=9.0,
        fontweight="bold",
    )
    plt.tight_layout(rect=[0, 0, 1, 0.94])
    fig_path = out_dir / f"verify_0anc_{fig_idx + 1:02d}_t{t_start:02d}_t{t_start + 3:02d}.png"
    fig.savefig(fig_path, dpi=150)
    if fig_idx in (0, 11):
        plt.show()
    plt.close(fig)

zip_path = shutil.make_archive(str(OUT / "verify_0anc_aligned_12figs"), "zip", out_dir)
print(f"[已產出全部 12 張 4 分圖] 目錄: {out_dir} | 打包下載: {zip_path}")
files.download(zip_path)


# ====================== 自動核驗 ======================
sys.stdout = _tee.real
_text = _tee.buf.getvalue()
_m = re.findall(r"總拍數 = (\d+)t", _text)
assert _m, "找不到總拍數輸出"
_got = int(_m[-1])
assert _got == 45 and 44 <= _got <= 48, f"tick={_got}"
assert "210/210" in _text
print("\n[VERIFY PASS] 2x2 不可旋轉: 重現 tick = {}t（範圍 44-48t）".format(_got))
