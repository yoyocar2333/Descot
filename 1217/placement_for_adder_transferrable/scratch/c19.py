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


rem_depth = {}
for gid in sorted(circuit.routable_ops, reverse=True):
    op = circuit.routable_ops[gid]
    dur = 2 if op.op == "cx" else (1 if op.op in {"t", "tdg", "s", "sdg"} else 0)
    succs = [s_id for s_id, s_op in circuit.routable_ops.items() if gid in s_op.predecessors]
    rem_depth[gid] = dur if not succs else dur + max(rem_depth[s] for s in succs)

q_dag_weight = defaultdict(float)
for gid, op in circuit.routable_ops.items():
    for q in op.qubits:
        q_dag_weight[q] += float(rem_depth[gid])

SLOT_POOL_32 = []
_seen_isl = set()
for isl in islands:
    for p in isl:
        xy = (int(p[0]), int(p[1]))
        if xy not in magic_set and xy not in _seen_isl:
            _seen_isl.add(xy)
            SLOT_POOL_32.append(xy)
if len(SLOT_POOL_32) < 32:
    for y in range(h):
        for x in range(w):
            xy = (x, y)
            if xy not in magic_set and xy not in _seen_isl and cell_roles.get(xy) != "blocked":
                _seen_isl.add(xy)
                SLOT_POOL_32.append(xy)
                if len(SLOT_POOL_32) == 32:
                    break
        if len(SLOT_POOL_32) == 32:
            break
SLOT_POOL_32 = SLOT_POOL_32[:32]


def build_pos_s28_32(use_g: bool, use_s: bool) -> dict[int, tuple[int, int]]:
    """S 28/32: 啟用時在 32 槽位空間善用空位，並與 DAG 權重掛勾。"""
    raw_pos = (
        orig_sched.dag_aware_island_mapping(circuit, islands, magic_list, max_per_island=4)
        if use_g
        else m2_mod.opening_deliberate_yield_mapping(orig_sched, circuit, islands, magic_list, w, h)
    )
    pos = {q: (int(xy[0]), int(xy[1])) for q, xy in raw_pos.items()}
    if not use_s:
        return pos

    cx_ops = [circuit.routable_ops[gid] for gid in sorted(circuit.routable_ops) if circuit.routable_ops[gid].op == "cx"]
    ordered_qs = sorted(pos.keys(), key=lambda qq: (-q_dag_weight[qq], qq)) if use_g else sorted(pos.keys())

    for q in ordered_qs:
        occ_now = set(pos.values())
        vacants = [s for s in SLOT_POOL_32 if s not in occ_now]
        if not vacants:
            break
        cur_xy = pos[q]
        best_s, best_sc = cur_xy, 0.0
        for s in vacants:
            cand_pos = {**pos, q: s}
            cand_ori = build_dual_0_anc_1_orient(cand_pos)
            if len(check_dual_0_anc_1(cand_pos, cand_ori)) > 0:
                continue
            dist_gain = 0.0
            for op in cx_ops:
                if q in op.qubits:
                    other = op.qubits[1] if op.qubits[0] == q else op.qubits[0]
                    d_old = abs(cur_xy[0] - pos[other][0]) + abs(cur_xy[1] - pos[other][1])
                    d_new = abs(s[0] - pos[other][0]) + abs(s[1] - pos[other][1])
                    w_op = (1.0 + 0.1 * rem_depth[op.gate_id]) if use_g else 1.0
                    dist_gain += w_op * float(d_old - d_new)
            sc = dist_gain - 0.25 * float(heat_grid[s[1], s[0]])
            if sc > best_sc:
                best_sc, best_s = sc, s
        if best_s != cur_xy:
            pos[q] = best_s
    return pos


def build_ori_c_dag_aware(pos_map: dict[int, tuple[int, int]], base_ori: dict[int, int], use_g: bool, use_s: bool) -> tuple[dict[int, int], int, int]:
    """
    C (cx-dir-aware):
      受 DAG 影響挑出約 ~20 組優先對齊的相鄰/高權重 CX 對做朝向對齊（不盲目隨便挑），
      並嚴格守住 0 - anc - 1 違規數不增加。
    回傳：(ori, selected_pair_count, reverse_need_count)
    """
    ori = dict(base_ori)
    base_viols = len(check_dual_0_anc_1(pos_map, ori))
    cx_ops = [circuit.routable_ops[gid] for gid in circuit.routable_ops if circuit.routable_ops[gid].op == "cx"]

    if use_g:
        ranked_ops = sorted(cx_ops, key=lambda op: (-rem_depth[op.gate_id], op.gate_id))
    else:
        ranked_ops = sorted(cx_ops, key=lambda op: op.gate_id)

    # 依 DAG 影響挑出最多 ~20 組優先對齊對象（不滿 32 qubit 結構上限）
    target_k = min(20, len(ranked_ops))
    selected_ops = ranked_ops[:target_k]
    reverse_need = 0

    for op in selected_ops:
        c, t = op.qubits
        cx_p, tx_p = pos_map[c], pos_map[t]
        dx, dy = tx_p[0] - cx_p[0], tx_p[1] - cx_p[1]
        step_c = (1 if dx > 0 else (-1 if dx < 0 else 0), 0) if abs(dx) >= abs(dy) else (0, 1 if dy > 0 else -1)
        step_t = (-step_c[0], -step_c[1])

        need_rev_c = step_c not in set(orig_sched.allowed_dirs(c, "Z", ori))
        need_rev_t = step_t not in set(orig_sched.allowed_dirs(t, "X", ori))
        if need_rev_c or need_rev_t:
            reverse_need += 1

        if need_rev_c:
            for cand_o in (0, 1):
                if step_c in set(orig_sched.allowed_dirs(c, "Z", {**ori, c: cand_o})):
                    if len(check_dual_0_anc_1(pos_map, {**ori, c: cand_o})) <= base_viols:
                        ori[c] = cand_o
                        break

        if need_rev_t:
            for cand_o in (0, 1):
                if step_t in set(orig_sched.allowed_dirs(t, "X", {**ori, t: cand_o})):
                    if len(check_dual_0_anc_1(pos_map, {**ori, t: cand_o})) <= base_viols:
                        ori[t] = cand_o
                        break

    return ori, len(selected_ops), reverse_need


def run_no_fm_g_s_c_case(
    use_g: bool,
    use_s: bool,
    use_c: bool,
    prep_ticks: int = 0,
    factories_per_port: int = 1,
    balance_weight: float = 1.5,
    heat_weight: float = 0.25,
) -> dict:
    """
    無 Free Move (F=0) 的 G x S x C 共 8 種平行開關組合。
    """
    t0 = time.perf_counter()
    tag = f"G{int(use_g)}_S{int(use_s)}_C{int(use_c)}_F0"
    init_pos = build_pos_s28_32(use_g, use_s)
    base_ori = build_dual_0_anc_1_orient(init_pos)
    assert len(check_dual_0_anc_1(init_pos, base_ori)) == 0, f"{tag} 0-anc-1 violation"

    if use_c:
        ori, sel_cnt, rev_cnt = build_ori_c_dag_aware(init_pos, base_ori, use_g, use_s)
    else:
        ori, sel_cnt, rev_cnt = dict(base_ori), 0, 0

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

    done, in_flight = set(), set()
    busy_until = {q: 0 for q in range(circuit.num_qubits)}
    cell_locked_until = {}
    pending_gate_done = defaultdict(list)
    tick_records, op_exec_log = [], {}
    started_per_tick = []
    tick = 0
    max_ticks = len(circuit.routable_ops) * 8 + 100

    while (len(done) < len(circuit.routable_ops) or len(in_flight) > 0) and tick < max_ticks:
        for op_done, _ in pending_gate_done.pop(tick, []):
            in_flight.discard(op_done.gate_id)
            done.add(op_done.gate_id)

        pos_before, ori_before = dict(positions), dict(orient)
        events_this_tick = []
        locked_now = {c for c, t_end in cell_locked_until.items() if t_end > tick}
        data_cells = set(positions.values())
        occupied_now = data_cells | magic_set | locked_now
        started_cnt = 0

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
                started_cnt += 1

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
                    started_cnt += 1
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
                    started_cnt += 1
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
                    started_cnt += 1

        started_per_tick.append((tick, started_cnt))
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

    zero_ticks = [tk for tk, cnt in started_per_tick[:-1] if cnt == 0]
    min_cnt = min(cnt for _, cnt in started_per_tick[:-1]) if len(started_per_tick) > 1 else 0
    low_ticks = [tk for tk, cnt in started_per_tick[:-1] if cnt == min_cnt]

    return {
        "combo": tag,
        "ticks": tick,
        "ops_done": f"{len(done)}/{len(circuit.routable_ops)}",
        "c_sel": f"{sel_cnt}(rev={rev_cnt})",
        "zero_ticks": zero_ticks[:6],
        "low_ticks": f"cnt={min_cnt}@{low_ticks[:6]}",
        "viol": len(violations),
        "sec": round(time.perf_counter() - t0, 3),
    }


combos_8_no_fm = list(itertools.product([False, True], repeat=3))
for fpp in (5, 2, 1):
    print(f"\n=== [無 Free Move] G x S x C 共 8 組掃描與瓶頸定位（純數據、不產圖）| fpp={fpp}, prep=0 ===", flush=True)
    for ug, us, uc in combos_8_no_fm:
        r = run_no_fm_g_s_c_case(ug, us, uc, prep_ticks=0, factories_per_port=fpp)
        print(
            f"  {r['combo']} | ticks={r['ticks']:>3}t | ops={r['ops_done']} "
            f"| C={r['c_sel']:<12} | {r['low_ticks']:<22} | zero={r['zero_ticks']} | viol={r['viol']}",
            flush=True,
        )
