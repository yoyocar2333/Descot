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


def _bfs_corridor_paths(
    layout: PlacementLayout,
    entry: Coord,
    target_pos: Coord,
    blocked: Set[Coord],
    max_len: int = 8,
    max_paths: int = 3,
) -> List[Tuple[Coord, ...]]:
    """Shortest simple paths inside corridor_tiles from `entry` to any tile adjacent to `target_pos`."""
    if entry not in layout.corridor_tiles or entry in blocked:
        return []
    goals = {
        (target_pos[0] + dr, target_pos[1] + dc)
        for dr, dc in ((-1, 0), (1, 0), (0, 1), (0, -1))
        if (target_pos[0] + dr, target_pos[1] + dc) in layout.corridor_tiles
        and (target_pos[0] + dr, target_pos[1] + dc) not in blocked
    }
    if not goals:
        return []
    if entry in goals:
        return [(entry,)]

    q = deque([(entry, (entry,))])
    best_dist: Dict[Coord, int] = {entry: 1}
    results: List[Tuple[Coord, ...]] = []
    min_found: Optional[int] = None

    while q:
        cur, path = q.popleft()
        if min_found is not None and len(path) >= min_found:
            continue
        if len(path) >= max_len:
            continue
        for dr, dc in ((-1, 0), (1, 0), (0, 1), (0, -1)):
            nxt = (cur[0] + dr, cur[1] + dc)
            if nxt in path or nxt in blocked or nxt not in layout.corridor_tiles:
                continue
            npath = path + (nxt,)
            if nxt in goals:
                if min_found is None:
                    min_found = len(npath)
                results.append(npath)
                if len(results) >= max_paths * 2:
                    break
                continue
            if len(npath) <= best_dist.get(nxt, 10**9) + 1:
                if nxt not in best_dist:
                    best_dist[nxt] = len(npath)
                q.append((nxt, npath))
        if len(results) >= max_paths * 2:
            break

    results.sort(key=lambda p: (len(p), count_turns(p)))
    return results[:max_paths]


def find_1tick_cnot_candidates(
    layout: PlacementLayout,
    ctrl: int,
    tgt: int,
    max_ext: int = 8,
    max_cands: int = 12,
    start_cid: int = 0,
) -> List[GateCandidate]:
    """
    Find valid 1-tick 2x2 Bell-Ancilla CNOT placements for (ctrl, tgt),
    including CircLS-verified (d=3, PASS_FULL_D3) 1x1 corridor extensions with L-turns
    and adjacent idle qubits. Uses round-robin across (c_ori, t_ori) buckets so
    no orientation pair is starved.
    """
    c_pos = layout.qubit_pos[ctrl]
    t_pos = layout.qubit_pos[tgt]
    buckets: Dict[Tuple[int, int], List[Tuple[int, int, Tuple[Coord, ...]]]] = {}
    seen_footprints: Set[Tuple[Tuple[Coord, ...], int, int]] = set()

    for r0 in range(layout.rows - 1):
        for c0 in range(layout.cols - 1):
            block = ((r0, c0), (r0, c0 + 1), (r0 + 1, c0), (r0 + 1, c0 + 1))
            if not all(tile in layout.corridor_tiles for tile in block):
                continue
            block_set = set(block)
            for c_rel, c_touch_rel, t_rel, t_touch_rel in KOVALQ_SYMMETRIES:
                c_out_dr = c_rel[0] - c_touch_rel[0]
                c_out_dc = c_rel[1] - c_touch_rel[1]
                t_out_dr = t_rel[0] - t_touch_rel[0]
                t_out_dc = t_rel[1] - t_touch_rel[1]

                c_touch = (r0 + c_touch_rel[0], c0 + c_touch_rel[1])
                t_touch = (r0 + t_touch_rel[0], c0 + t_touch_rel[1])
                c_entry = (c_touch[0] + c_out_dr, c_touch[1] + c_out_dc)
                t_entry = (t_touch[0] + t_out_dr, t_touch[1] + t_out_dc)

                if abs(c_entry[0] - c_pos[0]) + abs(c_entry[1] - c_pos[1]) > max_ext + 1:
                    continue
                if abs(t_entry[0] - t_pos[0]) + abs(t_entry[1] - t_pos[1]) > max_ext + 1:
                    continue

                if c_entry == c_pos:
                    c_exts: List[Tuple[Coord, ...]] = [()]
                    c_last_touches = [c_touch]
                else:
                    c_exts = _bfs_corridor_paths(layout, c_entry, c_pos, block_set, max_len=max_ext, max_paths=2)
                    c_last_touches = [p[-1] for p in c_exts]

                if not c_exts:
                    continue

                for c_ext, c_last in zip(c_exts, c_last_touches):
                    c_ori = required_ori_for_edge(edge_dir_between(c_pos, c_last), "X")
                    blocked_for_t = block_set | set(c_ext)
                    if t_entry == t_pos:
                        t_exts: List[Tuple[Coord, ...]] = [()]
                        t_last_touches = [t_touch]
                    else:
                        t_exts = _bfs_corridor_paths(layout, t_entry, t_pos, blocked_for_t, max_len=max_ext, max_paths=2)
                        t_last_touches = [p[-1] for p in t_exts]

                    for t_ext, t_last in zip(t_exts, t_last_touches):
                        all_tiles = block + c_ext + t_ext
                        if len(set(all_tiles)) != len(all_tiles):
                            continue
                        t_ori = required_ori_for_edge(edge_dir_between(t_pos, t_last), "Z")
                        fp_key = (tuple(sorted(all_tiles)), c_ori, t_ori)
                        if fp_key in seen_footprints:
                            continue
                        seen_footprints.add(fp_key)
                        turns = count_turns((c_touch,) + c_ext + (c_pos,)) + count_turns((t_touch,) + t_ext + (t_pos,))
                        buckets.setdefault((c_ori, t_ori), []).append((len(all_tiles), turns, all_tiles))

    for k in buckets:
        buckets[k].sort(key=lambda x: (x[0], x[1]))
    ordered_keys = sorted(buckets.keys(), key=lambda k: (buckets[k][0][0], buckets[k][0][1]))
    kept: List[Tuple[Tuple[Coord, ...], int, int]] = []
    idx = 0
    while len(kept) < max_cands:
        added = False
        for k in ordered_keys:
            if idx < len(buckets[k]) and len(kept) < max_cands:
                kept.append((buckets[k][idx][2], k[0], k[1]))
                added = True
        if not added:
            break
        idx += 1

    cands: List[GateCandidate] = []
    for i, (all_tiles, c_ori, t_ori) in enumerate(kept):
        cands.append(
            GateCandidate(
                cid=start_cid + i,
                mode="1tick_2x2",
                duration=1,
                tiles=all_tiles,
                ctrl_ori=c_ori,
                tgt_ori=t_ori,
            )
        )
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
    buckets: Dict[Tuple[int, int], List[Tuple[Coord, ...]]] = {}

    # Run independent shortest-path BFS per (start_tile, end_tile) pair so no exit/entry
    # orientation of a corner qubit is ever blocked by a shorter path to another end_tile.
    for s in start_tiles:
        c_ori = required_ori_for_edge(edge_dir_between(c_pos, s), "X")
        for e in sorted(end_set):
            t_ori = required_ori_for_edge(edge_dir_between(t_pos, e), "Z")
            if s == e:
                path = (s,)
                buckets.setdefault((c_ori, t_ori), []).append(path)
                found_paths.append(path)
                continue
            q: deque[Tuple[Coord, ...]] = deque([(s,)])
            vis: Dict[Coord, int] = {s: 1}
            local_found = 0
            local_limit = max_path_len
            while q and local_found < 3:
                path = q.popleft()
                if len(path) > local_limit:
                    break
                cur = path[-1]
                for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    nb = (cur[0] + dr, cur[1] + dc)
                    if nb not in layout.corridor_tiles or nb in path:
                        continue
                    nxt = path + (nb,)
                    if nb == e:
                        buckets.setdefault((c_ori, t_ori), []).append(nxt)
                        found_paths.append(nxt)
                        local_found += 1
                        if local_found == 1:
                            local_limit = min(max_path_len, len(nxt) + 2)
                        continue
                    if len(nxt) < local_limit and len(nxt) <= vis.get(nb, 10**9) + 1:
                        if len(nxt) < vis.get(nb, 10**9):
                            vis[nb] = len(nxt)
                        q.append(nxt)

    # Round-robin across (ctrl_ori, tgt_ori) buckets so no corner orientation is starved
    for k in buckets:
        buckets[k].sort(key=lambda p: (len(p), count_turns(p)))
    kept: List[Tuple[Coord, ...]] = []
    idx = 0
    ordered_keys = sorted(buckets.keys(), key=lambda k: (len(buckets[k][0]), count_turns(buckets[k][0])))
    while len(kept) < max_paths_per_pair:
        added = False
        for k in ordered_keys:
            if idx < len(buckets[k]) and len(kept) < max_paths_per_pair:
                kept.append(buckets[k][idx])
                added = True
        if not added:
            break
        idx += 1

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
    port_set = set(layout.factory_ports)
    adj_corridors = [
        (q_pos[0] + dr, q_pos[1] + dc)
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1))
        if (q_pos[0] + dr, q_pos[1] + dc) in layout.corridor_tiles
        or (factory_mode == "ports" and (q_pos[0] + dr, q_pos[1] + dc) in port_set)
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

    # factory_mode == "ports": run BFS per adjacent exit tile so BOTH orientations (0 and 1)
    # of a corner qubit are guaranteed to get paths to factory ports!
    max_path_len = layout.rows + layout.cols
    port_set = set(layout.factory_ports)
    by_ori: Dict[int, List[Tuple[Tuple[Coord, ...], Coord]]] = {}

    for s in adj_corridors:
        req_ori = required_ori_for_edge(edge_dir_between(q_pos, s), "X")
        if s in port_set:
            by_ori.setdefault(req_ori, []).append(((s,), s))
            continue
        q: deque[Tuple[Coord, ...]] = deque([(s,)])
        vis: Dict[Coord, int] = {s: 1}
        ports_seen: Set[Coord] = set()
        while q and len(ports_seen) < len(port_set):
            path = q.popleft()
            if len(path) >= max_path_len:
                continue
            cur = path[-1]
            for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                nb = (cur[0] + dr, cur[1] + dc)
                if (nb in layout.corridor_tiles or nb in port_set) and nb not in path:
                    nxt = path + (nb,)
                    if nb in port_set:
                        if nb not in ports_seen:
                            ports_seen.add(nb)
                            by_ori.setdefault(req_ori, []).append((nxt, nb))
                        continue
                    if len(nxt) <= vis.get(nb, 10**9):
                        if len(nxt) < vis.get(nb, 10**9):
                            vis[nb] = len(nxt)
                        q.append(nxt)

    for k in by_ori:
        by_ori[k].sort(key=lambda item: (len(item[0]), count_turns(item[0])))

    all_port_paths: List[Tuple[Tuple[Coord, ...], Coord]] = []
    idx = 0
    ori_keys = sorted(by_ori.keys())
    while len(all_port_paths) < max_t_paths:
        added = False
        for k in ori_keys:
            if idx < len(by_ori[k]) and len(all_port_paths) < max_t_paths:
                all_port_paths.append(by_ori[k][idx])
                added = True
        if not added:
            break
        idx += 1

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
