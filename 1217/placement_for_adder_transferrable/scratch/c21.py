from collections import defaultdict, deque
import heapq
import importlib
import json
from pathlib import Path
import random
import sys
import time
import numpy as np

pkg_dir = Path("/content/clean_pure/clean")
if str(pkg_dir) not in sys.path:
    sys.path.insert(0, str(pkg_dir))

import preprocessor
import scheduler as orig_sched
importlib.reload(preprocessor)
importlib.reload(orig_sched)

import inspect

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
Path("/content/best_46t_pos.json").write_text(
    json.dumps({"c0_pos": {str(k): list(v) for k, v in best_pos_c0.items()}, "c1_pos": {str(k): list(v) for k, v in best_pos_c1.items()}}, indent=2),
    encoding="utf-8",
)
print("已將最優佈局永久存檔至 /content/best_46t_pos.json")
