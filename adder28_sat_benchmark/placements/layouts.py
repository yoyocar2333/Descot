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


def build_cross_island_8_25(n_qubits: int = 28, factory_count: int = 6) -> PlacementLayout:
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

    slots: List[Tuple[Coord, str, Coord]] = []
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
                slots.append((pos, role, center))

    for qid in range(n_qubits):
        pos, role, center = slots[qid]
        qubit_pos[qid] = pos
        pos_to_qubit[pos] = qid
        qubit_role[qid] = role
        rot_tiles[qid] = () if role == "corner" else (center,)

    spare_slots = {pos for pos, _, _ in slots[n_qubits:]}

    for r in range(rows):
        for c in range(cols):
            coord = (r, c)
            if coord in pos_to_qubit or coord in rot_center_tiles:
                continue
            corridor_tiles.add(coord)
    corridor_tiles |= spare_slots

    # Perimeter M-factory ports (do not block internal 2x2 routing)
    ports_4 = ((0, 2), (0, 7), (9, 2), (9, 7))
    ports_6 = ports_4 + ((4, 0), (5, 9))
    ports_8 = ports_6 + ((4, 9), (5, 0))
    if factory_count == 4:
        factory_ports = ports_4
    elif factory_count == 6:
        factory_ports = ports_6
    elif factory_count == 8:
        factory_ports = ports_8
    else:
        raise ValueError(f"Unsupported factory_count={factory_count}; choose 4, 6, or 8")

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
