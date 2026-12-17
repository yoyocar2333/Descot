from collections import defaultdict, deque
import heapq
import importlib
import json
from pathlib import Path
import sys
import time
from google.colab import files
import matplotlib.pyplot as plt
import numpy as np

if "/content" not in sys.path:
    sys.path.insert(0, "/content")

import descot_opening_yield_baseline as base_mod
importlib.reload(base_mod)

orig_sched, circuit, qasm_path = base_mod.ensure_repo_and_load(
    Path("/content/descot_main"), Path("/content/restored_workspace")
)
w, h, islands, magic_list, cell_roles = orig_sched.build_quad_island_grid(circuit.num_qubits, center_width=3)
base_init_pos = base_mod.opening_deliberate_yield_mapping(orig_sched, circuit, islands, magic_list, w, h)

DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))

# 從基準組 Trace 萃取 13x11 空間擁擠熱度表 (供 M2 足跡尋路使用)
heat_grid = np.zeros((h, w), dtype=float)
base_pack = Path("/content/opening_yield_repro_pack")
if (base_pack / "traces_p5" / "trace_p5_cd0.json").exists():
    for fn in ["trace_p5_cd0.json", "trace_p5_cd2.json", "trace_p1_cd4.json"]:
        p_tr = base_pack / ("traces_p5" if "p5" in fn else "traces_p1") / fn
        if p_tr.exists():
            tr_d = json.loads(p_tr.read_text(encoding="utf-8"))
            for rec in tr_d["ticks"]:
                for ev in rec["events"]:
                    if ev["kind"] == "CX":
                        for x, y in ev["path"][1:-1]:
                            heat_grid[y, x] += 2.0
                    elif ev["kind"] in {"T", "TDG"}:
                        for x, y in ev["path"][1:-1]:
                            heat_grid[y, x] += 1.0
                    elif ev["kind"] == "ROTATE_START":
                        bx, by = ev["buf"]
                        heat_grid[by, bx] += 3.0
if heat_grid.max() > 0:
    heat_grid = heat_grid / heat_grid.max()


def run_variant_schedule(
    init_positions: dict[int, tuple[int, int]],
    prep_ticks: int = 10,
    factories_per_port: int = 5,
    balance_weight: float = 1.5,
    cx_first: bool = False,
    heat_weight: float = 0.0,
    slack_park_move: bool = False,
    audit: bool = True,
) -> dict:
    """
    通用確定性排程器（支援 M1 CX先T後 / M2 足跡熱度尋路 / M3 鬆弛視窗主動讓位與安全島停車）
    """
    magic_set = set(magic_list)
    legal_park_cells = {xy for xy, role in cell_roles.items() if role in {"island", "parking"}}
    parking_band = {xy for xy, role in cell_roles.items() if role == "parking"}

    rem_depth = {}
    for gid in sorted(circuit.routable_ops, reverse=True):
        op = circuit.routable_ops[gid]
        dur = 2 if op.op == "cx" else (1 if op.op in {"t", "tdg", "s", "sdg"} else 0)
        succs = [s_id for s_id, s_op in circuit.routable_ops.items() if gid in s_op.predecessors]
        rem_depth[gid] = dur if not succs else dur + max(rem_depth[s] for s in succs)

    q_chains: dict[int, list] = {q: [] for q in range(circuit.num_qubits)}
    for gid in sorted(circuit.routable_ops):
        op = circuit.routable_ops[gid]
        for q in op.qubits:
            q_chains[q].append(op)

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
            step_c = 1.0 + (heat_weight * heat_grid[ny, nx] if heat_weight > 0 else 0.0)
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
                ncost = cost_so_far + 1.0 + (heat_weight * heat_grid[ny, nx] if heat_weight > 0 else 0.0)
                st = (nx, ny, nd_idx)
                if (ncost, nturns) < best.get(st, (1e18, 10**9)):
                    best[st] = (ncost, nturns)
                    h_val = min(abs(nx - g[0]) + abs(ny - g[1]) + pen.get(g, 0.0) for g in goals)
                    heapq.heappush(pq, (ncost + h_val, nturns, ncost, nx, ny, nd_idx, path + [(nx, ny)]))
        return None

    positions = dict(init_positions)
    n_ports = max(1, len(magic_list))
    port_slots = {
        m: sorted(
            [
                0
                if prep_ticks == 0
                else ((p_idx * factories_per_port + k) * prep_ticks) // (n_ports * factories_per_port)
                for k in range(factories_per_port)
            ]
        )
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

    orient = {q: 0 for q in range(circuit.num_qubits)}
    done, in_flight = set(), set()
    busy_until = {q: 0 for q in range(circuit.num_qubits)}
    cell_locked_until, pending_rot_end = {}, {}
    pending_gate_done = defaultdict(list)
    recent_pos = {q: deque(maxlen=4) for q in range(circuit.num_qubits)}
    tick_records, op_exec_log = [], {}
    rot_cnt, move_cnt, t_stall_ticks, tick = 0, 0, 0, 0
    max_ticks = len(circuit.routable_ops) * 5 + 100

    def op_sort_key(gid: int):
        op = circuit.routable_ops[gid]
        if cx_first:
            # CX 只有唯一終點優先排，T/S 有多座工廠彈性退讓
            rk = 0 if op.op == "cx" else 1
            return (rk, -rem_depth[gid], gid)
        return (-rem_depth[gid], gid)

    def try_start_rotate(q: int, locked_now: set, occupied_now: set, tk: int):
        nonlocal rot_cnt
        if busy_until[q] > tk:
            return None
        qx, qy = positions[q]
        buf = next(
            (
                (qx + dx, qy + dy)
                for dx, dy in DIRS
                if 0 <= qx + dx < w and 0 <= qy + dy < h and (qx + dx, qy + dy) not in occupied_now
            ),
            None,
        )
        if buf is None:
            return None
        busy_until[q] = tk + 3
        pending_rot_end[q] = tk + 3
        cell_locked_until[buf] = tk + 3
        locked_now.add(buf)
        occupied_now.add(buf)
        rot_cnt += 1
        return buf

    while len(done) < len(circuit.routable_ops) and tick < max_ticks:
        for q in list(pending_rot_end):
            if tick >= pending_rot_end[q]:
                orient[q] ^= 1
                del pending_rot_end[q]
        for op_done, _ in pending_gate_done.pop(tick, []):
            in_flight.discard(op_done.gate_id)
            done.add(op_done.gate_id)

        pos_before, ori_before = dict(positions), dict(orient)
        events_this_tick = []
        if len(done) >= len(circuit.routable_ops):
            if audit:
                tick_records.append(
                    {
                        "tick": tick,
                        "positions_before": pos_before,
                        "positions_after": dict(positions),
                        "orient_before": ori_before,
                        "orient_after": dict(orient),
                        "events": [],
                    }
                )
            break

        ready = [
            circuit.routable_ops[gid]
            for gid in sorted(circuit.routable_ops, key=op_sort_key)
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

        locked_now = {c for c, t_end in cell_locked_until.items() if t_end > tick}
        data_cells = set(positions.values())
        occupied_now = data_cells | magic_set | locked_now
        started_this_tick, route_failed_ops, has_t_waiting = 0, [], False
        active_qs = set()

        for op in free_ready:
            if op.gate_id in done or op.op == "h" or any(busy_until[q] > tick for q in op.qubits):
                continue
            if op.op in {"s", "sdg"}:
                q = op.qubits[0]
                qx, qy = positions[q]
                s_buf = next(
                    (
                        (qx + dx, qy + dy)
                        for dx, dy in orig_sched.allowed_dirs(q, "Z", orient)
                        if 0 <= qx + dx < w and 0 <= qy + dy < h and (qx + dx, qy + dy) not in occupied_now
                    ),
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
                    active_qs.add(q)
                    started_this_tick += 1
                else:
                    route_failed_ops.append(op)
            elif op.op in {"t", "tdg"}:
                q = op.qubits[0]
                ready_m = ready_factories(tick)
                if not ready_m:
                    has_t_waiting = True
                    continue
                blocked = (data_cells - {positions[q]}) | (magic_set - ready_m) | locked_now
                res = find_path(
                    positions[q],
                    ready_m,
                    blocked,
                    s_dirs=orig_sched.allowed_dirs(q, "Z", orient),
                    penalties={m: load_penalty(m) for m in ready_m},
                )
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
                    active_qs.add(q)
                    started_this_tick += 1
                else:
                    route_failed_ops.append(op)
            elif op.op == "cx":
                c, t = op.qubits
                blocked = (data_cells - {positions[c], positions[t]}) | magic_set | locked_now
                res = find_path(
                    positions[c],
                    {positions[t]},
                    blocked,
                    s_dirs=orig_sched.allowed_dirs(c, "Z", orient),
                    g_dirs=orig_sched.allowed_dirs(t, "X", orient),
                )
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
                    active_qs.update([c, t])
                    started_this_tick += 1
                else:
                    route_failed_ops.append(op)

        if has_t_waiting:
            t_stall_ticks += 1

        # M3 鬆弛視窗主動讓位與安全島停車（針對完全閒置、無當拍就緒閘門、且正擋住他人出口或可退入 y=5/0/10 停車格的位元）
        if slack_park_move:
            ready_qs_now = {q for op in ready for q in op.qubits}
            blocked_exits = set()
            for op_f in route_failed_ops:
                for q_f in op_f.qubits:
                    req_b = op_f.req_basis[q_f]
                    qx_f, qy_f = positions[q_f]
                    for dx, dy in orig_sched.allowed_dirs(q_f, req_b, orient):
                        blocked_exits.add((qx_f + dx, qy_f + dy))

            for q in range(circuit.num_qubits):
                if busy_until[q] > tick or q in active_qs or q in ready_qs_now:
                    continue
                cur_xy = positions[q]
                # 只有在「正擋住某個失敗閘門的出口」或「下一道閘門是跨區長距離 CX 且可退入中央/邊緣停車帶」時才動
                is_blocking_neighbor = cur_xy in blocked_exits
                nxt_op = next((x for x in q_chains[q] if x.gate_id not in done and x.gate_id not in in_flight), None)
                if nxt_op is None and not is_blocking_neighbor:
                    continue
                best_dst = None
                best_score = 0.0
                for dx, dy in DIRS:
                    dst = (cur_xy[0] + dx, cur_xy[1] + dy)
                    if not (0 <= dst[0] < w and 0 <= dst[1] < h) or dst in occupied_now or dst in recent_pos[q]:
                        continue
                    if dst not in legal_park_cells:
                        continue
                    sc = 0.0
                    if is_blocking_neighbor and dst not in blocked_exits:
                        sc += 3.0
                    if nxt_op is not None and nxt_op.op == "cx":
                        other = nxt_op.qubits[1] if nxt_op.qubits[0] == q else nxt_op.qubits[0]
                        d_old = abs(cur_xy[0] - positions[other][0]) + abs(cur_xy[1] - positions[other][1])
                        d_new = abs(dst[0] - positions[other][0]) + abs(dst[1] - positions[other][1])
                        if d_old >= 6 and d_new < d_old and dst in parking_band:
                            sc += 2.0 * (d_old - d_new)
                    if sc > best_score:
                        best_score = sc
                        best_dst = dst

                if best_dst is not None:
                    recent_pos[q].append(cur_xy)
                    data_cells.discard(cur_xy)
                    data_cells.add(best_dst)
                    occupied_now.discard(cur_xy)
                    occupied_now.add(best_dst)
                    positions[q] = best_dst
                    busy_until[q] = tick + 1
                    active_qs.add(q)
                    move_cnt += 1

        for op in route_failed_ops:
            if any(busy_until[q] > tick for q in op.qubits):
                continue
            if op.op == "cx":
                c, t = op.qubits
                blocked = (data_cells - {positions[c], positions[t]}) | magic_set | locked_now
                can_rot_t = (
                    find_path(
                        positions[c],
                        {positions[t]},
                        blocked,
                        s_dirs=orig_sched.allowed_dirs(c, "Z", orient),
                        g_dirs=orig_sched.allowed_dirs(t, "X", {**orient, t: orient[t] ^ 1}),
                    )
                    is not None
                )
                can_rot_c = (
                    find_path(
                        positions[c],
                        {positions[t]},
                        blocked,
                        s_dirs=orig_sched.allowed_dirs(c, "Z", {**orient, c: orient[c] ^ 1}),
                        g_dirs=orig_sched.allowed_dirs(t, "X", orient),
                    )
                    is not None
                )
                if can_rot_t:
                    buf = try_start_rotate(t, locked_now, occupied_now, tick)
                    if buf is not None:
                        events_this_tick.append({"kind": "ROTATE_START", "qubit": t, "buf": buf})
                        started_this_tick += 1
                elif can_rot_c:
                    buf = try_start_rotate(c, locked_now, occupied_now, tick)
                    if buf is not None:
                        events_this_tick.append({"kind": "ROTATE_START", "qubit": c, "buf": buf})
                        started_this_tick += 1
            else:
                q = op.qubits[0]
                buf = try_start_rotate(q, locked_now, occupied_now, tick)
                if buf is not None:
                    events_this_tick.append({"kind": "ROTATE_START", "qubit": q, "buf": buf})
                    started_this_tick += 1

        if started_this_tick == 0 and not in_flight and not pending_rot_end:
            stuck_qs = list(
                dict.fromkeys(
                    [
                        q
                        for op in free_ready
                        if op.gate_id not in done and op.op != "h"
                        for q in op.qubits
                        if busy_until[q] <= tick
                    ]
                    + [q for q in range(circuit.num_qubits) if busy_until[q] <= tick]
                )
            )
            for q in stuck_qs:
                qx, qy = positions[q]
                cands = []
                for dx, dy in DIRS:
                    nx, ny = qx + dx, qy + dy
                    if not (0 <= nx < w and 0 <= ny < h) or (nx, ny) in occupied_now or (nx, ny) in recent_pos[q]:
                        continue
                    is_park = 1 if (nx, ny) in legal_park_cells else 0
                    open_deg = sum(
                        1
                        for ddx, ddy in DIRS
                        if 0 <= nx + ddx < w
                        and 0 <= ny + ddy < h
                        and (nx + ddx, ny + ddy) not in (occupied_now - {(qx, qy)})
                    )
                    cands.append((is_park, open_deg, (nx, ny)))
                if cands:
                    cands.sort(key=lambda x: (-x[0], -x[1]))
                    dst = cands[0][2]
                    recent_pos[q].append((qx, qy))
                    occupied_now.discard((qx, qy))
                    occupied_now.add(dst)
                    positions[q] = dst
                    busy_until[q] = tick + 1
                    move_cnt += 1
                    break

        if audit:
            tick_records.append(
                {
                    "tick": tick,
                    "positions_before": pos_before,
                    "positions_after": dict(positions),
                    "orient_before": ori_before,
                    "orient_after": dict(orient),
                    "events": events_this_tick,
                }
            )
        tick += 1

    if audit:
        violations = base_mod.strict_audit_trace(
            orig_sched, circuit, tick_records, op_exec_log, magic_list, prep_ticks, factories_per_port
        )
        assert not violations, f"Audit failed: {violations[:5]}"

    return {
        "total_ticks": tick,
        "rotations": rot_cnt,
        "step_moves": move_cnt,
        "t_stall_ticks": t_stall_ticks,
    }


def search_closed_loop_static_layout(start_pos: dict[int, tuple[int, int]], max_rounds: int = 3) -> dict[int, tuple[int, int]]:
    """
    M4 閉環排程評分的開局佈局搜尋 (5.6)：
    放寬靜態 CX 距離代理限制，直接以真實排程器在 (cd=0, 2, 10) 的平均拍數與旋轉數做確定性爬山搜尋。
    """
    all_slots = [cell for isl in islands for cell in isl]

    def eval_layout(pos_map: dict[int, tuple[int, int]]) -> tuple[float, int]:
        t0 = run_variant_schedule(pos_map, prep_ticks=0, factories_per_port=5, audit=False)
        t2 = run_variant_schedule(pos_map, prep_ticks=2, factories_per_port=5, audit=False)
        t10 = run_variant_schedule(pos_map, prep_ticks=10, factories_per_port=5, audit=False)
        mean_t = (t0["total_ticks"] + t2["total_ticks"] + t10["total_ticks"]) / 3.0
        sum_rot = t0["rotations"] + t2["rotations"] + t10["rotations"]
        return (mean_t, sum_rot)

    cur_pos = dict(start_pos)
    cur_val = eval_layout(cur_pos)
    print(f"[M4 閉環佈局搜尋起點] mean_ticks(cd=0,2,10)={cur_val[0]:.2f}t, sum_rot={cur_val[1]}", flush=True)

    for rnd in range(max_rounds):
        improved = False
        occ = set(cur_pos.values())
        empty_slots = [c for c in all_slots if c not in occ]
        # 優先測試高旋轉熱點位元 (q21, q27, q17, q14, q8, q26) 滑入鄰近空槽
        hot_qs = [21, 27, 17, 14, 8, 26, 13, 18, 22, 10]
        for q in hot_qs:
            old_xy = cur_pos[q]
            for dst in empty_slots:
                if abs(old_xy[0] - dst[0]) + abs(old_xy[1] - dst[1]) > 3:
                    continue
                trial = dict(cur_pos)
                trial[q] = dst
                val = eval_layout(trial)
                if val < cur_val:
                    cur_pos = trial
                    cur_val = val
                    improved = True
                    print(f"  -> Round {rnd+1}: q{q} {old_xy}->{dst} | mean_ticks={cur_val[0]:.2f}t, sum_rot={cur_val[1]}", flush=True)
                    break
            if improved:
                break
        if not improved:
            break
    return cur_pos


print("=== [平行實驗啟動] M4 閉環佈局搜尋 + M1/M2/M3/M4 全工作點對照 ===")
m4_init_pos = search_closed_loop_static_layout(base_init_pos, max_rounds=4)

methods = {
    "Baseline (Opening Yield Static)": (base_init_pos, dict(cx_first=False, heat_weight=0.0, slack_park_move=False)),
    "M1: CX-First (Least-Flex)": (base_init_pos, dict(cx_first=True, heat_weight=0.0, slack_park_move=False)),
    "M2: Footprint Heat-Aware": (base_init_pos, dict(cx_first=False, heat_weight=0.25, slack_park_move=False)),
    "M3: Slack-Window Parking": (base_init_pos, dict(cx_first=False, heat_weight=0.0, slack_park_move=True)),
    "M4: Closed-Loop Layout Opt": (m4_init_pos, dict(cx_first=False, heat_weight=0.0, slack_park_move=False)),
}

prep_list = [0, 2, 4, 6, 8, 10, 12, 16]
results_matrix: dict[str, dict[str, list[dict]]] = {m: {} for m in methods}

for p in (5, 2, 1):
    print(f"\n--- Pipes = {p} per port (全部經過 8 項硬約束 0 違規稽核) ---")
    for m_name, (pos_cfg, kw) in methods.items():
        rows = []
        for cd in prep_list:
            r = run_variant_schedule(pos_cfg, prep_ticks=cd, factories_per_port=p, audit=True, **kw)
            rows.append(r)
        results_matrix[m_name][f"pipes_{p}"] = rows
        t_str = " ".join(f"{r['total_ticks']:>3}t" for r in rows)
        avg_t = sum(r["total_ticks"] for r in rows) / len(rows)
        tot_mv = sum(r["step_moves"] for r in rows)
        print(f"{m_name:<32} | {t_str} | avg={avg_t:>5.2f}t | moves={tot_mv:>3}", flush=True)

# 繪製 5 線並排對比圖
fig, axes = plt.subplots(1, 3, figsize=(18, 5.5), dpi=150)
fig.suptitle("DeSCoT (13x11 Adder-n28) Parallel Portfolio Comparison (All 8-Rule Audited, 0 Violations)", fontsize=13.5, fontweight="bold")

palette = {
    "Baseline (Opening Yield Static)": ("#333333", "o--", 2.2),
    "M1: CX-First (Least-Flex)": ("#1f77b4", "s-", 2.0),
    "M2: Footprint Heat-Aware": ("#2ca02c", "^-", 2.0),
    "M3: Slack-Window Parking": ("#d62728", "D-", 2.0),
    "M4: Closed-Loop Layout Opt": ("#9467bd", "P-", 2.3),
}

for idx, p in enumerate((5, 2, 1)):
    ax = axes[idx]
    for m_name, (col, style, lw) in palette.items():
        rows = results_matrix[m_name][f"pipes_{p}"]
        xs = [r["prep_ticks"] for r in rows]
        ys = [r["total_ticks"] for r in rows]
        ax.plot(xs, ys, style, color=col, lw=lw, label=m_name)
    ax.set_title(f"pipes = {p} per port", fontsize=11, fontweight="bold")
    ax.set_xlabel("prep_ticks (Cooldown)")
    ax.set_ylabel("Total Ticks")
    ax.grid(True, alpha=0.3)
    if idx == 0:
        ax.legend(fontsize=8.5, loc="upper left")

plt.tight_layout(rect=[0, 0, 1, 0.93])
out_png = Path("/content/baseline_vs_4_contrast_methods.png")
plt.savefig(out_png, dpi=180)
plt.show()
files.download(str(out_png))
