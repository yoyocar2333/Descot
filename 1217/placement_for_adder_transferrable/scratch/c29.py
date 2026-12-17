from collections import defaultdict
import heapq
import importlib
import inspect
import itertools
import math
from pathlib import Path
import shutil
import sys
import time
from google.colab import files
import matplotlib.patches as patches
import matplotlib.pyplot as plt

pkg_dir = Path("/content/clean_pure/clean")
if str(pkg_dir) not in sys.path:
    sys.path.insert(0, str(pkg_dir))

import preprocessor
import scheduler as orig_sched
importlib.reload(preprocessor)
importlib.reload(orig_sched)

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

assert isinstance(circuit, preprocessor.PreprocessedCircuit)
n_q = circuit.num_qubits
w, h = 13, 11
DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))
magic_list = [(0, 0), (6, 0), (12, 0), (0, 5), (12, 5), (0, 10), (6, 10), (12, 10)]
magic_set = set(magic_list)

rem_depth = {}
succ_map: dict[int, list[int]] = defaultdict(list)
for gid in sorted(circuit.routable_ops):
    for p in circuit.routable_ops[gid].predecessors:
        succ_map[p].append(gid)

for gid in sorted(circuit.routable_ops, reverse=True):
    op = circuit.routable_ops[gid]
    dur = 2 if op.op == "cx" else (1 if op.op in {"t", "tdg", "s", "sdg"} else 0)
    succs = succ_map.get(gid, [])
    rem_depth[gid] = dur if not succs else dur + max(rem_depth[s] for s in succs)

cx_ops = [circuit.routable_ops[gid] for gid in sorted(circuit.routable_ops) if circuit.routable_ops[gid].op == "cx"]
pair_score = defaultdict(float)
for op in cx_ops:
    c, t = op.qubits
    u, v = min(c, t), max(c, t)
    pair_score[(u, v)] += float(rem_depth[op.gate_id])

t_load = defaultdict(float)
for gid in sorted(circuit.routable_ops):
    op = circuit.routable_ops[gid]
    if op.op in {"t", "tdg"}:
        t_load[op.qubits[0]] += float(rem_depth[gid])

t_combo_tie = {
    gid: 0.35 * math.tanh((6.0 + 0.25 * t_load[op.qubits[0]]) / 20.0)
    for gid, op in circuit.routable_ops.items()
    if op.op in {"t", "tdg"}
}

# =====================================================================
# 1. 修正四象限幾何：四個極端外角 (1,1),(11,1),(1,9),(11,9) 留空 1 格；
#    靠中帶橫排 (y=3 與 y=7，第三橫排對稱) 維持 4 組 1x2 滿員 (8 顆)！
# =====================================================================
QUAD_1X2_7SLOTS = {
    # 上左象限 (y=1 外角 (1,1) 留空 -> (2,1) 單格 + (4,1)-(5,1); y=3 滿員 4 顆)
    "TL": {
        "pairs": [[(4, 1), (5, 1)], [(1, 3), (2, 3)], [(4, 3), (5, 3)]],
        "single": [(2, 1)],
        "merge_pair_indices": (0, 2),
        "merged_targets": [(4, 2), (5, 2), (4, 3), (5, 3)],
    },
    # 上右象限 (y=1 外角 (11,1) 留空 -> (7,1)-(8,1) + (10,1) 單格; y=3 滿員 4 顆)
    "TR": {
        "pairs": [[(7, 1), (8, 1)], [(7, 3), (8, 3)], [(10, 3), (11, 3)]],
        "single": [(10, 1)],
        "merge_pair_indices": (0, 1),
        "merged_targets": [(7, 2), (8, 2), (7, 3), (8, 3)],
    },
    # 下左象限 (y=7 滿員 4 顆; y=9 外角 (1,9) 留空 -> (2,9) 單格 + (4,9)-(5,9))
    "BL": {
        "pairs": [[(1, 7), (2, 7)], [(4, 7), (5, 7)], [(4, 9), (5, 9)]],
        "single": [(2, 9)],
        "merge_pair_indices": (1, 2),
        "merged_targets": [(4, 7), (5, 7), (4, 8), (5, 8)],
    },
    # 下右象限 (y=7 滿員 4 顆; y=9 外角 (11,9) 留空 -> (7,9)-(8,9) + (10,9) 單格)
    "BR": {
        "pairs": [[(7, 7), (8, 7)], [(10, 7), (11, 7)], [(7, 9), (8, 9)]],
        "single": [(10, 9)],
        "merge_pair_indices": (0, 2),
        "merged_targets": [(7, 7), (8, 7), (7, 8), (8, 8)],
    },
}

# 1x1 + 常駐空心要點 (2,5)/(10,5) 構型（同樣保持外角留空與交錯奇偶）
QUAD_1X1_HUB_7SLOTS = {
    "BR": {
        "hub": (10, 5),
        "grid": [(7, 7), (9, 7), (11, 7), (7, 9), (9, 9), (10, 9)],
        "orient": {(10, 5): 0, (7, 7): 0, (9, 7): 1, (11, 7): 0, (7, 9): 1, (9, 9): 0, (10, 9): 1},
    },
    "BL": {
        "hub": (2, 5),
        "grid": [(5, 7), (3, 7), (1, 7), (5, 9), (3, 9), (2, 9)],
        "orient": {(2, 5): 1, (5, 7): 0, (3, 7): 1, (1, 7): 0, (5, 9): 1, (3, 9): 0, (2, 9): 1},
    },
}

# 隔一行 ancilla (y=4 與 y=6) 與上下交錯 1/0：
# - 左側 (2,3)=1, (2,7)=1 -> (2,5) 為 0 (或與相鄰交錯: (2,3) 朝向為 (2+3)%2=1 -> (2,5) 須為 0)
# - 右側 (10,3)=1, (10,7)=1 -> (10,5) 須為 0
HUB_REQUIRED_ORIENT = {(2, 5): 0, (10, 5): 0}


def check_self_consistent_4q_island(q4, merged_pos, merged_ori) -> bool:
    q_set = set(q4)
    inter_cx = [op for op in cx_ops if op.qubits[0] in q_set and op.qubits[1] in q_set]
    if not inter_cx:
        return False
    if not any(merged_pos[op.qubits[0]][1] != merged_pos[op.qubits[1]][1] for op in inter_cx):
        return False
    for op in inter_cx:
        c, t = op.qubits
        pc, pt = merged_pos[c], merged_pos[t]
        dx, dy = pt[0] - pc[0], pt[1] - pc[1]
        if abs(dx) == 1 and abs(dy) == 1:
            return False
        if abs(dx) + abs(dy) != 1:
            return False
        if (dx, dy) not in orig_sched.allowed_dirs(c, "Z", merged_ori) or (-dx, -dy) not in orig_sched.allowed_dirs(t, "X", merged_ori):
            return False
    return True


def find_self_consistent_4q_tuple(merged_targets: list[tuple[int, int]], excluded_qs: set[int]):
    avail = [q for q in range(n_q) if q not in excluded_qs]
    cx_adj = defaultdict(set)
    for op in cx_ops:
        u, v = op.qubits
        if u in avail and v in avail:
            cx_adj[u].add(v)
            cx_adj[v].add(u)

    m_ori_tpl = [(mxy[0] + mxy[1]) % 2 for mxy in merged_targets]
    best_q4 = None
    best_sc = -1.0

    for q0 in sorted(avail, key=lambda q: -len(cx_adj[q])):
        nbrs0 = sorted(cx_adj[q0])
        for q1 in nbrs0:
            for q2 in nbrs0:
                if q2 == q1:
                    continue
                for q3 in sorted((cx_adj[q1] | cx_adj[q2]) - {q0, q1, q2}):
                    q4 = [q0, q1, q2, q3]
                    m_pos = {q4[i]: merged_targets[i] for i in range(4)}
                    m_ori = {q4[i]: m_ori_tpl[i] for i in range(4)}
                    if check_self_consistent_4q_island(q4, m_pos, m_ori):
                        sc = sum(
                            pair_score.get((min(q4[i], q4[j]), max(q4[i], q4[j])), 0.0)
                            for i in range(4) for j in range(i + 1, 4)
                        )
                        if sc > best_sc:
                            best_sc = sc
                            best_q4 = q4
    return best_q4


def build_base_topology(n_1x1_zones: int, allow_2x2_merge: bool):
    if n_1x1_zones == 0:
        q_modes = {"TL": "1x2", "TR": "1x2", "BL": "1x2", "BR": "1x2"}
    elif n_1x1_zones == 1:
        q_modes = {"TL": "1x2", "TR": "1x2", "BL": "1x2", "BR": "1x1_hub"}
    else:
        q_modes = {"TL": "1x2", "TR": "1x2", "BL": "1x1_hub", "BR": "1x1_hub"}

    explicit_ori, open_hubs = {}, set()
    if q_modes["BL"] == "1x2" and q_modes["TL"] == "1x2":
        open_hubs.add((2, 5))
    if q_modes["BR"] == "1x2" and q_modes["TR"] == "1x2":
        open_hubs.add((10, 5))

    placed, pos = set(), {}
    merge_2x2_plans = []
    remaining_pair_slots = []
    single_slots_list = []

    did_cluster_4q = False
    for q_name in ("TL", "TR", "BL", "BR"):
        if q_modes[q_name] == "1x2":
            q_info = QUAD_1X2_7SLOTS[q_name]
            idx_a, idx_b = q_info["merge_pair_indices"]
            for p in q_info["pairs"]:
                for xy in p:
                    explicit_ori[xy] = (xy[0] + xy[1]) % 2
            for xy in q_info["single"]:
                explicit_ori[xy] = (xy[0] + xy[1]) % 2
            single_slots_list.extend(q_info["single"])

            if allow_2x2_merge and not did_cluster_4q:
                q4 = find_self_consistent_4q_tuple(q_info["merged_targets"], placed)
                if q4 is not None:
                    raw_coords = q_info["pairs"][idx_a] + q_info["pairs"][idx_b]
                    for q_item, rxy in zip(q4, raw_coords):
                        pos[q_item] = rxy
                    placed.update(q4)
                    m_pos = {q4[i]: q_info["merged_targets"][i] for i in range(4)}
                    m_ori = {q4[i]: (q_info["merged_targets"][i][0] + q_info["merged_targets"][i][1]) % 2 for i in range(4)}
                    moves_needed = {q_item: (pos[q_item], m_pos[q_item]) for q_item in q4 if pos[q_item] != m_pos[q_item]}
                    q4_set = set(q4)
                    island_cx_gids = {
                        op.gate_id for op in cx_ops
                        if op.qubits[0] in q4_set and op.qubits[1] in q4_set
                    }
                    merge_2x2_plans.append({
                        "quad": q_name,
                        "qubits": q4,
                        "moves": moves_needed,
                        "base_1x2_pos": {q_item: pos[q_item] for q_item in q4},
                        "base_1x2_ori": {q_item: explicit_ori[pos[q_item]] for q_item in q4},
                        "merged_pos": m_pos,
                        "merged_ori": m_ori,
                        "island_cx_gids": island_cx_gids,
                    })
                    for p_i, p_xy in enumerate(q_info["pairs"]):
                        if p_i not in (idx_a, idx_b):
                            remaining_pair_slots.append(list(p_xy))
                    did_cluster_4q = True
                    continue

            remaining_pair_slots.extend([list(p) for p in q_info["pairs"]])
        else:
            hub_info = QUAD_1X1_HUB_7SLOTS[q_name]
            single_slots_list.extend([hub_info["hub"]] + list(hub_info["grid"]))
            explicit_ori.update(hub_info["orient"])

    sorted_pairs = sorted(pair_score.items(), key=lambda kv: -kv[1])
    for p_xy in remaining_pair_slots:
        xy0, xy1 = p_xy[0], p_xy[1]
        o0, o1 = explicit_ori[xy0], explicit_ori[xy1]
        chosen_pair = None
        for (u, v), _ in sorted_pairs:
            if u in placed or v in placed:
                continue
            dx, dy = xy1[0] - xy0[0], xy1[1] - xy0[1]
            t_uv = {u: o0, v: o1}
            uv_ok = ((dx, dy) in orig_sched.allowed_dirs(u, "Z", t_uv) and (-dx, -dy) in orig_sched.allowed_dirs(v, "X", t_uv)) or (
                (-dx, -dy) in orig_sched.allowed_dirs(v, "Z", t_uv) and (dx, dy) in orig_sched.allowed_dirs(u, "X", t_uv)
            )
            t_vu = {v: o0, u: o1}
            vu_ok = ((dx, dy) in orig_sched.allowed_dirs(v, "Z", t_vu) and (-dx, -dy) in orig_sched.allowed_dirs(u, "X", t_vu)) or (
                (-dx, -dy) in orig_sched.allowed_dirs(u, "Z", t_vu) and (dx, dy) in orig_sched.allowed_dirs(v, "X", t_vu)
            )
            if uv_ok:
                chosen_pair = (u, v)
                break
            if vu_ok:
                chosen_pair = (v, u)
                break
        if chosen_pair is None:
            rem = [q for q in range(n_q) if q not in placed]
            chosen_pair = (rem[0], rem[1])
        pos[chosen_pair[0]], pos[chosen_pair[1]] = xy0, xy1
        placed.update(chosen_pair)

    rem_qs = sorted([q for q in range(n_q) if q not in placed], key=lambda q: -t_load[q])
    ranked_singles = sorted(single_slots_list, key=lambda xy: min(abs(xy[0] - m[0]) + abs(xy[1] - m[1]) for m in magic_list))
    for q, xy in zip(rem_qs, ranked_singles):
        pos[q] = xy
        placed.add(q)

    assert len(pos) == n_q
    ori = {q: explicit_ori[xy] for q, xy in pos.items()}
    yellow_slots = {xy for xy in pos.values() if xy[0] in (2, 4, 8, 10) and xy[1] != 5}
    return pos, ori, yellow_slots, open_hubs, merge_2x2_plans


def simulate_144combo(
    init_pos: dict[int, tuple[int, int]],
    init_ori: dict[int, int],
    yellow_slots: set[tuple[int, int]],
    open_hubs: set[tuple[int, int]],
    merge_plans: list[dict],
    c_on: bool,
    t_on: bool,
    s_on: bool,
    lookahead_steps: int,
    t_period: int = 1,
):
    base_home_pos = dict(init_pos)
    positions = dict(init_pos)
    orient = dict(init_ori)
    port_slots = {m: [0] for m in magic_list}
    usage_count = {m: 0 for m in magic_list}

    def can_0anc(c: int, t: int, p_map: dict[int, tuple[int, int]], o_map: dict[int, int]) -> bool:
        pc, pt = p_map[c], p_map[t]
        dx, dy = pt[0] - pc[0], pt[1] - pc[1]
        if abs(dx) + abs(dy) != 1:
            return False
        return ((dx, dy) in orig_sched.allowed_dirs(c, "Z", o_map)) and ((-dx, -dy) in orig_sched.allowed_dirs(t, "X", o_map))

    def min_factory_wait_at(target_tick: int, q_xy: tuple[int, int]) -> float:
        best_cost = 999.0
        for m in magic_list:
            nxt_ready = port_slots[m][0] if port_slots[m] else 0
            wait_tk = max(0, nxt_ready - target_tick)
            dist_m = abs(q_xy[0] - m[0]) + abs(q_xy[1] - m[1])
            cost = wait_tk * 2.5 + dist_m * 0.25
            if cost < best_cost:
                best_cost = cost
        return best_cost

    def eval_lookahead_tiebreaker(op, tk_now: int, p_map: dict[int, tuple[int, int]], o_map: dict[int, int]) -> float:
        if lookahead_steps <= 1:
            return 0.0
        dur_op = 2 if op.op == "cx" else (1 if op.op in {"t", "tdg", "s", "sdg"} else 0)
        t_after_1 = tk_now + dur_op
        raw_bonus = 0.0
        for s_gid in succ_map.get(op.gate_id, []):
            s_op = circuit.routable_ops[s_gid]
            if s_op.op in {"t", "tdg"}:
                sq = s_op.qubits[0]
                f_cost = min_factory_wait_at(t_after_1, p_map[sq])
                raw_bonus += max(-6.0, 10.0 - f_cost)
            elif s_op.op == "cx":
                sc, st = s_op.qubits
                if can_0anc(sc, st, p_map, o_map):
                    raw_bonus += 8.0
                else:
                    d_s = abs(p_map[sc][0] - p_map[st][0]) + abs(p_map[sc][1] - p_map[st][1])
                    raw_bonus += max(0.0, 5.0 - 0.5 * d_s)
            if lookahead_steps >= 3:
                dur_s = 2 if s_op.op == "cx" else (1 if s_op.op in {"t", "tdg", "s", "sdg"} else 0)
                t_after_2 = t_after_1 + dur_s
                for gs_gid in succ_map.get(s_gid, []):
                    gs_op = circuit.routable_ops[gs_gid]
                    if gs_op.op in {"t", "tdg"}:
                        gsq = gs_op.qubits[0]
                        gf_cost = min_factory_wait_at(t_after_2, p_map[gsq])
                        raw_bonus += 0.65 * max(-5.0, 9.0 - gf_cost)
                    elif gs_op.op == "cx":
                        gsc, gst = gs_op.qubits
                        if can_0anc(gsc, gst, p_map, o_map):
                            raw_bonus += 5.0
                        else:
                            gd_s = abs(p_map[gsc][0] - p_map[gst][0]) + abs(p_map[gsc][1] - p_map[gst][1])
                            raw_bonus += max(0.0, 3.5 - 0.35 * gd_s)
        return 0.45 * math.tanh(raw_bonus / 12.0)

    def priority_fn(op, tk_now: int, p_map, o_map) -> float:
        val = float(rem_depth[op.gate_id])
        if c_on and op.op == "cx":
            c, t = op.qubits
            dist = abs(p_map[c][0] - p_map[t][0]) + abs(p_map[c][1] - p_map[t][1])
            if can_0anc(c, t, p_map, o_map):
                val += 2.0
            elif dist <= 2:
                val += 1.0
        if t_on and op.op in {"t", "tdg"}:
            val += t_combo_tie[op.gate_id]
        val += eval_lookahead_tiebreaker(op, tk_now, p_map, o_map)
        return val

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
                    return [start, (nx, ny)]
                continue
            h_val = min(abs(nx - g[0]) + abs(ny - g[1]) + pen.get(g, 0.0) for g in goals)
            heapq.heappush(pq, (1.0 + h_val, 0, 1.0, nx, ny, d_idx, [start, (nx, ny)]))
            best[(nx, ny, d_idx)] = (1.0, 0)
        while pq:
            _, turns, csf, x, y, d_idx, path = heapq.heappop(pq)
            if (csf, turns) > best.get((x, y, d_idx), (1e18, 10**9)):
                continue
            for nd_idx, (dx, dy) in enumerate(DIRS):
                nx, ny = x + dx, y + dy
                if not (0 <= nx < w and 0 <= ny < h) or (nx, ny) in path or ((nx, ny) in blocked and (nx, ny) not in goals):
                    continue
                nt = turns + (0 if nd_idx == d_idx else 1)
                if (nx, ny) in goals:
                    if a_goal is None or (-dx, -dy) in a_goal:
                        return path + [(nx, ny)]
                    continue
                nc = csf + 1.0
                if (nc, nt) < best.get((nx, ny, nd_idx), (1e18, 10**9)):
                    best[(nx, ny, nd_idx)] = (nc, nt)
                    hv = min(abs(nx - g[0]) + abs(ny - g[1]) + pen.get(g, 0.0) for g in goals)
                    heapq.heappush(pq, (nc + hv, nt, nc, nx, ny, nd_idx, path + [(nx, ny)]))
        return None

    def ready_m(tk):
        return {m for m, sl in port_slots.items() if sl and sl[0] <= tk}

    def consume_m(m, tk):
        port_slots[m][0] = tk + t_period
        port_slots[m].sort()
        usage_count[m] += 1

    done, in_flight = set(), set()
    busy_until = {q: 0 for q in range(n_q)}
    cell_lock = {}
    pending_done = defaultdict(list)
    pending_rot_end = {}
    active_ops = {}
    snapshots = []
    z0_cnt = 0
    fm_helped_qs: set[int] = set()
    merged_active = [False] * len(merge_plans)
    reclaim_moves_cnt = 0
    tick = 0

    while (len(done) < len(circuit.routable_ops) or in_flight or pending_rot_end) and tick < 400:
        for q_rot in list(pending_rot_end):
            if tick >= pending_rot_end[q_rot]:
                orient[q_rot] ^= 1
                del pending_rot_end[q_rot]

        completed_cx = []
        for op_d, path_d in pending_done.pop(tick, []):
            in_flight.discard(op_d.gate_id)
            done.add(op_d.gate_id)
            active_ops.pop(op_d.gate_id, None)
            if op_d.op == "cx":
                completed_cx.append((op_d, path_d))

        step_moves = []

        if tick == 0 and merge_plans:
            occ_t0 = set(positions.values()) | magic_set
            for p_idx, plan in enumerate(merge_plans):
                if all(dst not in occ_t0 for _, dst in plan["moves"].values()):
                    for q_m, (src, dst) in plan["moves"].items():
                        occ_t0.discard(src)
                        occ_t0.add(dst)
                        positions[q_m] = dst
                        busy_until[q_m] = 1
                        step_moves.append((q_m, src, dst, "out"))
                    for q_all, m_o in plan["merged_ori"].items():
                        orient[q_all] = m_o
                    merged_active[p_idx] = True

        merged_qs_now = {q for p_i, pl in enumerate(merge_plans) if merged_active[p_i] for q in pl["qubits"]}
        if s_on and completed_cx and open_hubs and len(fm_helped_qs) < len(open_hubs):
            locked_t = {c for c, te in cell_lock.items() if te > tick}
            occ_t = set(positions.values()) | magic_set | locked_t
            avail_hubs = sorted(hb for hb in open_hubs if hb not in occ_t)
            if avail_hubs:
                cand_entries = []
                for op_d, path_d in completed_cx:
                    c_zone = set(path_d)
                    for zt in list(c_zone):
                        for dx, dy in DIRS:
                            c_zone.add((zt[0] + dx, zt[1] + dy))
                    for q_cand in op_d.qubits:
                        if busy_until[q_cand] > tick or q_cand in merged_qs_now:
                            continue
                        if q_cand not in fm_helped_qs and len(fm_helped_qs) >= len(open_hubs):
                            continue
                        nxt_target = None
                        for gid in sorted(circuit.routable_ops):
                            if gid not in done and gid not in in_flight and q_cand in circuit.routable_ops[gid].qubits:
                                nxt_op = circuit.routable_ops[gid]
                                if nxt_op.op == "cx":
                                    other = nxt_op.qubits[1] if nxt_op.qubits[0] == q_cand else nxt_op.qubits[0]
                                    nxt_target = positions[other]
                                break
                        if nxt_target is not None:
                            cand_entries.append((q_cand, c_zone, nxt_target))

                for hb in avail_hubs:
                    if len(fm_helped_qs) >= len(open_hubs):
                        break
                    valid_cands = []
                    for q_cand, c_zone, nxt_target in cand_entries:
                        if orient[q_cand] != HUB_REQUIRED_ORIENT[hb] or hb not in c_zone:
                            continue
                        cur_xy = positions[q_cand]
                        if cur_xy in open_hubs:
                            continue
                        cur_dist = abs(cur_xy[0] - nxt_target[0]) + abs(cur_xy[1] - nxt_target[1])
                        new_dist = abs(hb[0] - nxt_target[0]) + abs(hb[1] - nxt_target[1])
                        if new_dist < cur_dist:
                            dist_to_hb = abs(cur_xy[0] - hb[0]) + abs(cur_xy[1] - hb[1])
                            valid_cands.append((dist_to_hb, -(cur_dist - new_dist), q_cand))
                    if valid_cands:
                        valid_cands.sort(key=lambda item: (item[0], item[1], item[2]))
                        _, _, chosen_q = valid_cands[0]
                        occ_t.discard(positions[chosen_q])
                        occ_t.add(hb)
                        positions[chosen_q] = hb
                        fm_helped_qs.add(chosen_q)

        locked_now = {c for c, te in cell_lock.items() if te > tick}
        dcells = set(positions.values())
        occ_now = dcells | magic_set | locked_now
        ready_m_now = ready_m(tick)

        ready = [
            circuit.routable_ops[gid]
            for gid in sorted(circuit.routable_ops, key=lambda g: (-priority_fn(circuit.routable_ops[g], tick, positions, orient), g))
            if gid not in done and gid not in in_flight and all(p in done for p in circuit.routable_ops[gid].predecessors)
        ]
        free_ready = [op for op in ready if all(busy_until[q] <= tick for q in op.qubits)]

        for op in free_ready:
            if op.op == "h":
                orient[op.qubits[0]] ^= 1
                done.add(op.gate_id)

        free_ready.sort(key=lambda op: (-priority_fn(op, tick, positions, orient), op.gate_id))
        started_this_tick = 0
        failed_ops = []

        for op in free_ready:
            if op.gate_id in done or op.op == "h" or any(busy_until[q] > tick for q in op.qubits):
                continue
            if op.op in {"s", "sdg"}:
                q = op.qubits[0]
                qx, qy = positions[q]
                buf = next(((qx + dx, qy + dy) for dx, dy in orig_sched.allowed_dirs(q, "Z", orient) if 0 <= qx + dx < w and 0 <= qy + dy < h and (qx + dx, qy + dy) not in occ_now), None)
                if buf:
                    busy_until[q] = tick + 1
                    cell_lock[buf] = tick + 1
                    locked_now.add(buf)
                    occ_now.add(buf)
                    in_flight.add(op.gate_id)
                    pending_done[tick + 1].append((op, [positions[q], buf]))
                    active_ops[op.gate_id] = {"kind": op.op.upper(), "qubits": [q], "path": [positions[q], buf], "t_start": tick}
                    started_this_tick += 1
                else:
                    failed_ops.append(op)
            elif op.op in {"t", "tdg"}:
                q = op.qubits[0]
                rm = ready_m(tick)
                if not rm:
                    continue
                blk = (dcells - {positions[q]}) | (magic_set - rm) | locked_now
                pens = {m: 1.5 * (usage_count[m] / max(1e-6, sum(usage_count.values()) / len(magic_list))) for m in rm}
                pth = find_path(positions[q], rm, blk, s_dirs=orig_sched.allowed_dirs(q, "Z", orient), penalties=pens)
                if pth:
                    consume_m(pth[-1], tick)
                    busy_until[q] = tick + 1
                    for c in pth[1:-1]:
                        cell_lock[c] = tick + 1
                        locked_now.add(c)
                        occ_now.add(c)
                    in_flight.add(op.gate_id)
                    pending_done[tick + 1].append((op, pth))
                    active_ops[op.gate_id] = {"kind": op.op.upper(), "qubits": [q], "path": pth, "t_start": tick}
                    started_this_tick += 1
                else:
                    failed_ops.append(op)
            elif op.op == "cx":
                c, t = op.qubits
                pc, pt = positions[c], positions[t]
                if abs(pc[0] - pt[0]) + abs(pc[1] - pt[1]) == 2:
                    moved_el = False
                    for q_mv, q_anc in ((c, t), (t, c)):
                        if base_home_pos[q_mv] not in yellow_slots or positions[q_mv] != base_home_pos[q_mv]:
                            continue
                        qx, qy = positions[q_mv]
                        ax, ay = positions[q_anc]
                        for dx, dy in DIRS:
                            nx, ny = qx + dx, qy + dy
                            if abs(nx - ax) + abs(ny - ay) == 1 and 0 <= nx < w and 0 <= ny < h and (nx, ny) not in occ_now:
                                cand_p = dict(positions)
                                cand_p[q_mv] = (nx, ny)
                                if can_0anc(c, t, cand_p, orient):
                                    occ_now.discard((qx, qy))
                                    occ_now.add((nx, ny))
                                    dcells.discard((qx, qy))
                                    dcells.add((nx, ny))
                                    positions[q_mv] = (nx, ny)
                                    busy_until[q_mv] = tick + 1
                                    step_moves.append((q_mv, (qx, qy), (nx, ny), "out"))
                                    started_this_tick += 1
                                    moved_el = True
                                    break
                        if moved_el:
                            break
                    if moved_el:
                        continue

                blk = (dcells - {positions[c], positions[t]}) | magic_set | locked_now
                pth = find_path(positions[c], {positions[t]}, blk, s_dirs=orig_sched.allowed_dirs(c, "Z", orient), g_dirs=orig_sched.allowed_dirs(t, "X", orient))
                if pth:
                    if len(pth) == 2:
                        z0_cnt += 1
                    busy_until[c] = tick + 2
                    busy_until[t] = tick + 2
                    for c_t in pth[1:-1]:
                        cell_lock[c_t] = tick + 2
                        locked_now.add(c_t)
                        occ_now.add(c_t)
                    in_flight.add(op.gate_id)
                    pending_done[tick + 2].append((op, pth))
                    active_ops[op.gate_id] = {"kind": "CX", "qubits": [c, t], "path": pth, "t_start": tick}
                    started_this_tick += 1
                else:
                    failed_ops.append(op)

        has_unscheduled = any(gid not in done and gid not in in_flight for gid in circuit.routable_ops)
        if has_unscheduled and merge_plans:
            for p_idx, plan in enumerate(merge_plans):
                if not merged_active[p_idx]:
                    continue
                rem_internal_cx = [gid for gid in plan["island_cx_gids"] if gid not in done and gid not in in_flight]
                ready_internal_cx = any(
                    all(p in done for p in circuit.routable_ops[gid].predecessors)
                    for gid in rem_internal_cx
                )
                need_reclaim = (len(rem_internal_cx) == 0) or (not ready_internal_cx and len(failed_ops) > 0)
                if not need_reclaim:
                    continue

                movers = [q_m for q_m in plan["moves"] if positions[q_m] != base_home_pos[q_m]]
                if movers and all(
                    busy_until[q_m] <= tick and base_home_pos[q_m] not in occ_now
                    for q_m in movers
                ):
                    for q_m in movers:
                        cur_xy = positions[q_m]
                        orig_xy = base_home_pos[q_m]
                        occ_now.discard(cur_xy)
                        occ_now.add(orig_xy)
                        positions[q_m] = orig_xy
                        busy_until[q_m] = tick + 1
                        step_moves.append((q_m, cur_xy, orig_xy, "ret"))
                        started_this_tick += 1
                        reclaim_moves_cnt += 1
                    for q_all, orig_o in plan["base_1x2_ori"].items():
                        if busy_until[q_all] <= tick:
                            orient[q_all] = orig_o
                    merged_active[p_idx] = False

        if has_unscheduled:
            merged_qs_still = {q for p_i, pl in enumerate(merge_plans) if merged_active[p_i] for q in pl["qubits"]}
            for q in range(n_q):
                if q in merged_qs_still or busy_until[q] > tick or positions[q] == base_home_pos[q] or positions[q] in open_hubs:
                    continue
                hx, hy = base_home_pos[q]
                cx_q, cy_q = positions[q]
                if abs(hx - cx_q) + abs(hy - cy_q) == 1 and (hx, hy) not in occ_now:
                    occ_now.discard((cx_q, cy_q))
                    occ_now.add((hx, hy))
                    positions[q] = (hx, hy)
                    busy_until[q] = tick + 1
                    step_moves.append((q, (cx_q, cy_q), (hx, hy), "ret"))
                    started_this_tick += 1

        if started_this_tick == 0 and not in_flight and not pending_rot_end and failed_ops:
            for op in failed_ops:
                for q in op.qubits:
                    if busy_until[q] <= tick:
                        qx, qy = positions[q]
                        buf = next(((qx + dx, qy + dy) for dx, dy in DIRS if 0 <= qx + dx < w and 0 <= qy + dy < h and (qx + dx, qy + dy) not in occ_now), None)
                        if buf:
                            busy_until[q] = tick + 3
                            pending_rot_end[q] = tick + 3
                            cell_lock[buf] = tick + 3
                            started_this_tick += 1
                            break
                if started_this_tick > 0:
                    break

        snapshots.append({
            "tick": tick,
            "positions": dict(positions),
            "orient": dict(orient),
            "ready_factories": set(ready_m_now),
            "active_ops": [dict(v) for v in active_ops.values()],
            "step_moves": step_moves,
            "done_cnt": len(done),
        })
        tick += 1

    return tick, z0_cnt, len(fm_helped_qs), reclaim_moves_cnt, snapshots


# =====================================================================
# 3. 完整掃描 144 組測試 (3 構型 × 2 [2x2開關] × 3 Lookahead × 8 CTS)
# =====================================================================
t0 = time.perf_counter()
TOPO_MODES = [
    (0, "Topo0_0Zone1x1"),
    (1, "Topo1_1Zone1x1"),
    (2, "Topo2_2Zone1x1"),
]

print("=== [144 組完整測試: 四極端角落留空 + 第三橫排滿員 + 2x2 開/關對比] ===")
all_144_rows = []
combo_idx = 0

for n_zones, topo_label in TOPO_MODES:
    for allow_m2 in (False, True):
        b_pos, b_ori, b_yellow, b_hubs, m_plans = build_base_topology(n_zones, allow_2x2_merge=allow_m2)
        m2_tag = "M2=ON " if allow_m2 else "M2=OFF"
        m_desc = [f"{p['quad']}:{sorted(p['qubits'])}" for p in m_plans] if m_plans else ["Pure-1x2(不允許2x2)"]
        print(f"\n==================== {topo_label} | {m2_tag} | 開放FM要點={sorted(b_hubs)} | {m_desc} ====================")
        for la_steps in (1, 2, 3):
            for c_flag, t_flag, s_flag in itertools.product((False, True), repeat=3):
                combo_idx += 1
                cts_str = f"{m2_tag} | L={la_steps} | G=ON | C={'ON ' if c_flag else 'OFF'} | T={'ON ' if t_flag else 'OFF'} | S={'ON ' if s_flag else 'OFF'}"
                tp_list = []
                tot_tk = 0
                sn_tp1 = None
                for tp in (1, 2, 3, 4, 5, 6):
                    tk, z0, fmq, rec_cnt, sn = simulate_144combo(
                        b_pos, b_ori, b_yellow, b_hubs, m_plans,
                        c_on=c_flag, t_on=t_flag, s_on=s_flag, lookahead_steps=la_steps, t_period=tp,
                    )
                    tp_list.append(f"Tp={tp}:{tk}t")
                    tot_tk += tk
                    if tp == 1:
                        sn_tp1 = sn
                print(f"  [{combo_idx:03d}/144] {cts_str} | Sum={tot_tk}t -> " + " ".join(tp_list))
                all_144_rows.append((tot_tk, combo_idx, topo_label, allow_m2, la_steps, cts_str, sn_tp1, b_yellow))

print("\n=== [2x2 允許 vs 不允許 ＆ Lookahead (1-, 2-, 3-) 彙總比較 (共 144 組)] ===")
for allow_m2 in (False, True):
    sub_m = [r for r in all_144_rows if r[3] == allow_m2]
    avg_m = sum(r[0] for r in sub_m) / len(sub_m)
    best_m = min(sub_m, key=lambda r: r[0])
    print(f"  {'允許 2x2 合併 (72組)' if allow_m2 else '不允許 2x2 合併 (72組)'} | 平均總和 = {avg_m:.1f}t | 最佳 = {best_m[0]}t ([#{best_m[1]:03d}] {best_m[2]} | {best_m[5]})")

for la_s in (1, 2, 3):
    sub_l = [r for r in all_144_rows if r[4] == la_s]
    avg_l = sum(r[0] for r in sub_l) / len(sub_l)
    best_l = min(sub_l, key=lambda r: r[0])
    print(f"  Lookahead {la_s}-step (48組)   | 平均總和 = {avg_l:.1f}t | 最佳 = {best_l[0]}t ([#{best_l[1]:03d}] {best_l[2]} | {best_l[5]})")

all_144_rows.sort(key=lambda r: r[0])
win_sum, win_id, win_topo, win_m2, win_la, win_cts, snaps_champ, champ_yellow = all_144_rows[0]
elapsed = time.perf_counter() - t0
print(f"\n★ 144 組總冠軍 (耗時 {elapsed:.2f}s): [#{win_id:03d}] {win_topo} | {win_cts} (Tp1~6 總和={win_sum}t, done={snaps_champ[-1]['done_cnt']}/210)")

out_dir = Path("/content/verify_144combos_champ_12figs")
shutil.rmtree(out_dir, ignore_errors=True)
out_dir.mkdir(parents=True, exist_ok=True)
OP_COLORS = {"CX": "#e63946", "T": "#2a9d8f", "TDG": "#2a9d8f", "S": "#f4a261", "SDG": "#f4a261"}

for fig_idx in range(12):
    t_start = fig_idx * 4
    fig, axes = plt.subplots(2, 2, figsize=(11, 8.2), dpi=150)
    for sub_i, ax in enumerate(axes.flat):
        ax.set_xlim(-0.5, w - 0.5)
        ax.set_ylim(h - 0.5, -0.5)
        ax.set_xticks(range(w))
        ax.set_yticks(range(h))
        ax.tick_params(labelsize=6, length=2)
        ax.set_aspect("equal")
        idx_s = t_start + sub_i
        if idx_s >= len(snaps_champ):
            snap = snaps_champ[-1]
            act_list, smv_list = [], []
            t_lbl = f"Tick {idx_s:02d} (DONE {snap['done_cnt']}/210)"
        else:
            snap = snaps_champ[idx_s]
            act_list, smv_list = snap["active_ops"], snap["step_moves"]
            t_lbl = f"T{snap['tick']:02d} | done={snap['done_cnt']} | act={len(act_list)}" + (f" mv={len(smv_list)}" if smv_list else "")
        occ_now = set(snap["positions"].values())
        for x in range(w):
            for y in range(h):
                if (x, y) in magic_set:
                    fc = "#ffd166" if (x, y) in snap["ready_factories"] else "#ffe8a3"
                elif (x, y) in {(2, 5), (10, 5)}:
                    fc = "#cdeac0"
                elif (x, y) in champ_yellow:
                    fc = "#fff3b0"
                elif (x, y) in occ_now:
                    fc = "#dde7f2"
                else:
                    fc = "#f8f9fa"
                ax.add_patch(patches.Rectangle((x - 0.5, y - 0.5), 1, 1, facecolor=fc, edgecolor="#cfd8dc", linewidth=0.5))
        for mx, my in magic_list:
            ax.text(mx, my, "M", ha="center", va="center", fontsize=6.5, fontweight="bold", color="#7f4f24")
        for _, src_xy, dst_xy, kind_mv in smv_list:
            ax.annotate("", xy=dst_xy, xytext=src_xy, arrowprops=dict(arrowstyle="->", color="#0077b6" if kind_mv == "out" else "#6c757d", lw=1.8), zorder=4)
        for op_info in act_list:
            path = op_info["path"]
            col = OP_COLORS.get(op_info["kind"], "#457b9d")
            is_cont = (op_info["kind"] == "CX" and op_info["t_start"] < snap["tick"])
            is_0anc = (op_info["kind"] == "CX" and len(path) == 2)
            ax.plot([p[0] for p in path], [p[1] for p in path], color=col, linewidth=3.4 if is_0anc else 2.3, linestyle="--" if is_cont else "-", alpha=0.95 if is_0anc else 0.85, zorder=4 if is_0anc else 3)
        for q, (qx, qy) in snap["positions"].items():
            o = snap["orient"][q]
            patch = patches.Circle((qx, qy), radius=0.36, facecolor="#1d3557", edgecolor="white", linewidth=0.7, zorder=5) if o == 0 else patches.Rectangle((qx - 0.34, qy - 0.34), 0.68, 0.68, facecolor="#457b9d", edgecolor="white", linewidth=0.7, zorder=5)
            ax.add_patch(patch)
            ax.text(qx, qy, f"{q}", ha="center", va="center", fontsize=5.8, color="white", fontweight="bold", zorder=6)
        ax.set_title(t_lbl, fontsize=7.5, pad=3)
    fig.suptitle(f"144-Combo Champion [#{win_id:03d}] {win_topo} | {win_cts} [{fig_idx+1:02d}/12] (T{t_start:02d}~{t_start+3:02d})", fontsize=8.1, fontweight="bold")
    fig.subplots_adjust(left=0.04, right=0.98, top=0.92, bottom=0.04, wspace=0.14, hspace=0.22)
    fig.savefig(out_dir / f"verify_144c_{fig_idx+1:02d}_t{t_start:02d}_t{t_start+3:02d}.png", dpi=150)
    if fig_idx in (0, 11):
        plt.show()
    plt.close(fig)

zip_out = shutil.make_archive("/content/verify_144combos_champ_12figs", "zip", out_dir)
print(f"[已產出 144 組總冠軍 12 張驗證圖並打包] {zip_out}")
files.download(zip_out)
