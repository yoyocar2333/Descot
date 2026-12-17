from pathlib import Path
import shutil
import subprocess
from google.colab import files

SCRIPT_PATH = Path("/content/descot_opening_yield_baseline.py")

SCRIPT_CODE = '''#!/usr/bin/env python3
"""
DeSCoT 13x11 Adder-n28 基準與對照實驗完整可復現套件
- 最新基準組：Opening Deliberate Yielding (開局刻意讓位, 28/32 稀疏島槽, CX距離0退化)
- 物理硬約束：8 項逐拍嚴格稽核 (DAG序、空間互斥、跨2拍CX走廊鎖、3拍旋轉緩衝鎖、工廠冷卻槽位、XZ邊界、單步移動)
- 內建對照模組：
  1. 完整 prep_ticks x pipes 掃描 + Trace JSON 輸出 + 4-Panel 行為分析圖
  2. 5.1 多種子優先序微擾動分布評估 (N=30 seeds, 報告 min / median / mean / max)
  3. 5.2 最少彈性者優先 (CX 先鎖路、彈性 T 閘退讓) 對照組驗證
"""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
import heapq
import importlib
import inspect
import json
import math
from pathlib import Path
import random
import shutil
import statistics
import subprocess
import sys
import time

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))


def ensure_repo_and_load(repo_dir: Path, workspace_dir: Path):
    """載入乾淨的 clean/scheduler.py 與 clean/preprocessor.py，並定位 adder_n28_clifford_t.qasm。"""
    pkg_dir = repo_dir / "clean"
    if not (pkg_dir / "scheduler.py").exists():
        shutil.rmtree(repo_dir, ignore_errors=True)
        subprocess.run(
            [
                "git",
                "clone",
                "--depth",
                "1",
                "--branch",
                "exp/xz-aware-tactical",
                "https://github.com/yoyocar2333/Descot.git",
                str(repo_dir),
            ],
            check=True,
        )

    if str(pkg_dir) not in sys.path:
        sys.path.insert(0, str(pkg_dir))

    import preprocessor
    import scheduler as orig_sched

    importlib.reload(preprocessor)
    importlib.reload(orig_sched)

    qasm_candidates = list(repo_dir.rglob("adder_n28_clifford_t.qasm")) or list(
        workspace_dir.rglob("adder_n28_clifford_t.qasm")
    )
    if not qasm_candidates:
        raise FileNotFoundError("找不到 adder_n28_clifford_t.qasm，請確認倉庫或 workspace 路徑。")
    qasm_path = qasm_candidates[0]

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
    return orig_sched, circuit, qasm_path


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


def export_baseline_and_run_ablation(out_dir: Path, n_seeds: int = 30):
    orig_sched, circuit, qasm_path = ensure_repo_and_load(
        Path("/content/descot_main"), Path("/content/restored_workspace")
    )
    w, h, islands, magic_list, cell_roles = orig_sched.build_quad_island_grid(circuit.num_qubits, center_width=3)
    init_positions = opening_deliberate_yield_mapping(orig_sched, circuit, islands, magic_list, w, h)

    shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. 完整復現當前最新基準組 (pipes=5, 2, 1 x prep_ticks=0..16)
    print("=== [階段一] 完整復現最新基準組 (Opening Deliberate Yielding, 8項硬約束 0違規) ===", flush=True)
    prep_list = [0, 2, 4, 6, 8, 10, 12, 16]
    summary_all = {}
    for pipes in (5, 2, 1):
        (out_dir / f"traces_p{pipes}").mkdir(parents=True, exist_ok=True)
        rows = []
        for cd in prep_list:
            res = run_single_schedule(
                orig_sched,
                circuit,
                w,
                h,
                init_positions,
                magic_list,
                cell_roles,
                prep_ticks=cd,
                factories_per_port=pipes,
                cx_first_priority=False,
                jitter_seed=None,
                record_trace=True,
            )
            serializable_ticks = [
                {
                    "tick": r["tick"],
                    "positions_before": {str(k): list(v) for k, v in r["positions_before"].items()},
                    "positions_after": {str(k): list(v) for k, v in r["positions_after"].items()},
                    "orient_before": {str(k): v for k, v in r["orient_before"].items()},
                    "orient_after": {str(k): v for k, v in r["orient_after"].items()},
                    "events": r["events"],
                }
                for r in res["ticks"]
            ]
            payload = {k: v for k, v in res.items() if k != "ticks"}
            payload["ticks"] = serializable_ticks
            (out_dir / f"traces_p{pipes}" / f"trace_p{pipes}_cd{cd}.json").write_text(
                json.dumps(payload, indent=2, ensure_ascii=False) + "\\n", encoding="utf-8"
            )
            rows.append(
                {
                    "prep_ticks": cd,
                    "factories_per_port": pipes,
                    "total_ticks": res["total_ticks"],
                    "rotations": res["rotations"],
                    "t_stall_ticks": res["t_stall_ticks"],
                }
            )
            print(
                f"[Baseline | p={pipes}, cd={cd:>2}t] ticks={res['total_ticks']:>3}t | rot={res['rotations']:>2} | stall={res['t_stall_ticks']:>2} | 0違規 PASS",
                flush=True,
            )
        summary_all[f"pipes_{pipes}"] = rows

    (out_dir / "t_cycle_scan_summary_all.json").write_text(
        json.dumps(summary_all, indent=2, ensure_ascii=False) + "\\n", encoding="utf-8"
    )

    # 2. 5.1 種子分布評估 (N=30) + 5.2 最少彈性者優先 (CX 先 T 後) 對照實驗
    print(f"\\n=== [階段二] 5.1 種子分布評估 (N={n_seeds}) & 5.2 CX先T後 對照實驗 (p=5) ===", flush=True)
    ablation_summary = {}
    for mode_name, cx_first in [("Baseline_MixedOrder", False), ("Exp5_2_CX_First_T_Yield", True)]:
        mode_stats = {}
        for cd in (0, 2, 4, 10):
            det = run_single_schedule(
                orig_sched,
                circuit,
                w,
                h,
                init_positions,
                magic_list,
                cell_roles,
                prep_ticks=cd,
                factories_per_port=5,
                cx_first_priority=cx_first,
                jitter_seed=None,
                record_trace=True,
            )
            dist_ticks = []
            for sd in range(n_seeds):
                r_sd = run_single_schedule(
                    orig_sched,
                    circuit,
                    w,
                    h,
                    init_positions,
                    magic_list,
                    cell_roles,
                    prep_ticks=cd,
                    factories_per_port=5,
                    cx_first_priority=cx_first,
                    jitter_seed=1000 + sd,
                    record_trace=False,
                )
                dist_ticks.append(r_sd["total_ticks"])
            st = {
                "deterministic_ticks": det["total_ticks"],
                "deterministic_rot": det["rotations"],
                "seed_min": min(dist_ticks),
                "seed_median": statistics.median(dist_ticks),
                "seed_mean": round(statistics.mean(dist_ticks), 2),
                "seed_max": max(dist_ticks),
            }
            mode_stats[f"cd_{cd}"] = st
            print(
                f"[{mode_name:<24} | cd={cd:>2}t] det={st['deterministic_ticks']}t (rot={st['deterministic_rot']}) | "
                f"N={n_seeds} dist: min={st['seed_min']}t, med={st['seed_median']}t, mean={st['seed_mean']}t, max={st['seed_max']}t",
                flush=True,
            )
        ablation_summary[mode_name] = mode_stats

    (out_dir / "ablation_5_1_and_5_2_summary.json").write_text(
        json.dumps(ablation_summary, indent=2, ensure_ascii=False) + "\\n", encoding="utf-8"
    )

    # 3. 繪製基準組 4 合 1 行為診斷圖
    plt.rcParams["axes.unicode_minus"] = False
    fig, axes = plt.subplots(2, 2, figsize=(16, 11), dpi=150)
    fig.suptitle(
        "DeSCoT (13x11 Adder-n28 | Opening Deliberate Yielding Baseline) 8-Rule Audited Analysis",
        fontsize=14.5,
        fontweight="bold",
        y=0.98,
    )
    ax1 = axes[0, 0]
    colors = {5: "#1f77b4", 2: "#ff7f0e", 1: "#d62728"}
    markers = {5: "o", 2: "s", 1: "^"}
    for p in (5, 2, 1):
        rows = summary_all[f"pipes_{p}"]
        xs = [r["prep_ticks"] for r in rows]
        ax1.plot(xs, [r["total_ticks"] for r in rows], marker=markers[p], lw=2.2, color=colors[p], label=f"Total Ticks (pipes={p})")
        ax1.plot(xs, [r["t_stall_ticks"] for r in rows], marker=markers[p], lw=1.4, ls="--", alpha=0.7, color=colors[p], label=f"T-Stall Ticks (pipes={p})")
    ax1.axvline(2, color="gray", ls=":", lw=1.2)
    ax1.set_title("A. Total Latency & T-Factory Starvation vs. Cooldown", fontsize=11, fontweight="bold")
    ax1.set_xlabel("T-Factory Cooldown (prep_ticks)")
    ax1.set_ylabel("Ticks")
    ax1.grid(True, alpha=0.3)
    ax1.legend(fontsize=8.5, ncol=2, loc="upper left")

    ax2 = axes[0, 1]
    ax2_t = ax2.twinx()
    for p in (5, 2, 1):
        rows = summary_all[f"pipes_{p}"]
        xs = [r["prep_ticks"] for r in rows]
        ax2.plot(xs, [r["rotations"] for r in rows], marker=markers[p], lw=2.2, color=colors[p], label=f"Rotations (pipes={p})")
        avg_t_lens = []
        for r in rows:
            tr = json.loads((out_dir / f"traces_p{p}" / f"trace_p{p}_cd{r['prep_ticks']}.json").read_text(encoding="utf-8"))
            tl = [len(ev["path"]) - 1 for tk in tr["ticks"] for ev in tk["events"] if ev["kind"] in {"T", "TDG"}]
            avg_t_lens.append(sum(tl) / max(1, len(tl)))
        ax2_t.plot(xs, avg_t_lens, marker="x", lw=1.5, ls="--", color=colors[p], alpha=0.75, label=f"Avg T-Len (pipes={p})")
    ax2.set_title("B. Rotation Thrashing & T-Path Detour", fontsize=11, fontweight="bold")
    ax2.set_xlabel("T-Factory Cooldown (prep_ticks)")
    ax2.set_ylabel("Total Rotations (3-tick each)")
    ax2_t.set_ylabel("Avg T-Gate Corridor Steps")
    ax2.grid(True, alpha=0.3)
    l1, lb1 = ax2.get_legend_handles_labels()
    l2, lb2 = ax2_t.get_legend_handles_labels()
    ax2.legend(l1 + l2, lb1 + lb2, fontsize=8, ncol=2, loc="upper right")

    ax3 = axes[1, 0]
    for idx, (p, cd) in enumerate([(5, 10), (2, 10), (1, 10)]):
        tr = json.loads((out_dir / f"traces_p{p}" / f"trace_p{p}_cd{cd}.json").read_text(encoding="utf-8"))
        tks = [r["tick"] for r in tr["ticks"][:-1]]
        cx_cnt = [sum(1 for ev in r["events"] if ev["kind"] == "CX") for r in tr["ticks"][:-1]]
        t_cnt = [sum(1 for ev in r["events"] if ev["kind"] in {"T", "TDG"}) for r in tr["ticks"][:-1]]
        rot_cnt = [sum(1 for ev in r["events"] if ev["kind"] == "ROTATE_START") for r in tr["ticks"][:-1]]
        offset = (2 - idx) * 10.5
        ax3.bar(tks, cx_cnt, bottom=offset, width=0.85, color="#2b5c8f", label="CX Start" if idx == 0 else "")
        ax3.bar(tks, t_cnt, bottom=np.array(cx_cnt) + offset, width=0.85, color="#e67e22", label="T/Tdg Start" if idx == 0 else "")
        ax3.bar(tks, rot_cnt, bottom=np.array(cx_cnt) + np.array(t_cnt) + offset, width=0.85, color="#27ae60", label="Rotate Start" if idx == 0 else "")
        ax3.text(1, offset + 7.8, f"p={p}, cd={cd}t ({tr['total_ticks']}t)", fontsize=9.5, fontweight="bold")
        ax3.axhline(offset, color="#888888", lw=0.8)
    ax3.set_title("C. Tick-by-Tick Gate Launch Timeline (prep_ticks=10t)", fontsize=11, fontweight="bold")
    ax3.set_xlabel("Simulation Tick")
    ax3.set_yticks([])

    ax4 = axes[1, 1]
    tr_hot = json.loads((out_dir / "traces_p1" / "trace_p1_cd4.json").read_text(encoding="utf-8"))
    heat = np.zeros((h, w), dtype=int)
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
    plt.colorbar(im, ax=ax4, fraction=0.046, pad=0.04, label="Locked Tile-Ticks")
    for mx, my in magic_list:
        ax4.text(mx, my, "M", ha="center", va="center", color="blue", fontweight="bold", fontsize=10)
    for q_str, (qx, qy) in tr_hot["ticks"][0]["positions_before"].items():
        ax4.text(qx, qy, f"q{q_str}", ha="center", va="center", color="black", fontsize=6.8, fontweight="bold")
    ax4.set_title("D. 13x11 Spatial Corridor & Buffer Heatmap (p=1, cd=4t)", fontsize=10.5, fontweight="bold")
    ax4.set_xticks(range(w))
    ax4.set_yticks(range(h))

    plt.tight_layout(rect=[0, 0, 1, 0.96])
    plt.savefig(out_dir / "trace_behavior_analysis_opening_yield.png", dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="DeSCoT Opening Deliberate Yielding Baseline & Ablation")
    parser.add_argument("--out-dir", type=Path, default=Path("/content/opening_yield_repro_pack"))
    parser.add_argument("--seeds", type=int, default=30)
    args = parser.parse_args()
    export_baseline_and_run_ablation(args.out_dir, n_seeds=args.seeds)
'''

SCRIPT_PATH.write_text(SCRIPT_CODE, encoding="utf-8")
print(f"[已寫出獨立可復現腳本] {SCRIPT_PATH} ({SCRIPT_PATH.stat().st_size:,} bytes)", flush=True)

# 立即執行腳本生成完整基準包與 5.1/5.2 對照結果
subprocess.run(["python3", str(SCRIPT_PATH), "--out-dir", "/content/opening_yield_repro_pack", "--seeds", "30"], check=True)

# 把獨立 .py 一起複製進基準包並打包下載
shutil.copy2(SCRIPT_PATH, Path("/content/opening_yield_repro_pack") / SCRIPT_PATH.name)
zip_path = shutil.make_archive("/content/descot_opening_yield_baseline_repro", "zip", "/content/opening_yield_repro_pack")
print(f"\n[已打包完整可復現基準套件] {zip_path}", flush=True)
files.download(zip_path)
