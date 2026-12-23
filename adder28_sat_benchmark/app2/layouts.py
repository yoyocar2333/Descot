"""
Placement builders for:
1. Experimental Group B: 8/25 Cross-Island (10x10 = 100 tiles, 28 qubits, density = 0.28).
2. Control Group A: Equal-Area-Density 17x6 4-Quadrant Corridor (17x6 = 102 tiles, 28 qubits, density = 0.2745).

Orientation convention:
  ori = 0 -> Left/Right = Z-boundary (Blue), Top/Bottom = X-boundary (Red)
  ori = 1 -> Left/Right = X-boundary (Red),  Top/Bottom = Z-boundary (Blue)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Set, Tuple


Coord = Tuple[int, int]


@dataclass
class PlacementLayout:
    name: str
    rows: int
    cols: int
    qubit_pos: Dict[int, Coord]            # qid -> (r, c)
    pos_to_qubit: Dict[Coord, int]         # (r, c) -> qid
    qubit_role: Dict[int, str]             # "corner" | "edge" | "corridor_data"
    rot_tiles: Dict[int, Tuple[Coord, ...]]  # qid -> allowed free tiles for 2-tick rotation
    corridor_tiles: Set[Coord]             # free tiles usable for CNOT/T routing (1x1 or 2x2)
    rot_center_tiles: Set[Coord]           # internal island center tiles (only for edge rotations)
    factory_ports: Tuple[Coord, ...]       # 4, 6, or 8 magic-state factory port tiles
    init_ori: Dict[int, int]               # Phase A checkerboard parity (r + c) % 2
    anchor_qubit: int                      # symmetry-breaking anchor qubit

    @property
    def total_tiles(self) -> int:
        return self.rows * self.cols

    @property
    def area_density(self) -> float:
        return len(self.qubit_pos) / self.total_tiles


def build_cross_island_8_25(n_qubits: int = 28, factory_count: int = 6, allow_outer_rot: bool = True, use_routed_mapping: bool = True) -> PlacementLayout:
    """
    4 x (5x5) Cross-Island layout = 10x10 (100 tiles).
    Each 5x5 island has:
      - Outer 1-tile corridor ring (r%5 in {0,4} or c%5 in {0,4})
      - Inner 3x3 block (r%5 in {1,2,3}, c%5 in {1,2,3}):
        * Center (r%5==2, c%5==2): internal rotation tile (rot_center_tiles)
        * 4 Corners: expose 2 orthogonal outer edges -> no rotation needed in Phase A
        * 4 Edges: can time-multiplex the island's center tile for 2-tick rotation
    """
    rows, cols = 10, 10
    qubit_pos: Dict[int, Coord] = {}
    pos_to_qubit: Dict[Coord, int] = {}
    qubit_role: Dict[int, str] = {}
    rot_tiles: Dict[int, Tuple[Coord, ...]] = {}
    rot_center_tiles: Set[Coord] = set()
    corridor_tiles: Set[Coord] = set()

    # Collect 28 data slots (7 per island: leave the 4 outer-facing corners (1,1),(1,8),(8,1),(8,8) empty
    # to open corridors for the 4 outer-corner M-factories!).
    hollow_corners = {(1, 1), (1, 8), (8, 1), (8, 8)}
    slots: List[Tuple[Coord, str, Coord]] = []
    spare_slots: Set[Coord] = set()
    for ir in range(2):
        for ic in range(2):
            r0, c0 = ir * 5, ic * 5
            center = (r0 + 2, c0 + 2)
            rot_center_tiles.add(center)
            island_slots = [
                ((r0 + 1, c0 + 1), "corner"),
                ((r0 + 1, c0 + 2), "edge"),
                ((r0 + 1, c0 + 3), "corner"),
                ((r0 + 2, c0 + 1), "edge"),
                ((r0 + 2, c0 + 3), "edge"),
                ((r0 + 3, c0 + 1), "corner"),
                ((r0 + 3, c0 + 2), "edge"),
                ((r0 + 3, c0 + 3), "corner"),
            ]
            for pos, role in island_slots:
                if pos in hollow_corners:
                    spare_slots.add(pos)
                else:
                    slots.append((pos, role, center))

    assert len(slots) == n_qubits == 28
    # Optionally apply frozen routing-driven qubit-to-slot mapping if present
    from pathlib import Path
    import json
    routed_json = Path(__file__).resolve().parents[1] / "optimized_cross_island_mapping.json"
    if use_routed_mapping and routed_json.exists():
        rmap = json.loads(routed_json.read_text(encoding="utf-8"))
        slot_meta = {pos: (role, center) for pos, role, center in slots}
        for qid in range(n_qubits):
            pos = tuple(rmap[str(qid)])  # type: ignore[assignment]
            role, center = slot_meta[pos]
            qubit_pos[qid] = pos
            pos_to_qubit[pos] = qid
            qubit_role[qid] = role
            rot_tiles[qid] = () if role == "corner" else (center,)
    else:
        for qid in range(n_qubits):
            pos, role, center = slots[qid]
            qubit_pos[qid] = pos
            pos_to_qubit[pos] = qid
            qubit_role[qid] = role
            rot_tiles[qid] = () if role == "corner" else (center,)

    for r in range(rows):
        for c in range(cols):
            coord = (r, c)
            if coord in pos_to_qubit or coord in rot_center_tiles:
                continue
            corridor_tiles.add(coord)
    corridor_tiles |= spare_slots

    # 4 outer corners only (central cross-aisles r=4..5 and c=4..5 completely clear)
    ports_4 = ((0, 0), (0, 9), (9, 0), (9, 9))
    ports_6 = ports_4 + ((2, 0), (7, 9))
    ports_8 = ports_6 + ((2, 9), (7, 0))
    if factory_count == 4:
        factory_ports = ports_4
    elif factory_count == 6:
        factory_ports = ports_6
    elif factory_count == 8:
        factory_ports = ports_8
    else:
        raise ValueError(f"Unsupported factory_count={factory_count}; choose 4, 6, or 8")
    corridor_tiles -= set(factory_ports)
    if allow_outer_rot:
        allowed_rot_pool = corridor_tiles | rot_center_tiles
        for qid, (qr, qc) in qubit_pos.items():
            cands = [
                (qr + dr, qc + dc)
                for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1))
                if (qr + dr, qc + dc) in allowed_rot_pool
            ]
            # Always prioritize internal island center tiles (0 corridor penalty) before outer corridor tiles
            cands.sort(key=lambda tl: (0 if tl in rot_center_tiles else 1, tl))
            rot_tiles[qid] = tuple(cands)

    init_ori = {q: (pos[0] + pos[1]) % 2 for q, pos in qubit_pos.items()}
    return PlacementLayout(
        name="cross_island_8_25",
        rows=rows,
        cols=cols,
        qubit_pos=qubit_pos,
        pos_to_qubit=pos_to_qubit,
        qubit_role=qubit_role,
        rot_tiles=rot_tiles,
        corridor_tiles=corridor_tiles,
        rot_center_tiles=rot_center_tiles,
        factory_ports=factory_ports,
        init_ori=init_ori,
        anchor_qubit=0,
    )


def build_corridor_equal_density(n_qubits: int = 28, factory_count: int = 6) -> PlacementLayout:
    """
    Control Group A: 17 x 6 = 102 tiles (area density = 28 / 102 ~= 0.2745).
    - Central 2-wide vertical main aisle at c in {2, 3} (all 17 rows free for 2x2 & long-range routing).
    - Horizontal cross-aisle at r = 8, plus outer perimeter rows r = 0 and r = 16.
    - 4 Quadrants, each with exactly 7 data qubits (4 x 7 = 28):
      * Top-Left  (r in {1,3,5,7},  c in {0,1} minus (7,0)) -> 7 qubits
      * Top-Right (r in {1,3,5,7},  c in {4,5} minus (7,5)) -> 7 qubits
      * Bot-Left  (r in {9,11,13,15}, c in {0,1} minus (9,0)) -> 7 qubits
      * Bot-Right (r in {9,11,13,15}, c in {4,5} minus (9,5)) -> 7 qubits
      Every data qubit has free corridor rows above and below (r-1, r+1), eliminating row-to-row crowding.
    - Factories on 4 corners (0,0),(0,5),(16,0),(16,5) [+ 2 long-edge midpoints (8,0),(8,5) for 6].
    """
    rows, cols = 17, 6
    data_coords: List[Coord] = []

    # Top-Left (7)
    for r in (1, 3, 5):
        data_coords.extend([(r, 0), (r, 1)])
    data_coords.append((7, 1))
    # Top-Right (7)
    for r in (1, 3, 5):
        data_coords.extend([(r, 4), (r, 5)])
    data_coords.append((7, 4))
    # Bottom-Left (7)
    data_coords.append((9, 1))
    for r in (11, 13, 15):
        data_coords.extend([(r, 0), (r, 1)])
    # Bottom-Right (7)
    data_coords.append((9, 4))
    for r in (11, 13, 15):
        data_coords.extend([(r, 4), (r, 5)])

    assert len(data_coords) == n_qubits == 28

    qubit_pos: Dict[int, Coord] = {q: data_coords[q] for q in range(n_qubits)}
    pos_to_qubit: Dict[Coord, int] = {pos: q for q, pos in qubit_pos.items()}
    qubit_role: Dict[int, str] = {q: "corridor_data" for q in range(n_qubits)}

    corridor_tiles: Set[Coord] = {
        (r, c)
        for r in range(rows)
        for c in range(cols)
        if (r, c) not in pos_to_qubit
    }

    # Each data qubit can rotate into any orthogonal adjacent free tile
    rot_tiles: Dict[int, Tuple[Coord, ...]] = {}
    for q, (r, c) in qubit_pos.items():
        adj = []
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nb = (r + dr, c + dc)
            if nb in corridor_tiles:
                adj.append(nb)
        rot_tiles[q] = tuple(adj)

    ports_4 = ((0, 0), (0, 5), (16, 0), (16, 5))
    ports_6 = ports_4 + ((8, 0), (8, 5))
    if factory_count == 4:
        factory_ports = ports_4
    elif factory_count == 6:
        factory_ports = ports_6
    elif factory_count == 8:
        factory_ports = ports_6 + ((4, 0), (12, 5))
    else:
        raise ValueError(f"Unsupported factory_count={factory_count}; choose 4, 6, or 8")

    init_ori = {q: (pos[0] + pos[1]) % 2 for q, pos in qubit_pos.items()}
    return PlacementLayout(
        name="corridor_equal_density",
        rows=rows,
        cols=cols,
        qubit_pos=qubit_pos,
        pos_to_qubit=pos_to_qubit,
        qubit_role=qubit_role,
        rot_tiles=rot_tiles,
        corridor_tiles=corridor_tiles,
        rot_center_tiles=set(),
        factory_ports=factory_ports,
        init_ori=init_ori,
        anchor_qubit=0,
    )


def build_corridor_16x7_1aisle(n_qubits: int = 28, factory_count: int = 6) -> PlacementLayout:
    """
    16 x 7 = 112 tiles (density = 28 / 112 = 0.25).
    - Central 1-wide vertical aisle at c = 3 (all 16 rows free).
    - Outer top/bottom 1-row aisles at r = 0 and r = 15, outer left/right c = 0 and c = 6.
    - NO extra blank cross-aisle in the middle.
    - 7 data rows (r in {1,3,5,7,9,11,13}) x 4 data cols (c in {1,2,4,5}) = 28 qubits.
    """
    rows, cols = 16, 7
    data_coords: List[Coord] = []
    for r in (1, 3, 5, 7, 9, 11, 13):
        for c in (1, 2, 4, 5):
            data_coords.append((r, c))
    assert len(data_coords) == n_qubits == 28

    qubit_pos = {q: data_coords[q] for q in range(n_qubits)}
    pos_to_qubit = {pos: q for q, pos in qubit_pos.items()}
    qubit_role = {q: "corridor_data" for q in range(n_qubits)}
    corridor_tiles = {(r, c) for r in range(rows) for c in range(cols) if (r, c) not in pos_to_qubit}

    rot_tiles: Dict[int, Tuple[Coord, ...]] = {}
    for q, (r, c) in qubit_pos.items():
        rot_tiles[q] = tuple(
            (r + dr, c + dc)
            for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1))
            if (r + dr, c + dc) in corridor_tiles
        )

    ports_4 = ((0, 0), (0, 6), (15, 0), (15, 6))
    ports_6 = ports_4 + ((8, 0), (8, 6))
    ports_8 = ports_6 + ((0, 3), (15, 3))
    factory_ports = ports_4 if factory_count == 4 else (ports_6 if factory_count == 6 else ports_8)
    init_ori = {q: (pos[0] + pos[1]) % 2 for q, pos in qubit_pos.items()}
    return PlacementLayout(
        name="corridor_16x7_1aisle",
        rows=rows,
        cols=cols,
        qubit_pos=qubit_pos,
        pos_to_qubit=pos_to_qubit,
        qubit_role=qubit_role,
        rot_tiles=rot_tiles,
        corridor_tiles=corridor_tiles,
        rot_center_tiles=set(),
        factory_ports=factory_ports,
        init_ori=init_ori,
        anchor_qubit=0,
    )


def build_corridor_16x7_3aisle(n_qubits: int = 28, factory_count: int = 6) -> PlacementLayout:
    """
    16 x 7 = 112 tiles (density = 28 / 112 = 0.25).
    - 3 vertical aisles at c in {1, 3, 5} (all 16 rows free).
    - NO top/bottom outer blank row (r=0 and r=15 hold data), NO middle blank cross-aisle.
    - 7 data rows (r in {0, 2, 5, 8, 10, 13, 15}) x 4 data cols (c in {0, 2, 4, 6}) = 28 qubits.
    """
    rows, cols = 16, 7
    data_coords: List[Coord] = []
    for r in (0, 2, 5, 8, 10, 13, 15):
        for c in (0, 2, 4, 6):
            data_coords.append((r, c))
    assert len(data_coords) == n_qubits == 28

    qubit_pos = {q: data_coords[q] for q in range(n_qubits)}
    pos_to_qubit = {pos: q for q, pos in qubit_pos.items()}
    qubit_role = {q: "corridor_data" for q in range(n_qubits)}
    corridor_tiles = {(r, c) for r in range(rows) for c in range(cols) if (r, c) not in pos_to_qubit}

    rot_tiles: Dict[int, Tuple[Coord, ...]] = {}
    for q, (r, c) in qubit_pos.items():
        rot_tiles[q] = tuple(
            (r + dr, c + dc)
            for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1))
            if (r + dr, c + dc) in corridor_tiles
        )

    ports_4 = ((1, 1), (1, 5), (14, 1), (14, 5))
    ports_6 = ports_4 + ((7, 1), (7, 5))
    ports_8 = ports_6 + ((4, 3), (11, 3))
    factory_ports = ports_4 if factory_count == 4 else (ports_6 if factory_count == 6 else ports_8)
    init_ori = {q: (pos[0] + pos[1]) % 2 for q, pos in qubit_pos.items()}
    return PlacementLayout(
        name="corridor_16x7_3aisle",
        rows=rows,
        cols=cols,
        qubit_pos=qubit_pos,
        pos_to_qubit=pos_to_qubit,
        qubit_role=qubit_role,
        rot_tiles=rot_tiles,
        corridor_tiles=corridor_tiles,
        rot_center_tiles=set(),
        factory_ports=factory_ports,
        init_ori=init_ori,
        anchor_qubit=0,
    )


def build_corridor_10x10_8668(n_qubits: int = 28, factory_count: int = 6, use_routed_mapping: bool = True) -> PlacementLayout:
    """
    10 x 10 = 100 tiles (density = 28 / 100 = 0.28), matching the user's 4-row 8/6/6/8 diagram:
      - r=1: 8 qubits at c=1..8
      - r=3: 6 qubits at c=1,2,3 and c=6,7,8 (center c=4,5 free!)
      - r=5: 6 qubits at c=1,2,3 and c=6,7,8 (center c=4,5 free!)
      - r=7: 8 qubits at c=1..8
      - r=0, 2, 4, 6, 8, 9 + c=0, 9: free corridors
      - Factories: 4 corners (0,0),(0,9),(9,0),(9,9) + 2 of the 4 central t-ports (0,4),(9,5) for 6-factory mode.
    """
    rows, cols = 10, 10
    data_coords: List[Coord] = []
    for c in range(1, 9):
        data_coords.append((1, c))
    for c in (1, 2, 3, 6, 7, 8):
        data_coords.append((3, c))
    for c in (1, 2, 3, 6, 7, 8):
        data_coords.append((5, c))
    for c in range(1, 9):
        data_coords.append((7, c))
    assert len(data_coords) == n_qubits == 28

    from pathlib import Path
    import json
    routed_json = Path(__file__).resolve().parents[1] / "optimized_corridor_10x10_mapping.json"
    if use_routed_mapping and routed_json.exists():
        rmap = json.loads(routed_json.read_text(encoding="utf-8"))
        qubit_pos = {q: tuple(rmap[str(q)]) for q in range(n_qubits)}  # type: ignore[misc]
    else:
        qubit_pos = {q: data_coords[q] for q in range(n_qubits)}
    pos_to_qubit = {pos: q for q, pos in qubit_pos.items()}
    qubit_role = {q: "corridor_data" for q in range(n_qubits)}
    corridor_tiles = {(r, c) for r in range(rows) for c in range(cols) if (r, c) not in pos_to_qubit}

    rot_tiles: Dict[int, Tuple[Coord, ...]] = {}
    for q, (r, c) in qubit_pos.items():
        rot_tiles[q] = tuple(
            (r + dr, c + dc)
            for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1))
            if (r + dr, c + dc) in corridor_tiles
        )

    ports_4 = ((0, 0), (0, 9), (9, 0), (9, 9))
    ports_6 = ports_4 + ((0, 4), (9, 5))  # central 4-choose-2
    ports_8 = ports_6 + ((0, 5), (9, 4))
    factory_ports = ports_4 if factory_count == 4 else (ports_6 if factory_count == 6 else ports_8)
    corridor_tiles -= set(factory_ports)
    for q in rot_tiles:
        rot_tiles[q] = tuple(tl for tl in rot_tiles[q] if tl in corridor_tiles)
    init_ori = {q: (pos[0] + pos[1]) % 2 for q, pos in qubit_pos.items()}
    return PlacementLayout(
        name="corridor_10x10_8668",
        rows=rows,
        cols=cols,
        qubit_pos=qubit_pos,
        pos_to_qubit=pos_to_qubit,
        qubit_role=qubit_role,
        rot_tiles=rot_tiles,
        corridor_tiles=corridor_tiles,
        rot_center_tiles=set(),
        factory_ports=factory_ports,
        init_ori=init_ori,
        anchor_qubit=0,
    )


def build_corridor_18x6(n_qubits: int = 28, factory_count: int = 4) -> PlacementLayout:
    """
    18 x 6 = 108 tiles (area density = 28 / 108 ~= 0.2593):
      - Left 2 columns (c=0,1) and Right 2 columns (c=16,17) blank corridors.
      - Middle 14 columns (c=2..15) filled with 2 rows of 14 qubits: r=1 and r=4.
      - 2-wide central aisle at r=2..3 (plus top r=0 and bottom r=5 corridors).
      - 4 corner T factories: (0,0), (0,17), (5,0), (5,17).
    """
    rows, cols = 6, 18
    data_coords: List[Coord] = []
    for r in (1, 4):
        for c in range(2, 16):
            data_coords.append((r, c))
    assert len(data_coords) == n_qubits == 28

    qubit_pos = {q: data_coords[q] for q in range(n_qubits)}
    pos_to_qubit = {pos: q for q, pos in qubit_pos.items()}
    qubit_role = {q: "corridor_data" for q in range(n_qubits)}

    ports_4 = ((0, 0), (0, 17), (5, 0), (5, 17))
    ports_6 = ports_4 + ((0, 8), (5, 9))
    ports_8 = ports_6 + ((0, 9), (5, 8))
    factory_ports = ports_4 if factory_count == 4 else (ports_6 if factory_count == 6 else ports_8)
    fac_set = set(factory_ports)

    corridor_tiles = {(r, c) for r in range(rows) for c in range(cols) if (r, c) not in pos_to_qubit and (r, c) not in fac_set}
    rot_tiles: Dict[int, Tuple[Coord, ...]] = {}
    for q, (r, c) in qubit_pos.items():
        rot_tiles[q] = tuple(
            (r + dr, c + dc)
            for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1))
            if (r + dr, c + dc) in corridor_tiles
        )

    init_ori = {q: (pos[0] + pos[1]) % 2 for q, pos in qubit_pos.items()}
    return PlacementLayout(
        name="corridor_18x6",
        rows=rows,
        cols=cols,
        qubit_pos=qubit_pos,
        pos_to_qubit=pos_to_qubit,
        qubit_role=qubit_role,
        rot_tiles=rot_tiles,
        corridor_tiles=corridor_tiles,
        rot_center_tiles=set(),
        factory_ports=factory_ports,
        init_ori=init_ori,
        anchor_qubit=0,
    )
