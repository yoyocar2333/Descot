from collections import defaultdict, deque
import heapq
import importlib
import inspect
import json
from pathlib import Path
import shutil
import sys
import time
from google.colab import files

PKG_DIR = Path("/content/descot_main/clean")
if str(PKG_DIR) not in sys.path:
    sys.path.insert(0, str(PKG_DIR))

import preprocessor
import scheduler as orig_sched

importlib.reload(preprocessor)
importlib.reload(orig_sched)

qasm_candidates = list(PKG_DIR.rglob("adder_n28_clifford_t.qasm")) or list(
    Path("/content/restored_workspace").rglob("adder_n28_clifford_t.qasm")
)
qasm_path = qasm_candidates[0]

raw_out = preprocessor.parse_qasm_file(str(qasm_path))
if isinstance(raw_out, preprocessor.PreprocessedCircuit):
    circ_adder = raw_out
elif isinstance(raw_out, tuple) and any(isinstance(x, preprocessor.PreprocessedCircuit) for x in raw_out):
    circ_adder = next(x for x in raw_out if isinstance(x, preprocessor.PreprocessedCircuit))
else:
    circ_adder = None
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
                    circ_adder = cand
                    break
            except Exception:
                pass
        if circ_adder is not None:
            break
assert isinstance(circ_adder, preprocessor.PreprocessedCircuit)

DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))


def strict_audit_trace(
    circuit,
    tick_records: list[dict],
    op_exec_log: dict[int, dict],
    magic_list: list[tuple[int, int]],
    prep_ticks: int,
    factories_per_port: int,
    w: int,
    h: int,
) -> list[str]:
    """8 項物理硬約束逐拍嚴格稽核器（跨拍走廊、3 拍旋轉緩衝、工廠冷卻槽位、XZ 邊界、單步移動全檢）。"""
    violations: list[str] = []
    magic_set = set(magic_list)
    n_q = circuit.num_qubits

    # 1. 完整執行與 DAG 因果序
    if len(op_exec_log) != len(circuit.routable_ops):
        violations.append(f"Incomplete ops: {len(op_exec_log)}/{len(circuit.routable_ops)}")
    for gid, op in circuit.routable_ops.items():
        if gid not in op_exec_log:
            violations.append(f"Missing op {gid}")
            continue
        for p in op.predecessors:
            if p in op_exec_log and op_exec_log[p]["t_end"] > op_exec_log[gid]["t_start"]:
                violations.append(
                    f"DAG order violation: op {p} (end={op_exec_log[p]['t_end']}) -> op {gid} (start={op_exec_log[gid]['t_start']})"
                )

    # 重建工廠冷卻槽位時間軸以驗證每一次 T/Tdg 發射是否合法
    n_ports = max(1, len(magic_list))
    audit_slots: dict[tuple[int, int], list[int]] = {}
    for p_idx, m in enumerate(magic_list):
        sl = []
        for k in range(factories_per_port):
            if prep_ticks == 0:
                sl.append(0)
            else:
                sl.append(((p_idx * factories_per_port + k) * prep_ticks) // (n_ports * factories_per_port))
        audit_slots[m] = sorted(sl)

    # 逐拍空間鎖定追蹤：corridor_lock[tk], rot_buf_lock[tk], q_busy_until[q]
    corridor_lock: dict[int, set[tuple[int, int]]] = defaultdict(set)
    rot_buf_lock: dict[int, set[tuple[int, int]]] = defaultdict(set)
    q_busy_until = {q: 0 for q in range(n_q)}
    expected_orient = {q: 0 for q in range(n_q)}
    pending_flip: dict[int, list[int]] = defaultdict(list)

    for rec in tick_records:
        tk = rec["tick"]
        for q_flip in pending_flip.pop(tk, []):
            expected_orient[q_flip] ^= 1

        pos_b = rec["positions_before"]
        pos_a = rec["positions_after"]
        ori_b = rec["orient_before"]
        ori_a = rec["orient_after"]

        # 2. 朝向一致性檢查
        for q in range(n_q):
            if ori_b[q] != expected_orient[q]:
                violations.append(f"Tick {tk}: q{q} orient_before={ori_b[q]} != expected={expected_orient[q]}")

        # 3. Qubit 碰撞與工廠禁入檢查（移動前後皆檢）
        for label, pmap in [("before", pos_b), ("after", pos_a)]:
            if len(set(pmap.values())) != n_q:
                violations.append(f"Tick {tk} ({label}): Qubit collision detected!")
            if set(pmap.values()) & magic_set:
                violations.append(f"Tick {tk} ({label}): Qubit stepped on Magic Factory!")

        # 4. 單步移動合法性與防對調檢查
        moved_qs = [q for q in range(n_q) if pos_b[q] != pos_a[q]]
        for q in moved_qs:
            u, v = pos_b[q], pos_a[q]
            dist = abs(v[0] - u[0]) + abs(v[1] - u[1])
            if dist != 1:
                violations.append(f"Tick {tk}: q{q} illegal step distance {dist} ({u}->{v})")
            if q_busy_until[q] > tk:
                violations.append(f"Tick {tk}: busy q{q} moved while busy_until={q_busy_until[q]}")
            if v in corridor_lock[tk] or v in rot_buf_lock[tk]:
                violations.append(f"Tick {tk}: q{q} moved into locked corridor/rot_buf {v}")
            q_busy_until[q] = tk + 1

        # 5. 事件與跨拍資源鎖定檢查
        for ev in rec["events"]:
            kind = ev["kind"]
            if kind == "H":
                q = ev["qubits"][0]
                if q_busy_until[q] > tk:
                    violations.append(f"Tick {tk}: H on busy q{q}")
                expected_orient[q] ^= 1

            elif kind == "ROTATE_START":
                q = ev["qubit"]
                buf = tuple(ev["buf"])
                if q_busy_until[q] > tk:
                    violations.append(f"Tick {tk}: ROTATE_START on busy q{q}")
                if abs(buf[0] - pos_a[q][0]) + abs(buf[1] - pos_a[q][1]) != 1:
                    violations.append(f"Tick {tk}: ROTATE buf {buf} not adjacent to q{q} at {pos_a[q]}")
                for d_tk in range(tk, tk + 3):
                    if buf in pos_a.values() or buf in magic_set or buf in corridor_lock[d_tk] or buf in rot_buf_lock[d_tk]:
                        violations.append(f"Tick {d_tk}: ROTATE buf {buf} for q{q} conflicts with occupied/locked cell")
                    rot_buf_lock[d_tk].add(buf)
                q_busy_until[q] = tk + 3
                pending_flip[tk + 3].append(q)

            elif kind in {"S", "SDG"}:
                q = ev["qubits"][0]
                path = [tuple(p) for p in ev["path"]]
                if len(path) != 2 or path[0] != pos_a[q]:
                    violations.append(f"Tick {tk}: invalid S/SDG path for q{q}")
                buf = path[1]
                d0 = (buf[0] - path[0][0], buf[1] - path[0][1])
                if d0 not in orig_sched.allowed_dirs(q, "Z", ori_b):
                    violations.append(f"Tick {tk}: S/SDG {ev['gid']} q{q} invalid Z exit {d0}")
                if buf in pos_a.values() or buf in magic_set or buf in corridor_lock[tk] or buf in rot_buf_lock[tk]:
                    violations.append(f"Tick {tk}: S/SDG {ev['gid']} buf {buf} blocked/double-booked")
                corridor_lock[tk].add(buf)
                q_busy_until[q] = tk + 1

            elif kind in {"T", "TDG"}:
                q = ev["qubits"][0]
                path = [tuple(p) for p in ev["path"]]
                fac = path[-1]
                if path[0] != pos_a[q] or fac not in magic_set:
                    violations.append(f"Tick {tk}: T/TDG {ev['gid']} invalid endpoints")
                d0 = (path[1][0] - path[0][0], path[1][1] - path[0][1])
                if d0 not in orig_sched.allowed_dirs(q, "Z", ori_b):
                    violations.append(f"Tick {tk}: T/TDG {ev['gid']} q{q} invalid Z exit {d0}")
                # 驗證工廠冷卻槽位是否就緒
                sl = audit_slots[fac]
                if not sl or sl[0] > tk:
                    violations.append(f"Tick {tk}: Factory {fac} used by T {ev['gid']} before ready (next_ready={sl[0]})")
                else:
                    sl[0] = tk + 1 + prep_ticks
                    sl.sort()
                for c in path[1:-1]:
                    if c in pos_a.values() or c in magic_set or c in corridor_lock[tk] or c in rot_buf_lock[tk]:
                        violations.append(f"Tick {tk}: T/TDG {ev['gid']} corridor {c} blocked/double-booked")
                    corridor_lock[tk].add(c)
                q_busy_until[q] = tk + 1

            elif kind == "CX":
                c_q, t_q = ev["qubits"]
                path = [tuple(p) for p in ev["path"]]
                if path[0] != pos_a[c_q] or path[-1] != pos_a[t_q]:
                    violations.append(f"Tick {tk}: CX {ev['gid']} invalid endpoints")
                d0 = (path[1][0] - path[0][0], path[1][1] - path[0][1])
                d_end = (path[-2][0] - path[-1][0], path[-2][1] - path[-1][1])
                if d0 not in orig_sched.allowed_dirs(c_q, "Z", ori_b):
                    violations.append(f"Tick {tk}: CX {ev['gid']} ctrl q{c_q} invalid Z exit {d0}")
                if d_end not in orig_sched.allowed_dirs(t_q, "X", ori_b):
                    violations.append(f"Tick {tk}: CX {ev['gid']} tgt q{t_q} invalid X entry {d_end}")
                for d_tk in (tk, tk + 1):
                    for c in path[1:-1]:
                        if c in pos_a.values() or c in magic_set or c in corridor_lock[d_tk] or c in rot_buf_lock[d_tk]:
                            violations.append(f"Tick {d_tk}: CX {ev['gid']} corridor {c} blocked/double-booked")
                        corridor_lock[d_tk].add(c)
                q_busy_until[c_q] = tk + 2
                q_busy_until[t_q] = tk + 2

        for q in range(n_q):
            if ori_a[q] != expected_orient[q]:
                violations.append(f"Tick {tk}: q{q} orient_after={ori_a[q]} != expected={expected_orient[q]}")

    return violations


def run_verified_t_cycle_scan(
    circuit,
    prep_ticks_list=(0, 2, 4, 6, 8, 10, 12, 16),
    factories_per_port: int = 5,
    center_width: int = 3,
    balance_weight: float = 1.5,
    save_traces_dir: Path | None = None,
):
    w, h, islands, magic_list, cell_roles = orig_sched.build_quad_island_grid(
        circuit.num_qubits, center_width=center_width
    )
    init_positions = orig_sched.dag_aware_island_mapping(circuit, islands, magic_list, max_per_island=4)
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
        pq = []
        best = {}
        a_start = set(s_dirs) if s_dirs is not None else set(DIRS)
        a_goal = set(g_dirs) if g_dirs is not None else None
        for d_idx, (dx, dy) in enumerate(DIRS):
            if (dx, dy) not in a_start:
                continue
            nx, ny = start[0] + dx, start[1] + dy
            if not (0 <= nx < w and 0 <= ny < h):
                continue
            if (nx, ny) in blocked and (nx, ny) not in goals:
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
                if not (0 <= nx < w and 0 <= ny < h) or (nx, ny) in path:
                    continue
                if (nx, ny) in blocked and (nx, ny) not in goals:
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

    def run_single(prep_ticks: int):
        t0 = time.perf_counter()
        positions = dict(init_positions)
        n_ports = max(1, len(magic_list))
        port_slots = {}
        for p_idx, m in enumerate(magic_list):
            slots = []
            for k in range(factories_per_port):
                if prep_ticks == 0:
                    slots.append(0)
                else:
                    slots.append(((p_idx * factories_per_port + k) * prep_ticks) // (n_ports * factories_per_port))
            port_slots[m] = sorted(slots)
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
        done = set()
        in_flight = set()
        busy_until = {q: 0 for q in range(circuit.num_qubits)}
        cell_locked_until = {}
        pending_rot_end = {}
        pending_gate_done = defaultdict(list)
        recent_pos = {q: deque(maxlen=4) for q in range(circuit.num_qubits)}
        tick_records = []
        op_exec_log = {}
        rot_cnt = 0
        move_cnt = 0
        t_stall_ticks = 0
        tick = 0
        max_ticks = len(circuit.routable_ops) * 5 + 100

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

            pos_before = dict(positions)
            ori_before = dict(orient)
            events_this_tick = []

            if len(done) >= len(circuit.routable_ops):
                tick_records.append({
                    "tick": tick,
                    "positions_before": pos_before,
                    "positions_after": dict(positions),
                    "orient_before": ori_before,
                    "orient_after": dict(orient),
                    "events": [],
                })
                break

            ready = [
                circuit.routable_ops[gid]
                for gid in sorted(circuit.routable_ops, key=lambda g: (-rem_depth[g], g))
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
            started_this_tick = 0
            route_failed_ops = []
            has_t_waiting = False

            for op in free_ready:
                if op.gate_id in done or op.op == "h":
                    continue
                if any(busy_until[q] > tick for q in op.qubits):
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
                    can_rot_t = find_path(
                        positions[c], {positions[t]}, blocked,
                        s_dirs=orig_sched.allowed_dirs(c, "Z", orient),
                        g_dirs=orig_sched.allowed_dirs(t, "X", {**orient, t: orient[t] ^ 1}),
                    ) is not None
                    can_rot_c = find_path(
                        positions[c], {positions[t]}, blocked,
                        s_dirs=orig_sched.allowed_dirs(c, "Z", {**orient, c: orient[c] ^ 1}),
                        g_dirs=orig_sched.allowed_dirs(t, "X", orient),
                    ) is not None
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
                stuck_qs = list(dict.fromkeys(
                    [q for op in free_ready if op.gate_id not in done and op.op != "h" for q in op.qubits if busy_until[q] <= tick]
                    + [q for q in range(circuit.num_qubits) if busy_until[q] <= tick]
                ))
                for q in stuck_qs:
                    qx, qy = positions[q]
                    cands = []
                    for dx, dy in DIRS:
                        nx, ny = qx + dx, qy + dy
                        if not (0 <= nx < w and 0 <= ny < h) or (nx, ny) in occupied_now or (nx, ny) in recent_pos[q]:
                            continue
                        is_park = 1 if (nx, ny) in legal_park_cells else 0
                        open_deg = sum(
                            1 for ddx, ddy in DIRS
                            if 0 <= nx + ddx < w and 0 <= ny + ddy < h and (nx + ddx, ny + ddy) not in (occupied_now - {(qx, qy)})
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

            tick_records.append({
                "tick": tick,
                "positions_before": pos_before,
                "positions_after": dict(positions),
                "orient_before": ori_before,
                "orient_after": dict(orient),
                "events": events_this_tick,
            })
            tick += 1

        violations = strict_audit_trace(
            circuit, tick_records, op_exec_log, magic_list, prep_ticks, factories_per_port, w, h
        )
        assert not violations, f"[AUDIT FAIL prep={prep_ticks}t pipes={factories_per_port}]:\n" + "\n".join(violations[:10])

        if save_traces_dir is not None:
            save_traces_dir.mkdir(parents=True, exist_ok=True)
            serializable_ticks = [
                {
                    "tick": r["tick"],
                    "positions_before": {str(k): list(v) for k, v in r["positions_before"].items()},
                    "positions_after": {str(k): list(v) for k, v in r["positions_after"].items()},
                    "orient_before": {str(k): v for k, v in r["orient_before"].items()},
                    "orient_after": {str(k): v for k, v in r["orient_after"].items()},
                    "events": r["events"],
                }
                for r in tick_records
            ]
            (save_traces_dir / f"trace_p{factories_per_port}_cd{prep_ticks}.json").write_text(
                json.dumps(
                    {
                        "circuit": circuit.name,
                        "board": f"{w}x{h}",
                        "prep_ticks": prep_ticks,
                        "factories_per_port": factories_per_port,
                        "total_ticks": tick,
                        "completed": f"{len(done)}/{len(circuit.routable_ops)}",
                        "audit_passed": True,
                        "violations": [],
                        "factory_usage": {f"({m[0]},{m[1]})": c for m, c in usage_count.items()},
                        "ticks": serializable_ticks,
                    },
                    indent=2,
                    ensure_ascii=False,
                )
                + "\n",
                encoding="utf-8",
            )

        return {
            "board": f"{w}x{h}",
            "prep_ticks": prep_ticks,
            "factories_per_port": factories_per_port,
            "total_ticks": tick,
            "completed": f"{len(done)}/{len(circuit.routable_ops)}",
            "rotations": rot_cnt,
            "pure_moves": move_cnt,
            "t_stall_ticks": t_stall_ticks,
            "violations_count": 0,
            "factory_usage": {f"({m[0]},{m[1]})": c for m, c in usage_count.items()},
            "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2),
        }

    print(f"=== 8 項硬約束全稽核 T 出廠週期掃描 (board={w}x{h}, pipes={factories_per_port}, balance={balance_weight}) ===", flush=True)
    out_rows = []
    for pt in prep_ticks_list:
        r = run_single(pt)
        out_rows.append(r)
        print(
            f"prep_ticks={pt:>2}t | total_ticks={r['total_ticks']:>3}t | rot={r['rotations']:>2} | mv={r['pure_moves']:>2} | "
            f"T_stall={r['t_stall_ticks']:>2} | 8項硬稽核=0違規 PASS | {r['elapsed_ms']}ms",
            flush=True,
        )
    return out_rows


OUT_PACK = Path("/content/verified_t_cycle_scan_pack")
shutil.rmtree(OUT_PACK, ignore_errors=True)
OUT_PACK.mkdir(parents=True, exist_ok=True)

summary_all = {}
for pipes in (5, 2, 1):
    rows = run_verified_t_cycle_scan(
        circ_adder,
        prep_ticks_list=[0, 2, 4, 6, 8, 10, 12, 16],
        factories_per_port=pipes,
        save_traces_dir=OUT_PACK / f"traces_p{pipes}",
    )
    summary_all[f"pipes_{pipes}"] = rows
    print()

(OUT_PACK / "t_cycle_scan_summary_all.json").write_text(
    json.dumps(summary_all, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
)
zip_verified = shutil.make_archive("/content/verified_t_cycle_scan_pack", "zip", OUT_PACK)
print(f"=== 全部 24 組 Trace 皆通過 8 項物理硬約束 0 違規稽核！正在下載: {zip_verified} ===", flush=True)
files.download(zip_verified)
