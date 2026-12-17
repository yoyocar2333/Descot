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
import matplotlib.pyplot as plt
import numpy as np

# 1. 確保還原後的乾淨基準模組可用（若已載入則直接重載）
REPO_DIR = Path("/content/descot_main")
PKG_DIR = REPO_DIR / "clean"
if not (PKG_DIR / "scheduler.py").exists():
    import subprocess
    shutil.rmtree(REPO_DIR, ignore_errors=True)
    subprocess.run(
        [
            "bash",
            "-c",
            "git clone --depth 1 --branch exp/xz-aware-tactical https://github.com/yoyocar2333/Descot.git /content/descot_main",
        ],
        check=True,
    )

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


def build_sparse_28_32_mapping(circuit, islands: list[list[tuple[int, int]]], magic_list: list[tuple[int, int]]):
    """
    將 28 顆量子位安排到 32 個稀疏島槽（每座 2x2 島群最多佔用 3 格，共 4 座島 -> 32 格中留出 4 個空槽位）。
    依 DAG 互動共現強度與剩餘深度排序，讓高互動量子位靠近彼此與就近工廠。
    """
    all_island_cells = [cell for isl in islands for cell in isl]
    assert len(all_island_cells) >= 32, f"島槽總數不足 32: {len(all_island_cells)}"
    slot_pool = all_island_cells[:32]
    spare_slots = all_island_cells[32:]

    rem_depth = {}
    for gid in sorted(circuit.routable_ops, reverse=True):
        op = circuit.routable_ops[gid]
        dur = 2 if op.op == "cx" else (1 if op.op in {"t", "tdg", "s", "sdg"} else 0)
        succs = [s_id for s_id, s_op in circuit.routable_ops.items() if gid in s_op.predecessors]
        rem_depth[gid] = dur if not succs else dur + max(rem_depth[s] for s in succs)

    co_weight: dict[tuple[int, int], float] = defaultdict(float)
    q_priority: dict[int, float] = defaultdict(float)
    for gid, op in circuit.routable_ops.items():
        w_op = 1.0 + 0.1 * rem_depth[gid]
        for q in op.qubits:
            q_priority[q] += w_op
        if len(op.qubits) == 2:
            a, b = op.qubits[0], op.qubits[1]
            co_weight[(a, b)] += w_op
            co_weight[(b, a)] += w_op

    ordered_qs = sorted(range(circuit.num_qubits), key=lambda q: (-q_priority[q], q))
    assigned: dict[int, tuple[int, int]] = {}
    used_slots: set[tuple[int, int]] = set()
    isl_load = [0] * len(islands)
    cell_to_isl = {cell: idx for idx, isl in enumerate(islands) for cell in isl}

    for q in ordered_qs:
        best_cell = None
        best_score = float("inf")
        for cell in slot_pool:
            if cell in used_slots:
                continue
            i_idx = cell_to_isl.get(cell, -1)
            # 每座 2x2 島群最多放 3 顆位元（留 1 格稀疏空槽）
            if i_idx >= 0 and isl_load[i_idx] >= 3:
                continue
            partner_cost = 0.0
            for prev_q, prev_xy in assigned.items():
                cw = co_weight.get((q, prev_q), 0.0)
                if cw > 0.0:
                    dist = abs(cell[0] - prev_xy[0]) + abs(cell[1] - prev_xy[1])
                    partner_cost += cw * dist
            fac_dist = min(abs(cell[0] - m[0]) + abs(cell[1] - m[1]) for m in magic_list) if magic_list else 0
            balance_cost = (isl_load[i_idx] * 2.5) if i_idx >= 0 else 0.0
            score = partner_cost + 0.35 * fac_dist + balance_cost
            if score < best_score:
                best_score = score
                best_cell = cell

        if best_cell is None:
            best_cell = next(c for c in all_island_cells if c not in used_slots)

        assigned[q] = best_cell
        used_slots.add(best_cell)
        if best_cell in cell_to_isl:
            isl_load[cell_to_isl[best_cell]] += 1

    return assigned, slot_pool, spare_slots


def strict_audit_trace(
    circuit,
    tick_records: list[dict],
    op_exec_log: dict[int, dict],
    magic_list: list[tuple[int, int]],
    prep_ticks: int,
    factories_per_port: int,
) -> list[str]:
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
        sl = []
        for k in range(factories_per_port):
            if prep_ticks == 0:
                sl.append(0)
            else:
                sl.append(((p_idx * factories_per_port + k) * prep_ticks) // (n_ports * factories_per_port))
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

        pos_b = rec["positions_before"]
        pos_a = rec["positions_after"]
        ori_b = rec["orient_before"]
        ori_a = rec["orient_after"]

        for q in range(n_q):
            if ori_b[q] != expected_orient[q]:
                violations.append(f"Tick {tk}: q{q} orient_before mismatch")

        for label, pmap in [("before", pos_b), ("after", pos_a)]:
            if len(set(pmap.values())) != n_q:
                violations.append(f"Tick {tk} ({label}): Qubit collision")
            if set(pmap.values()) & magic_set:
                violations.append(f"Tick {tk} ({label}): Stepped on factory")

        moved_qs = [q for q in range(n_q) if pos_b[q] != pos_a[q]]
        for q in moved_qs:
            u, v = pos_b[q], pos_a[q]
            if abs(v[0] - u[0]) + abs(v[1] - u[1]) != 1:
                violations.append(f"Tick {tk}: q{q} illegal move {u}->{v}")
            if q_busy_until[q] > tk or v in corridor_lock[tk] or v in rot_buf_lock[tk]:
                violations.append(f"Tick {tk}: q{q} move lock conflict")
            q_busy_until[q] = tk + 1

        for ev in rec["events"]:
            kind = ev["kind"]
            if kind == "H":
                expected_orient[ev["qubits"][0]] ^= 1
            elif kind == "ROTATE_START":
                q = ev["qubit"]
                buf = tuple(ev["buf"])
                for d_tk in range(tk, tk + 3):
                    if buf in pos_a.values() or buf in magic_set or buf in corridor_lock[d_tk] or buf in rot_buf_lock[d_tk]:
                        violations.append(f"Tick {d_tk}: ROTATE buf {buf} conflict")
                    rot_buf_lock[d_tk].add(buf)
                q_busy_until[q] = tk + 3
                pending_flip[tk + 3].append(q)
            elif kind in {"S", "SDG"}:
                path = [tuple(p) for p in ev["path"]]
                buf = path[1]
                if buf in pos_a.values() or buf in magic_set or buf in corridor_lock[tk] or buf in rot_buf_lock[tk]:
                    violations.append(f"Tick {tk}: S/SDG buf {buf} conflict")
                corridor_lock[tk].add(buf)
                q_busy_until[ev["qubits"][0]] = tk + 1
            elif kind in {"T", "TDG"}:
                path = [tuple(p) for p in ev["path"]]
                fac = path[-1]
                sl = audit_slots[fac]
                if not sl or sl[0] > tk:
                    violations.append(f"Tick {tk}: Factory {fac} not ready")
                else:
                    sl[0] = tk + 1 + prep_ticks
                    sl.sort()
                for c in path[1:-1]:
                    if c in pos_a.values() or c in magic_set or c in corridor_lock[tk] or c in rot_buf_lock[tk]:
                        violations.append(f"Tick {tk}: T corridor {c} conflict")
                    corridor_lock[tk].add(c)
                q_busy_until[ev["qubits"][0]] = tk + 1
            elif kind == "CX":
                c_q, t_q = ev["qubits"]
                path = [tuple(p) for p in ev["path"]]
                for d_tk in (tk, tk + 1):
                    for c in path[1:-1]:
                        if c in pos_a.values() or c in magic_set or c in corridor_lock[d_tk] or c in rot_buf_lock[d_tk]:
                            violations.append(f"Tick {d_tk}: CX corridor {c} conflict")
                        corridor_lock[d_tk].add(c)
                q_busy_until[c_q] = tk + 2
                q_busy_until[t_q] = tk + 2

        for q in range(n_q):
            if ori_a[q] != expected_orient[q]:
                violations.append(f"Tick {tk}: q{q} orient_after mismatch")

    return violations


def run_sparse_heuristic_scan(circuit, prep_ticks_list=(0, 2, 4, 6, 8, 10, 12, 16), pipes_list=(5, 2, 1), balance_weight=1.5):
    w, h, islands, magic_list, cell_roles = orig_sched.build_quad_island_grid(
        circuit.num_qubits, center_width=3
    )
    init_positions, _, _ = build_sparse_28_32_mapping(circuit, islands, magic_list)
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

    out_dir = Path("/content/sparse_28_32_heuristic_pack")
    shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    summary_all = {}

    for pipes in pipes_list:
        (out_dir / f"traces_p{pipes}").mkdir(parents=True, exist_ok=True)
        rows = []
        for prep_ticks in prep_ticks_list:
            positions = dict(init_positions)
            n_ports = max(1, len(magic_list))
            port_slots = {}
            for p_idx, m in enumerate(magic_list):
                slots = []
                for k in range(pipes):
                    if prep_ticks == 0:
                        slots.append(0)
                    else:
                        slots.append(((p_idx * pipes + k) * prep_ticks) // (n_ports * pipes))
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

            violations = strict_audit_trace(circuit, tick_records, op_exec_log, magic_list, prep_ticks, pipes)
            assert not violations, f"Audit failed for p={pipes}, cd={prep_ticks}: {violations[:5]}"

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
            (out_dir / f"traces_p{pipes}" / f"trace_p{pipes}_cd{prep_ticks}.json").write_text(
                json.dumps(
                    {
                        "circuit": circuit.name,
                        "board": f"{w}x{h}",
                        "mapping_mode": "sparse_28_32_dag_aware",
                        "prep_ticks": prep_ticks,
                        "factories_per_port": pipes,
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

            rows.append({
                "prep_ticks": prep_ticks,
                "factories_per_port": pipes,
                "total_ticks": tick,
                "rotations": rot_cnt,
                "t_stall_ticks": t_stall_ticks,
            })
            print(f"[Sparse 28/32 | p={pipes}, cd={prep_ticks:>2}t] ticks={tick:>3}t | rot={rot_cnt:>2} | stall={t_stall_ticks:>2} | 0違規 PASS", flush=True)

        summary_all[f"pipes_{pipes}"] = rows

    (out_dir / "t_cycle_scan_summary_all.json").write_text(json.dumps(summary_all, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out_dir, summary_all, init_positions, magic_list


pack_dir, summary, init_pos, magic_coords = run_sparse_heuristic_scan(circ_adder)

# 2. 繪製與前一張完全同版面的 4-Panel 診斷圖（Sparse 28/32 Heuristic 版）
plt.rcParams["axes.unicode_minus"] = False
fig, axes = plt.subplots(2, 2, figsize=(16, 11), dpi=150)
fig.suptitle("DeSCoT (13x11 Adder-n28 | Sparse 28/32 Heuristic) Strict 8-Rule Audited Trace Analysis", fontsize=14.5, fontweight="bold", y=0.98)

# Panel A
ax1 = axes[0, 0]
colors = {5: "#1f77b4", 2: "#ff7f0e", 1: "#d62728"}
markers = {5: "o", 2: "s", 1: "^"}
for p in (5, 2, 1):
    rows = summary[f"pipes_{p}"]
    xs = [r["prep_ticks"] for r in rows]
    ys = [r["total_ticks"] for r in rows]
    stalls = [r["t_stall_ticks"] for r in rows]
    ax1.plot(xs, ys, marker=markers[p], lw=2.2, color=colors[p], label=f"Total Ticks (pipes={p})")
    ax1.plot(xs, stalls, marker=markers[p], lw=1.4, ls="--", alpha=0.7, color=colors[p], label=f"T-Stall Ticks (pipes={p})")

ax1.axvline(2, color="gray", ls=":", lw=1.2)
ax1.text(2.2, max(r["total_ticks"] for r in summary["pipes_1"]) * 0.85, "Knee Point (pipes=1)\nRouting -> Factory Bound", fontsize=9, color="#444444")
ax1.set_title("A. Total Latency & T-Factory Starvation vs. Cooldown (Sparse 28/32)", fontsize=11, fontweight="bold")
ax1.set_xlabel("T-Factory Cooldown (prep_ticks)")
ax1.set_ylabel("Ticks")
ax1.grid(True, alpha=0.3)
ax1.legend(fontsize=8.5, ncol=2, loc="upper left")

# Panel B
ax2 = axes[0, 1]
ax2_t = ax2.twinx()
for p in (5, 2, 1):
    rows = summary[f"pipes_{p}"]
    xs = [r["prep_ticks"] for r in rows]
    rots = [r["rotations"] for r in rows]
    ax2.plot(xs, rots, marker=markers[p], lw=2.2, color=colors[p], label=f"Rotations (pipes={p})")

    avg_t_lens = []
    for r in rows:
        tr = json.loads((pack_dir / f"traces_p{p}" / f"trace_p{p}_cd{r['prep_ticks']}.json").read_text(encoding="utf-8"))
        tl = [len(ev["path"]) - 1 for tk in tr["ticks"] for ev in tk["events"] if ev["kind"] in {"T", "TDG"}]
        avg_t_lens.append(sum(tl) / max(1, len(tl)))
    ax2_t.plot(xs, avg_t_lens, marker="x", lw=1.5, ls="--", color=colors[p], alpha=0.75, label=f"Avg T-Len (pipes={p})")

ax2.set_title("B. Starvation-Induced Rotation Thrashing & T-Path Detour", fontsize=11, fontweight="bold")
ax2.set_xlabel("T-Factory Cooldown (prep_ticks)")
ax2.set_ylabel("Total Rotations (3-tick each)")
ax2_t.set_ylabel("Avg T-Gate Corridor Steps")
ax2.grid(True, alpha=0.3)
lines1, labels1 = ax2.get_legend_handles_labels()
lines2, labels2 = ax2_t.get_legend_handles_labels()
ax2.legend(lines1 + lines2, labels1 + labels2, fontsize=8, ncol=2, loc="upper right")

# Panel C
ax3 = axes[1, 0]
t_p5 = summary["pipes_5"][5]["total_ticks"]
t_p2 = summary["pipes_2"][5]["total_ticks"]
t_p1 = summary["pipes_1"][5]["total_ticks"]
cases_c = [
    (5, 10, f"p=5, cd=10t ({t_p5}t, Sparse 28/32)"),
    (2, 10, f"p=2, cd=10t ({t_p2}t, Sparse 28/32)"),
    (1, 10, f"p=1, cd=10t ({t_p1}t, Sparse 28/32)"),
]
for idx, (p, cd, title_lbl) in enumerate(cases_c):
    tr = json.loads((pack_dir / f"traces_p{p}" / f"trace_p{p}_cd{cd}.json").read_text(encoding="utf-8"))
    tks = [r["tick"] for r in tr["ticks"][:-1]]
    cx_cnt = [sum(1 for ev in r["events"] if ev["kind"] == "CX") for r in tr["ticks"][:-1]]
    t_cnt = [sum(1 for ev in r["events"] if ev["kind"] in {"T", "TDG"}) for r in tr["ticks"][:-1]]
    rot_cnt = [sum(1 for ev in r["events"] if ev["kind"] == "ROTATE_START") for r in tr["ticks"][:-1]]
    offset = (2 - idx) * 10.5
    ax3.bar(tks, cx_cnt, bottom=offset, width=0.85, color="#2b5c8f", label="CX Start" if idx == 0 else "")
    ax3.bar(tks, t_cnt, bottom=np.array(cx_cnt) + offset, width=0.85, color="#e67e22", label="T/Tdg Start" if idx == 0 else "")
    ax3.bar(tks, rot_cnt, bottom=np.array(cx_cnt) + np.array(t_cnt) + offset, width=0.85, color="#27ae60", label="Rotate Start" if idx == 0 else "")
    ax3.text(1, offset + 7.8, title_lbl, fontsize=9.5, fontweight="bold", color="#222222")
    ax3.axhline(offset, color="#888888", lw=0.8)

ax3.set_title("C. Tick-by-Tick Gate Launch Timeline (prep_ticks=10t)", fontsize=11, fontweight="bold")
ax3.set_xlabel("Simulation Tick")
ax3.set_ylabel("Launched Ops per Tick (Stacked by Regime)")
ax3.set_yticks([])
ax3.set_xlim(-1, max(136, t_p1 + 4))
ax3.legend(loc="upper right", fontsize=8.5)

# Panel D
ax4 = axes[1, 1]
tr_hot = json.loads((pack_dir / "traces_p1" / "trace_p1_cd4.json").read_text(encoding="utf-8"))
w_g, h_g = map(int, tr_hot["board"].split("x"))
heat = np.zeros((h_g, w_g), dtype=int)
for rec in tr_hot["ticks"]:
    for ev in rec["events"]:
        k = ev["kind"]
        if k == "CX":
            for x, y in ev["path"][1:-1]:
                heat[y, x] += 2
        elif k in {"T", "TDG"}:
            for x, y in ev["path"][1:-1]:
                heat[y, x] += 1
        elif k == "ROTATE_START":
            bx, by = ev["buf"]
            heat[by, bx] += 3

im = ax4.imshow(heat, cmap="YlOrRd", aspect="auto")
cbar = plt.colorbar(im, ax=ax4, fraction=0.046, pad=0.04)
cbar.set_label("Locked Tile-Ticks")

for mx, my in magic_coords:
    ax4.text(mx, my, "M", ha="center", va="center", color="blue", fontweight="bold", fontsize=10)
q_init = tr_hot["ticks"][0]["positions_before"]
for q_str, (qx, qy) in q_init.items():
    ax4.text(qx, qy, f"q{q_str}", ha="center", va="center", color="black", fontsize=6.8, fontweight="bold")

ax4.set_title("D. 13x11 Spatial Corridor & Buffer Heatmap (Sparse 28/32, p=1, cd=4t)", fontsize=10.5, fontweight="bold")
ax4.set_xticks(range(w_g))
ax4.set_yticks(range(h_g))
ax4.set_xlabel("Grid X")
ax4.set_ylabel("Grid Y")

plt.tight_layout(rect=[0, 0, 1, 0.96])
out_png = Path("/content/trace_behavior_analysis_sparse28_32.png")
plt.savefig(out_png, dpi=200)
plt.show()
files.download(str(out_png))
