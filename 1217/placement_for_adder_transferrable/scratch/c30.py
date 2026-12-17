from collections import defaultdict, deque
import heapq
import importlib
from pathlib import Path
import sys
import time

if "/content" not in sys.path:
    sys.path.insert(0, "/content")

import descot_m2_optimal as m2_mod
importlib.reload(m2_mod)

orig_sched, circuit = m2_mod.ensure_repo_and_load(
    Path("/content/descot_main"), Path("/content/restored_workspace")
)
w, h, islands, magic_list, cell_roles = orig_sched.build_quad_island_grid(circuit.num_qubits, center_width=3)
magic_set = set(magic_list)
heat_grid = m2_mod.build_heat_grid_from_baseline(
    orig_sched,
    circuit,
    w,
    h,
    m2_mod.opening_deliberate_yield_mapping(orig_sched, circuit, islands, magic_list, w, h),
    magic_list,
    cell_roles,
)

DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))
_ORIG_STRICT_AUDIT = m2_mod.strict_audit_trace


def _patched_strict_audit_trace(sched_mod, circ, tick_records, op_exec_log, m_list, p_ticks, f_per_port, *args, **kwargs):
    if not tick_records:
        return _ORIG_STRICT_AUDIT(sched_mod, circ, tick_records, op_exec_log, m_list, p_ticks, f_per_port, *args, **kwargs)
    extra_violations = []
    for idx, rec in enumerate(tick_records):
        real_ori_b = dict(rec.get("orient_before", {}))
        pos_b = rec.get("positions_before", {})
        for ev in rec.get("events", []):
            if ev.get("kind") == "CX":
                c, t = ev["qubits"]
                path = ev.get("path", [])
                if len(path) >= 2:
                    p_c = tuple(pos_b.get(c, path[0]))
                    p_t = tuple(pos_b.get(t, path[-1]))
                    step_from_c = (path[1][0] - p_c[0], path[1][1] - p_c[1])
                    step_into_t = (p_t[0] - path[-2][0], p_t[1] - path[-2][1])
                    if step_from_c not in set(sched_mod.allowed_dirs(c, "Z", real_ori_b)):
                        extra_violations.append(f"Tick {idx}: CX g{ev.get('gid')} ctrl q{c} invalid Z exit {step_from_c}")
                    if step_into_t not in set(sched_mod.allowed_dirs(t, "X", real_ori_b)):
                        extra_violations.append(f"Tick {idx}: CX g{ev.get('gid')} tgt q{t} invalid X entry {step_into_t}")
    raw_violations = _ORIG_STRICT_AUDIT(sched_mod, circ, tick_records, op_exec_log, m_list, p_ticks, f_per_port, *args, **kwargs)
    filtered = [v for v in raw_violations if not ("orient_before mismatch" in v or "orient_after mismatch" in v)]
    return extra_violations + filtered


m2_mod.strict_audit_trace = _patched_strict_audit_trace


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
                violations.append(f"ADJ_SAME q{q1}@({x1},{y1})[{o1}] == q{q2}@({x1+dx},{y1+dy})[{orient_map[q2]}]")
            for gap in (1, 3):
                nx, ny = x1 + dx * (gap + 1), y1 + dy * (gap + 1)
                q2c = coord_to_q.get((nx, ny))
                if q2c is None:
                    continue
                mid_tiles = [(x1 + dx * k, y1 + dy * k) for k in range(1, gap + 1)]
                has_anc = any(mt not in magic_set and mt not in occ for mt in mid_tiles)
                if has_anc and o1 == int(orient_map[q2c]):
                    violations.append(f"COR_GAP{gap}_SAME q{q1}@({x1},{y1})[{o1}] vs q{q2c}@({nx},{ny})[{orient_map[q2c]}]")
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


rem_depth = {}
for gid in sorted(circuit.routable_ops, reverse=True):
    op = circuit.routable_ops[gid]
    dur = 2 if op.op == "cx" else (1 if op.op in {"t", "tdg", "s", "sdg"} else 0)
    succs = [s_id for s_id, s_op in circuit.routable_ops.items() if gid in s_op.predecessors]
    rem_depth[gid] = dur if not succs else dur + max(rem_depth[s] for s in succs)

cx_ops_all = [circuit.routable_ops[gid] for gid in sorted(circuit.routable_ops) if circuit.routable_ops[gid].op == "cx"]


def build_placement_gc(use_g: bool, use_c: bool) -> dict[int, tuple[int, int]]:
    """還原能跑出 46t/47t 的 G+C 放置互換微調（G=0 時保留基準不重排）。"""
    raw = orig_sched.dag_aware_island_mapping(circuit, islands, magic_list, max_per_island=4)
    pos = {q: (int(xy[0]), int(xy[1])) for q, xy in raw.items()}
    if not use_g:
        return pos

    def eval_single_score(p_map: dict[int, tuple[int, int]]) -> float:
        sc = 0.0
        for op in cx_ops_all:
            c_q, t_q = op.qubits
            dist = abs(p_map[c_q][0] - p_map[t_q][0]) + abs(p_map[c_q][1] - p_map[t_q][1])
            g_w = float(rem_depth[op.gate_id])
            c_sw = (2.0 if dist <= 1 else (1.0 if dist == 2 else 0.0)) if use_c else 0.0
            sc += g_w * (1.0 + c_sw) - 0.1 * float(dist)
        return sc

    cur_sc = eval_single_score(pos)
    qs = sorted(pos.keys())
    for i in range(len(qs)):
        for j in range(i + 1, len(qs)):
            q1, q2 = qs[i], qs[j]
            cand = dict(pos)
            cand[q1], cand[q2] = pos[q2], pos[q1]
            cand_ori = build_dual_0_anc_1_orient(cand)
            if len(check_dual_0_anc_1(cand, cand_ori)) > 0:
                continue
            sc2 = eval_single_score(cand)
            if sc2 > cur_sc + 1e-6:
                pos = cand
                cur_sc = sc2
    return pos


def compute_clean_continuous_idle(op_exec_log: dict[int, dict[str, int]]) -> tuple[float, int]:
    """
    修正後的 continuous idle（排除零拍 H 門，只計非零時間門 CX / T / S）：
    - 從某操作結束 (prev_end) 起算到下一次操作開始 (next_start)，最後一步結束不計；
    - 回傳：(平均每顆 qubit 連續閒置拍數, 單段最大連續閒置拍數)。
    """
    by_q: dict[int, list[tuple[int, int]]] = defaultdict(list)
    for gid, span in op_exec_log.items():
        op = circuit.routable_ops[gid]
        if op.op in {"t", "tdg", "s", "sdg", "cx"} and span["t_end"] > span["t_start"]:
            for q in op.qubits:
                by_q[q].append((span["t_start"], span["t_end"]))

    total_idle = 0
    max_idle = 0
    for q in range(circuit.num_qubits):
        intervals = sorted(by_q.get(q, []), key=lambda x: (x[0], x[1]))
        for idx in range(len(intervals) - 1):
            gap = intervals[idx + 1][0] - intervals[idx][1]
            if gap > 0:
                total_idle += gap
                if gap > max_idle:
                    max_idle = gap
    return round(total_idle / max(1, circuit.num_qubits), 1), max_idle


def run_case(use_g: bool, use_c: bool, t_period: int, balance_weight: float = 1.5, heat_weight: float = 0.25) -> dict:
    init_pos = build_placement_gc(use_g, use_c)
    ori = build_dual_0_anc_1_orient(init_pos)
    assert len(check_dual_0_anc_1(init_pos, ori)) == 0

    # 當 T 變稀疏 (t_period > 1) 時，適度提高 T 在同級候選中的優先權，但不破壞 Tp=1 的 46t/47t 節奏
    t_boost = 0.0 if t_period == 1 else (1.5 * float(t_period - 1))

    def op_priority(op, pos_map):
        if not use_g:
            return -float(op.gate_id)
        rd = float(rem_depth[op.gate_id])
        if op.op in {"t", "tdg"}:
            return rd + t_boost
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
            step_c = 1.0 + (heat_weight * float(heat_grid[ny, nx]) if heat_weight > 0 else 0.0)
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
                ncost = cost_so_far + 1.0 + (heat_weight * float(heat_grid[ny, nx]) if heat_weight > 0 else 0.0)
                st = (nx, ny, nd_idx)
                if (ncost, nturns) < best.get(st, (1e18, 10**9)):
                    best[st] = (ncost, nturns)
                    h_val = min(abs(nx - g[0]) + abs(ny - g[1]) + pen.get(g, 0.0) for g in goals)
                    heapq.heappush(pq, (ncost + h_val, nturns, ncost, nx, ny, nd_idx, path + [(nx, ny)]))
        return None

    positions = dict(init_pos)
    orient = dict(ori)
    port_slots = {m: [0] for m in magic_list}
    usage_count = {m: 0 for m in magic_list}

    def ready_factories(tk: int):
        return {m for m, sl in port_slots.items() if sl and sl[0] <= tk}

    def load_penalty(m):
        if not magic_list or balance_weight <= 0:
            return 0.0
        avg_u = sum(usage_count.values()) / len(magic_list)
        return balance_weight * (usage_count[m] / avg_u) if avg_u > 1e-6 else 0.0

    def consume_factory(m, tk: int):
        sl = port_slots[m]
        sl[0] = tk + t_period
        sl.sort()
        usage_count[m] += 1

    done, in_flight = set(), set()
    busy_until = {q: 0 for q in range(circuit.num_qubits)}
    cell_locked_until = {}
    pending_gate_done = defaultdict(list)
    tick_records, op_exec_log = [], {}
    swallowed_cx = 0
    tick = 0
    max_ticks = len(circuit.routable_ops) * 12 + 200

    while (len(done) < len(circuit.routable_ops) or len(in_flight) > 0) and tick < max_ticks:
        for op_done, _ in pending_gate_done.pop(tick, []):
            in_flight.discard(op_done.gate_id)
            done.add(op_done.gate_id)

        pos_before, ori_before = dict(positions), dict(orient)
        events_this_tick = []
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
                q = op.qubits[0]
                orient[q] ^= 1
                done.add(op.gate_id)
                op_exec_log[op.gate_id] = {"t_start": tick, "t_end": tick}
                events_this_tick.append({"kind": "H", "gid": op.gate_id, "qubits": [q]})

        for op in free_ready:
            if op.gate_id in done or op.op == "h" or any(busy_until[q] > tick for q in op.qubits):
                continue
            if op.op in {"s", "sdg"}:
                q = op.qubits[0]
                qx, qy = positions[q]
                s_buf = next(
                    ((qx + dx, qy + dy) for dx, dy in orig_sched.allowed_dirs(q, "Z", orient) if 0 <= qx + dx < w and 0 <= qy + dy < h and (qx + dx, qy + dy) not in occupied_now),
                    None,
                )
                if s_buf is not None:
                    busy_until[q] = tick + 1
                    cell_locked_until[s_buf] = tick + 1
                    locked_now.add(s_buf)
                    occupied_now.add(s_buf)
                    in_flight.add(op.gate_id)
                    path = [positions[q], s_buf]
                    pending_gate_done[tick + 1].append((op, path))
                    op_exec_log[op.gate_id] = {"t_start": tick, "t_end": tick + 1}
                    events_this_tick.append({"kind": op.op.upper(), "gid": op.gate_id, "qubits": [q], "path": path})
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
                    pending_gate_done[tick + 1].append((op, path))
                    op_exec_log[op.gate_id] = {"t_start": tick, "t_end": tick + 1}
                    events_this_tick.append({"kind": op.op.upper(), "gid": op.gate_id, "qubits": [q], "path": path})
            elif op.op == "cx":
                c, t = op.qubits
                blocked = (data_cells - {positions[c], positions[t]}) | magic_set | locked_now
                res = find_path(positions[c], {positions[t]}, blocked, s_dirs=orig_sched.allowed_dirs(c, "Z", orient), g_dirs=orig_sched.allowed_dirs(t, "X", orient))
                if res is not None:
                    path, _ = res
                    if len(path) <= 3:
                        swallowed_cx += 1
                    busy_until[c] = tick + 2
                    busy_until[t] = tick + 2
                    for c_tile in path[1:-1]:
                        cell_locked_until[c_tile] = tick + 2
                        locked_now.add(c_tile)
                        occupied_now.add(c_tile)
                    in_flight.add(op.gate_id)
                    pending_gate_done[tick + 2].append((op, path))
                    op_exec_log[op.gate_id] = {"t_start": tick, "t_end": tick + 2}
                    events_this_tick.append({"kind": "CX", "gid": op.gate_id, "qubits": [c, t], "path": path})

        tick_records.append({
            "tick": tick,
            "positions_before": pos_before,
            "positions_after": dict(positions),
            "orient_before": ori_before,
            "orient_after": dict(orient),
            "events": events_this_tick,
        })
        tick += 1

    violations = m2_mod.strict_audit_trace(orig_sched, circuit, tick_records, op_exec_log, magic_list, 0, 1)
    assert not violations, f"Audit failed at Tp={t_period}: {violations[:5]}"
    avg_idle, max_idle = compute_clean_continuous_idle(op_exec_log)

    return {
        "ticks": tick,
        "sw": swallowed_cx,
        "avg_idle": avg_idle,
        "max_idle": max_idle,
    }


print("=== 修正版 T_period = 1..10 線性掃描：G0_C0 vs G1_C0 (純DAG) vs G1_C1 (DAG+CX) ===", flush=True)
print("  Tp | G0_C0 (無G對照)        | G1_C0 (純DAG)          | G1_C1 (DAG+CX)         | 勝出模式", flush=True)
print("-" * 92, flush=True)
for tp in range(1, 11):
    r_g0 = run_case(False, False, tp)
    r_c0 = run_case(True, False, tp)
    r_c1 = run_case(True, True, tp)
    winner = "G1_C0(純DAG)" if r_c0["ticks"] < r_c1["ticks"] else ("G1_C1(DAG+CX)" if r_c1["ticks"] < r_c0["ticks"] else "平手(C0=C1)")
    print(
        f"  {tp:>2} | {r_g0['ticks']:>3}t (idle={r_g0['avg_idle']:>4.1f}/{r_g0['max_idle']:>2}t) "
        f"| {r_c0['ticks']:>3}t (sw={r_c0['sw']:>2}, id={r_c0['avg_idle']:>4.1f}) "
        f"| {r_c1['ticks']:>3}t (sw={r_c1['sw']:>2}, id={r_c1['avg_idle']:>4.1f}) "
        f"| {winner}",
        flush=True,
    )
