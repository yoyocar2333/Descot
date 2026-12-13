"""
2x1 雙人組 不可旋轉（黃色列伸縮）
- 來源: Untitled0.ipynb cell 27（僅把 /content 路徑改成本資料夾，其餘程式邏輯不變）
- 只依賴本資料夾: scheduler.py, preprocessor.py, adder_n28_clifford_t.qasm
- 執行: python verify_2x1_noRotate.py
- 輸出圖/中間檔: verify_output/2x1_noRotate/
- 預期: Tp=1 為 47t（資料夾名稱標示 46t）
"""
import io, re, sys, types
from pathlib import Path

BASE = Path(__file__).resolve().parent
OUT = BASE / "verify_output" / "2x1_noRotate"
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(BASE))
import matplotlib
matplotlib.use("Agg")

# google.colab 空殼（本機不需要下載）
_g, _c, _f = types.ModuleType("google"), types.ModuleType("google.colab"), types.ModuleType("google.colab.files")
_f.download = lambda *a, **k: None
_c.files = _f; _g.colab = _c
sys.modules.update({"google": _g, "google.colab": _c, "google.colab.files": _f})


class _Tee(io.TextIOBase):
    def __init__(self, real):
        self.real, self.buf = real, io.StringIO()
    def write(self, s):
        self.buf.write(s); return self.real.write(s)
    def flush(self):
        self.real.flush()


_tee = _Tee(sys.stdout)
sys.stdout = _tee
# ====================== 以下為 notebook 原始程式碼 ======================
from pathlib import Path

elastic_2x1_code = '''from __future__ import annotations
from collections import defaultdict
import heapq
import random
import numpy as np

DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))


def build_2x1_elastic_grid() -> tuple[int, int, list[tuple[int, int]], dict[tuple[int, int], int], set[tuple[int, int]], list[tuple[int, int]]]:
    """
    嚴格依照 image_3.png 建立 13x11 網格上的 8 座 2x1 雙人組 (32 格位) 與黃色伸縮列 (x in {2, 4, 8, 10})：
      - y in {1, 3, 7, 9}
      - x in {1, 2} (左一), {4, 5} (左二), {7, 8} (右一), {10, 11} (右二)
      - 黃色列 x in {2, 4, 8, 10} 可執行 1-tick move 踏入 x in {3, 9} (或 y in {2, 8}) 縮短距離做 0-ancilla CX，空閒時抽空 1-step 移回原位。
    """
    w, h = 13, 11
    slots: list[tuple[int, int]] = []
    slot_orient: dict[tuple[int, int], int] = {}
    yellow_slots: set[tuple[int, int]] = set()

    # 嚴格對應 image_3.png 的 0/1 初始朝向表：
    # y=9: x=1->1, x=2->0 | x=4->1, x=5->0 || x=7->1, x=8->0 | x=10->1, x=11->0
    # y=7: x=1->0, x=2->1 | x=4->0, x=5->1 || x=7->0, x=8->1 | x=10->0, x=11->1
    # y=3: x=1->1, x=2->0 | x=4->1, x=5->0 || x=7->1, x=8->0 | x=10->1, x=11->0
    # y=1: x=1->0, x=2->1 | x=4->0, x=5->1 || x=7->0, x=8->1 | x=10->0, x=11->1
    row_base = {1: 0, 3: 1, 7: 0, 9: 1}
    col_val = {1: 0, 2: 1, 4: 0, 5: 1, 7: 0, 8: 1, 10: 0, 11: 1}

    for y in (1, 3, 7, 9):
        for x in (1, 2, 4, 5, 7, 8, 10, 11):
            slots.append((x, y))
            slot_orient[(x, y)] = row_base[y] ^ col_val[x]
            if x in (2, 4, 8, 10):
                yellow_slots.add((x, y))

    magic_list = [
        (0, 0), (6, 0), (12, 0),
        (0, 5), (12, 5),
        (0, 10), (6, 10), (12, 10),
    ]
    return w, h, slots, slot_orient, yellow_slots, magic_list


def check_0_anc_1_elastic(pos_map: dict[int, tuple[int, int]], orient_map: dict[int, int], magic_set: set[tuple[int, int]]) -> list[str]:
    """嚴格驗證所有相鄰 (gap=0) 或中間全空走廊穿透 (gap=1, 3) 的位元對皆滿足 0 - anc - 1 異色。"""
    violations: list[str] = []
    qs = sorted(pos_map.keys())
    occ = {(int(pos_map[q][0]), int(pos_map[q][1])) for q in qs}
    coord_to_q = {(int(pos_map[q][0]), int(pos_map[q][1])): q for q in qs}

    for q1 in qs:
        x1, y1 = int(pos_map[q1][0]), int(pos_map[q1][1])
        o1 = int(orient_map[q1])
        for dx, dy in ((1, 0), (0, 1)):
            q2_adj = coord_to_q.get((x1 + dx, y1 + dy))
            if q2_adj is not None and o1 == int(orient_map[q2_adj]):
                violations.append(f"ADJ_SAME q{q1}==q{q2_adj}")
            for gap in (1, 3):
                nx, ny = x1 + dx * (gap + 1), y1 + dy * (gap + 1)
                q2_cor = coord_to_q.get((nx, ny))
                if q2_cor is None:
                    continue
                mid_tiles = [(x1 + dx * k, y1 + dy * k) for k in range(1, gap + 1)]
                if all(mt not in magic_set and mt not in occ for mt in mid_tiles) and o1 == int(orient_map[q2_cor]):
                    violations.append(f"COR_GAP{gap}_SAME q{q1}==q{q2_cor}")
    return violations


def can_zero_ancilla_cx(c: int, t: int, pos_map: dict[int, tuple[int, int]], ori_map: dict[int, int], allowed_dirs_fn) -> bool:
    """檢查相鄰 (dist==1) 的 CX(c, t) 是否滿足邊界同向咬合 0-ancilla 原位直連。"""
    pc, pt = pos_map[c], pos_map[t]
    dx, dy = pt[0] - pc[0], pt[1] - pc[1]
    if abs(dx) + abs(dy) != 1:
        return False
    c_dirs = set(allowed_dirs_fn(c, "Z", ori_map))
    t_dirs = set(allowed_dirs_fn(t, "X", ori_map))
    return ((dx, dy) in c_dirs) and ((-dx, -dy) in t_dirs)


def optimize_2x1_elastic_placement(
    circuit,
    slots: list[tuple[int, int]],
    slot_orient: dict[tuple[int, int], int],
    yellow_slots: set[tuple[int, int]],
    magic_list: list[tuple[int, int]],
    allowed_dirs_fn,
    n_restarts: int = 24,
) -> dict[int, tuple[int, int]]:
    """
    在 32 個 2x1 雙人組槽位中放置 28 顆位元（留 4 個角落/邊緣空位）：
      1) 組內緊貼配對直接 0-ancilla 原位直連；
      2) 跨組高頻 CX 配對優先放在同排黃色列 (x=2 與 x=4，或 x=8 與 x=10)，使 1-tick move 縮短一步即可零走廊直連！
    """
    magic_set = set(magic_list)
    n_q = circuit.num_qubits
    rem_depth = {}
    for gid in sorted(circuit.routable_ops, reverse=True):
        op = circuit.routable_ops[gid]
        dur = 2 if op.op == "cx" else (1 if op.op in {"t", "tdg", "s", "sdg"} else 0)
        succs = [s_id for s_id, s_op in circuit.routable_ops.items() if gid in s_op.predecessors]
        rem_depth[gid] = dur if not succs else dur + max(rem_depth[s] for s in succs)

    first_h_gid = {}
    t_weight = {q: 0.0 for q in range(n_q)}
    cx_ops = []
    for gid in sorted(circuit.routable_ops):
        op = circuit.routable_ops[gid]
        if op.op == "h":
            first_h_gid.setdefault(op.qubits[0], gid)
        elif op.op in {"t", "tdg"}:
            t_weight[op.qubits[0]] += float(rem_depth[gid])
        elif op.op == "cx":
            cx_ops.append(op)

    def eval_board(p_map: dict[int, tuple[int, int]]) -> float:
        o_map = {q: slot_orient[xy] for q, xy in p_map.items()}
        if check_0_anc_1_elastic(p_map, o_map, magic_set):
            return -1e18
        sc = 0.0
        for q in range(n_q):
            if t_weight[q] > 0:
                d_m = min(abs(p_map[q][0] - m[0]) + abs(p_map[q][1] - m[1]) for m in magic_list)
                sc -= 0.08 * t_weight[q] * float(d_m)

        for op in cx_ops:
            c_q, t_q = op.qubits
            pc, pt = p_map[c_q], p_map[t_q]
            dist = abs(pc[0] - pt[0]) + abs(pc[1] - pt[1])
            g_w = float(rem_depth[op.gate_id])
            is_early = (op.gate_id < first_h_gid.get(c_q, 10**9)) and (op.gate_id < first_h_gid.get(t_q, 10**9))
            boost = 1.7 if is_early else 1.0

            if dist == 1:
                if can_zero_ancilla_cx(c_q, t_q, p_map, o_map, allowed_dirs_fn):
                    sc += g_w * 4.0 * boost
                else:
                    sc -= g_w * 2.5 * boost
            elif dist == 2 and pc[1] == pt[1] and (pc in yellow_slots and pt in yellow_slots):
                # 同排黃色對接位 (例如 (2, y) 與 (4, y) 或 (8, y) 與 (10, y))：僅需 1-tick move 踏入 x=3/9 即可 0-ancilla 直連！
                sc += g_w * 3.1 * boost
            elif dist == 2 and pc[0] == pt[0] and (pc in yellow_slots or pt in yellow_slots):
                # 同列上下相隔 y=2/8 走廊：1-tick move 縮短即可直連
                sc += g_w * 2.4 * boost
            else:
                sc += g_w * 1.0 - 0.16 * float(dist)
        return sc

    # 32 格留空 4 個外角 ((1,1), (11,1), (1,9), (11,9))，完整保留所有 16 格黃色伸縮中繼位與內部搭檔
    four_outer = {(1, 1), (11, 1), (1, 9), (11, 9)}
    base_28 = [xy for xy in slots if xy not in four_outer]
    assert len(base_28) == n_q

    deg = {q: 0.0 for q in range(n_q)}
    for op in cx_ops:
        for q in op.qubits:
            deg[q] += float(rem_depth[op.gate_id])
    q_order = sorted(range(n_q), key=lambda q: -(t_weight[q] + deg[q]))

    ranked_28 = sorted(
        base_28,
        key=lambda xy: (abs(xy[0] - 6) + abs(xy[1] - 5)) + 0.5 * min(abs(xy[0] - m[0]) + abs(xy[1] - m[1]) for m in magic_list),
    )

    rng = random.Random(2026)
    best_pos = {q_order[i]: ranked_28[i] for i in range(n_q)}
    best_sc = eval_board(best_pos)
    assert best_sc > -1e17

    for r_idx in range(n_restarts):
        if r_idx == 0:
            cur = dict(best_pos)
        else:
            perm = list(base_28)
            rng.shuffle(perm)
            cur = {q: perm[q] for q in range(n_q)}

        cur_sc = eval_board(cur)
        if cur_sc < -1e17:
            continue

        for _ in range(4):
            improved = False
            for i in range(n_q):
                for j in range(i + 1, n_q):
                    cand = dict(cur)
                    cand[i], cand[j] = cur[j], cur[i]
                    sc2 = eval_board(cand)
                    if sc2 > cur_sc + 1e-6:
                        cur, cur_sc = cand, sc2
                        improved = True
            if not improved:
                break

        if cur_sc > best_sc:
            best_sc = cur_sc
            best_pos = dict(cur)

    return best_pos


def simulate_2x1_elastic(
    circuit,
    home_pos: dict[int, tuple[int, int]],
    slot_orient: dict[tuple[int, int], int],
    yellow_slots: set[tuple[int, int]],
    magic_list: list[tuple[int, int]],
    allowed_dirs_fn,
    t_period: int = 1,
):
    """
    在 8 座 2x1 雙人組 + 黃色伸縮列上執行排程：
      1) 黃色列位元 (x in {2, 4, 8, 10}) 遇見跨組 CX 對象時，可花 1-tick move 踏入鄰接走廊格 (如 x=3/9 或 y=2/8) 縮短成 0-ancilla 緊貼直連；
      2) CX 完成後，若當前無緊迫相鄰需求，則抽空花 1-step move 移回原本的黃色家位 home_pos[q]。
    """
    w, h = 13, 11
    magic_set = set(magic_list)
    ori = {q: slot_orient[xy] for q, xy in home_pos.items()}
    assert not check_0_anc_1_elastic(home_pos, ori, magic_set)

    rem_depth = {}
    for gid in sorted(circuit.routable_ops, reverse=True):
        op = circuit.routable_ops[gid]
        dur = 2 if op.op == "cx" else (1 if op.op in {"t", "tdg", "s", "sdg"} else 0)
        succs = [s_id for s_id, s_op in circuit.routable_ops.items() if gid in s_op.predecessors]
        rem_depth[gid] = dur if not succs else dur + max(rem_depth[s] for s in succs)

    def op_priority(op, pos_map, ori_map):
        rd = float(rem_depth[op.gate_id])
        if op.op == "cx" and can_zero_ancilla_cx(op.qubits[0], op.qubits[1], pos_map, ori_map, allowed_dirs_fn):
            return rd + 25.0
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
            step_c = 1.0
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
                ncost = cost_so_far + 1.0
                st = (nx, ny, nd_idx)
                if (ncost, nturns) < best.get(st, (1e18, 10**9)):
                    best[st] = (ncost, nturns)
                    h_val = min(abs(nx - g[0]) + abs(ny - g[1]) + pen.get(g, 0.0) for g in goals)
                    heapq.heappush(pq, (ncost + h_val, nturns, ncost, nx, ny, nd_idx, path + [(nx, ny)]))
        return None

    positions, orient = dict(home_pos), dict(ori)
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
    active_ops = {}
    op_exec_log = {}
    snapshots = []
    zero_anc_cx = 0
    elastic_out_moves = 0
    elastic_return_moves = 0
    tick = 0

    def get_next_qubit_op(q: int):
        for gid in sorted(circuit.routable_ops):
            if gid in done or gid in in_flight:
                continue
            op = circuit.routable_ops[gid]
            if q in op.qubits:
                return op
        return None

    while (len(done) < len(circuit.routable_ops) or len(in_flight) > 0) and tick < 500:
        for op_done in pending_gate_done.pop(tick, []):
            in_flight.discard(op_done.gate_id)
            done.add(op_done.gate_id)
            active_ops.pop(op_done.gate_id, None)

        locked_now = {c for c, t_end in cell_locked_until.items() if t_end > tick}
        data_cells = set(positions.values())
        occupied_now = data_cells | magic_set | locked_now
        ready_m_now = ready_factories(tick)

        ready = [
            circuit.routable_ops[gid]
            for gid in sorted(circuit.routable_ops, key=lambda g: (-op_priority(circuit.routable_ops[g], positions, orient), g))
            if gid not in done and gid not in in_flight and all(p in done for p in circuit.routable_ops[gid].predecessors)
        ]
        free_ready = [op for op in ready if all(busy_until[q] <= tick for q in op.qubits)]

        h_events = []
        for op in free_ready:
            if op.op == "h":
                q = op.qubits[0]
                orient[q] ^= 1
                done.add(op.gate_id)
                op_exec_log[op.gate_id] = {"t_start": tick, "t_end": tick}
                h_events.append(f"H(q{q})")

        free_ready.sort(key=lambda op: (-op_priority(op, positions, orient), op.gate_id))
        step_moves_this_tick = []

        # 階段 A：執行標準門操作 (S / T / CX)，其中黃色位元若發現走 1-tick move 即可縮短成 0-ancilla 緊貼 CX，則發動 1-tick 伸縮移動！
        for op in free_ready:
            if op.gate_id in done or op.op == "h" or any(busy_until[q] > tick for q in op.qubits):
                continue
            if op.op in {"s", "sdg"}:
                q = op.qubits[0]
                qx, qy = positions[q]
                s_buf = next(((qx + dx, qy + dy) for dx, dy in allowed_dirs_fn(q, "Z", orient) if 0 <= qx + dx < w and 0 <= qy + dy < h and (qx + dx, qy + dy) not in occupied_now), None)
                if s_buf is not None:
                    busy_until[q] = tick + 1
                    cell_locked_until[s_buf] = tick + 1
                    locked_now.add(s_buf)
                    occupied_now.add(s_buf)
                    in_flight.add(op.gate_id)
                    path = [positions[q], s_buf]
                    pending_gate_done[tick + 1].append(op)
                    op_exec_log[op.gate_id] = {"t_start": tick, "t_end": tick + 1}
                    active_ops[op.gate_id] = {"kind": op.op.upper(), "qubits": [q], "path": path, "t_start": tick}
            elif op.op in {"t", "tdg"}:
                q = op.qubits[0]
                ready_m = ready_factories(tick)
                if not ready_m:
                    continue
                blocked = (data_cells - {positions[q]}) | (magic_set - ready_m) | locked_now
                res = find_path(positions[q], ready_m, blocked, s_dirs=allowed_dirs_fn(q, "Z", orient), penalties={m: load_penalty(m) for m in ready_m})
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
                    op_exec_log[op.gate_id] = {"t_start": tick, "t_end": tick + 1}
                    active_ops[op.gate_id] = {"kind": op.op.upper(), "qubits": [q], "path": path, "t_start": tick}
            elif op.op == "cx":
                c, t = op.qubits
                pc, pt = positions[c], positions[t]
                dist_ct = abs(pc[0] - pt[0]) + abs(pc[1] - pt[1])

                # 檢查是否能透過黃色列 1-tick move 踏入相鄰走廊格，直接縮短成 0-ancilla 緊貼直連（例如 (2,y)->(3,y) 貼緊 (4,y)）
                if dist_ct == 2:
                    moved_elastic = False
                    for q_mover, q_anchor in ((c, t), (t, c)):
                        if home_pos[q_mover] not in yellow_slots or positions[q_mover] != home_pos[q_mover]:
                            continue
                        qx, qy = positions[q_mover]
                        ax, ay = positions[q_anchor]
                        for dx, dy in DIRS:
                            nx, ny = qx + dx, qy + dy
                            if abs(nx - ax) + abs(ny - ay) != 1:
                                continue
                            if not (0 <= nx < w and 0 <= ny < h) or (nx, ny) in occupied_now:
                                continue
                            cand_pos = dict(positions)
                            cand_pos[q_mover] = (nx, ny)
                            if can_zero_ancilla_cx(c, t, cand_pos, orient, allowed_dirs_fn) and not check_0_anc_1_elastic(cand_pos, orient, magic_set):
                                occupied_now.discard((qx, qy))
                                occupied_now.add((nx, ny))
                                data_cells.discard((qx, qy))
                                data_cells.add((nx, ny))
                                positions[q_mover] = (nx, ny)
                                busy_until[q_mover] = tick + 1
                                elastic_out_moves += 1
                                step_moves_this_tick.append((q_mover, (qx, qy), (nx, ny), "out"))
                                moved_elastic = True
                                break
                        if moved_elastic:
                            break
                    if moved_elastic:
                        continue

                blocked = (data_cells - {positions[c], positions[t]}) | magic_set | locked_now
                res = find_path(positions[c], {positions[t]}, blocked, s_dirs=allowed_dirs_fn(c, "Z", orient), g_dirs=allowed_dirs_fn(t, "X", orient))
                if res is not None:
                    path, _ = res
                    if len(path) == 2:
                        zero_anc_cx += 1
                    busy_until[c] = tick + 2
                    busy_until[t] = tick + 2
                    for c_tile in path[1:-1]:
                        cell_locked_until[c_tile] = tick + 2
                        locked_now.add(c_tile)
                        occupied_now.add(c_tile)
                    in_flight.add(op.gate_id)
                    pending_gate_done[tick + 2].append(op)
                    op_exec_log[op.gate_id] = {"t_start": tick, "t_end": tick + 2}
                    active_ops[op.gate_id] = {"kind": "CX", "qubits": [c, t], "path": path, "t_start": tick}

        # 階段 B：抽空利用 1-step move 移回去（凡是離開 home_pos 的黃色位元，只要本拍空閒且歸位路線無阻、下一拍不會立刻再與當前鄰居做 0-ancilla CX，就自動退回原位讓出走廊）
        for q in range(circuit.num_qubits):
            if busy_until[q] > tick or positions[q] == home_pos[q]:
                continue
            nxt_op = get_next_qubit_op(q)
            if nxt_op is not None and nxt_op.op == "cx":
                c_n, t_n = nxt_op.qubits
                if can_zero_ancilla_cx(c_n, t_n, positions, orient, allowed_dirs_fn):
                    continue
            hx, hy = home_pos[q]
            cx_q, cy_q = positions[q]
            if abs(hx - cx_q) + abs(hy - cy_q) == 1 and (hx, hy) not in occupied_now:
                cand_pos = dict(positions)
                cand_pos[q] = (hx, hy)
                if not check_0_anc_1_elastic(cand_pos, orient, magic_set):
                    occupied_now.discard((cx_q, cy_q))
                    occupied_now.add((hx, hy))
                    positions[q] = (hx, hy)
                    busy_until[q] = tick + 1
                    elastic_return_moves += 1
                    step_moves_this_tick.append((q, (cx_q, cy_q), (hx, hy), "ret"))

        snapshots.append({
            "tick": tick,
            "positions": dict(positions),
            "orient": dict(orient),
            "ready_factories": set(ready_m_now),
            "active_ops": [dict(v) for v in active_ops.values()],
            "step_moves": step_moves_this_tick,
            "h_events": h_events,
            "done_cnt": len(done),
        })
        tick += 1

    by_q = defaultdict(list)
    for gid, span in op_exec_log.items():
        op = circuit.routable_ops[gid]
        if op.op in {"t", "tdg", "s", "sdg", "cx"} and span["t_end"] > span["t_start"]:
            for q in op.qubits:
                by_q[q].append((span["t_start"], span["t_end"]))
    tot_idle = 0
    for q in range(circuit.num_qubits):
        ivs = sorted(by_q.get(q, []))
        for idx in range(len(ivs) - 1):
            if ivs[idx + 1][0] > ivs[idx][1]:
                tot_idle += ivs[idx + 1][0] - ivs[idx][1]
    avg_idle = round(tot_idle / max(1, circuit.num_qubits), 1)
    return tick, avg_idle, zero_anc_cx, (elastic_out_moves, elastic_return_moves), snapshots
'''

Path(str(OUT / "pair_2x1_elastic_scheduler.py")).write_text(elastic_2x1_code, encoding="utf-8")
print("已建立全新獨立模組 /content/pair_2x1_elastic_scheduler.py")

import importlib
import inspect
import shutil
import sys
from google.colab import files
import matplotlib.patches as patches
import matplotlib.pyplot as plt

if str(OUT) not in sys.path:
    sys.path.insert(0, str(OUT))
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

import preprocessor
import scheduler as orig_sched
import pair_2x1_elastic_scheduler as el2x1
importlib.reload(el2x1)

qasm_path = Path(str(BASE / "adder_n28_clifford_t.qasm"))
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
        for args in [(raw_out,), raw_out if isinstance(raw_out, tuple) else (), (qasm_path.stem, *raw_out) if isinstance(raw_out, tuple) else ()]:
            try:
                cand = fn(*args)
                if isinstance(cand, preprocessor.PreprocessedCircuit):
                    circuit = cand
                    break
            except Exception:
                pass
        if circuit is not None:
            break

w, h, slots, slot_orient, yellow_slots, magic_list = el2x1.build_2x1_elastic_grid()
magic_set = set(magic_list)
slot_set = set(slots)

best_2x1_pos = el2x1.optimize_2x1_elastic_placement(
    circuit, slots, slot_orient, yellow_slots, magic_list, orig_sched.allowed_dirs, n_restarts=24
)

print("=== [全新 8x(2x1) 雙人組 + 黃色列 1-tick 伸縮對接 + 抽空 1-step 歸位] Tp=1..6 掃描 ===")
snaps_tp1 = None
for tp in range(1, 7):
    tk, avg_id, z_cnt, (m_out, m_ret), snaps = el2x1.simulate_2x1_elastic(
        circuit, best_2x1_pos, slot_orient, yellow_slots, magic_list, orig_sched.allowed_dirs, t_period=tp
    )
    if tp == 1:
        snaps_tp1 = snaps
    print(f"  Tp={tp:>2} | 總拍數={tk:>3}t | avg_idle={avg_id:>4.1f}t | 0-ancilla直連CX={z_cnt} | 伸縮(出={m_out}/回={m_ret}) | done={snaps[-1]['done_cnt']}/210")

# 產出完整 12 張 2x2 四分圖並顯示第 1 張 (T00~T03) 與收尾第 12 張
out_dir = Path(str(OUT / "verify_2x1_elastic_12figs"))
shutil.rmtree(out_dir, ignore_errors=True)
out_dir.mkdir(parents=True, exist_ok=True)

OP_COLORS = {"CX": "#e63946", "T": "#2a9d8f", "TDG": "#2a9d8f", "S": "#f4a261", "SDG": "#f4a261"}


def draw_2x1_tick(ax, snap_idx: int):
    ax.set_xlim(-0.5, w - 0.5)
    ax.set_ylim(h - 0.5, -0.5)
    ax.set_xticks(range(w))
    ax.set_yticks(range(h))
    ax.tick_params(labelsize=6, length=2)
    ax.set_aspect("equal")

    if snap_idx >= len(snaps_tp1):
        snap = snaps_tp1[-1]
        active_list = []
        smoves = []
        title_str = f"Tick {snap_idx:02d} (DONE {snap['done_cnt']}/210)"
    else:
        snap = snaps_tp1[snap_idx]
        active_list = snap["active_ops"]
        smoves = snap["step_moves"]
        title_str = f"2x1 Elastic T{snap['tick']:02d} | done={snap['done_cnt']} | act={len(active_list)}"
        if smoves:
            title_str += f" mv={len(smoves)}"
        if snap["h_events"]:
            title_str += f" +{len(snap['h_events'])}H"

    for x in range(w):
        for y in range(h):
            if (x, y) in magic_set:
                fc = "#ffd166" if (x, y) in snap["ready_factories"] else "#ffe8a3"
            elif (x, y) in yellow_slots:
                fc = "#fff3b0"  # 淡黃色標示黃色伸縮列家位
            elif (x, y) in slot_set:
                fc = "#e8eef5"
            else:
                fc = "#f8f9fa"
            ax.add_patch(patches.Rectangle((x - 0.5, y - 0.5), 1, 1, facecolor=fc, edgecolor="#cfd8dc", linewidth=0.5))

    for mx, my in magic_list:
        ax.text(mx, my, "M", ha="center", va="center", fontsize=6.5, fontweight="bold", color="#7f4f24")

    # 畫 1-tick 伸縮移動與抽空歸位箭頭 (藍色實線=出擊對接, 灰色虛線=歸位)
    for q_mv, src_xy, dst_xy, kind_mv in smoves:
        ax.annotate(
            "",
            xy=dst_xy,
            xytext=src_xy,
            arrowprops=dict(
                arrowstyle="->",
                color="#0077b6" if kind_mv == "out" else "#6c757d",
                lw=1.8,
                ls="-" if kind_mv == "out" else "--",
            ),
            zorder=4,
        )

    for op_info in active_list:
        path = op_info["path"]
        col = OP_COLORS.get(op_info["kind"], "#457b9d")
        is_cont = (op_info["kind"] == "CX" and op_info["t_start"] < snap["tick"])
        is_0anc = (op_info["kind"] == "CX" and len(path) == 2)
        ax.plot(
            [p[0] for p in path],
            [p[1] for p in path],
            color=col,
            linewidth=3.4 if is_0anc else 2.3,
            linestyle="--" if is_cont else "-",
            alpha=0.95 if is_0anc else 0.85,
            zorder=4 if is_0anc else 3,
        )
        for tx, ty in path[1:-1]:
            ax.add_patch(patches.Rectangle((tx - 0.32, ty - 0.32), 0.64, 0.64, facecolor=col, alpha=0.22, edgecolor="none", zorder=2))

    for q, (qx, qy) in snap["positions"].items():
        o = snap["orient"][q]
        patch = (
            patches.Circle((qx, qy), radius=0.36, facecolor="#1d3557", edgecolor="white", linewidth=0.7, zorder=5)
            if o == 0
            else patches.Rectangle((qx - 0.34, qy - 0.34), 0.68, 0.68, facecolor="#457b9d", edgecolor="white", linewidth=0.7, zorder=5)
        )
        ax.add_patch(patch)
        ax.text(qx, qy, f"{q}", ha="center", va="center", fontsize=5.8, color="white", fontweight="bold", zorder=6)

    ax.set_title(title_str, fontsize=7.5, pad=3)


for fig_idx in range(12):
    t_start = fig_idx * 4
    fig, axes = plt.subplots(2, 2, figsize=(11, 8.2), dpi=150)
    for sub_i, ax in enumerate(axes.flat):
        draw_2x1_tick(ax, t_start + sub_i)
    fig.suptitle(
        f"New Module: 8x(2x1) Pairs + Yellow 1-Tick Elastic Move & Return [{fig_idx + 1:02d}/12] — Ticks {t_start:02d} ~ {t_start + 3:02d}\n"
        "(Yellow Cells: Elastic Relay Columns x=2,4,8,10 | Blue Arrow: 1-Tick Shorten, Gray Dashed: 1-Step Return)",
        fontsize=9.0,
        fontweight="bold",
    )
    plt.tight_layout(rect=[0, 0, 1, 0.94])
    fig_path = out_dir / f"verify_2x1_elastic_{fig_idx + 1:02d}_t{t_start:02d}_t{t_start + 3:02d}.png"
    fig.savefig(fig_path, dpi=150)
    if fig_idx in (0, 11):
        plt.show()
    plt.close(fig)

zip_path = shutil.make_archive(str(OUT / "verify_2x1_elastic_12figs"), "zip", out_dir)
print(f"[已產出全部 12 張 4 分圖] 目錄: {out_dir} | 打包下載: {zip_path}")
files.download(zip_path)


# ====================== 自動核驗 ======================
sys.stdout = _tee.real
_text = _tee.buf.getvalue()
_m = re.findall(r"Tp= 1 \| 總拍數= (\d+)t", _text)
assert _m
_got = int(_m[-1])
assert _got == 47 and 44 <= _got <= 48
print("\n[VERIFY PASS] 2x1: 重現 tick = {}t（範圍 44-48t）".format(_got))
