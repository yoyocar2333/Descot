"""
Standalone Reproducible Script: placement_2x2_baseline_48t.py
- Corresponds to: verify_2x2_baseline48t_sheets (48t rotatable two-stage heat-aware baseline)
- Dependencies: core/preprocessor.py, core/scheduler.py, data/adder_n28_clifford_t.qasm
"""
from __future__ import annotations

from collections import defaultdict, deque
import heapq
import importlib
import inspect
import json
from pathlib import Path
import random
import statistics
import sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT_DIR = Path(__file__).resolve().parents[1]
CORE_DIR = ROOT_DIR / "core"
DATA_DIR = ROOT_DIR / "data"
if str(CORE_DIR) not in sys.path:
    sys.path.insert(0, str(CORE_DIR))

import preprocessor
import scheduler as orig_sched

DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))


def load_local_circuit():
    qasm_path = DATA_DIR / "adder_n28_clifford_t.qasm"
    assert qasm_path.exists(), f"找不到基準電路檔: {qasm_path}"
    raw_out = preprocessor.parse_qasm_file(str(qasm_path))
    if isinstance(raw_out, preprocessor.PreprocessedCircuit):
        return raw_out
    if isinstance(raw_out, tuple) and any(isinstance(x, preprocessor.PreprocessedCircuit) for x in raw_out):
        return next(x for x in raw_out if isinstance(x, preprocessor.PreprocessedCircuit))
    for name, fn in inspect.getmembers(preprocessor, inspect.isfunction):
        if fn.__module__ != preprocessor.__name__ or name == "parse_qasm_file":
            continue
        for args in [(raw_out,), raw_out if isinstance(raw_out, tuple) else (), (qasm_path.stem, *raw_out) if isinstance(raw_out, tuple) else ()]:
            try:
                cand = fn(*args)
                if isinstance(cand, preprocessor.PreprocessedCircuit):
                    return cand
            except Exception:
                pass
    raise RuntimeError("無法解析 PreprocessedCircuit")
def opening_deliberate_yield_mapping(
    orig_sched,
    circuit,
    islands: list[list[tuple[int, int]]],
    magic_list: list[tuple[int, int]],
    w: int,
    h: int,
) -> dict[int, tuple[int, int]]:
    """
    最新基準組：開局刻意讓位映射（Opening Deliberate Yielding）
    - 硬約束：不增加任何 CX 互動對的加權曼哈頓距離 (delta_cx_dist <= 0)
    - 目標：清空面向中腹十字樞紐 (x in {5,6,7} or y in {4,5,6}) 的瓶頸格，並確保首道閘門 Z/X 出口暢通
    """
    base_pos = orig_sched.dag_aware_island_mapping(circuit, islands, magic_list, max_per_island=4)
    all_slots = [cell for isl in islands for cell in isl]

    cx_weights: dict[tuple[int, int], float] = defaultdict(float)
    first_op: dict[int, tuple[str, str]] = {}
    for gid in sorted(circuit.routable_ops):
        op = circuit.routable_ops[gid]
        if op.op == "cx":
            a, b = op.qubits[0], op.qubits[1]
            cx_weights[(a, b)] += 1.0
            cx_weights[(b, a)] += 1.0
            first_op.setdefault(a, ("cx", "Z"))
            first_op.setdefault(b, ("cx", "X"))
        elif op.op in {"t", "tdg", "s", "sdg"}:
            first_op.setdefault(op.qubits[0], (op.op, "Z"))

    central_hub_cells = {(x, y) for x in range(w) for y in range(h) if x in {5, 6, 7} or y in {4, 5, 6}}

    def cx_weighted_dist(q: int, xy: tuple[int, int], pos_map: dict[int, tuple[int, int]]) -> float:
        total = 0.0
        for other in range(circuit.num_qubits):
            if other == q:
                continue
            w_pair = cx_weights.get((q, other), 0.0)
            if w_pair > 0.0:
                oxy = pos_map[other]
                total += w_pair * (abs(xy[0] - oxy[0]) + abs(xy[1] - oxy[1]))
        return total

    def central_slack_score(pos_map: dict[int, tuple[int, int]]) -> float:
        occ = set(pos_map.values())
        empty_slots = [c for c in all_slots if c not in occ]
        score = 0.0
        for ec in empty_slots:
            adj_central = sum(1 for dx, dy in DIRS if (ec[0] + dx, ec[1] + dy) in central_hub_cells)
            score += 3.0 * adj_central
            if ec[0] in {5, 7}:
                score += 2.0
            if ec[1] in {3, 7}:
                score += 2.0
        ori0 = {q: 0 for q in range(circuit.num_qubits)}
        for q, (_, req_b) in first_op.items():
            qx, qy = pos_map[q]
            for dx, dy in orig_sched.allowed_dirs(q, req_b, ori0):
                nx, ny = qx + dx, qy + dy
                if 0 <= nx < w and 0 <= ny < h and (nx, ny) not in occ:
                    score += 1.5
                    break
        return score

    cur_pos = dict(base_pos)
    improved = True
    while improved:
        improved = False
        cur_score = central_slack_score(cur_pos)
        best_move = None
        best_gain = 1e-6
        occ_now = set(cur_pos.values())
        empty_now = [c for c in all_slots if c not in occ_now]

        for q in range(circuit.num_qubits):
            old_xy = cur_pos[q]
            d_cx_old = cx_weighted_dist(q, old_xy, cur_pos)
            for cand_xy in empty_now:
                d_cx_new = cx_weighted_dist(q, cand_xy, cur_pos)
                if d_cx_new > d_cx_old + 1e-9:
                    continue
                trial_pos = dict(cur_pos)
                trial_pos[q] = cand_xy
                gain = (central_slack_score(trial_pos) - cur_score) + 0.5 * (d_cx_old - d_cx_new)
                if gain > best_gain:
                    best_gain = gain
                    best_move = (q, cand_xy)

        if best_move is not None:
            q_mv, dst_xy = best_move
            cur_pos[q_mv] = dst_xy
            improved = True

    return cur_pos

def strict_audit_trace(
    orig_sched,
    circuit,
    tick_records: list[dict],
    op_exec_log: dict[int, dict],
    magic_list: list[tuple[int, int]],
    prep_ticks: int,
    factories_per_port: int,
) -> list[str]:
    """8 項物理硬約束逐拍全稽核器（0 違規驗證）。"""
    violations: list[str] = []
    magic_set = set(magic_list)
    n_q = circuit.num_qubits

    if len(op_exec_log) != len(circuit.routable_ops):
        violations.append(f"Incomplete ops: {len(op_exec_log)}/{len(circuit.routable_ops)}")
    for gid, op in circuit.routable_ops.items():
        if gid not in op_exec_log:
            violations.append(f"Missing op {gid}")
            continue
        for p in op.predecessors:
            if p in op_exec_log and op_exec_log[p]["t_end"] > op_exec_log[gid]["t_start"]:
                violations.append(f"DAG order violation: {p}->{gid}")

    n_ports = max(1, len(magic_list))
    audit_slots: dict[tuple[int, int], list[int]] = {}
    for p_idx, m in enumerate(magic_list):
        sl = [
            0 if prep_ticks == 0 else ((p_idx * factories_per_port + k) * prep_ticks) // (n_ports * factories_per_port)
            for k in range(factories_per_port)
        ]
        audit_slots[m] = sorted(sl)

    corridor_lock: dict[int, set[tuple[int, int]]] = defaultdict(set)
    rot_buf_lock: dict[int, set[tuple[int, int]]] = defaultdict(set)
    q_busy_until = {q: 0 for q in range(n_q)}
    expected_orient = {q: 0 for q in range(n_q)}
    pending_flip: dict[int, list[int]] = defaultdict(list)

    for rec in tick_records:
        tk = rec["tick"]
        for q_flip in pending_flip.pop(tk, []):
            expected_orient[q_flip] ^= 1

        pos_b, pos_a = rec["positions_before"], rec["positions_after"]
        ori_b, ori_a = rec["orient_before"], rec["orient_after"]

        for q in range(n_q):
            if ori_b[q] != expected_orient[q]:
                violations.append(f"Tick {tk}: q{q} orient_before mismatch")

        for label, pmap in [("before", pos_b), ("after", pos_a)]:
            if len(set(pmap.values())) != n_q:
                violations.append(f"Tick {tk} ({label}): Qubit collision")
            if set(pmap.values()) & magic_set:
                violations.append(f"Tick {tk} ({label}): Stepped on factory")

        for q in [q for q in range(n_q) if pos_b[q] != pos_a[q]]:
            u, v = pos_b[q], pos_a[q]
            if (
                abs(v[0] - u[0]) + abs(v[1] - u[1]) != 1
                or q_busy_until[q] > tk
                or v in corridor_lock[tk]
                or v in rot_buf_lock[tk]
            ):
                violations.append(f"Tick {tk}: q{q} illegal move")
            q_busy_until[q] = tk + 1

        for ev in rec["events"]:
            kind = ev["kind"]
            if kind == "H":
                expected_orient[ev["qubits"][0]] ^= 1
            elif kind == "ROTATE_START":
                q, buf = ev["qubit"], tuple(ev["buf"])
                for d_tk in range(tk, tk + 3):
                    if (
                        buf in pos_a.values()
                        or buf in magic_set
                        or buf in corridor_lock[d_tk]
                        or buf in rot_buf_lock[d_tk]
                    ):
                        violations.append(f"Tick {d_tk}: ROTATE buf {buf} conflict")
                    rot_buf_lock[d_tk].add(buf)
                q_busy_until[q] = tk + 3
                pending_flip[tk + 3].append(q)
            elif kind in {"S", "SDG"}:
                q = ev["qubits"][0]
                path = [tuple(p) for p in ev["path"]]
                buf = path[1]
                d0 = (buf[0] - path[0][0], buf[1] - path[0][1])
                if d0 not in orig_sched.allowed_dirs(q, "Z", ori_b):
                    violations.append(f"Tick {tk}: S/SDG invalid Z exit")
                if buf in pos_a.values() or buf in magic_set or buf in corridor_lock[tk] or buf in rot_buf_lock[tk]:
                    violations.append(f"Tick {tk}: S/SDG buf conflict")
                corridor_lock[tk].add(buf)
                q_busy_until[q] = tk + 1
            elif kind in {"T", "TDG"}:
                q = ev["qubits"][0]
                path = [tuple(p) for p in ev["path"]]
                fac = path[-1]
                d0 = (path[1][0] - path[0][0], path[1][1] - path[0][1])
                if d0 not in orig_sched.allowed_dirs(q, "Z", ori_b):
                    violations.append(f"Tick {tk}: T/TDG invalid Z exit")
                sl = audit_slots[fac]
                if not sl or sl[0] > tk:
                    violations.append(f"Tick {tk}: Factory {fac} not ready")
                else:
                    sl[0] = tk + 1 + prep_ticks
                    sl.sort()
                for c in path[1:-1]:
                    if c in pos_a.values() or c in magic_set or c in corridor_lock[tk] or c in rot_buf_lock[tk]:
                        violations.append(f"Tick {tk}: T corridor conflict")
                    corridor_lock[tk].add(c)
                q_busy_until[q] = tk + 1
            elif kind == "CX":
                c_q, t_q = ev["qubits"]
                path = [tuple(p) for p in ev["path"]]
                d0 = (path[1][0] - path[0][0], path[1][1] - path[0][1])
                d_end = (path[-2][0] - path[-1][0], path[-2][1] - path[-1][1])
                if d0 not in orig_sched.allowed_dirs(c_q, "Z", ori_b):
                    violations.append(f"Tick {tk}: CX ctrl invalid Z exit")
                if d_end not in orig_sched.allowed_dirs(t_q, "X", ori_b):
                    violations.append(f"Tick {tk}: CX tgt invalid X entry")
                for d_tk in (tk, tk + 1):
                    for c in path[1:-1]:
                        if c in pos_a.values() or c in magic_set or c in corridor_lock[d_tk] or c in rot_buf_lock[d_tk]:
                            violations.append(f"Tick {d_tk}: CX corridor conflict")
                        corridor_lock[d_tk].add(c)
                q_busy_until[c_q] = tk + 2
                q_busy_until[t_q] = tk + 2

        for q in range(n_q):
            if ori_a[q] != expected_orient[q]:
                violations.append(f"Tick {tk}: q{q} orient_after mismatch")
    return violations

def run_single_schedule(
    orig_sched,
    circuit,
    w: int,
    h: int,
    init_positions: dict[int, tuple[int, int]],
    magic_list: list[tuple[int, int]],
    cell_roles: dict[tuple[int, int], str],
    prep_ticks: int = 10,
    factories_per_port: int = 5,
    balance_weight: float = 1.5,
    cx_first_priority: bool = False,
    jitter_seed: int | None = None,
    jitter_amp: float = 0.05,
    record_trace: bool = True,
) -> dict:
    """
    核心排程器（支援：
    - 基準模式: cx_first_priority=False, jitter_seed=None -> 精準復現 52t/55t/56t 基準
    - 5.1 分布評估: jitter_seed != None -> 對優先序加入微幅隨機擾動
    - 5.2 最少彈性者優先: cx_first_priority=True -> CX 優先鎖路、彈性 T 閘退讓
    )"""
    rng = random.Random(jitter_seed) if jitter_seed is not None else None
    magic_set = set(magic_list)
    legal_park_cells = {xy for xy, role in cell_roles.items() if role in {"island", "parking"}}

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
            h_val = min(abs(nx - g[0]) + abs(ny - g[1]) + pen.get(g, 0.0) for g in goals)
            heapq.heappush(pq, (1.0 + h_val, 0, 1, nx, ny, d_idx, [start, (nx, ny)]))
            best[(nx, ny, d_idx)] = (1.0, 0)
        while pq:
            _, turns, steps, x, y, d_idx, path = heapq.heappop(pq)
            if (float(steps), turns) > best.get((x, y, d_idx), (1e18, 10**9)):
                continue
            for nd_idx, (dx, dy) in enumerate(DIRS):
                nx, ny = x + dx, y + dy
                if not (0 <= nx < w and 0 <= ny < h) or (nx, ny) in path or ((nx, ny) in blocked and (nx, ny) not in goals):
                    continue
                nturns = turns + (0 if nd_idx == d_idx else 1)
                nsteps = steps + 1
                if (nx, ny) in goals:
                    if a_goal is None or (-dx, -dy) in a_goal:
                        return path + [(nx, ny)], nturns
                    continue
                st = (nx, ny, nd_idx)
                if (float(nsteps), nturns) < best.get(st, (1e18, 10**9)):
                    best[st] = (float(nsteps), nturns)
                    h_val = min(abs(nx - g[0]) + abs(ny - g[1]) + pen.get(g, 0.0) for g in goals)
                    heapq.heappush(pq, (float(nsteps) + h_val, nturns, nsteps, nx, ny, nd_idx, path + [(nx, ny)]))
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
    rot_cnt, t_stall_ticks, tick = 0, 0, 0
    max_ticks = len(circuit.routable_ops) * 5 + 100

    # 為每個閘門生成固定微小擾動鍵（若有啟用種子）
    gid_jitter = {gid: (rng.uniform(-jitter_amp, jitter_amp) if rng is not None else 0.0) for gid in circuit.routable_ops}

    def op_sort_key(gid: int):
        op = circuit.routable_ops[gid]
        # 5.2 最少彈性者優先：CX 只有唯一終點優先排，T/S 有多座工廠彈性退讓
        type_rank = 0 if (cx_first_priority and op.op == "cx") else (1 if cx_first_priority else 0)
        return (type_rank, -(rem_depth[gid] + gid_jitter[gid]), gid)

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
            if record_trace:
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
                    started_this_tick += 1
                else:
                    route_failed_ops.append(op)

        if has_t_waiting:
            t_stall_ticks += 1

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
                    break

        if record_trace:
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

    violations = []
    if record_trace:
        violations = strict_audit_trace(orig_sched, circuit, tick_records, op_exec_log, magic_list, prep_ticks, factories_per_port)
        assert not violations, f"Audit failed: {violations[:5]}"

    return {
        "circuit": circuit.name,
        "board": f"{w}x{h}",
        "mapping_mode": "opening_deliberate_yield",
        "cx_first_priority": cx_first_priority,
        "prep_ticks": prep_ticks,
        "factories_per_port": factories_per_port,
        "total_ticks": tick,
        "completed": f"{len(done)}/{len(circuit.routable_ops)}",
        "rotations": rot_cnt,
        "t_stall_ticks": t_stall_ticks,
        "audit_passed": len(violations) == 0,
        "violations": violations,
        "factory_usage": {f"({m[0]},{m[1]})": c for m, c in usage_count.items()},
        "ticks": tick_records,
    }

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
        "prep_ticks": prep_ticks
    }


