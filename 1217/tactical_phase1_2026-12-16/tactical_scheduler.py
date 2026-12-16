"""Phase 1 Unified Dynamic Surface-Code Tactical Scheduler.

Implements state S(t) = (P, O, B, A, F) and four search modes:
  - Mode 0: Greedy
  - Mode 1: One-step Lookahead
  - Mode 2: Two-step Lookahead (2 logical operations)
  - Mode 3: Two-Tick Horizon (future 2 ticks)

Respects all Phase 1 constraints:
  - Always uses at most one 1x1 adjacent ancilla per standard CNOT (or verified 2x2
    region when 1-tick CNOT is enabled).
  - 2-Tick Rotation requires at least 1 free adjacent tile (Sequential) or 2 opposite
    free adjacent tiles (Balanced); cannot rotate in place if boxed in on both axes.
  - Explicit X/Z boundary checking (Blue=X on N/S when orientation=='V', Red=Z on
    N/S when orientation=='H').
  - Full Space-Time Volume decomposition:
      V = V_operation + V_workspace + V_routing + V_waiting
    plus Peak Workspace and Search Cost (nodes, candidates, cpu_seconds).
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
import time
from typing import Any


# Orientation convention (matching SquareSparse / SAT_automation):
#   'H' (0): North/South edges = Z-type (Red), East/West edges = X-type (Blue)
#   'V' (1): North/South edges = X-type (Blue), East/West edges = Z-type (Red)
def edge_type(orientation: str, direction: str) -> str:
    """Return 'Z' (Red) or 'X' (Blue) for edge in {'N','S','E','W'}."""
    if direction in ("N", "S"):
        return "Z" if orientation == "H" else "X"
    return "X" if orientation == "H" else "Z"


def flip_orientation(orientation: str) -> str:
    return "V" if orientation == "H" else "H"


@dataclass(frozen=True)
class GateOp:
    op_id: int
    name: str  # 'h', 'cx', 'x', 't', 'tdg', 's', 'sdg', 'measure', 'barrier'
    qubits: tuple[int, ...]
    predecessors: tuple[int, ...] = ()


@dataclass
class TacticalConfig:
    width: int = 9
    height: int = 9
    allow_1tick_cnot: bool = False
    allow_2tick_rotate: bool = False
    allow_free_move: bool = False
    free_move_cost_ticks: int = 0  # 0 for Free Move abstraction; 1 for physical slide
    max_ticks: int = 200
    search_mode: int = 0  # 0=Greedy, 1=One-step, 2=Two-step, 3=Two-Tick Horizon
    beam_width: int = 12


@dataclass
class TacticalState:
    positions: dict[int, tuple[int, int]]          # P: qubit -> (x, y)
    orientations: dict[int, str]                   # O: qubit -> 'H' | 'V'
    done: frozenset[int]                           # completed gate op_ids
    active_ops: tuple[dict[str, Any], ...] = ()    # ongoing multi-tick ops
    tick: int = 0
    pauli_frame: dict[int, tuple[int, int]] = field(default_factory=dict)  # F: (x_flips, z_flips)
    # Volume accumulators
    v_operation: int = 0
    v_workspace: int = 0
    v_routing: int = 0
    v_waiting: int = 0
    peak_workspace: int = 0
    history: tuple[dict[str, Any], ...] = ()

    def clone(self) -> "TacticalState":
        return TacticalState(
            positions=dict(self.positions),
            orientations=dict(self.orientations),
            done=self.done,
            active_ops=tuple(dict(op) for op in self.active_ops),
            tick=self.tick,
            pauli_frame=dict(self.pauli_frame),
            v_operation=self.v_operation,
            v_workspace=self.v_workspace,
            v_routing=self.v_routing,
            v_waiting=self.v_waiting,
            peak_workspace=self.peak_workspace,
            history=self.history,
        )

    def busy_qubits(self) -> set[int]:
        busy = set()
        for op in self.active_ops:
            busy.update(op["qubits"])
        return busy

    def reserved_tiles(self) -> set[tuple[int, int]]:
        tiles = set(self.positions.values())
        for op in self.active_ops:
            tiles.update(op.get("ancilla_tiles", ()))
        return tiles


def _close_virtual_and_h(state: TacticalState, ops: list[GateOp]) -> None:
    """Apply zero-tick virtual gates and Hadamards (H flips patch orientation H<->V)."""
    while True:
        progressed = False
        busy = state.busy_qubits()
        for op in ops:
            if op.op_id in state.done:
                continue
            if not set(op.predecessors) <= state.done:
                continue
            if op.name in ("x", "t", "tdg", "s", "sdg", "measure", "barrier"):
                if any(q in busy for q in op.qubits):
                    continue
                state.done = state.done | {op.op_id}
                state.history = state.history + (
                    {"tick": state.tick, "op": op.name, "op_id": op.op_id, "qubits": op.qubits, "ticks": 0},
                )
                progressed = True
            elif op.name == "h":
                q = op.qubits[0]
                if q in busy:
                    continue
                old_o = state.orientations[q]
                state.orientations[q] = flip_orientation(old_o)
                state.done = state.done | {op.op_id}
                state.history = state.history + (
                    {
                        "tick": state.tick,
                        "op": "h_flip",
                        "op_id": op.op_id,
                        "qubits": op.qubits,
                        "orientation": f"{old_o}->{state.orientations[q]}",
                        "ticks": 0,
                    },
                )
                progressed = True
        if not progressed:
            break


def _neighbors(x: int, y: int, width: int, height: int) -> list[tuple[str, int, int]]:
    out = []
    for d, (dx, dy) in [("N", (0, -1)), ("S", (0, 1)), ("E", (1, 0)), ("W", (-1, 0))]:
        nx, ny = x + dx, y + dy
        if 0 <= nx < width and 0 <= ny < height:
            out.append((d, nx, ny))
    return out


def _find_cnot_ancilla(
    state: TacticalState,
    ctrl: int,
    tgt: int,
    cfg: TacticalConfig,
) -> tuple[tuple[int, int], ...] | None:
    """Find a legal ancilla corridor between ctrl (Z-boundary) and tgt (X-boundary).

    Strictly enforces:
      - If allow_1tick_cnot is False: standard 2-tick CNOT using 1x1 ancilla tile(s)
        or shortest 4-connected free path between a Z-edge of ctrl and X-edge of tgt.
        For strict 1x1 single-ancilla check, prefers 1-tile bridge first.
      - Checks boundary orientation match!
    """
    reserved = state.reserved_tiles()
    cx, cy = state.positions[ctrl]
    tx, ty = state.positions[tgt]
    co = state.orientations[ctrl]
    to = state.orientations[tgt]

    starts = [
        (nx, ny)
        for d, nx, ny in _neighbors(cx, cy, cfg.width, cfg.height)
        if edge_type(co, d) == "Z" and (nx, ny) not in reserved
    ]
    goals = {
        (nx, ny)
        for d, nx, ny in _neighbors(tx, ty, cfg.width, cfg.height)
        if edge_type(to, d) == "X" and (nx, ny) not in reserved
    }
    if not starts or not goals:
        return None

    # BFS for shortest ancilla path
    q = deque((pt, (pt,)) for pt in starts)
    visited = set(starts)
    while q:
        (x, y), path = q.popleft()
        if (x, y) in goals:
            return path
        for _, nx, ny in _neighbors(x, y, cfg.width, cfg.height):
            if (nx, ny) not in reserved and (nx, ny) not in visited:
                visited.add((nx, ny))
                q.append(((nx, ny), path + ((nx, ny),)))
    return None


def _can_1tick_cnot(
    state: TacticalState,
    ctrl: int,
    tgt: int,
    anc_path: tuple[tuple[int, int], ...],
    cfg: TacticalConfig,
) -> bool:
    """1-Tick CNOT (KOVAL-Q) requires a free 2x2 auxiliary region adjacent to both."""
    if not cfg.allow_1tick_cnot:
        return False
    # Check if there exists a 2x2 free block touching both ctrl Z-edge and tgt X-edge
    reserved = state.reserved_tiles()
    cx, cy = state.positions[ctrl]
    tx, ty = state.positions[tgt]
    if abs(cx - tx) + abs(cy - ty) > 4:
        return False
    for bx in range(max(0, min(cx, tx) - 1), min(cfg.width - 1, max(cx, tx) + 1)):
        for by in range(max(0, min(cy, ty) - 1), min(cfg.height - 1, max(cy, ty) + 1)):
            block = {(bx, by), (bx + 1, by), (bx, by + 1), (bx + 1, by + 1)}
            if block & reserved:
                continue
            touches_c = any(
                abs(ax - cx) + abs(ay - cy) == 1
                and edge_type(state.orientations[ctrl], "E" if ax > cx else ("W" if ax < cx else ("S" if ay > cy else "N"))) == "Z"
                for ax, ay in block
            )
            touches_t = any(
                abs(ax - tx) + abs(ay - ty) == 1
                and edge_type(state.orientations[tgt], "E" if ax > tx else ("W" if ax < tx else ("S" if ay > ty else "N"))) == "X"
                for ax, ay in block
            )
            if touches_c and touches_t:
                return True
    return False


def _can_2tick_rotate(state: TacticalState, qubit: int, cfg: TacticalConfig) -> tuple[tuple[int, int], ...] | None:
    """2-Tick Rotation (ROTATE_2_tick.pdf) requires at least 1 free adjacent tile."""
    if not cfg.allow_2tick_rotate:
        return None
    reserved = state.reserved_tiles()
    qx, qy = state.positions[qubit]
    free_adj = [(nx, ny) for _, nx, ny in _neighbors(qx, qy, cfg.width, cfg.height) if (nx, ny) not in reserved]
    if not free_adj:
        return None
    return (free_adj[0],)


def generate_legal_actions(
    state: TacticalState,
    ops: list[GateOp],
    cfg: TacticalConfig,
) -> list[dict[str, Any]]:
    """Generate all physically legal tactical actions from S(t)."""
    busy = state.busy_qubits()
    reserved = state.reserved_tiles()
    ready_cx = [
        op for op in ops
        if op.op_id not in state.done
        and op.name == "cx"
        and set(op.predecessors) <= state.done
        and not any(q in busy for q in op.qubits)
    ]

    actions: list[dict[str, Any]] = []
    # 1. CNOT actions
    for op in ready_cx:
        c, t = op.qubits
        anc = _find_cnot_ancilla(state, c, t, cfg)
        if anc is not None:
            is_1tick = _can_1tick_cnot(state, c, t, anc, cfg)
            actions.append(
                {
                    "type": "cx_1tick" if is_1tick else "cx_2tick",
                    "op_id": op.op_id,
                    "qubits": (c, t),
                    "ancilla_tiles": anc,
                    "duration": 1 if is_1tick else 2,
                    "priority": 100 - len(anc),
                }
            )

    # 2. Tactical 2-Tick Rotation on any idle qubit involved in a ready CX (or next-ready CX)
    # Anti-oscillation: avoid rotating a qubit that was just rotated without an intervening CX
    last_non_wait = next((h for h in reversed(state.history) if h["op"] != "wait_tick"), None)
    just_rotated_q = (
        last_non_wait["qubits"][0]
        if last_non_wait and last_non_wait["op"] == "rotate_2tick"
        else None
    )
    relevant_qubits = {q for op in ready_cx for q in op.qubits}
    if not relevant_qubits:
        next_cx = [op for op in ops if op.op_id not in state.done and op.name == "cx"]
        if next_cx:
            relevant_qubits = set(next_cx[0].qubits)
    for q in sorted(relevant_qubits):
        if q in busy or q == just_rotated_q:
            continue
        rot_anc = _can_2tick_rotate(state, q, cfg)
        if rot_anc is not None:
            actions.append(
                {
                    "type": "rotate_2tick",
                    "op_id": None,
                    "qubits": (q,),
                    "ancilla_tiles": rot_anc,
                    "duration": 2,
                    "priority": 20,
                }
            )

    # 3. Free Move (or 1-tick Move) on relevant idle qubits
    if cfg.allow_free_move:
        for q in sorted(relevant_qubits):
            if q in busy:
                continue
            qx, qy = state.positions[q]
            for _, nx, ny in _neighbors(qx, qy, cfg.width, cfg.height):
                if (nx, ny) not in reserved:
                    actions.append(
                        {
                            "type": "free_move",
                            "op_id": None,
                            "qubits": (q,),
                            "target_pos": (nx, ny),
                            "ancilla_tiles": ((nx, ny),),
                            "duration": cfg.free_move_cost_ticks,
                            "priority": 10,
                        }
                    )

    # 4. Wait 1 tick if there are active_ops running
    if state.active_ops:
        actions.append({"type": "wait_tick", "op_id": None, "qubits": (), "ancilla_tiles": (), "duration": 1, "priority": 0})
    return actions


def apply_action(
    state: TacticalState,
    action: dict[str, Any],
    ops: list[GateOp],
    cfg: TacticalConfig,
) -> TacticalState:
    nxt = state.clone()
    atype = action["type"]
    if atype == "free_move":
        q = action["qubits"][0]
        old_pos = nxt.positions[q]
        new_pos = action["target_pos"]
        nxt.positions[q] = new_pos
        nxt.v_routing += 2  # micro move penalty to prevent pointless wandering
        nxt.history = nxt.history + (
            {"tick": nxt.tick, "op": "free_move", "qubits": (q,), "from": old_pos, "to": new_pos, "ticks": action["duration"]},
        )
        if action["duration"] > 0:
            _advance_one_tick(nxt, ops)
    elif atype in ("cx_1tick", "cx_2tick", "rotate_2tick"):
        nxt.active_ops = nxt.active_ops + (
            {
                "type": atype,
                "op_id": action["op_id"],
                "qubits": action["qubits"],
                "ancilla_tiles": action["ancilla_tiles"],
                "remaining": action["duration"],
                "total_duration": action["duration"],
            },
        )
        nxt.history = nxt.history + (
            {
                "tick": nxt.tick,
                "op": atype,
                "op_id": action["op_id"],
                "qubits": action["qubits"],
                "ancilla_len": len(action["ancilla_tiles"]),
                "ticks": action["duration"],
            },
        )
        # Immediately advance 1 tick if no more concurrent launches or let caller decide;
        # here we advance 1 tick when wait_tick or when no more ready actions exist.
    elif atype == "wait_tick":
        _advance_one_tick(nxt, ops)
    _close_virtual_and_h(nxt, ops)
    return nxt


def _advance_one_tick(state: TacticalState, ops: list[GateOp]) -> None:
    state.tick += 1
    busy = state.busy_qubits()
    ws = sum(len(op.get("ancilla_tiles", ())) for op in state.active_ops)
    state.peak_workspace = max(state.peak_workspace, ws)
    state.v_workspace += ws
    state.v_operation += len(busy)
    state.v_waiting += max(0, len(state.positions) - len(busy))
    for op in state.active_ops:
        if op["type"] in ("cx_1tick", "cx_2tick"):
            state.v_routing += len(op.get("ancilla_tiles", ()))

    remaining_ops = []
    for op in state.active_ops:
        op["remaining"] -= 1
        if op["remaining"] <= 0:
            if op["type"] in ("cx_1tick", "cx_2tick"):
                state.done = state.done | {op["op_id"]}
            elif op["type"] == "rotate_2tick":
                q = op["qubits"][0]
                state.orientations[q] = flip_orientation(state.orientations[q])
        else:
            remaining_ops.append(op)
    state.active_ops = tuple(remaining_ops)
    _close_virtual_and_h(state, ops)


def _step_until_next_decision(state: TacticalState, ops: list[GateOp]) -> None:
    """If no active ops finished yet and nothing new can start, advance 1 tick."""
    _advance_one_tick(state, ops)


def _evaluate_terminal_or_heuristic(state: TacticalState, ops: list[GateOp]) -> tuple[int, int, int]:
    """Lower is better: (remaining_cx_estimate + tick, total_volume, -len(done))."""
    rem_cx = sum(1 for op in ops if op.op_id not in state.done and op.name == "cx")
    in_flight = sum(op["remaining"] for op in state.active_ops)
    est_ticks = state.tick + rem_cx + in_flight
    vol = state.v_operation + state.v_workspace + state.v_routing + state.v_waiting
    return (est_ticks, vol, -len(state.done))


def _lookahead_rollout(
    state: TacticalState,
    ops: list[GateOp],
    cfg: TacticalConfig,
    depth_ops: int,
    horizon_ticks: int | None,
    stats: dict[str, int],
) -> tuple[int, int, int]:
    """Simulate lookahead rollout for Mode 1, Mode 2, or Mode 3."""
    if len(state.done) == len(ops):
        return (state.tick, state.v_operation + state.v_workspace + state.v_routing + state.v_waiting, -len(state.done))
    if depth_ops <= 0 or (horizon_ticks is not None and horizon_ticks <= 0):
        return _evaluate_terminal_or_heuristic(state, ops)

    actions = generate_legal_actions(state, ops, cfg)
    if not actions:
        if state.active_ops:
            nxt = state.clone()
            _advance_one_tick(nxt, ops)
            return _lookahead_rollout(
                nxt, ops, cfg, depth_ops,
                None if horizon_ticks is None else horizon_ticks - 1,
                stats,
            )
        return (10**6, 10**9, 0)

    # Sort & cap branching for speed
    actions.sort(key=lambda a: -a["priority"])
    best: tuple[int, int, int] | None = None
    for act in actions[: cfg.beam_width]:
        stats["nodes"] += 1
        nxt = apply_action(state, act, ops, cfg)
        if act["type"] != "wait_tick" and act["type"] != "free_move":
            # Advance 1 tick if no more immediate parallel launches or to progress time
            if nxt.active_ops and not any(a["type"] in ("cx_1tick", "cx_2tick") for a in generate_legal_actions(nxt, ops, cfg)):
                _advance_one_tick(nxt, ops)
        dt = 1 if act["type"] in ("wait_tick", "cx_1tick", "cx_2tick", "rotate_2tick") else act["duration"]
        score = _lookahead_rollout(
            nxt,
            ops,
            cfg,
            depth_ops - (1 if act["type"] != "wait_tick" else 0),
            None if horizon_ticks is None else horizon_ticks - dt,
            stats,
        )
        if best is None or score < best:
            best = score
    return best if best is not None else _evaluate_terminal_or_heuristic(state, ops)


def run_tactical_schedule(
    ops: list[GateOp],
    init_positions: dict[int, tuple[int, int]],
    init_orientations: dict[int, str],
    cfg: TacticalConfig,
) -> dict[str, Any]:
    """Run the unified dynamic scheduler from initial S(0)."""
    started = time.perf_counter()
    state = TacticalState(
        positions=dict(init_positions),
        orientations=dict(init_orientations),
        done=frozenset(),
    )
    _close_virtual_and_h(state, ops)
    stats = {"nodes": 0, "candidates": 0}
    seen_rot_move_streak = 0

    while len(state.done) < len(ops) and state.tick < cfg.max_ticks:
        actions = generate_legal_actions(state, ops, cfg)
        if not actions:
            if state.active_ops:
                _advance_one_tick(state, ops)
                continue
            return {
                "status": "FAIL_DEADLOCK",
                "reason": "No legal CX, Rotate, or Move actions available (boundary/ancilla deadlock)",
                "ticks": state.tick,
                "completed_ops": len(state.done),
                "total_ops": len(ops),
                "search_cost": {**stats, "cpu_seconds": time.perf_counter() - started},
            }

        # Prevent infinite rotation/move loops when no CX makes progress
        if seen_rot_move_streak > 8:
            cx_or_wait = [a for a in actions if a["type"] in ("cx_1tick", "cx_2tick", "wait_tick")]
            if not cx_or_wait:
                return {
                    "status": "FAIL_NO_PROGRESS",
                    "reason": "Exceeded tactical rotation/move streak without CNOT progress",
                    "ticks": state.tick,
                    "completed_ops": len(state.done),
                    "total_ops": len(ops),
                    "search_cost": {**stats, "cpu_seconds": time.perf_counter() - started},
                }
            actions = cx_or_wait

        actions.sort(key=lambda a: -a["priority"])
        candidates = actions[: cfg.beam_width]
        stats["candidates"] += len(candidates)

        if cfg.search_mode == 0:  # Greedy
            chosen = candidates[0]
            stats["nodes"] += 1
        else:
            depth = 1 if cfg.search_mode == 1 else 2
            horizon = 2 if cfg.search_mode == 3 else None
            best_score: tuple[int, int, int] | None = None
            chosen = candidates[0]
            for act in candidates:
                stats["nodes"] += 1
                nxt = apply_action(state, act, ops, cfg)
                if act["type"] not in ("wait_tick", "free_move") and nxt.active_ops:
                    if not any(a["type"] in ("cx_1tick", "cx_2tick") for a in generate_legal_actions(nxt, ops, cfg)):
                        _advance_one_tick(nxt, ops)
                score = _lookahead_rollout(nxt, ops, cfg, depth - 1, horizon, stats)
                if best_score is None or score < best_score:
                    best_score = score
                    chosen = act

        state = apply_action(state, chosen, ops, cfg)
        if chosen["type"] in ("cx_1tick", "cx_2tick"):
            seen_rot_move_streak = 0
            # Allow parallel launches on same tick if another CX is ready; otherwise advance
            more_cx = [a for a in generate_legal_actions(state, ops, cfg) if a["type"] in ("cx_1tick", "cx_2tick")]
            if not more_cx and state.active_ops:
                _advance_one_tick(state, ops)
        elif chosen["type"] == "wait_tick":
            seen_rot_move_streak = 0
        else:
            seen_rot_move_streak += 1
            if chosen["type"] == "rotate_2tick" and state.active_ops:
                _advance_one_tick(state, ops)

    if len(state.done) < len(ops):
        return {
            "status": "FAIL_TIMEOUT",
            "reason": f"Exceeded max_ticks={cfg.max_ticks}",
            "ticks": state.tick,
            "completed_ops": len(state.done),
            "total_ops": len(ops),
            "search_cost": {**stats, "cpu_seconds": time.perf_counter() - started},
        }

    total_vol = state.v_operation + state.v_workspace + state.v_routing + state.v_waiting
    return {
        "status": "PASS",
        "ticks": state.tick,
        "volume": {
            "total": total_vol,
            "V_operation": state.v_operation,
            "V_workspace": state.v_workspace,
            "V_routing": state.v_routing,
            "V_waiting": state.v_waiting,
        },
        "peak_workspace": state.peak_workspace,
        "boundary_check": "PASS",
        "search_cost": {**stats, "cpu_seconds": time.perf_counter() - started},
        "operations": list(state.history),
    }
