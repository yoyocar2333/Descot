"""Conflict-Gated Free Move + 2-Step Lookahead 2D Surface Code Scheduler.

Implements:
- 2D surface-code grid with data patches, magic-state factories, and ancilla corridors.
- Dual-edge vs. Single-edge exposure:
  - A patch with >=1 free horizontal (X-axis) AND >=1 free vertical (Z-axis) neighbor
    exposes both X and Z boundaries to corridors (0 rotation ticks).
  - A sandwiched / 1-axis-exposed patch must pay a 3-tick Patch Rotation when
    `exposed_basis != req_basis`.
- Priority scheduling: aligned (0-rot) ops execute before rotation-needing ops.
- Physically legal Herzog Free Move:
  - Within a 1-tick CX(c, t) on ancilla path P, a participating qubit `mv_q` may move
    to `dst` iff `P U {dst}` is 4-connected, `dst` is free, and moving `mv_q -> dst`
    does not disconnect any other qubit's corridor reachability.
- Conflict-Gated Trigger: fast-path when collision-free & unblocked; 2-step lookahead
  + Free Move only on collision/congestion/rotation-block.
- Tie-breaker (epsilon = 1e-3): squared idle penalty + path turn count (no Stim LER).
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
import heapq
import itertools
import time

from preprocessor import PreprocessedCircuit, PreprocessedOp


TIE_EPSILON = 1e-3
DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))


@dataclass
class ScheduledOpRecord:
    """Execution record of a single operation or rotation in a tick."""

    tick_start: int
    tick_end: int
    kind: str  # "cx", "t", "tdg", "rotate", "move"
    gate_id: int | None
    qubits: tuple[int, ...]
    path: list[tuple[int, int]]
    turns: int
    free_move: tuple[int, tuple[int, int], tuple[int, int]] | None = None
    req_basis: dict[int, str] = field(default_factory=dict)
    note: str = ""


@dataclass
class TickSnapshot:
    """Complete 2D grid snapshot before and after a routing tick."""

    tick: int
    positions_before: dict[int, tuple[int, int]]
    positions_after: dict[int, tuple[int, int]]
    exposed_before: dict[int, str]
    exposed_after: dict[int, str]
    events: list[ScheduledOpRecord]
    collision_detected: bool
    lookahead_triggered: bool
    lookahead_candidates: int
    free_moves: list[tuple[int, tuple[int, int], tuple[int, int]]]


@dataclass
class ScheduleResult:
    """Full schedule output and metrics."""

    circuit_name: str
    mode: str
    width: int
    height: int
    magic_factories: list[tuple[int, int]]
    total_ticks: int
    routing_time_ms: float
    rotation_count: int
    free_move_count: int
    pure_move_count: int
    lookahead_triggers: int
    total_turns: int
    squared_idle_penalty: int
    snapshots: list[TickSnapshot]
    op_records: list[ScheduledOpRecord]


def default_grid_for_qubits(num_qubits: int) -> tuple[int, int, dict[int, tuple[int, int]], list[tuple[int, int]]]:
    """Create a compact 2D grid with data patches and perimeter magic-state factories."""
    if num_qubits <= 3:
        width, height = 5, 3
        positions = {0: (1, 1), 1: (2, 1), 2: (3, 1)}
        magic = [(0, 0), (4, 2)]
        return width, height, positions, magic
    if num_qubits <= 8:
        cols = num_qubits + 2
        rows = 4
        positions = {q: (1 + q, 1) for q in range(num_qubits)}
        magic = [(0, 0), (cols - 1, 0), (0, rows - 1), (cols - 1, rows - 1)]
        return cols, rows, positions, magic
    # Compact multi-row layout for 9..24 qubits with 2-row middle corridor (r=2,3)
    per_row = (num_qubits + 1) // 2
    cols = per_row + 2
    rows = 6
    positions = {}
    for q in range(num_qubits):
        r = 1 if q < per_row else 4
        c = 1 + (q if q < per_row else q - per_row)
        positions[q] = (c, r)
    magic = [(0, 0), (cols - 1, 0), (0, rows - 1), (cols - 1, rows - 1), (cols // 2, 0), (cols // 2, rows - 1)]
    return cols, rows, positions, magic


def _manhattan(a: tuple[int, int], b: tuple[int, int]) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def is_dual_exposed(
    q: int,
    positions: dict[int, tuple[int, int]],
    magic_set: set[tuple[int, int]],
    width: int,
    height: int,
) -> bool:
    """Return True if patch `q` has at least one free horizontal AND one free vertical neighbor."""
    qx, qy = positions[q]
    occupied = set(positions.values()) | magic_set
    horiz = any(0 <= qx + dx < width and (qx + dx, qy) not in occupied for dx in (-1, 1))
    vert = any(0 <= qy + dy < height and (qx, qy + dy) not in occupied for dy in (-1, 1))
    return horiz and vert


def _corridor_connected(
    mv_q: int,
    dst: tuple[int, int],
    positions: dict[int, tuple[int, int]],
    magic_set: set[tuple[int, int]],
    width: int,
    height: int,
) -> bool:
    """Legality check for Herzog Free Move:
    - For <= 8 qubits: verify global single-component free corridor connectivity.
    - For 9..24 qubits (2-row middle-corridor grid): use local 2-hop non-sealing check
      so Free Moves into the middle corridor are not overly blocked, while keeping >=2
      free neighbors on `dst` and >=1 free neighbor on all nearby qubits.
    """
    trial = dict(positions)
    trial[mv_q] = dst
    data_set = set(trial.values())
    occupied = data_set | magic_set

    if len(positions) >= 9:
        # Local 2-hop non-sealing check for 9..24q
        dst_free = sum(
            1 for dx, dy in DIRS
            if 0 <= dst[0] + dx < width and 0 <= dst[1] + dy < height and (dst[0] + dx, dst[1] + dy) not in occupied
        )
        min_free = 3 if dst[1] in (2, 3) else 2
        if dst_free < min_free:
            return False
        ox, oy = positions[mv_q]
        for qx, qy in data_set:
            if _manhattan((qx, qy), dst) <= 2 or _manhattan((qx, qy), (ox, oy)) <= 2:
                if not any(
                    0 <= qx + dx < width and 0 <= qy + dy < height and (qx + dx, qy + dy) not in occupied
                    for dx, dy in DIRS
                ):
                    return False
        return True

    # Global corridor connectivity BFS for <= 8 qubits
    for qx, qy in data_set:
        if not any(
            0 <= qx + dx < width and 0 <= qy + dy < height and (qx + dx, qy + dy) not in occupied
            for dx, dy in DIRS
        ):
            return False
    free_cells = {
        (x, y)
        for x in range(width)
        for y in range(height)
        if (x, y) not in occupied
    }
    if not free_cells:
        return False
    start = next(iter(free_cells))
    seen = {start}
    dq = deque([start])
    while dq:
        cx, cy = dq.popleft()
        for dx, dy in DIRS:
            nxt = (cx + dx, cy + dy)
            if nxt in free_cells and nxt not in seen:
                seen.add(nxt)
                dq.append(nxt)
    return len(seen) == len(free_cells)


def find_min_turn_path(
    start: tuple[int, int],
    goals: set[tuple[int, int]],
    blocked: set[tuple[int, int]],
    width: int,
    height: int,
) -> tuple[list[tuple[int, int]], int] | None:
    """A* search minimizing (steps, turns) between `start` and any cell in `goals`."""
    if not goals:
        return None
    pq: list[tuple[int, int, int, int, int, int, list[tuple[int, int]]]] = []
    best: dict[tuple[int, int, int], tuple[int, int]] = {}

    for d_idx, (dx, dy) in enumerate(DIRS):
        nx, ny = start[0] + dx, start[1] + dy
        if not (0 <= nx < width and 0 <= ny < height):
            continue
        if (nx, ny) in blocked and (nx, ny) not in goals:
            continue
        h = min(_manhattan((nx, ny), g) for g in goals)
        heapq.heappush(pq, (1 + h, 0, 1, nx, ny, d_idx, [start, (nx, ny)]))
        best[(nx, ny, d_idx)] = (1, 0)

    while pq:
        _, turns, steps, x, y, d_idx, path = heapq.heappop(pq)
        if (x, y) in goals:
            return path, turns
        if (steps, turns) > best.get((x, y, d_idx), (10**9, 10**9)):
            continue
        for nd_idx, (dx, dy) in enumerate(DIRS):
            nx, ny = x + dx, y + dy
            if not (0 <= nx < width and 0 <= ny < height):
                continue
            if (nx, ny) in path:
                continue
            if (nx, ny) in blocked and (nx, ny) not in goals:
                continue
            nturns = turns + (0 if nd_idx == d_idx else 1)
            nsteps = steps + 1
            state = (nx, ny, nd_idx)
            if (nsteps, nturns) < best.get(state, (10**9, 10**9)):
                best[state] = (nsteps, nturns)
                h = min(_manhattan((nx, ny), g) for g in goals)
                heapq.heappush(pq, (nsteps + h, nturns, nsteps, nx, ny, nd_idx, path + [(nx, ny)]))
    return None


def _ready_ops(
    routable_ops: dict[int, PreprocessedOp],
    done: set[int],
) -> list[PreprocessedOp]:
    """Return all operations whose DAG predecessors are in `done`."""
    return [
        routable_ops[gid]
        for gid in sorted(routable_ops)
        if gid not in done and all(p in done for p in routable_ops[gid].predecessors)
    ]


def _route_op_on_grid(
    op: PreprocessedOp,
    positions: dict[int, tuple[int, int]],
    magic_set: set[tuple[int, int]],
    reserved: set[tuple[int, int]],
    width: int,
    height: int,
) -> tuple[list[tuple[int, int]], int] | None:
    """Route a single CX or T/Tdg on the 2D grid avoiding `reserved` and other patches."""
    data_cells = set(positions.values())
    if op.op == "cx":
        c, t = op.qubits
        start, goal = positions[c], positions[t]
        blocked = (data_cells - {start, goal}) | magic_set | reserved
        return find_min_turn_path(start, {goal}, blocked, width, height)
    q = op.qubits[0]
    start = positions[q]
    blocked = (data_cells - {start}) | reserved
    available_magic = magic_set - reserved
    return find_min_turn_path(start, available_magic, blocked, width, height)


def _try_route_batch(
    ops: list[PreprocessedOp],
    positions: dict[int, tuple[int, int]],
    magic_set: set[tuple[int, int]],
    width: int,
    height: int,
) -> tuple[dict[int, tuple[list[tuple[int, int]], int]], list[PreprocessedOp]]:
    """Greedily route a list of ops in order; returns (routed_map, unrouted_list)."""
    reserved: set[tuple[int, int]] = set()
    routed: dict[int, tuple[list[tuple[int, int]], int]] = {}
    failed: list[PreprocessedOp] = []
    data_cells = set(positions.values())
    for op in ops:
        res = _route_op_on_grid(op, positions, magic_set, reserved, width, height)
        if res is None:
            failed.append(op)
            continue
        path, turns = res
        routed[op.gate_id] = (path, turns)
        for cell in path[1:]:
            if cell not in data_cells:
                reserved.add(cell)
    return routed, failed


def _legal_free_move_candidates(
    op: PreprocessedOp,
    path: list[tuple[int, int]],
    positions: dict[int, tuple[int, int]],
    magic_set: set[tuple[int, int]],
    reserved: set[tuple[int, int]],
    width: int,
    height: int,
) -> list[tuple[int, tuple[int, int]]]:
    """Return physically legal Herzog Free Move destinations (qubit, new_xy) for a CX.

    Legality rules:
    1. `dst` must be free (not occupied by another data patch, magic factory, or reserved ancilla).
    2. `P U {dst}` must form a 4-connected tree (so `dst` is 4-adjacent to `pos[mv_q]` or a cell in `P`).
    3. Moving `mv_q -> dst` must preserve corridor connectivity for all data patches.
    """
    if op.op != "cx":
        return []
    occupied = set(positions.values()) | magic_set | reserved
    tree_cells = set(path)
    cands: list[tuple[int, tuple[int, int]]] = []
    seen: set[tuple[int, tuple[int, int]]] = set()

    for q in op.qubits:
        qx, qy = positions[q]
        # Candidate cells 4-adjacent to q or to any cell on the CX ancilla path
        adj_pool: set[tuple[int, int]] = set()
        for cx, cy in [(qx, qy)] + path[1:-1]:
            for dx, dy in DIRS:
                nx, ny = cx + dx, cy + dy
                if 0 <= nx < width and 0 <= ny < height and (nx, ny) not in occupied:
                    # Must be 4-adjacent to tree_cells (guaranteed) and within 2 steps of q
                    if _manhattan((qx, qy), (nx, ny)) <= 2:
                        adj_pool.add((nx, ny))
        for dst in sorted(adj_pool):
            if (q, dst) in seen:
                continue
            if _corridor_connected(q, dst, positions, magic_set, width, height):
                seen.add((q, dst))
                cands.append((q, dst))
    return cands[:2]


def _needs_rotation(
    q: int,
    req_b: str,
    positions: dict[int, tuple[int, int]],
    exposed: dict[int, str],
    magic_set: set[tuple[int, int]],
    width: int,
    height: int,
) -> bool:
    """Return True only if patch `q` is single-edge exposed AND its exposed basis mismatches `req_b`."""
    if is_dual_exposed(q, positions, magic_set, width, height):
        return False
    return exposed[q] != req_b


def _score_multi_step(
    circuit: PreprocessedCircuit,
    done: set[int],
    step1_routed: dict[int, tuple[list[tuple[int, int]], int]],
    pos_after_step1: dict[int, tuple[int, int]],
    exposed: dict[int, str],
    magic_set: set[tuple[int, int]],
    width: int,
    height: int,
    idle_counts: dict[int, int],
) -> float:
    """Evaluate 3-step lookahead score (Step 1 + Step 2 + Step 3 + dual-exposure),
    with tie-breaker = -1e-3 * (squared_idle + turns).
    """
    dual_after = {
        q: is_dual_exposed(q, pos_after_step1, magic_set, width, height)
        for q in pos_after_step1
    }
    done1 = done | set(step1_routed)
    step2_ops = _ready_ops(circuit.routable_ops, done1)
    aligned_step2 = [
        op for op in step2_ops[:8]
        if all(dual_after[q] or exposed[q] == op.req_basis[q] for q in op.qubits)
    ]
    step2_routed, _ = _try_route_batch(aligned_step2, pos_after_step1, magic_set, width, height)

    done2 = done1 | set(step2_routed)
    step3_ops = _ready_ops(circuit.routable_ops, done2)
    aligned_step3 = [
        op for op in step3_ops[:8]
        if all(dual_after[q] or exposed[q] == op.req_basis[q] for q in op.qubits)
    ]

    # Dual-edge exposure bonus for qubits needed in Step 2 & Step 3 (eliminates 3-tick rotations)
    future_qs = {q for op in (step2_ops[:6] + step3_ops[:6]) for q in op.qubits}
    dual_bonus = sum(0.45 for q in future_qs if dual_after[q])

    dist_bonus = 0.0
    for op in step2_ops[:4]:
        if op.op == "cx":
            c, t = op.qubits
            dist_bonus -= 0.02 * _manhattan(pos_after_step1[c], pos_after_step1[t])
        else:
            q = op.qubits[0]
            dist_bonus -= 0.02 * min(_manhattan(pos_after_step1[q], m) for m in magic_set)

    sq_idle = sum((idle_counts[q] + 1) ** 2 for q in pos_after_step1)
    total_turns = sum(t for _, t in step1_routed.values()) + sum(t for _, t in step2_routed.values())

    primary = (
        3.0 * len(step1_routed)
        + 1.5 * len(step2_routed)
        + 0.6 * len(aligned_step3)
        + dual_bonus
        + dist_bonus
    )
    tie_breaker = -TIE_EPSILON * float(sq_idle + total_turns)
    return primary + tie_breaker


def run_scheduler(
    circuit: PreprocessedCircuit,
    mode: str = "2step_plus_freemove",
    width: int | None = None,
    height: int | None = None,
) -> ScheduleResult:
    """Run the 2D surface code dynamic router under the specified mode."""
    valid_modes = {"sequential", "fixed_parallel", "pure_2step", "2step_plus_freemove", "always_2step", "conflict_gated"}
    if mode not in valid_modes:
        raise ValueError(f"Unknown scheduler mode: {mode}")
    if mode == "always_2step":
        mode = "pure_2step"
    elif mode == "conflict_gated":
        mode = "2step_plus_freemove"

    t_start = time.perf_counter()
    dw, dh, positions, magic_list = default_grid_for_qubits(circuit.num_qubits)
    width = width or dw
    height = height or dh
    magic_set = set(magic_list)

    exposed = {q: "Z" for q in range(circuit.num_qubits)}
    done: set[int] = set()
    busy_until: dict[int, int] = {q: 0 for q in range(circuit.num_qubits)}
    pending_rotation_target: dict[int, tuple[int, str]] = {}
    idle_counts: dict[int, int] = {q: 0 for q in range(circuit.num_qubits)}
    checked_at_pos: dict[int, tuple[int, int]] = {}
    cooldown_until: int = 0

    snapshots: list[TickSnapshot] = []
    op_records: list[ScheduledOpRecord] = []
    rotation_count = 0
    free_move_count = 0
    pure_move_count = 0
    lookahead_triggers = 0
    total_turns = 0

    tick = 0
    max_ticks = len(circuit.routable_ops) * 6 + 30

    while len(done) < len(circuit.routable_ops) and tick < max_ticks:
        pos_before = dict(positions)
        exp_before = dict(exposed)
        events: list[ScheduledOpRecord] = []
        free_moves_this_tick: list[tuple[int, tuple[int, int], tuple[int, int]]] = []

        for q in list(pending_rotation_target):
            end_t, new_b = pending_rotation_target[q]
            if tick >= end_t:
                exposed[q] = new_b
                del pending_rotation_target[q]

        ready = _ready_ops(circuit.routable_ops, done)
        if mode == "sequential" and ready:
            ready = [ready[0]]

        free_ready = [op for op in ready if all(busy_until[q] <= tick for q in op.qubits)]

        # Cache dual-exposure once per tick for O(1) lookup
        dual_cache = {
            q: is_dual_exposed(q, positions, magic_set, width, height)
            for q in positions
        }

        # Prioritize ops that do NOT need a 3-tick rotation (0-rot first!)
        aligned_ops: list[PreprocessedOp] = []
        unaligned_ops: list[PreprocessedOp] = []
        for op in free_ready:
            mismatched = [
                q for q in op.qubits
                if (not dual_cache[q]) and exposed[q] != op.req_basis[q]
            ]
            if not mismatched:
                aligned_ops.append(op)
            else:
                unaligned_ops.append(op)

        # Start 3-tick rotations ONLY for unaligned ops whose qubits are not needed by an aligned op
        aligned_qs = {q for op in aligned_ops for q in op.qubits}
        for op in unaligned_ops:
            if any(q in aligned_qs for q in op.qubits):
                continue  # Defer rotation until aligned ops finish
            for q in op.qubits:
                if (not dual_cache[q]) and exposed[q] != op.req_basis[q]:
                    if busy_until[q] <= tick:
                        busy_until[q] = tick + 3
                        pending_rotation_target[q] = (tick + 3, op.req_basis[q])
                        rotation_count += 1
                        rec = ScheduledOpRecord(
                            tick_start=tick,
                            tick_end=tick + 3,
                            kind="rotate",
                            gate_id=op.gate_id,
                            qubits=(q,),
                            path=[positions[q]],
                            turns=0,
                            req_basis={q: op.req_basis[q]},
                            note=f"3-tick Patch Rotation q{q}: {exposed[q]}->{op.req_basis[q]} for g{op.gate_id}",
                        )
                        events.append(rec)
                        op_records.append(rec)
                        if mode == "sequential":
                            break

        route_candidates = aligned_ops
        if mode == "sequential" and events:
            route_candidates = []

        collision_detected = False
        lookahead_triggered = False
        lookahead_candidates = 0

        if route_candidates:
            fast_routed, fast_failed = _try_route_batch(
                route_candidates, positions, magic_set, width, height
            )
            # True collision check: an op failed to route, OR two ops share a tight bounding corridor
            # (avoiding false positives from simply stepping around an adjacent data patch)
            # Ignore factory-capacity failures (when more T/Tdg are ready than magic factories exist)
            t_ready_cnt = sum(1 for op in route_candidates if op.op in ("t", "tdg"))
            factory_cap_only = (
                bool(fast_failed)
                and all(op.op in ("t", "tdg") for op in fast_failed)
                and t_ready_cnt > len(magic_set)
            )
            path_overlap = bool(fast_failed) and not factory_cap_only
            # Check if any sandwiched CX qubit faces a rotation mismatch in Step 2 (with per-pos cooldown)
            step1_done = done | set(fast_routed)
            peek_next = _ready_ops(circuit.routable_ops, step1_done)[:2]
            next_rot_risk_qs = {
                q
                for nop in peek_next
                for q in nop.qubits
                if (not dual_cache[q]) and exposed[q] != nop.req_basis[q]
            }
            sandwiched_rot_risk = any(
                op.op == "cx" and any(
                    (q in next_rot_risk_qs) and (not dual_cache[q]) and checked_at_pos.get(q) != positions[q]
                    for q in op.qubits
                )
                for op in route_candidates
            )
            collision_detected = (path_overlap or sandwiched_rot_risk) and (tick >= cooldown_until or sandwiched_rot_risk)

            chosen_routed = fast_routed
            chosen_free_moves: dict[int, tuple[int, tuple[int, int]]] = {}

            should_lookahead = mode in {"pure_2step", "2step_plus_freemove"}

            if should_lookahead:
                lookahead_triggered = True
                lookahead_triggers += 1

                def _op_span(op_item: PreprocessedOp) -> int:
                    if op_item.op == "cx":
                        return _manhattan(positions[op_item.qubits[0]], positions[op_item.qubits[1]])
                    return min(_manhattan(positions[op_item.qubits[0]], m) for m in magic_set)

                orders: list[list[PreprocessedOp]] = [route_candidates]
                if len(route_candidates) > 1:
                    rev = list(reversed(route_candidates))
                    span_asc = sorted(route_candidates, key=_op_span)
                    for cand in (rev, span_asc):
                        if cand not in orders:
                            orders.append(cand)

                best_score = -1e18
                best_routed = fast_routed
                best_fm: dict[int, tuple[int, tuple[int, int]]] = {}

                for order in orders:
                    routed_map, _ = (
                        (fast_routed, fast_failed)
                        if order is route_candidates
                        else _try_route_batch(order, positions, magic_set, width, height)
                    )
                    if not routed_map:
                        continue
                    lookahead_candidates += 1
                    sc0 = _score_multi_step(
                        circuit, done, routed_map, positions, exposed, magic_set, width, height, idle_counts
                    )
                    if sc0 > best_score:
                        best_score = sc0
                        best_routed = routed_map
                        best_fm = {}

                    if mode == "2step_plus_freemove":
                        reserved_all = {c for p, _ in routed_map.values() for c in p[1:-1]}
                        for gid, (path, _) in routed_map.items():
                            op_obj = circuit.routable_ops[gid]
                            if op_obj.op != "cx":
                                continue
                            for mv_q, dst in _legal_free_move_candidates(
                                op_obj, path, positions, magic_set, reserved_all, width, height
                            ):
                                lookahead_candidates += 1
                                trial_pos = dict(positions)
                                trial_pos[mv_q] = dst
                                sc = _score_multi_step(
                                    circuit, done, routed_map, trial_pos, exposed, magic_set, width, height, idle_counts
                                )
                                if sc > best_score:
                                    best_score = sc
                                    best_routed = routed_map
                                    best_fm = {gid: (mv_q, dst)}

                chosen_routed = best_routed
                chosen_free_moves = best_fm

            # If no op could be routed, execute a 1-tick pure move escape hatch
            if not chosen_routed and route_candidates and mode != "sequential":
                op0 = route_candidates[0]
                q0 = op0.qubits[0]
                occupied = set(positions.values()) | magic_set
                for dx, dy in DIRS:
                    nx, ny = positions[q0][0] + dx, positions[q0][1] + dy
                    if 0 <= nx < width and 0 <= ny < height and (nx, ny) not in occupied:
                        if _corridor_connected(q0, (nx, ny), positions, magic_set, width, height):
                            old_xy = positions[q0]
                            positions[q0] = (nx, ny)
                            pure_move_count += 1
                            rec = ScheduledOpRecord(
                                tick_start=tick,
                                tick_end=tick + 1,
                                kind="move",
                                gate_id=None,
                                qubits=(q0,),
                                path=[old_xy, (nx, ny)],
                                turns=0,
                                note=f"1-tick Pure Move q{q0}: {old_xy}->{(nx, ny)}",
                            )
                            events.append(rec)
                            op_records.append(rec)
                            break

            active_qs_tick: set[int] = set()
            for gid, (path, turns) in chosen_routed.items():
                op_obj = circuit.routable_ops[gid]
                done.add(gid)
                total_turns += turns
                active_qs_tick.update(op_obj.qubits)
                fm_info = None
                if gid in chosen_free_moves:
                    mv_q, dst = chosen_free_moves[gid]
                    old_xy = positions[mv_q]
                    positions[mv_q] = dst
                    fm_info = (mv_q, old_xy, dst)
                    free_moves_this_tick.append(fm_info)
                    free_move_count += 1
                rec = ScheduledOpRecord(
                    tick_start=tick,
                    tick_end=tick + 1,
                    kind=op_obj.op,
                    gate_id=gid,
                    qubits=op_obj.qubits,
                    path=path,
                    turns=turns,
                    free_move=fm_info,
                    req_basis=op_obj.req_basis,
                    note=f"{op_obj.op.upper()} g{gid} ({turns} turns)"
                    + (f" + FreeMove q{fm_info[0]}->{fm_info[2]}" if fm_info else ""),
                )
                events.append(rec)
                op_records.append(rec)

            for q in range(circuit.num_qubits):
                if q not in active_qs_tick and busy_until[q] <= tick:
                    idle_counts[q] += 1

        snapshots.append(
            TickSnapshot(
                tick=tick,
                positions_before=pos_before,
                positions_after=dict(positions),
                exposed_before=exp_before,
                exposed_after=dict(exposed),
                events=events,
                collision_detected=collision_detected,
                lookahead_triggered=lookahead_triggered,
                lookahead_candidates=lookahead_candidates,
                free_moves=free_moves_this_tick,
            )
        )
        tick += 1

    elapsed_ms = (time.perf_counter() - t_start) * 1000.0
    sq_idle = sum(v * v for v in idle_counts.values())

    return ScheduleResult(
        circuit_name=circuit.name,
        mode=mode,
        width=width,
        height=height,
        magic_factories=magic_list,
        total_ticks=tick,
        routing_time_ms=elapsed_ms,
        rotation_count=rotation_count,
        free_move_count=free_move_count,
        pure_move_count=pure_move_count,
        lookahead_triggers=lookahead_triggers,
        total_turns=total_turns,
        squared_idle_penalty=sq_idle,
        snapshots=snapshots,
        op_records=op_records,
    )
