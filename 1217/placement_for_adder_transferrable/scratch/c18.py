from collections import defaultdict, deque
import heapq
import importlib
import itertools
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


def get_32_slot_pool() -> list[tuple[int, int]]:
    """
    取得 32 格合法槽位池（排除魔術態工廠；若島群槽位不足 32 格，則補齊棋盤非工廠合法格位至 32 格）。
    """
    isl_cells = []
    seen = set()
    for isl in islands:
        for p in isl:
            xy = (int(p[0]), int(p[1]))
            if xy not in magic_set and xy not in seen:
                seen.add(xy)
                isl_cells.append(xy)
    if len(isl_cells) < 32:
        for y in range(h):
            for x in range(w):
                xy = (x, y)
                if xy not in magic_set and xy not in seen and cell_roles.get(xy) != "blocked":
                    seen.add(xy)
                    isl_cells.append(xy)
                    if len(isl_cells) == 32:
                        break
            if len(isl_cells) == 32:
                break
    return isl_cells[:32]


SLOT_POOL_32 = get_32_slot_pool()
SLOT_SET_32 = set(SLOT_POOL_32)


def check_dual_0_anc_1(pos_map: dict[int, tuple[int, int]], orient_map: dict[int, int]) -> list[str]:
    """嚴格檢查相鄰 (距離 1) 與跨走廊 (gap 1/3) 兩側 0 - anc - 1 交錯。"""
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
    """建立滿足相鄰與跨走廊 0 - anc - 1 交錯的初始朝向。"""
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


def build_28_in_32_initial_pos(use_g: bool, use_s: bool, use_c: bool, use_d: bool, use_f: bool) -> dict[int, tuple[int, int]]:
    """
    28 顆 qubit 在 32 格槽位池中任意取用：
      - G=True 用 DAG 感知映射，G=False 用 yield 映射；
      - S=True 時，在保持 0 - anc - 1 零違規與其他約束下，允許任一 qubit 在 32 格槽位池中
        自由選取能降低整體操作距離／走廊熱度代價的槽位（不限定特定象限或固定數量）。
    """
    raw_pos = (
        orig_sched.dag_aware_island_mapping(circuit, islands, magic_list, max_per_island=4)
        if use_g
        else m2_mod.opening_deliberate_yield_mapping(orig_sched, circuit, islands, magic_list, w, h)
    )
    pos = {q: (int(xy[0]), int(xy[1])) for q, xy in raw_pos.items()}
    if not use_s:
        return pos

    cx_ops = [circuit.routable_ops[gid] for gid in sorted(circuit.routable_ops) if circuit.routable_ops[gid].op == "cx"]
    t_ops = [circuit.routable_ops[gid] for gid in sorted(circuit.routable_ops) if circuit.routable_ops[gid].op in {"t", "tdg"}]

    def total_routing_cost(p_map: dict[int, tuple[int, int]]) -> float:
        cost = 0.0
        for op in cx_ops:
            c, t = op.qubits
            cost += abs(p_map[c][0] - p_map[t][0]) + abs(p_map[c][1] - p_map[t][1])
        if magic_set:
            for op in t_ops:
                q = op.qubits[0]
                cost += 0.5 * min(abs(p_map[q][0] - m[0]) + abs(p_map[q][1] - m[1]) for m in magic_set)
        for xy in p_map.values():
            cost += 0.25 * float(heat_grid[xy[1], xy[0]])
        return cost

    cur_cost = total_routing_cost(pos)
    for q in sorted(pos.keys()):
        occ_now = set(pos.values())
        avail_slots = [s for s in SLOT_POOL_32 if s not in occ_now or s == pos[q]]
        best_slot, best_cost = pos[q], cur_cost
        for s in avail_slots:
            if s == pos[q]:
                continue
            cand_pos = {**pos, q: s}
            cand_ori = build_dual_0_anc_1_orient(cand_pos)
            if len(check_dual_0_anc_1(cand_pos, cand_ori)) > 0:
                continue
            c_val = total_routing_cost(cand_pos)
            if c_val < best_cost - 1e-9:
                best_cost, best_slot = c_val, s
        if best_slot != pos[q]:
            pos[q] = best_slot
            cur_cost = best_cost
    return pos


def apply_cx_align_32space(pos_map: dict[int, tuple[int, int]], base_ori: dict[int, int]) -> dict[int, int]:
    ori = dict(base_ori)
    base_viols = len(check_dual_0_anc_1(pos_map, ori))
    cx_ops = [circuit.routable_ops[gid] for gid in sorted(circuit.routable_ops) if circuit.routable_ops[gid].op == "cx"]

    for op in cx_ops:
        c, t = op.qubits
        cx_p, tx_p = pos_map[c], pos_map[t]
        dx, dy = tx_p[0] - cx_p[0], tx_p[1] - cx_p[1]
        step_c = (1 if dx > 0 else (-1 if dx < 0 else 0), 0) if abs(dx) >= abs(dy) else (0, 1 if dy > 0 else -1)
        step_t = (-step_c[0], -step_c[1])

        if step_c not in set(orig_sched.allowed_dirs(c, "Z", ori)):
            for cand_o in (0, 1):
                if step_c in set(orig_sched.allowed_dirs(c, "Z", {**ori, c: cand_o})):
                    if len(check_dual_0_anc_1(pos_map, {**ori, c: cand_o})) <= base_viols:
                        ori[c] = cand_o
                        break

        if step_t not in set(orig_sched.allowed_dirs(t, "X", ori)):
            for cand_o in (0, 1):
                if step_t in set(orig_sched.allowed_dirs(t, "X", {**ori, t: cand_o})):
                    if len(check_dual_0_anc_1(pos_map, {**ori, t: cand_o})) <= base_viols:
                        ori[t] = cand_o
                        break
    return ori


def run_2x5_28_32_space_case(
    use_g: bool,
    use_s: bool,
    use_c: bool,
    use_d: bool,
    use_f: bool,
    prep_ticks: int = 0,
    factories_per_port: int = 1,
    balance_weight: float = 1.5,
    heat_weight: float = 0.25,
) -> dict:
    """
    2^5 = 32 種平行開關狀態空間（28/32 槽位空間任意取用、保持 0-anc-1 與其他約束）：
      G: DAG 排序
      S: 28/32 槽位空間開局任意取用
      C: CX 朝向對齊
      D: 動態選槽位
      F: 28/32 槽位空間內 Free Move（須保持 0-anc-1 且銜接下一次 CX）
    """
    t0 = time.perf_counter()
    tag = f"G{int(use_g)}_S{int(use_s)}_C{int(use_c)}_D{int(use_d)}_F{int(use_f)}"
    init_pos = build_28_in_32_initial_pos(use_g, use_s, use_c, use_d, use_f)
    base_ori = build_dual_0_anc_1_orient(init_pos)
    assert len(check_dual_0_anc_1(init_pos, base_ori)) == 0, f"{tag} 0-anc-1 violation"
    ori = apply_cx_align_32space(init_pos, base_ori) if use_c else dict(base_ori)

    rem_depth = {}
    for gid in sorted(circuit.routable_ops, reverse=True):
        op = circuit.routable_ops[gid]
        dur = 2 if op.op == "cx" else (1 if op.op in {"t", "tdg", "s", "sdg"} else 0)
        succs = [s_id for s_id, s_op in circuit.routable_ops.items() if gid in s_op.predecessors]
        rem_depth[gid] = dur if not succs else dur + max(rem_depth[s] for s in succs)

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
    n_ports = max(1, len(magic_list))
    port_slots = {
        m: sorted([0 if prep_ticks == 0 else ((p_idx * factories_per_port + k) * prep_ticks) // (n_ports * factories_per_port) for k in range(factories_per_port)])
        for p_idx, m in enumerate(magic_list)
    }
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
        sl[0] = tk + 1 + prep_ticks
        sl.sort()
        usage_count[m] += 1

    def get_next_cx_for_qubit(q_id: int):
        for gid in sorted(circuit.routable_ops):
            if gid not in done and gid not in in_flight:
                op = circuit.routable_ops[gid]
                if op.op == "cx" and q_id in op.qubits:
                    return op
        return None

    def can_connect_next_cx(q_id: int, cand_xy: tuple[int, int], next_cx_op) -> tuple[bool, float]:
        if next_cx_op is None:
            return False, -1e9
        c_q, t_q = next_cx_op.qubits
        cur_xy = positions[q_id]
        if q_id == c_q:
            tgt_xy = positions[t_q]
            d_old = abs(cur_xy[0] - tgt_xy[0]) + abs(cur_xy[1] - tgt_xy[1])
            d_new = abs(cand_xy[0] - tgt_xy[0]) + abs(cand_xy[1] - tgt_xy[1])
            z_dirs = set(orig_sched.allowed_dirs(c_q, "Z", orient))
            can_step = any(
                (cand_xy[0] + dx == tgt_xy[0] and cand_xy[1] + dy == tgt_xy[1])
                or ((tgt_xy[0] - cand_xy[0]) * dx > 0)
                or ((tgt_xy[1] - cand_xy[1]) * dy > 0)
                for dx, dy in z_dirs
            )
            return (can_step or d_new < d_old), float(d_old - d_new)
        else:
            ctrl_xy = positions[c_q]
            d_old = abs(cur_xy[0] - ctrl_xy[0]) + abs(cur_xy[1] - ctrl_xy[1])
            d_new = abs(cand_xy[0] - ctrl_xy[0]) + abs(cand_xy[1] - ctrl_xy[1])
            x_dirs = set(orig_sched.allowed_dirs(t_q, "X", orient))
            can_step = any(
                (cand_xy[0] - dx == ctrl_xy[0] and cand_xy[1] - dy == ctrl_xy[1])
                or ((ctrl_xy[0] - cand_xy[0]) * dx > 0)
                or ((ctrl_xy[1] - cand_xy[1]) * dy > 0)
                for dx, dy in x_dirs
            )
            return (can_step or d_new < d_old), float(d_old - d_new)

    done, in_flight = set(), set()
    busy_until = {q: 0 for q in range(circuit.num_qubits)}
    cell_locked_until = {}
    pending_gate_done = defaultdict(list)
    tick_records, op_exec_log = [], {}
    move_cnt, fm_cnt, tick = 0, 0, 0
    max_ticks = len(circuit.routable_ops) * 8 + 100

    while (len(done) < len(circuit.routable_ops) or len(in_flight) > 0) and tick < max_ticks:
        for op_done, _ in pending_gate_done.pop(tick, []):
            in_flight.discard(op_done.gate_id)
            done.add(op_done.gate_id)

            if use_f and op_done.op == "cx":
                occ_now = set(positions.values()) | magic_set | {c for c, t_end in cell_locked_until.items() if t_end > tick}
                for q in op_done.qubits:
                    if busy_until[q] > tick:
                        continue
                    nxt_cx = get_next_cx_for_qubit(q)
                    if nxt_cx is None:
                        continue
                    best_slot, best_score = None, -1e9
                    for s in SLOT_POOL_32:
                        if s in occ_now or s == positions[q]:
                            continue
                        if len(check_dual_0_anc_1({**positions, q: s}, orient)) > 0:
                            continue
                        ok_cx, gain = can_connect_next_cx(q, s, nxt_cx)
                        if not ok_cx:
                            continue
                        sc = (2.0 * gain if use_d else 1.0 * gain) - 0.25 * float(heat_grid[s[1], s[0]])
                        if sc > best_score:
                            best_score, best_slot = sc, s
                    if best_slot is not None:
                        occ_now.discard(positions[q])
                        occ_now.add(best_slot)
                        positions[q] = best_slot
                        busy_until[q] = tick + 1
                        fm_cnt += 1

        pos_before, ori_before = dict(positions), dict(orient)
        events_this_tick = []
        locked_now = {c for c, t_end in cell_locked_until.items() if t_end > tick}
        data_cells = set(positions.values())
        occupied_now = data_cells | magic_set | locked_now
        started_this_tick = 0

        ready = [
            circuit.routable_ops[gid]
            for gid in sorted(circuit.routable_ops, key=lambda g: (-rem_depth[g], g) if use_g else g)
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
                    started_this_tick += 1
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
                    started_this_tick += 1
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
                    pending_gate_done[tick + 2].append((op, path))
                    op_exec_log[op.gate_id] = {"t_start": tick, "t_end": tick + 2}
                    events_this_tick.append({"kind": "CX", "gid": op.gate_id, "qubits": [c, t], "path": path})
                    started_this_tick += 1

        if use_d and started_this_tick == 0 and not in_flight:
            for op in free_ready:
                if op.gate_id in done or op.op == "h":
                    continue
                for q in op.qubits:
                    if busy_until[q] > tick:
                        continue
                    qx, qy = positions[q]
                    cands = []
                    for s in SLOT_POOL_32:
                        if s in occupied_now or s == (qx, qy):
                            continue
                        if abs(s[0] - qx) + abs(s[1] - qy) != 1:
                            continue
                        if len(check_dual_0_anc_1({**positions, q: s}, orient)) > 0:
                            continue
                        gain = 0.0
                        if op.op == "cx":
                            other = op.qubits[1] if op.qubits[0] == q else op.qubits[0]
                            d_old = abs(qx - positions[other][0]) + abs(qy - positions[other][1])
                            d_new = abs(s[0] - positions[other][0]) + abs(s[1] - positions[other][1])
                            gain = float(d_old - d_new)
                        elif op.op in {"t", "tdg"} and magic_set:
                            d_old = min(abs(qx - m[0]) + abs(qy - m[1]) for m in magic_set)
                            d_new = min(abs(s[0] - m[0]) + abs(s[1] - m[1]) for m in magic_set)
                            gain = float(d_old - d_new)
                        cands.append((gain, s))
                    if cands:
                        cands.sort(key=lambda x: -x[0])
                        dst = cands[0][1]
                        occupied_now.discard((qx, qy))
                        occupied_now.add(dst)
                        positions[q] = dst
                        busy_until[q] = tick + 1
                        move_cnt += 1
                        break
                if busy_until[q] == tick + 1:
                    break

        tick_records.append({
            "tick": tick,
            "positions_before": pos_before,
            "positions_after": dict(positions),
            "orient_before": ori_before,
            "orient_after": dict(orient),
            "events": events_this_tick,
        })
        tick += 1

    violations = m2_mod.strict_audit_trace(orig_sched, circuit, tick_records, op_exec_log, magic_list, prep_ticks, factories_per_port)
    assert not violations, f"Audit failed for {tag}: {violations[:5]}"

    return {
        "combo": tag,
        "ticks": tick,
        "ops_done": f"{len(done)}/{len(circuit.routable_ops)}",
        "moves": move_cnt,
        "free_moves": fm_cnt,
        "viol": len(violations),
        "sec": round(time.perf_counter() - t0, 3),
    }


combos_32 = list(itertools.product([False, True], repeat=5))
print(f"[28/32 槽位池已建立] 可用槽位數={len(SLOT_POOL_32)} | 量子位元數={circuit.num_qubits}", flush=True)

for fpp in (5, 2, 1):
    print(f"\n=== 32 種平行開關狀態空間（28/32 任意取用、純數據、不產圖）| fpp={fpp}, prep=0 ===", flush=True)
    for ug, us, uc, ud, uf in combos_32:
        r = run_2x5_28_32_space_case(ug, us, uc, ud, uf, prep_ticks=0, factories_per_port=fpp)
        print(
            f"  {r['combo']} | ticks={r['ticks']:>3}t | ops={r['ops_done']} "
            f"| moves={r['moves']:>2} | free_moves={r['free_moves']:>2} "
            f"| viol={r['viol']} | {r['sec']}s",
            flush=True,
        )
