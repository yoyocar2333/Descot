from collections import defaultdict, deque


def is_corridor_tile(xy: tuple[int, int], qubit_positions: dict[int, tuple[int, int]], magic_set: set[tuple[int, int]]) -> bool:
    """判斷某格位是否屬於非資料位元、非魔術態工廠的走廊/通道格 (anc)。"""
    t_xy = (int(xy[0]), int(xy[1]))
    if t_xy in magic_set:
        return False
    occ = {(int(p[0]), int(p[1])) for p in qubit_positions.values()}
    return t_xy not in occ


def check_0_anc_1_law(
    pos_map: dict[int, tuple[int, int]],
    orient_map: dict[int, int],
    magic_set: set[tuple[int, int]],
) -> tuple[bool, list[str]]:
    """
    校驗「走廊兩側 0 - anc - 1」鐵律：
    1) 直接相鄰 (距離 1) 的兩顆 qubit：orient 必須互異 (o1 != o2)；
    2) 水平或垂直方向隔著 1 格或 3 格走廊 (anc) 的兩顆 qubit：兩側 orient 必須互異 (0 - anc - 1 / 1 - anc - 0)。
    """
    violations: list[str] = []
    qs = sorted(pos_map.keys())
    coord_to_q = {(int(pos_map[q][0]), int(pos_map[q][1])): q for q in qs}

    for i, q1 in enumerate(qs):
        x1, y1 = int(pos_map[q1][0]), int(pos_map[q1][1])
        o1 = int(orient_map[q1])

        # 1. 直接相鄰 (dx, dy) in {(1, 0), (0, 1)}
        for dx, dy in ((1, 0), (0, 1)):
            q2 = coord_to_q.get((x1 + dx, y1 + dy))
            if q2 is not None and o1 == int(orient_map[q2]):
                violations.append(f"Adj same parity: q{q1}@({x1},{y1})[{o1}] == q{q2}@({x1+dx},{y1+dy})[{orient_map[q2]}]")

        # 2. 隔 1 格或 3 格走廊 (gap in {1, 3} -> step in {2, 4})
        for dx, dy in ((1, 0), (0, 1)):
            for gap in (1, 3):
                nx, ny = x1 + dx * (gap + 1), y1 + dy * (gap + 1)
                q2 = coord_to_q.get((nx, ny))
                if q2 is None:
                    continue
                mid_tiles = [(x1 + dx * k, y1 + dy * k) for k in range(1, gap + 1)]
                has_anc = any(is_corridor_tile(mt, pos_map, magic_set) for mt in mid_tiles)
                if has_anc and o1 == int(orient_map[q2]):
                    violations.append(
                        f"Corridor(gap={gap}) same parity (not 0-anc-1): q{q1}@({x1},{y1})[{o1}] vs q{q2}@({nx},{ny})[{orient_map[q2]}]"
                    )

    for q2 in qs[i + 1 :]:
        pass
    return (len(violations) == 0), violations


def build_0_anc_1_base_orient(
    pos_map: dict[int, tuple[int, int]],
    magic_set: set[tuple[int, int]],
) -> dict[int, int]:
    """
    建立滿足「走廊兩側 0 - anc - 1」鐵律的初始朝向表。
    以 BFS 傳播交錯奇偶：相鄰或隔走廊 (gap in {1, 3}) 皆要求互異 (^ 1)。
    """
    qs = sorted(pos_map.keys())
    coord_to_q = {(int(pos_map[q][0]), int(pos_map[q][1])): q for q in qs}
    graph: dict[int, list[int]] = defaultdict(list)

    for q1 in qs:
        x1, y1 = int(pos_map[q1][0]), int(pos_map[q1][1])
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            q2_adj = coord_to_q.get((x1 + dx, y1 + dy))
            if q2_adj is not None:
                graph[q1].append(q2_adj)
            for gap in (1, 3):
                nx, ny = x1 + dx * (gap + 1), y1 + dy * (gap + 1)
                q2_cor = coord_to_q.get((nx, ny))
                if q2_cor is not None:
                    mid_tiles = [(x1 + dx * k, y1 + dy * k) for k in range(1, gap + 1)]
                    if any(is_corridor_tile(mt, pos_map, magic_set) for mt in mid_tiles):
                        graph[q1].append(q2_cor)

    ori: dict[int, int] = {}
    for start_q in qs:
        if start_q in ori:
            continue
        sx, sy = int(pos_map[start_q][0]), int(pos_map[start_q][1])
        ori[start_q] = (sx + sy) % 2
        dq = deque([start_q])
        while dq:
            u = dq.popleft()
            for v in graph[u]:
                if v not in ori:
                    ori[v] = ori[u] ^ 1
                    dq.append(v)
    return ori
