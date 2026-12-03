"""XZ-Boundary-Aware 2D Surface Code Dynamic Scheduler (exp/xz-aware-tactical).

Implements:
1. Physical patch orientation `orient[q] in {0, 1}` (Litinski 2019 / O3LS):
   - orient=0: Z-sides=(0,±1), X-sides=(±1,0); orient=1: swapped.
   - 3-tick Patch Rotation flips `orient[q] ^= 1`.
2. Hard boundary-direction constraints in A* (`start_dirs` and `goal_entry_dirs`).
3. Exact rotation trigger: only rotate when BOTH directions in `allowed_dirs` are blocked.
4. O(1) 2-step `need_mask(q)` in {'NONE','X','Z','XZ'} + `is_side_satisfied` (allows hugging).
5. Idle Pre-Alignment: start 3-tick rotation early on idle qubits whose next op is blocked.
6. Tactical Free Move (Top-2 O(1) pre-filter over full 4-connected CX tree) + 2-Step Lookahead.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
import heapq
import math
import time

from preprocessor import PreprocessedCircuit, PreprocessedOp


TIE_EPSILON = 1e-3
DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))


@dataclass
class ScheduledOpRecord:
    """Execution record of a single operation, rotation, or move in a tick."""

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
    orient_before: dict[int, int]
    orient_after: dict[int, int]
    events: list[ScheduledOpRecord]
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
    idle_prerot_count: int
    free_move_count: int
    pure_move_count: int
    lookahead_triggers: int
    total_turns: int
    squared_idle_penalty: int
    snapshots: list[TickSnapshot]
    op_records: list[ScheduledOpRecord]


def build_quad_island_grid(
    num_qubits: int,
    center_width: int = 1,
) -> tuple[int, int, list[list[tuple[int, int]]], list[tuple[int, int]], dict[tuple[int, int], str]]:
    """Parameterized 2x2 Quad-Block Island + center_width main road + 2-row boundary parking generator.

    Returns (width, height, islands, magic_factories, cell_roles) where:
    - islands: list of 2x2 slot lists [[(x,y), ...], ...]
    - cell_roles: dict mapping (x,y) -> 'island' | 'through_lane' | 'parking'
    """
    if center_width not in (1, 2, 3):
        raise ValueError("center_width must be 1, 2, or 3")

    num_islands = max(1, math.ceil(num_qubits / 4))
    islands: list[list[tuple[int, int]]] = []
    cell_roles: dict[tuple[int, int], str] = {}

    if num_qubits <= 4:
        # 1 island (2x2) + 1-cell side corridors + 2-row top/bottom parking + center_width below
        width = 5
        height = 5 + center_width
        top_park_rows = [0, 1]
        bot_park_rows = [height - 1]
        through_rows = set(range(4, 4 + center_width))
        median_rows = {5} if center_width == 3 else set()
        through_rows -= median_rows
        islands.append([(1, 2), (2, 2), (1, 3), (2, 3)])
    elif num_qubits <= 8:
        # 2 islands in top band + 2-row top parking + center_width + bottom parking
        island_cols = 2
        width = 3 * island_cols + 1
        height = 5 + center_width
        top_park_rows = [0, 1]
        bot_park_rows = [height - 1]
        through_rows = set(range(4, 4 + center_width))
        median_rows = {5} if center_width == 3 else set()
        through_rows -= median_rows
        for ix in range(island_cols):
            x0 = ix * 3 + 1
            islands.append([(x0, 2), (x0 + 1, 2), (x0, 3), (x0 + 1, 3)])
    else:
        # Top & bottom island bands separated by center_width main road + 2-row boundary parking
        island_cols = math.ceil(num_islands / 2)
        width = 3 * island_cols + 1
        height = 8 + center_width
        top_park_rows = [0, 1]
        bot_park_rows = [height - 2, height - 1]
        c_start = 4
        through_rows = set(range(c_start, c_start + center_width))
        median_rows = {c_start + 1} if center_width == 3 else set()
        through_rows -= median_rows
        for ix in range(island_cols):
            x0 = ix * 3 + 1
            islands.append([(x0, 2), (x0 + 1, 2), (x0, 3), (x0 + 1, 3)])
        by0 = c_start + center_width
        for ix in range(island_cols):
            x0 = ix * 3 + 1
            islands.append([(x0, by0), (x0 + 1, by0), (x0, by0 + 1), (x0 + 1, by0 + 1)])

    # Assign geometric cell roles
    parking_rows = set(top_park_rows) | set(bot_park_rows) | median_rows
    island_cell_set = {xy for isl in islands for xy in isl}
    for x in range(width):
        for y in range(height):
            if (x, y) in island_cell_set:
                cell_roles[(x, y)] = "island"
            elif y in through_rows:
                cell_roles[(x, y)] = "through_lane"
            elif y in parking_rows:
                cell_roles[(x, y)] = "parking"
            else:
                # Vertical branch roads between 2x2 islands
                cell_roles[(x, y)] = "through_lane"

    # Perimeter Magic State Factories (corners + outer edge midpoints)
    corners = [(0, 0), (width - 1, height - 1), (width - 1, 0), (0, height - 1)]
    mid_edges = [(width // 2, 0), (width // 2, height - 1), (0, height // 2), (width - 1, height // 2)]
    if num_qubits <= 3:
        magic = corners[:2]
    elif num_qubits <= 8:
        magic = corners
    elif num_qubits <= 16:
        magic = list(dict.fromkeys(corners + mid_edges[:2]))
    else:
        magic = list(dict.fromkeys(corners + mid_edges))

    return width, height, islands, magic, cell_roles


def build_compact_quad_grid(
    num_qubits: int,
    center_width: int = 1,
    dual_rim_park: bool = False,
    island_buffer_n28: bool = False,
) -> tuple[int, int, list[list[tuple[int, int]]], list[tuple[int, int]], dict[tuple[int, int], str], set[tuple[int, int]]]:
    """Finalized SHIFT O-Ring Compact 2x2 Quad-Island Grid with rim_parking_cells whitelist.

    - Opt1 (dual_rim_park): relaxes rim_parking_cells to upper/lower dual outer rings (y in {0,1,H-2,H-1} or x in {0,W-1}).
    - Opt2 (island_buffer_n28): when num_qubits >= 28, expands island columns so every 2x2 island is at most 3/4 full.
    """
    if island_buffer_n28 and num_qubits >= 28:
        num_islands = max(1, math.ceil(num_qubits / 3))
    else:
        num_islands = max(1, math.ceil(num_qubits / 4))
    cell_roles: dict[tuple[int, int], str] = {}
    islands: list[list[tuple[int, int]]] = []

    if num_islands == 1:
        width, height = 4, 4
        islands.append([(1, 1), (2, 1), (1, 2), (2, 2)])
    elif num_islands == 2:
        island_cols = 2
        width, height = 3 * island_cols + 1, 6
        for ix in range(island_cols):
            x0 = ix * 3 + 1
            islands.append([(x0, 2), (x0 + 1, 2), (x0, 3), (x0 + 1, 3)])
    else:
        island_cols = math.ceil(num_islands / 2)
        width, height = 3 * island_cols + 1, 9
        for ix in range(island_cols):
            x0 = ix * 3 + 1
            islands.append([(x0, 2), (x0 + 1, 2), (x0, 3), (x0 + 1, 3)])
        for ix in range(island_cols):
            x0 = ix * 3 + 1
            islands.append([(x0, 5), (x0 + 1, 5), (x0, 6), (x0 + 1, 6)])

    corners = [(0, 0), (width - 1, height - 1), (width - 1, 0), (0, height - 1)]
    mid_edges = [(width // 2, 0), (width // 2, height - 1), (0, height // 2), (width - 1, height // 2)]
    if num_qubits <= 3:
        magic = corners[:2]
    elif num_qubits <= 8:
        magic = corners
    elif num_qubits <= 16:
        magic = list(dict.fromkeys(corners + mid_edges[:2]))
    else:
        magic = list(dict.fromkeys(corners + mid_edges))

    magic_set = set(magic)
    island_cell_set = {xy for isl in islands for xy in isl}
    m_xs = {mx for mx, _ in magic}
    m_ys = {my for _, my in magic}
    if dual_rim_park:
        rim_parking_cells = {
            (x, y)
            for x in range(width)
            for y in range(height)
            if (y in {0, 1, height - 2, height - 1} or x in {0, width - 1})
            and (x, y) not in magic_set
            and (x, y) not in island_cell_set
        }
    else:
        rim_parking_cells = {
            (x, y)
            for x in range(width)
            for y in range(height)
            if (x in {0, width - 1} or y in {0, height - 1})
            and (x in m_xs or y in m_ys)
            and (x, y) not in magic_set
        }

    for x in range(width):
        for y in range(height):
            if (x, y) in island_cell_set:
                cell_roles[(x, y)] = "island"
            elif (x, y) in rim_parking_cells:
                cell_roles[(x, y)] = "parking"
            else:
                cell_roles[(x, y)] = "through_lane"

    return width, height, islands, magic, cell_roles, rim_parking_cells


def build_sliding_quad_grid(
    num_qubits: int,
) -> tuple[int, int, list[list[tuple[int, int]]], list[tuple[int, int]], dict[tuple[int, int], str], set[tuple[int, int]]]:
    """3/4-Full Sliding-Puzzle 2x2 Island Layout (3 qubits + 1 private slot per island) + w_center=1.

    Returns (width, height, islands, magic_factories, cell_roles, island_parking_slots).
    """
    num_islands = max(1, math.ceil(num_qubits / 3))
    if num_islands == 1:
        island_cols, island_rows = 1, 1
    elif num_islands == 2:
        island_cols, island_rows = 2, 1
    else:
        island_cols = math.ceil(num_islands / 2)
        island_rows = 2

    width = 3 * island_cols + 1
    height = 3 * island_rows + 1  # 4 for 1 row, 7 for 2 rows (1 outer row + 2x2 + 1 center lane + 2x2 + 1 outer row)

    islands: list[list[tuple[int, int]]] = []
    for iy in range(island_rows):
        y0 = iy * 3 + 1
        for ix in range(island_cols):
            x0 = ix * 3 + 1
            islands.append([(x0, y0), (x0 + 1, y0), (x0, y0 + 1), (x0 + 1, y0 + 1)])

    island_parking_slots = {xy for isl in islands for xy in isl}
    cell_roles: dict[tuple[int, int], str] = {}
    for x in range(width):
        for y in range(height):
            cell_roles[(x, y)] = "island" if (x, y) in island_parking_slots else "through_lane"

    corners = [(0, 0), (width - 1, height - 1), (width - 1, 0), (0, height - 1)]
    mid_edges = [(width // 2, 0), (width // 2, height - 1), (0, height // 2), (width - 1, height // 2)]
    if num_qubits <= 3:
        magic = corners[:2]
    elif num_qubits <= 8:
        magic = corners
    elif num_qubits <= 16:
        magic = list(dict.fromkeys(corners + mid_edges[:2]))
    else:
        magic = list(dict.fromkeys(corners + mid_edges))

    return width, height, islands, magic, cell_roles, island_parking_slots


def dag_aware_island_mapping(
    circuit: PreprocessedCircuit,
    islands: list[list[tuple[int, int]]],
    magic_factories: list[tuple[int, int]],
    max_per_island: int = 4,
) -> dict[int, tuple[int, int]]:
    """Map logical qubits to 2x2 islands using time-decayed DAG CX & T weights."""
    n = circuit.num_qubits
    depth: dict[int, int] = {}
    for gid in sorted(circuit.routable_ops):
        op = circuit.routable_ops[gid]
        depth[gid] = 1 + max((depth[p] for p in op.predecessors), default=0)

    w_pair: dict[tuple[int, int], float] = {}
    w_t: dict[int, float] = {q: 0.0 for q in range(n)}
    w_cx_total: dict[int, float] = {q: 0.0 for q in range(n)}

    for gid, op in circuit.routable_ops.items():
        w = 1.0 / (1.0 + 0.1 * depth[gid])
        if op.op == "cx":
            u, v = op.qubits
            key = (min(u, v), max(u, v))
            w_pair[key] = w_pair.get(key, 0.0) + w
            w_cx_total[u] += w
            w_cx_total[v] += w
        else:
            q = op.qubits[0]
            w_t[q] += w

    # Sort islands by min Manhattan distance to nearest Magic State Factory
    def _island_dist(isl: list[tuple[int, int]]) -> float:
        return min(_manhattan(xy, m) for xy in isl for m in magic_factories)

    sorted_islands = sorted(islands, key=_island_dist)
    unassigned = set(range(n))
    positions: dict[int, tuple[int, int]] = {}

    for isl in sorted_islands:
        if not unassigned:
            break
        seed = max(unassigned, key=lambda q: (w_t[q], w_cx_total[q], -q))
        unassigned.remove(seed)
        group = [seed]
        # Bind top-(max_per_island - 1) unassigned partners with highest W(seed, v)
        take = min(max_per_island, len(isl)) - 1
        partners = sorted(
            unassigned,
            key=lambda v: (w_pair.get((min(seed, v), max(seed, v)), 0.0), w_cx_total[v], -v),
            reverse=True,
        )[:take]
        for p in partners:
            unassigned.remove(p)
            group.append(p)
        # Assign group to slots in `isl` sorted by distance to nearest M
        isl_slots = sorted(isl, key=lambda xy: min(_manhattan(xy, m) for m in magic_factories))
        for q, slot in zip(group, isl_slots):
            positions[q] = slot

    return positions


def default_grid_for_qubits(
    num_qubits: int,
    center_width: int = 1,
) -> tuple[int, int, dict[int, tuple[int, int]], list[tuple[int, int]]]:
    """Compatibility wrapper returning (width, height, sequential_positions, magic)."""
    w, h, islands, magic, _ = build_quad_island_grid(num_qubits, center_width=center_width)
    slots = [xy for isl in islands for xy in isl]
    positions = {q: slots[q] for q in range(num_qubits)}
    return w, h, positions, magic


def _manhattan(a: tuple[int, int], b: tuple[int, int]) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def allowed_dirs(q: int, req_b: str, orient: dict[int, int]) -> tuple[tuple[int, int], tuple[int, int]]:
    """Return the two legal (dx, dy) boundary directions for qubit `q` to expose `req_b`."""
    z_is_vert = (orient[q] == 0)
    use_vert = (req_b == "Z") if z_is_vert else (req_b == "X")
    return ((0, 1), (0, -1)) if use_vert else ((1, 0), (-1, 0))


def _has_free_dir(
    pos_q: tuple[int, int],
    dirs_pair: tuple[tuple[int, int], tuple[int, int]],
    occupied: set[tuple[int, int]],
    width: int,
    height: int,
) -> bool:
    return any(
        0 <= pos_q[0] + dx < width and 0 <= pos_q[1] + dy < height and (pos_q[0] + dx, pos_q[1] + dy) not in occupied
        for dx, dy in dirs_pair
    )


def _needs_rotation_op(
    op: PreprocessedOp,
    q: int,
    positions: dict[int, tuple[int, int]],
    orient: dict[int, int],
    magic_set: set[tuple[int, int]],
    width: int,
    height: int,
) -> bool:
    """Return True iff BOTH legal boundary directions for `q` are blocked."""
    req_b = op.req_basis[q]
    dirs_pair = allowed_dirs(q, req_b, orient)
    data_set = set(positions.values())
    occupied = data_set | magic_set
    qx, qy = positions[q]

    for dx, dy in dirs_pair:
        nx, ny = qx + dx, qy + dy
        if not (0 <= nx < width and 0 <= ny < height):
            continue
        if (nx, ny) not in occupied:
            return False
        # Direct adjacent CX connection is valid if partner's entry side also matches!
        if op.op == "cx":
            other = op.qubits[1] if op.qubits[0] == q else op.qubits[0]
            if (nx, ny) == positions[other]:
                other_dirs = allowed_dirs(other, op.req_basis[other], orient)
                if (-dx, -dy) in other_dirs:
                    return False
        elif (nx, ny) in magic_set:
            return False
    return True


def is_side_satisfied(
    q: int,
    pos_q: tuple[int, int],
    orient: dict[int, int],
    need_mask: str,
    occupied: set[tuple[int, int]],
    width: int,
    height: int,
) -> bool:
    """Check if `pos_q` exposes required sides in `need_mask` (allows hugging neighbors)."""
    if need_mask == "NONE":
        return True
    if need_mask in ("X", "Z"):
        return _has_free_dir(pos_q, allowed_dirs(q, need_mask, orient), occupied, width, height)
    return (
        _has_free_dir(pos_q, allowed_dirs(q, "X", orient), occupied, width, height)
        and _has_free_dir(pos_q, allowed_dirs(q, "Z", orient), occupied, width, height)
    )


def _corridor_connected(
    mv_q: int,
    dst: tuple[int, int],
    positions: dict[int, tuple[int, int]],
    magic_set: set[tuple[int, int]],
    width: int,
    height: int,
    remaining_cx_pairs: set[tuple[int, int]] | None = None,
) -> bool:
    """Topological reachability check after moving `mv_q -> dst`:
    1. Every data qubit can reach at least one Magic State Factory via free corridor cells.
    2. Every uncompleted CX pair (u, v) is either adjacent or shares a free corridor component.
    """
    trial = dict(positions)
    trial[mv_q] = dst
    data_set = set(trial.values())
    occupied = data_set | magic_set

    free_cells = {(x, y) for x in range(width) for y in range(height) if (x, y) not in occupied}
    if not free_cells:
        return False

    # Label connected components of free_cells
    comp_id: dict[tuple[int, int], int] = {}
    cid = 0
    for cell in free_cells:
        if cell in comp_id:
            continue
        comp_id[cell] = cid
        dq = deque([cell])
        while dq:
            cx, cy = dq.popleft()
            for dx, dy in DIRS:
                nxt = (cx + dx, cy + dy)
                if nxt in free_cells and nxt not in comp_id:
                    comp_id[nxt] = cid
                    dq.append(nxt)
        cid += 1

    # Ensure no Magic State Factory's last exit is cut off
    for m in magic_set:
        if free_deg(m, occupied, width, height) == 0:
            return False

    # Components that touch at least one Magic State Factory
    magic_comps: set[int] = set()
    for mx, my in magic_set:
        for dx, dy in DIRS:
            nb = (mx + dx, my + dy)
            if nb in comp_id:
                magic_comps.add(comp_id[nb])

    q_comps: dict[int, set[int]] = {}
    for q, (qx, qy) in trial.items():
        cs = {comp_id[(qx + dx, qy + dy)] for dx, dy in DIRS if (qx + dx, qy + dy) in comp_id}
        if not (cs & magic_comps):
            return False
        q_comps[q] = cs

    if remaining_cx_pairs:
        for u, v in remaining_cx_pairs:
            if _manhattan(trial[u], trial[v]) == 1:
                continue
            if not (q_comps[u] & q_comps[v]):
                return False
    return True


def find_min_turn_path(
    start: tuple[int, int],
    goals: set[tuple[int, int]],
    blocked: set[tuple[int, int]],
    width: int,
    height: int,
    start_dirs: tuple[tuple[int, int], ...] | None = None,
    goal_entry_dirs: tuple[tuple[int, int], ...] | None = None,
    max_expansions: int | None = None,
) -> tuple[list[tuple[int, int]], int] | None:
    """A* search minimizing (steps, turns) with hard start/goal boundary direction constraints."""
    if not goals:
        return None
    pq: list[tuple[int, int, int, int, int, int, list[tuple[int, int]]]] = []
    best: dict[tuple[int, int, int], tuple[int, int]] = {}
    allowed_start = set(start_dirs) if start_dirs is not None else set(DIRS)
    allowed_goal_entry = set(goal_entry_dirs) if goal_entry_dirs is not None else None

    for d_idx, (dx, dy) in enumerate(DIRS):
        if (dx, dy) not in allowed_start:
            continue
        nx, ny = start[0] + dx, start[1] + dy
        if not (0 <= nx < width and 0 <= ny < height):
            continue
        if (nx, ny) in blocked and (nx, ny) not in goals:
            continue
        if (nx, ny) in goals:
            if allowed_goal_entry is None or (-dx, -dy) in allowed_goal_entry:
                return [start, (nx, ny)], 0
            continue
        h = min(_manhattan((nx, ny), g) for g in goals)
        heapq.heappush(pq, (1 + h, 0, 1, nx, ny, d_idx, [start, (nx, ny)]))
        best[(nx, ny, d_idx)] = (1, 0)

    expansions = 0
    while pq:
        expansions += 1
        if max_expansions is not None and expansions > max_expansions:
            return None
        _, turns, steps, x, y, d_idx, path = heapq.heappop(pq)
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
            if (nx, ny) in goals:
                if allowed_goal_entry is None or (-dx, -dy) in allowed_goal_entry:
                    return path + [(nx, ny)], nturns
                continue
            state = (nx, ny, nd_idx)
            if (nsteps, nturns) < best.get(state, (10**9, 10**9)):
                best[state] = (nsteps, nturns)
                h = min(_manhattan((nx, ny), g) for g in goals)
                heapq.heappush(pq, (nsteps + h, nturns, nsteps, nx, ny, nd_idx, path + [(nx, ny)]))
    return None


def _ready_ops(routable_ops: dict[int, PreprocessedOp], done: set[int]) -> list[PreprocessedOp]:
    return [
        routable_ops[gid]
        for gid in sorted(routable_ops)
        if gid not in done and all(p in done for p in routable_ops[gid].predecessors)
    ]


def _route_op_on_grid(
    op: PreprocessedOp,
    positions: dict[int, tuple[int, int]],
    orient: dict[int, int],
    magic_set: set[tuple[int, int]],
    reserved: set[tuple[int, int]],
    width: int,
    height: int,
    max_expansions: int | None = None,
) -> tuple[list[tuple[int, int]], int] | None:
    """Route CX or T/Tdg enforcing start_dirs and goal_entry_dirs."""
    data_cells = set(positions.values())
    if op.op == "cx":
        c, t = op.qubits
        start, goal = positions[c], positions[t]
        blocked = (data_cells - {start, goal}) | magic_set | reserved
        s_dirs = allowed_dirs(c, op.req_basis[c], orient)
        g_dirs = allowed_dirs(t, op.req_basis[t], orient)
        return find_min_turn_path(start, {goal}, blocked, width, height, s_dirs, g_dirs, max_expansions=max_expansions)
    q = op.qubits[0]
    start = positions[q]
    blocked = (data_cells - {start}) | reserved
    s_dirs = allowed_dirs(q, op.req_basis[q], orient)
    return find_min_turn_path(start, magic_set - reserved, blocked, width, height, s_dirs, None, max_expansions=max_expansions)


def _try_route_batch(
    ops: list[PreprocessedOp],
    positions: dict[int, tuple[int, int]],
    orient: dict[int, int],
    magic_set: set[tuple[int, int]],
    width: int,
    height: int,
    max_expansions: int | None = None,
) -> tuple[dict[int, tuple[list[tuple[int, int]], int]], list[PreprocessedOp]]:
    reserved: set[tuple[int, int]] = set()
    routed: dict[int, tuple[list[tuple[int, int]], int]] = {}
    failed: list[PreprocessedOp] = []
    data_cells = set(positions.values())
    for op in ops:
        res = _route_op_on_grid(op, positions, orient, magic_set, reserved, width, height, max_expansions=max_expansions)
        if res is None:
            failed.append(op)
            continue
        path, turns = res
        routed[op.gate_id] = (path, turns)
        for cell in path[1:]:
            if cell not in data_cells:
                reserved.add(cell)
    return routed, failed


def free_deg(
    cell: tuple[int, int],
    occupied: set[tuple[int, int]],
    width: int,
    height: int,
) -> int:
    """Count 4-connected unoccupied neighbors of `cell`."""
    cx, cy = cell
    return sum(
        1 for dx, dy in DIRS
        if 0 <= cx + dx < width and 0 <= cy + dy < height and (cx + dx, cy + dy) not in occupied
    )


def count_dual_exposed(
    positions: dict[int, tuple[int, int]],
    magic_set: set[tuple[int, int]],
    width: int,
    height: int,
) -> int:
    """Count how many qubits simultaneously expose at least one free horizontal AND vertical edge."""
    occupied = set(positions.values()) | magic_set
    cnt = 0
    for qx, qy in positions.values():
        h_free = any(0 <= qx + dx < width and (qx + dx, qy) not in occupied for dx in (-1, 1))
        v_free = any(0 <= qy + dy < height and (qx, qy + dy) not in occupied for dy in (-1, 1))
        if h_free and v_free:
            cnt += 1
    return cnt


def _reachable_island_slots(
    start_xy: tuple[int, int],
    occupied: set[tuple[int, int]],
    width: int,
    height: int,
    island_parking_slots: set[tuple[int, int]],
    max_dist: int = 6,
) -> list[tuple[int, int]]:
    """BFS through empty cells (excluding occupied) to find reachable empty island slots."""
    visited: set[tuple[int, int]] = {start_xy}
    q: deque[tuple[tuple[int, int], int]] = deque([(start_xy, 0)])
    out: list[tuple[int, int]] = []
    while q:
        (cx, cy), d = q.popleft()
        if d >= max_dist:
            continue
        for dx, dy in DIRS:
            nx, ny = cx + dx, cy + dy
            nxt = (nx, ny)
            if 0 <= nx < width and 0 <= ny < height and nxt not in visited and nxt not in occupied:
                visited.add(nxt)
                if nxt in island_parking_slots:
                    out.append(nxt)
                q.append((nxt, d + 1))
    return out


def _tactical_free_move_candidates(
    op: PreprocessedOp,
    path: list[tuple[int, int]],
    positions: dict[int, tuple[int, int]],
    orient: dict[int, int],
    magic_set: set[tuple[int, int]],
    reserved: set[tuple[int, int]],
    width: int,
    height: int,
    need_masks: dict[int, str],
    next_ops_by_q: dict[int, PreprocessedOp | None],
    remaining_cx_pairs: set[tuple[int, int]] | None = None,
    recently_vacated: set[tuple[int, int]] | None = None,
    road_dwell: dict[int, int] | None = None,
    cell_roles: dict[tuple[int, int], str] | None = None,
    island_parking_slots: set[tuple[int, int]] | None = None,
    max_candidates: int = 2,
) -> list[tuple[int, tuple[int, int]]]:
    """Select tactical Free Move destinations using geometric cell_roles, island_parking_slots, and Lazy BFS."""
    if op.op != "cx":
        return []
    data_set = set(positions.values())
    occupied = data_set | magic_set | reserved
    vacated = recently_vacated or set()
    dwell = road_dwell or {}
    roles = cell_roles or {}
    isl_slots = island_parking_slots or set()
    base_n_dual = count_dual_exposed(positions, magic_set, width, height)
    scored: list[tuple[float, tuple, int, tuple[int, int]]] = []
    seen_pair: set[tuple[int, tuple[int, int]]] = set()

    tree_cells = list(dict.fromkeys(path))
    adj_cells: set[tuple[int, int]] = set()
    if isl_slots:
        bfs_vis: set[tuple[int, int]] = set(tree_cells)
        bfs_q: deque[tuple[tuple[int, int], int]] = deque((c, 0) for c in tree_cells)
        while bfs_q:
            (cx, cy), d = bfs_q.popleft()
            if d >= 2:
                continue
            for dx, dy in DIRS:
                nx, ny = cx + dx, cy + dy
                nxt = (nx, ny)
                if 0 <= nx < width and 0 <= ny < height and nxt not in occupied and nxt not in bfs_vis:
                    bfs_vis.add(nxt)
                    if nxt in isl_slots:
                        adj_cells.add(nxt)
                    bfs_q.append((nxt, d + 1))
    else:
        for cx, cy in tree_cells:
            for dx, dy in DIRS:
                nx, ny = cx + dx, cy + dy
                if 0 <= nx < width and 0 <= ny < height and (nx, ny) not in occupied:
                    adj_cells.add((nx, ny))

    for q in op.qubits:
        old_xy = positions[q]
        mask = need_masks[q]
        was_sat = is_side_satisfied(q, old_xy, orient, mask, occupied, width, height)
        old_on_through = roles.get(old_xy, "through_lane") == "through_lane"
        q_dwell = dwell.get(q, 0)
        nop = next_ops_by_q.get(q)

        def _target_dist(xy: tuple[int, int]) -> int:
            if nop is None:
                return 0
            if nop.op == "cx":
                other = nop.qubits[1] if nop.qubits[0] == q else nop.qubits[0]
                return _manhattan(xy, positions[other])
            return min(_manhattan(xy, m) for m in magic_set)

        d_old = _target_dist(old_xy)

        for dst in adj_cells:
            if (q, dst) in seen_pair:
                continue
            seen_pair.add((q, dst))
            if isl_slots and dst not in isl_slots:
                continue

            trial_pos = dict(positions)
            trial_pos[q] = dst
            trial_occ = (data_set - {old_xy}) | {dst} | magic_set
            now_sat = is_side_satisfied(q, dst, orient, mask, trial_occ, width, height)
            dst_role = roles.get(dst, "through_lane")
            dst_on_through = (dst_role == "through_lane") and (dst not in vacated)

            t_score = 0.0
            if (not was_sat) and now_sat:
                t_score += 1.5
            elif was_sat and (not now_sat):
                t_score -= 1.0

            delta_n_dual = count_dual_exposed(trial_pos, magic_set, width, height) - base_n_dual
            t_score += 1.5 * float(delta_n_dual)

            if dst in vacated:
                t_score += 2.0
            elif any(_manhattan(dst, v) == 1 for v in vacated):
                t_score += 0.8

            # Role-based parking & single-lane protection (island_parking_slots prioritized!)
            if isl_slots:
                if dst in isl_slots:
                    t_score += 1.6
                else:
                    t_score -= (1.2 + 0.8 * q_dwell)
            else:
                if dst_on_through:
                    t_score -= (0.6 + 0.9 * q_dwell)
                elif old_on_through and not dst_on_through:
                    t_score += (1.2 + 0.5 * q_dwell)
            # Small penalty if parking directly blocks an adjacent M factory's exit
            if not dst_on_through and any(_manhattan(dst, m) == 1 for m in magic_set):
                if any(free_deg(m, trial_occ, width, height) == 0 for m in magic_set if _manhattan(dst, m) == 1):
                    t_score -= 1.2

            d_new = _target_dist(dst)
            t_score += 0.4 * float(d_old - d_new)

            sat_x = _has_free_dir(dst, allowed_dirs(q, "X", orient), trial_occ, width, height)
            sat_z = _has_free_dir(dst, allowed_dirs(q, "Z", orient), trial_occ, width, height)
            eq_key = (q, sat_x, sat_z, dst in vacated, dst_on_through, d_new)
            scored.append((t_score, eq_key, q, dst))

    scored.sort(key=lambda item: (-item[0], item[2], item[3]))
    deduped: list[tuple[int, tuple[int, int]]] = []
    seen_eq: set[tuple] = set()
    for _, eq_key, q, dst in scored:
        if len(positions) > 8 and eq_key in seen_eq:
            continue
        if not _corridor_connected(q, dst, positions, magic_set, width, height, remaining_cx_pairs):
            continue
        seen_eq.add(eq_key)
        deduped.append((q, dst))
        if len(deduped) >= max_candidates:
            break
    return deduped


def _score_two_step(
    circuit: PreprocessedCircuit,
    done: set[int],
    step1_routed: dict[int, tuple[list[tuple[int, int]], int]],
    pos_after_step1: dict[int, tuple[int, int]],
    orient: dict[int, int],
    magic_set: set[tuple[int, int]],
    width: int,
    height: int,
    idle_counts: dict[int, int],
    need_masks_fn,
    max_expansions: int | None = None,
) -> tuple[float, int, int]:
    """Strict 2-Step Lookahead returning (score, step2_routed_cnt, step2_rot_needed)."""
    done1 = done | set(step1_routed)
    step2_ops = _ready_ops(circuit.routable_ops, done1)
    aligned_step2 = []
    step2_rot_needed = 0
    for op in step2_ops[:8]:
        if any(_needs_rotation_op(op, q, pos_after_step1, orient, magic_set, width, height) for q in op.qubits):
            step2_rot_needed += 1
        else:
            aligned_step2.append(op)
    step2_routed, _ = _try_route_batch(aligned_step2, pos_after_step1, orient, magic_set, width, height, max_expansions=max_expansions)

    occupied = set(pos_after_step1.values()) | magic_set
    step2_qs = {q for op in step2_ops[:6] for q in op.qubits}
    side_bonus = sum(
        0.55 for q in step2_qs
        if is_side_satisfied(q, pos_after_step1[q], orient, need_masks_fn(q, done1), occupied, width, height)
    )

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

    primary = 3.0 * len(step1_routed) + 1.5 * len(step2_routed) + side_bonus + dist_bonus
    tie_breaker = -TIE_EPSILON * float(sq_idle + total_turns)
    return primary + tie_breaker, len(step2_routed), step2_rot_needed


def run_scheduler(
    circuit: PreprocessedCircuit,
    mode: str = "2step_plus_freemove",
    width: int | None = None,
    height: int | None = None,
    center_width: int = 1,
    use_dag_mapping: bool = True,
    layout_mode: str = "quad_island",
    dual_rim_park: bool = False,
    island_buffer_n28: bool = False,
    congestion_early_abort: bool = False,
) -> ScheduleResult:
    """Run the XZ-boundary-aware 2D surface code dynamic router."""
    valid_modes = {"sequential", "fixed_parallel", "pure_2step", "2step_plus_freemove", "move_plus_freemove"}
    if mode not in valid_modes:
        raise ValueError(f"Unknown scheduler mode: {mode}")

    t_start = time.perf_counter()
    max_exp = 150 if congestion_early_abort else None
    if layout_mode == "sliding_quad":
        dw, dh, islands, magic_list, cell_roles, island_parking_slots = build_sliding_quad_grid(circuit.num_qubits)
        max_per_isl = 3
    elif layout_mode == "compact_quad":
        dw, dh, islands, magic_list, cell_roles, rim_parking_cells = build_compact_quad_grid(
            circuit.num_qubits,
            center_width=center_width,
            dual_rim_park=dual_rim_park,
            island_buffer_n28=island_buffer_n28,
        )
        island_parking_slots = rim_parking_cells | {xy for isl in islands for xy in isl}
        max_per_isl = 3 if (island_buffer_n28 and circuit.num_qubits >= 28) else 4
    else:
        dw, dh, islands, magic_list, cell_roles = build_quad_island_grid(circuit.num_qubits, center_width=center_width)
        island_parking_slots = set()
        max_per_isl = 4
    slot_to_island: dict[tuple[int, int], int] = {xy: idx for idx, isl in enumerate(islands) for xy in isl}
    width = width or dw
    height = height or dh
    magic_set = set(magic_list)
    if use_dag_mapping:
        positions = dag_aware_island_mapping(circuit, islands, magic_list, max_per_island=max_per_isl)
    else:
        slots = [xy for isl in islands for xy in isl[:max_per_isl]]
        positions = {q: slots[q] for q in range(circuit.num_qubits)}

    # Precompute per-qubit ordered op chains for O(1) 2-step need_mask lookup
    qubit_chains: dict[int, list[PreprocessedOp]] = {q: [] for q in range(circuit.num_qubits)}
    for gid in sorted(circuit.routable_ops):
        op = circuit.routable_ops[gid]
        for q in op.qubits:
            qubit_chains[q].append(op)

    def get_2step_need_mask(q: int, done_set: set[int]) -> str:
        bases: set[str] = set()
        for op in qubit_chains[q]:
            if op.gate_id not in done_set:
                bases.add(op.req_basis[q])
                if len(bases) == 2:
                    return "XZ"
        if not bases:
            return "NONE"
        return next(iter(bases))

    def get_next_op(q: int, done_set: set[int]) -> PreprocessedOp | None:
        for op in qubit_chains[q]:
            if op.gate_id not in done_set:
                return op
        return None

    orient = {q: 0 for q in range(circuit.num_qubits)}
    done: set[int] = set()
    busy_until: dict[int, int] = {q: 0 for q in range(circuit.num_qubits)}
    pending_rotation_end: dict[int, int] = {}
    idle_counts: dict[int, int] = {q: 0 for q in range(circuit.num_qubits)}

    snapshots: list[TickSnapshot] = []
    op_records: list[ScheduledOpRecord] = []
    rotation_count = 0
    idle_prerot_count = 0
    free_move_count = 0
    pure_move_count = 0
    lookahead_triggers = 0
    total_turns = 0
    vacated_history: dict[tuple[int, int], int] = {}  # cell -> tick when vacated
    prev_pos: dict[int, tuple[int, int]] = {}  # anti-ping-pong memory for pure moves
    road_dwell: dict[int, int] = {q: 0 for q in range(circuit.num_qubits)}

    tick = 0
    max_ticks = len(circuit.routable_ops) * 6 + 30

    while len(done) < len(circuit.routable_ops) and tick < max_ticks:
        pos_before = dict(positions)
        ori_before = dict(orient)
        events: list[ScheduledOpRecord] = []
        free_moves_this_tick: list[tuple[int, tuple[int, int], tuple[int, int]]] = []

        for q in list(pending_rotation_end):
            if tick >= pending_rotation_end[q]:
                orient[q] ^= 1
                del pending_rotation_end[q]

        ready = _ready_ops(circuit.routable_ops, done)
        if mode == "sequential" and ready:
            ready = [ready[0]]

        free_ready = [op for op in ready if all(busy_until[q] <= tick for q in op.qubits)]

        aligned_ops: list[PreprocessedOp] = []
        unaligned_ops: list[PreprocessedOp] = []
        for op in free_ready:
            if any(_needs_rotation_op(op, q, positions, orient, magic_set, width, height) for q in op.qubits):
                unaligned_ops.append(op)
            else:
                aligned_ops.append(op)

        # Compute remaining uncompleted CX pairs for topological reachability
        rem_cx_pairs = {
            (min(op_r.qubits), max(op_r.qubits))
            for gid_r, op_r in circuit.routable_ops.items()
            if gid_r not in done and op_r.op == "cx"
        }
        recently_vacated = {c for c, t_v in vacated_history.items() if tick - t_v <= 1}
        active_qs_tick: set[int] = set()

        aligned_qs = {q for op in aligned_ops for q in op.qubits}
        for op in unaligned_ops:
            if any(q in aligned_qs for q in op.qubits):
                continue
            for q in op.qubits:
                if _needs_rotation_op(op, q, positions, orient, magic_set, width, height) and busy_until[q] <= tick and q not in active_qs_tick:
                    moved_to_break_wall = False
                    if mode == "move_plus_freemove":
                        occupied_now = set(positions.values()) | magic_set
                        req_b = op.req_basis[q]
                        # Option A: Self Wall-Breaking (1-tick Move instead of 3-tick Rotation)
                        wb_dsts = (
                            _reachable_island_slots(positions[q], occupied_now, width, height, island_parking_slots, max_dist=5)
                            if island_parking_slots
                            else [
                                (positions[q][0] + dx, positions[q][1] + dy)
                                for dx, dy in DIRS
                                if 0 <= positions[q][0] + dx < width and 0 <= positions[q][1] + dy < height and (positions[q][0] + dx, positions[q][1] + dy) not in occupied_now
                            ]
                        )
                        for dst in wb_dsts:
                            if dst == prev_pos.get(q):
                                continue
                            trial_occ = (set(positions.values()) - {positions[q]}) | {dst} | magic_set
                            if _has_free_dir(dst, allowed_dirs(q, req_b, orient), trial_occ, width, height):
                                if _corridor_connected(q, dst, positions, magic_set, width, height, rem_cx_pairs):
                                    trial_p = dict(positions)
                                    trial_p[q] = dst
                                    if _route_op_on_grid(op, trial_p, orient, magic_set, set(), width, height) is None:
                                        continue
                                    old_xy = positions[q]
                                    prev_pos[q] = old_xy
                                    positions[q] = dst
                                    vacated_history[old_xy] = tick
                                    recently_vacated.add(old_xy)
                                    busy_until[q] = tick + 1
                                    pure_move_count += 1
                                    active_qs_tick.add(q)
                                    rec = ScheduledOpRecord(
                                        tick_start=tick, tick_end=tick + 1, kind="move", gate_id=op.gate_id,
                                        qubits=(q,), path=[old_xy, dst], turns=0,
                                        note=f"Wall-Break Move q{q}: {old_xy}->{dst} (1t replaces 3t Rot for g{op.gate_id})",
                                    )
                                    events.append(rec)
                                    op_records.append(rec)
                                    moved_to_break_wall = True
                                    break
                        # Option B: Idle Neighbor Yielding (1-tick Move on idle neighbor u)
                        if not moved_to_break_wall:
                            for dx, dy in DIRS:
                                nb_xy = (positions[q][0] + dx, positions[q][1] + dy)
                                u = next((qq for qq, pxy in positions.items() if pxy == nb_xy), None)
                                if u is None or u in active_qs_tick or u in aligned_qs or busy_until[u] > tick:
                                    continue
                                if (dx, dy) not in allowed_dirs(q, req_b, orient):
                                    continue
                                ny_dsts = (
                                    _reachable_island_slots(nb_xy, occupied_now, width, height, island_parking_slots, max_dist=4)
                                    if island_parking_slots
                                    else [
                                        (nb_xy[0] + ux, nb_xy[1] + uy)
                                        for ux, uy in DIRS
                                        if 0 <= nb_xy[0] + ux < width and 0 <= nb_xy[1] + uy < height and (nb_xy[0] + ux, nb_xy[1] + uy) not in occupied_now
                                    ]
                                )
                                for udst in ny_dsts:
                                    if _corridor_connected(u, udst, positions, magic_set, width, height, rem_cx_pairs):
                                        positions[u] = udst
                                        vacated_history[nb_xy] = tick
                                        recently_vacated.add(nb_xy)
                                        busy_until[u] = tick + 1
                                        pure_move_count += 1
                                        active_qs_tick.add(u)
                                        rec = ScheduledOpRecord(
                                            tick_start=tick, tick_end=tick + 1, kind="move", gate_id=op.gate_id,
                                            qubits=(u,), path=[nb_xy, udst], turns=0,
                                            note=f"Neighbor-Yield Move q{u}: {nb_xy}->{udst} (opens q{q} for g{op.gate_id})",
                                        )
                                        events.append(rec)
                                        op_records.append(rec)
                                        moved_to_break_wall = True
                                        break
                                if moved_to_break_wall:
                                    break

                    if not moved_to_break_wall:
                        busy_until[q] = tick + 3
                        pending_rotation_end[q] = tick + 3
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
                            note=f"3-tick Patch Rotation q{q} (orient {orient[q]}->{orient[q]^1}) for g{op.gate_id}",
                        )
                        events.append(rec)
                        op_records.append(rec)
                        if mode == "sequential":
                            break

        # Filter route_candidates so qubits that just executed a 1-tick Move wait until next tick
        route_candidates = [op for op in aligned_ops if all(q not in active_qs_tick for q in op.qubits)]
        if mode == "sequential" and events:
            route_candidates = []

        lookahead_triggered = False
        lookahead_candidates = 0
        reserved_paths_cells: set[tuple[int, int]] = set()

        if route_candidates:
            fast_routed, fast_failed = _try_route_batch(
                route_candidates, positions, orient, magic_set, width, height, max_expansions=max_exp
            )
            chosen_routed = fast_routed
            chosen_free_moves: dict[int, tuple[int, tuple[int, int]]] = {}

            if mode in {"pure_2step", "2step_plus_freemove", "move_plus_freemove"}:
                lookahead_triggered = True
                lookahead_triggers += 1

                def _op_span(op_item: PreprocessedOp) -> int:
                    if op_item.op == "cx":
                        return _manhattan(positions[op_item.qubits[0]], positions[op_item.qubits[1]])
                    return min(_manhattan(positions[op_item.qubits[0]], m) for m in magic_set)

                orders: list[list[PreprocessedOp]] = [route_candidates]
                if len(route_candidates) > 1:
                    for cand in (list(reversed(route_candidates)), sorted(route_candidates, key=_op_span)):
                        if cand not in orders:
                            orders.append(cand)

                best_score = -1e18
                best_routed = fast_routed
                best_fm: dict[int, tuple[int, tuple[int, int]]] = {}

                need_masks = {q: get_2step_need_mask(q, done) for q in range(circuit.num_qubits)}
                next_ops_by_q = {q: get_next_op(q, done) for q in range(circuit.num_qubits)}

                # Evaluate all no-op orderings first; for >8q, evaluate Free Moves only on the best no-op ordering
                noop_results: list[tuple[float, int, int, dict, list[PreprocessedOp]]] = []
                for order in orders:
                    routed_map, _ = (
                        (fast_routed, fast_failed)
                        if order is route_candidates
                        else _try_route_batch(order, positions, orient, magic_set, width, height, max_expansions=max_exp)
                    )
                    if not routed_map:
                        continue
                    lookahead_candidates += 1
                    sc0, base_s2_cnt, base_s2_rot = _score_two_step(
                        circuit, done, routed_map, positions, orient, magic_set, width, height, idle_counts, get_2step_need_mask, max_expansions=max_exp
                    )
                    noop_results.append((sc0, base_s2_cnt, base_s2_rot, routed_map, order))
                    if sc0 > best_score:
                        best_score = sc0
                        best_routed = routed_map
                        best_fm = {}

                if mode in {"2step_plus_freemove", "move_plus_freemove"} and noop_results:
                    # For >8q, expand Free Moves only on the top-1 no-op ordering to keep compile time <600ms
                    fm_eval_list = (
                        [max(noop_results, key=lambda x: x[0])]
                        if len(positions) > 8
                        else noop_results
                    )
                    for sc0, base_s2_cnt, base_s2_rot, routed_map, _ in fm_eval_list:
                        reserved_all = {c for p, _ in routed_map.values() for c in p[1:-1]}
                        max_cand = (12 if len(positions) <= 8 else 4) if mode == "move_plus_freemove" else 2
                        for gid, (path, _) in routed_map.items():
                            op_obj = circuit.routable_ops[gid]
                            if op_obj.op != "cx":
                                continue
                            for mv_q, dst in _tactical_free_move_candidates(
                                op_obj, path, positions, orient, magic_set, reserved_all,
                                width, height, need_masks, next_ops_by_q,
                                remaining_cx_pairs=rem_cx_pairs if mode == "move_plus_freemove" else None,
                                recently_vacated=recently_vacated if mode == "move_plus_freemove" else None,
                                road_dwell=road_dwell if mode == "move_plus_freemove" else None,
                                cell_roles=cell_roles if mode == "move_plus_freemove" else None,
                                island_parking_slots=island_parking_slots if mode == "move_plus_freemove" else None,
                                max_candidates=max_cand,
                            ):
                                lookahead_candidates += 1
                                trial_pos = dict(positions)
                                trial_pos[mv_q] = dst
                                sc, s2_cnt, s2_rot = _score_two_step(
                                    circuit, done, routed_map, trial_pos, orient, magic_set, width, height, idle_counts, get_2step_need_mask, max_expansions=max_exp
                                )
                                if mode == "move_plus_freemove":
                                    dst_on_main = (cell_roles.get(dst, "through_lane") == "through_lane") and (dst not in recently_vacated)
                                    yields_road = (
                                        (road_dwell.get(mv_q, 0) >= 1)
                                        and (not dst_on_main)
                                        and (s2_cnt >= base_s2_cnt)
                                        and (s2_rot <= base_s2_rot)
                                    )
                                    strict_gain = (s2_cnt > base_s2_cnt) or (s2_rot < base_s2_rot) or yields_road
                                    if not strict_gain:
                                        continue
                                if sc > best_score:
                                    best_score = sc
                                    best_routed = routed_map
                                    best_fm = {gid: (mv_q, dst)}

                chosen_routed = best_routed
                chosen_free_moves = best_fm

            # Pure-move escape hatch if no aligned op could route this tick (anti-ping-pong + goal-directed)
            if not chosen_routed and route_candidates and (mode != "sequential" or not events):
                occupied = set(positions.values()) | magic_set
                best_escape: tuple[float, int, tuple[int, int]] | None = None
                for op_cand in route_candidates[:3]:
                    for q_mv in op_cand.qubits:
                        if q_mv in active_qs_tick:
                            continue
                        if op_cand.op == "cx":
                            other = op_cand.qubits[1] if op_cand.qubits[0] == q_mv else op_cand.qubits[0]
                            d_cur = _manhattan(positions[q_mv], positions[other])
                        else:
                            d_cur = min(_manhattan(positions[q_mv], m) for m in magic_set)
                        esc_dsts = (
                            _reachable_island_slots(positions[q_mv], occupied, width, height, island_parking_slots, max_dist=6)
                            if island_parking_slots
                            else [
                                (positions[q_mv][0] + dx, positions[q_mv][1] + dy)
                                for dx, dy in DIRS
                                if 0 <= positions[q_mv][0] + dx < width and 0 <= positions[q_mv][1] + dy < height and (positions[q_mv][0] + dx, positions[q_mv][1] + dy) not in occupied
                            ]
                        )
                        for dst in esc_dsts:
                            if not _corridor_connected(q_mv, dst, positions, magic_set, width, height, rem_cx_pairs):
                                continue
                            trial_p = dict(positions)
                            trial_p[q_mv] = dst
                            routable_now = _route_op_on_grid(op_cand, trial_p, orient, magic_set, set(), width, height) is not None
                            if op_cand.op == "cx":
                                d_new = _manhattan(dst, positions[other])
                            else:
                                d_new = min(_manhattan(dst, m) for m in magic_set)
                            sc = (10.0 if routable_now else 0.0) + float(d_cur - d_new) - (5.0 if dst == prev_pos.get(q_mv) else 0.0)
                            if best_escape is None or sc > best_escape[0]:
                                best_escape = (sc, q_mv, dst)
                if best_escape is not None:
                    _, q_esc, dst_esc = best_escape
                    old_xy = positions[q_esc]
                    prev_pos[q_esc] = old_xy
                    positions[q_esc] = dst_esc
                    vacated_history[old_xy] = tick
                    pure_move_count += 1
                    active_qs_tick.add(q_esc)
                    rec = ScheduledOpRecord(
                        tick_start=tick, tick_end=tick + 1, kind="move", gate_id=None,
                        qubits=(q_esc,), path=[old_xy, dst_esc], turns=0,
                        note=f"1-tick Pure Move q{q_esc}: {old_xy}->{dst_esc}",
                    )
                    events.append(rec)
                    op_records.append(rec)

            # Full-island awareness: if a 2x2 island is full (4/4), borrow a CX Free Move to swap homes
            if island_parking_slots and chosen_routed:
                pos_to_q = {xy: qq for qq, xy in positions.items()}
                routed_qs = {qq for g_id in chosen_routed for qq in circuit.routable_ops[g_id].qubits}
                all_reserved = set(reserved_paths_cells)
                for p_cells, _ in chosen_routed.values():
                    all_reserved.update(p_cells)
                for gid, (path, _) in chosen_routed.items():
                    op_obj = circuit.routable_ops[gid]
                    if op_obj.op != "cx" or gid in chosen_free_moves:
                        continue
                    path_set = set(path)
                    # Find full islands adjacent to this CX path
                    full_islands = [
                        idx for idx, isl in enumerate(islands)
                        if all(xy in pos_to_q for xy in isl)
                        and any(_manhattan(xy, p) == 1 for xy in isl for p in path_set)
                    ]
                    if not full_islands:
                        continue
                    swapped = False
                    for mv_q in op_obj.qubits:
                        old_xy = positions[mv_q]
                        nop_mv = get_next_op(mv_q, done | {gid})
                        if nop_mv is None:
                            continue
                        if nop_mv.op == "cx":
                            other_mv = nop_mv.qubits[1] if nop_mv.qubits[0] == mv_q else nop_mv.qubits[0]
                            d_mv_cur = _manhattan(old_xy, positions[other_mv])
                        elif nop_mv.op in {"t", "tdg"}:
                            d_mv_cur = min(_manhattan(old_xy, m) for m in magic_set)
                        else:
                            continue
                        occ_block = set(positions.values()) | magic_set | all_reserved
                        for isl_idx in full_islands:
                            for occ_xy in islands[isl_idx]:
                                if not any(_manhattan(occ_xy, p) == 1 for p in path_set):
                                    continue
                                occ_q = pos_to_q.get(occ_xy)
                                if occ_q is None or occ_q in active_qs_tick or occ_q in routed_qs or busy_until[occ_q] > tick:
                                    continue
                                nop_occ = get_next_op(occ_q, done | {gid})
                                if nop_mv.op == "cx":
                                    other_mv = nop_mv.qubits[1] if nop_mv.qubits[0] == mv_q else nop_mv.qubits[0]
                                    d_mv_new = _manhattan(occ_xy, positions[other_mv])
                                else:
                                    d_mv_new = min(_manhattan(occ_xy, m) for m in magic_set)
                                if d_mv_new >= d_mv_cur:
                                    continue
                                # Find an empty island slot for occ_q to yield into (or mv_q's old_xy if reachable)
                                yield_cands = _reachable_island_slots(
                                    occ_xy, occ_block, width, height, island_parking_slots, max_dist=5
                                )
                                if not yield_cands:
                                    continue
                                # Score best yield destination for occ_q
                                best_vac: tuple[float, tuple[int, int]] | None = None
                                if nop_occ is not None and nop_occ.op == "cx":
                                    other_occ = nop_occ.qubits[1] if nop_occ.qubits[0] == occ_q else nop_occ.qubits[0]
                                    d_occ_cur = _manhattan(occ_xy, positions[other_occ])
                                elif nop_occ is not None and nop_occ.op in {"t", "tdg"}:
                                    d_occ_cur = min(_manhattan(occ_xy, m) for m in magic_set)
                                else:
                                    d_occ_cur = 0
                                for v_dst in yield_cands:
                                    if nop_occ is not None and nop_occ.op == "cx":
                                        other_occ = nop_occ.qubits[1] if nop_occ.qubits[0] == occ_q else nop_occ.qubits[0]
                                        d_occ_new = _manhattan(v_dst, positions[other_occ])
                                    elif nop_occ is not None and nop_occ.op in {"t", "tdg"}:
                                        d_occ_new = min(_manhattan(v_dst, m) for m in magic_set)
                                    else:
                                        d_occ_new = 0
                                    t_priority = (nop_mv.op in {"t", "tdg"}) and (nop_occ is None or nop_occ.op not in {"t", "tdg"})
                                    net_gain = (d_mv_cur - d_mv_new) + (d_occ_cur - d_occ_new)
                                    if t_priority or net_gain >= 2:
                                        sc_v = (5.0 if t_priority else 0.0) + float(net_gain)
                                        if best_vac is None or sc_v > best_vac[0]:
                                            best_vac = (sc_v, v_dst)
                                if best_vac is not None:
                                    _, vac_dst = best_vac
                                    chosen_free_moves[gid] = (mv_q, occ_xy)
                                    prev_pos[occ_q] = occ_xy
                                    positions[occ_q] = vac_dst
                                    vacated_history[occ_xy] = tick
                                    busy_until[occ_q] = tick + 1
                                    pure_move_count += 1
                                    active_qs_tick.add(occ_q)
                                    routed_qs.add(occ_q)
                                    pos_to_q.pop(occ_xy, None)
                                    pos_to_q[vac_dst] = occ_q
                                    rec_sw = ScheduledOpRecord(
                                        tick_start=tick, tick_end=tick + 1, kind="move", gate_id=None,
                                        qubits=(occ_q,), path=[occ_xy, vac_dst], turns=0,
                                        note=f"Island-Swap Move q{occ_q}: {occ_xy}->{vac_dst} (yields full island to FreeMove q{mv_q})",
                                    )
                                    events.append(rec_sw)
                                    op_records.append(rec_sw)
                                    swapped = True
                                    break
                            if swapped:
                                break
                        if swapped:
                            break

            for gid, (path, turns) in chosen_routed.items():
                op_obj = circuit.routable_ops[gid]
                done.add(gid)
                total_turns += turns
                active_qs_tick.update(op_obj.qubits)
                reserved_paths_cells.update(path)
                fm_info = None
                if gid in chosen_free_moves:
                    mv_q, dst = chosen_free_moves[gid]
                    old_xy = positions[mv_q]
                    positions[mv_q] = dst
                    vacated_history[old_xy] = tick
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

        # Idle Pre-Alignment: rotate idle qubits early if their next op is side-blocked
        if mode in {"pure_2step", "2step_plus_freemove", "move_plus_freemove"}:
            for q in range(circuit.num_qubits):
                if q in active_qs_tick or busy_until[q] > tick:
                    continue
                nop = get_next_op(q, done)
                if nop is not None and _needs_rotation_op(nop, q, positions, orient, magic_set, width, height):
                    busy_until[q] = tick + 3
                    pending_rotation_end[q] = tick + 3
                    rotation_count += 1
                    idle_prerot_count += 1
                    rec = ScheduledOpRecord(
                        tick_start=tick,
                        tick_end=tick + 3,
                        kind="rotate",
                        gate_id=nop.gate_id,
                        qubits=(q,),
                        path=[positions[q]],
                        turns=0,
                        req_basis={q: nop.req_basis[q]},
                        note=f"Idle Pre-Rot q{q} (orient {orient[q]}->{orient[q]^1}) for g{nop.gate_id}",
                    )
                    events.append(rec)
                    op_records.append(rec)

        for q in range(circuit.num_qubits):
            if q not in active_qs_tick and busy_until[q] <= tick:
                idle_counts[q] += 1
            if cell_roles.get(positions[q], "through_lane") == "through_lane":
                road_dwell[q] += 1
            else:
                road_dwell[q] = 0

        snapshots.append(
            TickSnapshot(
                tick=tick,
                positions_before=pos_before,
                positions_after=dict(positions),
                orient_before=ori_before,
                orient_after=dict(orient),
                events=events,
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
        idle_prerot_count=idle_prerot_count,
        free_move_count=free_move_count,
        pure_move_count=pure_move_count,
        lookahead_triggers=lookahead_triggers,
        total_turns=total_turns,
        squared_idle_penalty=sq_idle,
        snapshots=snapshots,
        op_records=op_records,
    )
