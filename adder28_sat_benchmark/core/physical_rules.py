"""
Physical hard-constraint candidate enumerators for:
1. 1-tick 2x2 Bell-Ancilla CNOT (KOVAL-Q Fig. 13b, 8 dihedral symmetries, NO L-turns).
2. 2-tick 1x1 Standard Corridor CNOT (simple path len >= 1, X_ctrl -> Z_tgt).
3. T-gate (factory-port corridor with cooldown Tp, or always_supply).
4. 2-tick Rotation (locks 1 allowed free tile for 2 ticks, flips orientation).

Orientation convention:
  ori = 0 -> Left/Right = Z-boundary, Top/Bottom = X-boundary
  ori = 1 -> Left/Right = X-boundary, Top/Bottom = Z-boundary
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Dict, List, Optional, Set, Tuple

from placements.layouts import Coord, PlacementLayout


def required_ori_for_edge(edge_dir: str, boundary_type: str) -> int:
    if edge_dir in ("N", "S"):
        return 0 if boundary_type == "X" else 1
    return 1 if boundary_type == "X" else 0


def edge_dir_between(a: Coord, b: Coord) -> str:
    dr, dc = b[0] - a[0], b[1] - a[1]
    if (dr, dc) == (-1, 0):
        return "N"
    if (dr, dc) == (1, 0):
        return "S"
    if (dr, dc) == (0, 1):
        return "E"
    if (dr, dc) == (0, -1):
        return "W"
    raise ValueError(f"Non-adjacent coords: {a} -> {b}")


def count_turns(path: Tuple[Coord, ...]) -> int:
    if len(path) < 3:
        return 0
    turns = 0
    prev_dir = (path[1][0] - path[0][0], path[1][1] - path[0][1])
    for i in range(2, len(path)):
        cur_dir = (path[i][0] - path[i - 1][0], path[i][1] - path[i - 1][1])
        if cur_dir != prev_dir:
            turns += 1
        prev_dir = cur_dir
    return turns


@dataclass(frozen=True)
class GateCandidate:
    cid: int
    mode: str                 # "1tick_2x2" | "2tick_corridor" | "t_supply" | "t_port" | "h_0" | "h_1"
    duration: int
    tiles: Tuple[Coord, ...]  # locked ancilla/corridor tiles during [t, t + duration - 1]
    ctrl_ori: Optional[int]   # required orientation of qubit[0] at start tick t (None = any)
    tgt_ori: Optional[int]    # required orientation of qubit[1] at start tick t (None = any)
    port: Optional[Coord] = None


def _kovalq_8_symmetries() -> List[Tuple[Coord, Coord, Coord, Coord]]:
    def rot90(p: Coord) -> Coord:
        return (p[1], 1 - p[0])

    def flip_h(p: Coord) -> Coord:
        return (p[0], 1 - p[1])

    base = ((-1, 1), (0, 1), (1, -1), (1, 0))
    syms: List[Tuple[Coord, Coord, Coord, Coord]] = []
    for mirror in (False, True):
        cur = tuple(flip_h(p) for p in base) if mirror else base
        for _ in range(4):
            syms.append(cur)  # type: ignore[arg-type]
            cur = tuple(rot90(p) for p in cur)  # type: ignore[assignment]
    out: List[Tuple[Coord, Coord, Coord, Coord]] = []
    for s in syms:
        if s not in out:
            out.append(s)
    return out


KOVALQ_SYMMETRIES = _kovalq_8_symmetries()


def find_1tick_cnot_candidates(
    layout: PlacementLayout,
    ctrl: int,
    tgt: int,
    start_cid: int = 0,
) -> List[GateCandidate]:
    """Find all valid 1-tick 2x2 Bell-Ancilla CNOT placements for (ctrl, tgt)."""
    c_pos = layout.qubit_pos[ctrl]
    t_pos = layout.qubit_pos[tgt]
    cands: List[GateCandidate] = []
    cid = start_cid

    for r0 in range(layout.rows - 1):
        for c0 in range(layout.cols - 1):
            block = ((r0, c0), (r0, c0 + 1), (r0 + 1, c0), (r0 + 1, c0 + 1))
            if not all(tile in layout.corridor_tiles for tile in block):
                continue
            for c_rel, c_touch_rel, t_rel, t_touch_rel in KOVALQ_SYMMETRIES:
                if (r0 + c_rel[0], c0 + c_rel[1]) == c_pos and (r0 + t_rel[0], c0 + t_rel[1]) == t_pos:
                    c_touch = (r0 + c_touch_rel[0], c0 + c_touch_rel[1])
                    t_touch = (r0 + t_touch_rel[0], c0 + t_touch_rel[1])
                    c_ori = required_ori_for_edge(edge_dir_between(c_pos, c_touch), "X")
                    t_ori = required_ori_for_edge(edge_dir_between(t_pos, t_touch), "Z")
                    cands.append(
                        GateCandidate(
                            cid=cid,
                            mode="1tick_2x2",
                            duration=1,
                            tiles=block,
                            ctrl_ori=c_ori,
                            tgt_ori=t_ori,
                        )
                    )
                    cid += 1
    return cands


def find_2tick_cnot_candidates(
    layout: PlacementLayout,
    ctrl: int,
    tgt: int,
    max_paths_per_pair: int = 8,
    max_path_len: Optional[int] = None,
    start_cid: int = 0,
) -> List[GateCandidate]:
    """
    Find up to `max_paths_per_pair` diverse simple corridor paths (len >= 1)
    connecting an orthogonal neighbor of `ctrl` to an orthogonal neighbor of `tgt`.
    Strict rule: len >= 1 (0-corridor direct merge forbidden).
    """
    if max_path_len is None:
        max_path_len = layout.rows + layout.cols

    c_pos = layout.qubit_pos[ctrl]
    t_pos = layout.qubit_pos[tgt]

    start_tiles = [
        (c_pos[0] + dr, c_pos[1] + dc)
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1))
        if (c_pos[0] + dr, c_pos[1] + dc) in layout.corridor_tiles
    ]
    end_set = {
        (t_pos[0] + dr, t_pos[1] + dc)
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1))
        if (t_pos[0] + dr, t_pos[1] + dc) in layout.corridor_tiles
    }

    if not start_tiles or not end_set:
        return []

    found_paths: List[Tuple[Coord, ...]] = []
    q: deque[Tuple[Coord, ...]] = deque((s,) for s in start_tiles)
    seen_len_limit = max_path_len
    visited_best_len: Dict[Coord, int] = {s: 1 for s in start_tiles}

    while q and len(found_paths) < max_paths_per_pair * 4:
        path = q.popleft()
        if len(path) > seen_len_limit:
            break
        cur = path[-1]
        if cur in end_set:
            found_paths.append(path)
            if len(found_paths) == 1:
                seen_len_limit = min(max_path_len, len(path) + 4)
            continue
        if len(path) >= seen_len_limit:
            continue
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nb = (cur[0] + dr, cur[1] + dc)
            if nb in layout.corridor_tiles and nb not in path:
                # Relaxed slack (+4) to preserve valid detours around congested corridors
                if len(path) + 1 <= visited_best_len.get(nb, 10**9) + 4:
                    if len(path) + 1 < visited_best_len.get(nb, 10**9):
                        visited_best_len[nb] = len(path) + 1
                    q.append(path + (nb,))

    found_paths.sort(key=lambda p: (len(p), count_turns(p)))
    kept = found_paths[:max_paths_per_pair]

    cands: List[GateCandidate] = []
    cid = start_cid
    for path in kept:
        c_ori = required_ori_for_edge(edge_dir_between(c_pos, path[0]), "X")
        t_ori = required_ori_for_edge(edge_dir_between(t_pos, path[-1]), "Z")
        cands.append(
            GateCandidate(
                cid=cid,
                mode="2tick_corridor",
                duration=2,
                tiles=path,
                ctrl_ori=c_ori,
                tgt_ori=t_ori,
            )
        )
        cid += 1
    return cands


def find_t_candidates(
    layout: PlacementLayout,
    qubit: int,
    factory_mode: str = "ports",
    max_t_paths: int = 6,
    start_cid: int = 0,
) -> List[GateCandidate]:
    """
    T / Tdg gate candidates:
    - ports (default): shortest simple paths to multiple factory ports, bounded by
      max_path_len = rows + cols, sorted by (length, turns) with per-port diversity.
    - always_supply: 1 tick, no factory port contention.
    """
    q_pos = layout.qubit_pos[qubit]
    adj_corridors = [
        (q_pos[0] + dr, q_pos[1] + dc)
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1))
        if (q_pos[0] + dr, q_pos[1] + dc) in layout.corridor_tiles
    ]
    if factory_mode == "always_supply":
        oris_seen: Set[int] = set()
        cands: List[GateCandidate] = []
        cid = start_cid
        for adj in adj_corridors:
            req_ori = required_ori_for_edge(edge_dir_between(q_pos, adj), "X")
            if req_ori not in oris_seen:
                oris_seen.add(req_ori)
                cands.append(
                    GateCandidate(
                        cid=cid,
                        mode="t_supply",
                        duration=1,
                        tiles=(),
                        ctrl_ori=req_ori,
                        tgt_ori=None,
                    )
                )
                cid += 1
        return cands

    # factory_mode == "ports": find diverse paths across multiple factory ports
    max_path_len = layout.rows + layout.cols
    port_set = set(layout.factory_ports)
    paths_by_port: Dict[Coord, List[Tuple[Coord, ...]]] = {}
    q: deque[Tuple[Coord, ...]] = deque((s,) for s in adj_corridors)
    visited: Dict[Coord, int] = {s: 1 for s in adj_corridors}

    while q:
        path = q.popleft()
        cur = path[-1]
        if cur in port_set:
            plist = paths_by_port.setdefault(cur, [])
            if len(plist) < 2:
                plist.append(path)
            if len(paths_by_port) == len(port_set) and all(len(v) >= 1 for v in paths_by_port.values()):
                break
            continue
        if len(path) >= max_path_len:
            continue
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nb = (cur[0] + dr, cur[1] + dc)
            if nb in layout.corridor_tiles and nb not in path:
                if len(path) + 1 <= visited.get(nb, 10**9) + 2:
                    if len(path) + 1 < visited.get(nb, 10**9):
                        visited[nb] = len(path) + 1
                    q.append(path + (nb,))

    # Collect best path per port first (ensuring port diversity), then extras sorted by (len, turns)
    all_port_paths: List[Tuple[Tuple[Coord, ...], Coord]] = []
    for port, plist in paths_by_port.items():
        plist.sort(key=lambda p: (len(p), count_turns(p)))
        all_port_paths.append((plist[0], port))
    all_port_paths.sort(key=lambda item: (len(item[0]), count_turns(item[0])))

    if len(all_port_paths) < max_t_paths:
        extras: List[Tuple[Tuple[Coord, ...], Coord]] = []
        for port, plist in paths_by_port.items():
            for p in plist[1:]:
                extras.append((p, port))
        extras.sort(key=lambda item: (len(item[0]), count_turns(item[0])))
        all_port_paths.extend(extras[: max_t_paths - len(all_port_paths)])
    else:
        all_port_paths = all_port_paths[:max_t_paths]

    cands = []
    cid = start_cid
    for path, port in all_port_paths:
        req_ori = required_ori_for_edge(edge_dir_between(q_pos, path[0]), "X")
        cands.append(
            GateCandidate(
                cid=cid,
                mode="t_port",
                duration=1,
                tiles=path,
                ctrl_ori=req_ori,
                tgt_ori=None,
                port=port,
            )
        )
        cid += 1
    return cands
