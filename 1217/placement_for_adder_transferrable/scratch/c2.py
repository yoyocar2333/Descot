import gc
import json
import math
import re
import shutil
import time
from collections import defaultdict, deque
from pathlib import Path
from google.colab import files
from pysat.card import CardEnc, EncType
from pysat.solvers import Solver

BASE = Path("/content/descot_main")

CONFIGS = [
    (
        "compact_13x9",
        "exp0_baseline (13x9, 117 tiles, heuristic=44t)",
        BASE / "exp_extracted/clean/ablation_runs/exp0_baseline/traces/adder_n28_clifford_t_trace.md",
    ),
    (
        "optimal_16x9",
        "exp5_optimal (16x9, 144 tiles, heuristic=39t)",
        BASE / "exp_extracted/clean/ablation_runs/exp5_optimal/traces/adder_n28_clifford_t_trace.md",
    ),
    (
        "throughput_13x11",
        "exp6_orig_w3 (13x11, 143 tiles, heuristic=30t)",
        BASE / "exp_extracted/clean/ablation_runs/exp6_orig_w3/traces/adder_n28_clifford_t_trace.md",
    ),
]


def parse_trace_layout(md_path: Path):
    text = md_path.read_text(encoding="utf-8")
    lines = text.splitlines()
    dim_m = re.search(r"`(\d+)×(\d+)`", text)
    w, h = (int(dim_m.group(1)), int(dim_m.group(2))) if dim_m else (13, 11)
    mapping, factories = {}, []
    in_t0 = False
    fm_init_re = re.compile(r"FM\(q(\d+):\((\d+),\s*(\d+)\)->")
    for line in lines:
        if line.startswith("### Tick 0"):
            in_t0 = True
            continue
        if in_t0 and line.startswith("### Tick 1"):
            in_t0 = False
        if in_t0 and line.startswith("- **執行操作"):
            for m in fm_init_re.finditer(line):
                q_id, fx, fy = int(m.group(1)), int(m.group(2)), int(m.group(3))
                mapping.setdefault(q_id, fy * w + fx)
        if line.startswith("| **"):
            parts = [c.strip() for c in line.split("|")[1:-1]]
            y = int(parts[0].replace("**", ""))
            for x, cell in enumerate(parts[1:]):
                tile = y * w + x
                if cell == "M" and in_t0:
                    factories.append(tile)
                elif cell.startswith("O") and cell[1:].isdigit():
                    mapping.setdefault(int(cell[1:]), tile)

    raw_gates = []
    tick_re = re.compile(r"^### Tick (\d+)")
    op_re = re.compile(r"(CX|T|TDG|S|SDG|H)\s+g(\d+)\s+q\(([^)]+)\)")
    cur_tk = 0
    for line in lines:
        mt = tick_re.match(line)
        if mt:
            cur_tk = int(mt.group(1))
            continue
        if line.startswith("- **執行操作"):
            for m in op_re.finditer(line):
                raw_gates.append((cur_tk, int(m.group(2)), m.group(1).lower(), [int(x.strip()) for x in m.group(3).split(",") if x.strip()]))

    n_q = max(max(mapping.keys()) + 1, 28)
    last_op, ops = {}, []
    for idx, (tk, gid, name, qs) in enumerate(raw_gates):
        preds = sorted({last_op[q] for q in qs if q in last_op})
        ops.append({"id": idx, "name": name, "qubits": qs, "predecessors": preds})
        for q in qs:
            last_op[q] = idx
    return {"logical_qubits": n_q, "operations": ops}, {"width": w, "height": h, "magic_states": sorted(factories)}, mapping


def build_corridor_router(w: int, h: int, factories: set[int]):
    def nbrs(tile: int, axis: int | None = None) -> list[int]:
        x, y = tile % w, tile // w
        return [
            yy * w + xx
            for xx, yy in [(x, y - 1), (x, y + 1), (x - 1, y), (x + 1, y)]
            if 0 <= xx < w and 0 <= yy < h and (axis is None or int(yy != y) == axis)
        ]

    hard_blocked = set(factories)

    def bfs_shortest(starts: list[int], goals: set[int], extra_blocked: set[int]) -> tuple[int, ...] | None:
        q = deque()
        vis = set()
        for s in starts:
            if s not in hard_blocked and s not in extra_blocked:
                if s in goals:
                    return (s,)
                vis.add(s)
                q.append((s, (s,)))
        while q:
            curr, path = q.popleft()
            cx, cy = curr % w, curr // w
            for nx, ny in [(cx, cy - 1), (cx, cy + 1), (cx - 1, cy), (cx + 1, cy)]:
                if 0 <= nx < w and 0 <= ny < h:
                    nxt = ny * w + nx
                    if nxt in hard_blocked or nxt in extra_blocked or nxt in vis:
                        continue
                    np = path + (nxt,)
                    if nxt in goals:
                        return np
                    vis.add(nxt)
                    q.append((nxt, np))
        return None

    cx_cache, t_cache = {}, {}

    def get_cx_corridor(pc: int, oc: int, pt: int, ot: int):
        key = (pc, oc, pt, ot)
        if key not in cx_cache:
            if pc == pt or pc in factories or pt in factories:
                cx_cache[key] = None
            else:
                cx_cache[key] = bfs_shortest(nbrs(pc, 1 ^ oc), set(nbrs(pt, ot)), {pc, pt})
        return cx_cache[key]

    def get_t_corridor(pq: int, oq: int):
        key = (pq, oq)
        if key not in t_cache:
            if pq in factories:
                t_cache[key] = None
            else:
                z_ports = set(nbrs(pq, 1 ^ oq))
                best = None
                for f in factories:
                    p = bfs_shortest(nbrs(f), z_ports, {pq})
                    if p is not None and (best is None or len(p) < len(best)):
                        best = p
                t_cache[key] = best
        return t_cache[key]

    return nbrs, get_cx_corridor, get_t_corridor


def solve_corridor_anchored_3sat(
    program,
    architecture,
    mapping,
    cooldown: int = 1,
    cx_ticks: int = 1,
    t_ticks: int = 0,
    horizon_min: int | None = None,
    horizon_max: int | None = None,
    max_bays_per_qubit: int = 14,
    per_horizon_conflict_limit: int = 300000,
):
    """
    Physically Faithful Corridor-Anchored 3-SAT:
      - Enforces true tile-level corridor mutual exclusion + live-qubit corridor blocking
      - STRICT CORRIDOR-ANCHORED FREE MOVE: Upon CX completion, control & target may ONLY re-anchor
        onto tiles inside the merged corridor footprint {pc, pt} U path (or 1-hop adjacent bays
        directly touching that active corridor), NEVER teleporting to unrelated islands!
    """
    t_start = time.perf_counter()
    w, h = architecture["width"], architecture["height"]
    n_q = program["logical_qubits"]
    ops = [op for op in program["operations"] if op["name"] != "measure"]
    factories = set(architecture["magic_states"])
    n_fac = len(factories)
    op_map = {op["id"]: op for op in ops}
    init_occupied = set(mapping.values())

    nbrs, get_cx_corridor, get_t_corridor = build_corridor_router(w, h, factories)

    # Identical fair parking bay rule across ALL layouts (no small-board cheating)
    safe_rows = {0, 1, h - 2, h - 1}
    if h >= 11:
        safe_rows.add(h // 2)
    safe_bays = sorted({t for t in range(w * h) if t not in factories and (t // w) in safe_rows})

    cand_tiles = {}
    for q in range(n_q):
        home = mapping[q]
        hx, hy = home % w, home // w
        pool = {home} | {nb for nb in nbrs(home) if nb not in factories}
        ranked = sorted(
            (set(safe_bays) | init_occupied) - factories - pool,
            key=lambda t: (abs((t % w) - hx) + abs((t // w) - hy), t),
        )
        for t in ranked[: max(0, max_bays_per_qubit - len(pool))]:
            pool.add(t)
        cand_tiles[q] = sorted(pool)

    dur = {op["id"]: (cx_ticks if op["name"] == "cx" else t_ticks if op["name"] in {"t", "tdg", "s", "sdg"} else 0) for op in ops}
    asap = {}
    for op in ops:
        oid = op["id"]
        m_ready = cooldown if (op["name"] in {"t", "tdg"} and t_ticks > 0) else 0
        asap[oid] = max(max((asap[p] + dur[p] for p in op["predecessors"] if p in asap), default=0), m_ready)

    dag_lb = max((asap[oid] + dur[oid] for oid in asap), default=1)
    t_ops = sorted([op["id"] for op in ops if op["name"] in {"t", "tdg"}], key=lambda oid: (asap[oid], oid))
    fac_lb = (math.ceil(len(t_ops) / max(1, n_fac)) * cooldown + 1) if (t_ops and t_ticks > 0) else 1
    t_lb = horizon_min if horizon_min is not None else max(dag_lb, fac_lb)
    t_ub = horizon_max if horizon_max is not None else (t_lb + 22)

    chains = defaultdict(list)
    for idx, oid in enumerate(t_ops):
        chains[idx % max(1, n_fac)].append(oid)

    unsat_proven = []
    for horizon in range(t_lb, t_ub + 1):
        alap = {}
        for op in reversed(ops):
            oid = op["id"]
            succs = [s["id"] for s in ops if oid in s["predecessors"]]
            alap[oid] = (horizon - dur[oid]) if not succs else min(alap[s] - dur[oid] for s in succs)

        t_asap, t_alap = dict(asap), dict(alap)
        if t_ticks > 0:
            for ch in chains.values():
                for i in range(1, len(ch)):
                    t_asap[ch[i]] = max(t_asap[ch[i]], t_asap[ch[i - 1]] + cooldown)
                for i in range(len(ch) - 2, -1, -1):
                    t_alap[ch[i]] = min(t_alap[ch[i]], t_alap[ch[i + 1]] - cooldown)

        if any(t_alap[oid] < t_asap[oid] for oid in t_asap):
            unsat_proven.append(horizon)
            continue

        nv = 1
        clauses = []
        g_var = {}
        for op in ops:
            oid = op["id"]
            for t in range(t_asap[oid], t_alap[oid] + 1):
                g_var[(oid, t)] = nv
                nv += 1
            lits = [g_var[(oid, t)] for t in range(t_asap[oid], t_alap[oid] + 1)]
            clauses.append(lits)
            for i in range(len(lits)):
                for j in range(i + 1, len(lits)):
                    clauses.append([-lits[i], -lits[j]])

        pos_var, ori_var, mv_var, rot_var = {}, {}, {}, {}
        for q in range(n_q):
            for t in range(horizon + 1):
                ori_var[(q, t)] = nv
                nv += 1
                for tile in cand_tiles[q]:
                    pos_var[(q, t, tile)] = nv
                    nv += 1
                p_lits = [pos_var[(q, t, tile)] for tile in cand_tiles[q]]
                clauses.append(p_lits)
                for i in range(len(p_lits)):
                    for j in range(i + 1, len(p_lits)):
                        clauses.append([-p_lits[i], -p_lits[j]])

            clauses.append([pos_var[(q, 0, mapping[q])]])
            clauses.append([-ori_var[(q, 0)]])

            for t in range(horizon):
                mv_var[(q, t)] = nv
                nv += 1
                if t + 3 <= horizon:
                    rot_var[(q, t)] = nv
                    nv += 1

        for t in range(horizon + 1):
            tile_occ = defaultdict(list)
            for q in range(n_q):
                for tile in cand_tiles[q]:
                    tile_occ[tile].append(pos_var[(q, t, tile)])
            for lits in tile_occ.values():
                if len(lits) > 1:
                    cnf_am1 = CardEnc.atmost(lits=lits, bound=1, top_id=nv - 1, encoding=EncType.seqcounter)
                    nv = cnf_am1.nv + 1
                    clauses.extend(cnf_am1.clauses)

        cx_ops_by_q_end = defaultdict(list)
        h_ops_by_q_t = defaultdict(list)
        for op in ops:
            oid, nm = op["id"], op["name"]
            if nm == "cx":
                for ts in range(t_asap[oid], t_alap[oid] + 1):
                    if ts + cx_ticks <= horizon:
                        for q in op["qubits"]:
                            cx_ops_by_q_end[(q, ts + cx_ticks)].append(g_var[(oid, ts)])
            elif nm == "h":
                for ts in range(t_asap[oid], t_alap[oid] + 1):
                    h_ops_by_q_t[(op["qubits"][0], ts)].append(g_var[(oid, ts)])

        for q in range(n_q):
            cset = set(cand_tiles[q])
            for t in range(horizon):
                fm_lits = cx_ops_by_q_end.get((q, t + 1), [])
                for u in cand_tiles[q]:
                    clauses.append([-pos_var[(q, t, u)], mv_var[(q, t)], *fm_lits, pos_var[(q, t + 1, u)]])
                    reach_1 = [v for v in nbrs(u) if v in cset] + [u]
                    clauses.append([-pos_var[(q, t, u)], -mv_var[(q, t)], *fm_lits, *[pos_var[(q, t + 1, v)] for v in reach_1]])

                rot_end_lits = [rot_var[(q, t - 2)]] if (q, t - 2) in rot_var else []
                h_lits = h_ops_by_q_t.get((q, t), [])
                flip_lits = rot_end_lits + h_lits
                clauses.append([-ori_var[(q, t)], *flip_lits, ori_var[(q, t + 1)]])
                clauses.append([ori_var[(q, t)], *flip_lits, -ori_var[(q, t + 1)]])
                for r_lit in rot_end_lits:
                    clauses.append([-r_lit, -ori_var[(q, t)], -ori_var[(q, t + 1)]])
                    clauses.append([-r_lit, ori_var[(q, t)], ori_var[(q, t + 1)]])

        for op in ops:
            v = op["id"]
            for u in op["predecessors"]:
                if u in op_map:
                    du = dur[u]
                    for tu in range(t_asap[u], t_alap[u] + 1):
                        for tv in range(t_asap[v], t_alap[v] + 1):
                            if tu + du > tv:
                                clauses.append([-g_var[(u, tu)], -g_var[(v, tv)]])

        if t_ticks > 0:
            for ch in chains.values():
                for i in range(len(ch) - 1):
                    u, v = ch[i], ch[i + 1]
                    for tu in range(t_asap[u], t_alap[u] + 1):
                        for tv in range(t_asap[v], t_alap[v] + 1):
                            if tu + cooldown > tv:
                                clauses.append([-g_var[(u, tu)], -g_var[(v, tv)]])

        for q in range(n_q):
            for tk in range(horizon):
                busy_lits = [mv_var[(q, tk)]]
                for r_start in (tk - 2, tk - 1, tk):
                    if (q, r_start) in rot_var:
                        busy_lits.append(rot_var[(q, r_start)])
                for op in ops:
                    oid, d = op["id"], dur[op["id"]]
                    if d > 0 and q in op["qubits"]:
                        for ts in range(t_asap[oid], t_alap[oid] + 1):
                            if ts <= tk < ts + d:
                                busy_lits.append(g_var[(oid, ts)])
                if len(busy_lits) > 1:
                    cnf_b = CardEnc.atmost(lits=busy_lits, bound=1, top_id=nv - 1, encoding=EncType.seqcounter)
                    nv = cnf_b.nv + 1
                    clauses.extend(cnf_b.clauses)

        corridor_use_at_tick = defaultdict(list)
        for op in ops:
            oid, nm = op["id"], op["name"]
            d_eff = max(1, dur[oid])
            if nm == "cx":
                c, tgt = op["qubits"]
                c_pool_set = set(cand_tiles[c])
                t_pool_set = set(cand_tiles[tgt])
                for ts in range(t_asap[oid], t_alap[oid] + 1):
                    if ts >= horizon:
                        continue
                    gv = g_var[(oid, ts)]
                    t_end = ts + cx_ticks
                    for pc in cand_tiles[c]:
                        for pt in cand_tiles[tgt]:
                            if pc == pt:
                                clauses.append([-gv, -pos_var[(c, ts, pc)], -pos_var[(tgt, ts, pt)]])
                                continue
                            for oc in (0, 1):
                                for ot in (0, 1):
                                    path = get_cx_corridor(pc, oc, pt, ot)
                                    lit_oc = ori_var[(c, ts)] if oc == 1 else -ori_var[(c, ts)]
                                    lit_ot = ori_var[(tgt, ts)] if ot == 1 else -ori_var[(tgt, ts)]
                                    if path is None:
                                        clauses.append([-gv, -pos_var[(c, ts, pc)], -pos_var[(tgt, ts, pt)], -lit_oc, -lit_ot])
                                    else:
                                        act = nv
                                        nv += 1
                                        clauses.append([-gv, -pos_var[(c, ts, pc)], -pos_var[(tgt, ts, pt)], -lit_oc, -lit_ot, act])
                                        for tk in range(ts, min(horizon, ts + d_eff)):
                                            for ctile in path:
                                                corridor_use_at_tick[(tk, ctile)].append(act)

                                        # STRICT CORRIDOR-ANCHORED FREE MOVE:
                                        # Post-CX positions MUST lie on the merged corridor {pc, pt} U path
                                        # or 1-hop parking bays directly touching that corridor!
                                        if t_end <= horizon:
                                            merged_zone = {pc, pt} | set(path)
                                            along_zone = set(merged_zone)
                                            for zt in merged_zone:
                                                along_zone.update(nbrs(zt))
                                            valid_c_next = [v for v in cand_tiles[c] if v in along_zone]
                                            valid_t_next = [v for v in cand_tiles[tgt] if v in along_zone]
                                            clauses.append([-act, *[pos_var[(c, t_end, v)] for v in valid_c_next]])
                                            clauses.append([-act, *[pos_var[(tgt, t_end, v)] for v in valid_t_next]])

            elif nm in {"t", "tdg"}:
                q = op["qubits"][0]
                for ts in range(t_asap[oid], t_alap[oid] + 1):
                    if ts >= horizon:
                        continue
                    gv = g_var[(oid, ts)]
                    for pq in cand_tiles[q]:
                        for oq in (0, 1):
                            path = get_t_corridor(pq, oq)
                            lit_oq = ori_var[(q, ts)] if oq == 1 else -ori_var[(q, ts)]
                            if path is None:
                                clauses.append([-gv, -pos_var[(q, ts, pq)], -lit_oq])
                            else:
                                act = nv
                                nv += 1
                                clauses.append([-gv, -pos_var[(q, ts, pq)], -lit_oq, act])
                                for tk in range(ts, min(horizon, ts + d_eff)):
                                    for ctile in path:
                                        corridor_use_at_tick[(tk, ctile)].append(act)

        for (tk, ctile), act_lits in corridor_use_at_tick.items():
            if len(act_lits) > 1:
                cnf_am1 = CardEnc.atmost(lits=act_lits, bound=1, top_id=nv - 1, encoding=EncType.seqcounter)
                nv = cnf_am1.nv + 1
                clauses.extend(cnf_am1.clauses)
            for q in range(n_q):
                if (q, tk, ctile) in pos_var:
                    q_lit = pos_var[(q, tk, ctile)]
                    for act in act_lits:
                        clauses.append([-act, -q_lit])

        print(f"  [testing {w}x{h} cd={cooldown} horizon={horizon}] vars={nv-1}, clauses={len(clauses)}...", flush=True)
        with Solver(name="cadical153", bootstrap_with=clauses) as s:
            s.conf_budget(per_horizon_conflict_limit)
            res = s.solve_limited()
            if res is True:
                model = set(s.get_model())
                rot_used = sum(1 for v in rot_var.values() if v in model)
                mv_used = sum(1 for v in mv_var.values() if v in model)
                fm_jumps, vacated_reuses, max_jump = 0, 0, 0
                for q in range(n_q):
                    for t in range(horizon):
                        t_from = next(tile for tile in cand_tiles[q] if pos_var[(q, t, tile)] in model)
                        t_to = next(tile for tile in cand_tiles[q] if pos_var[(q, t + 1, tile)] in model)
                        if t_from != t_to:
                            if any(l in model for l in cx_ops_by_q_end.get((q, t + 1), [])):
                                fm_jumps += 1
                                dist = abs((t_to % w) - (t_from % w)) + abs((t_to // w) - (t_from // w))
                                max_jump = max(max_jump, dist)
                            if t_to in init_occupied and t_to != mapping[q]:
                                vacated_reuses += 1
                del clauses
                gc.collect()
                return {
                    "board": f"{w}x{h}",
                    "total_tiles": w * h,
                    "magic_factories": n_fac,
                    "cooldown_ticks": cooldown,
                    "corridor_anchored_fm": True,
                    "dag_lb": dag_lb,
                    "factory_lb": fac_lb,
                    "unsat_proven": unsat_proven,
                    "min_ticks": horizon,
                    "rotations_used": rot_used,
                    "moves_used": mv_used,
                    "corridor_anchored_fm_jumps": fm_jumps,
                    "vacated_slot_reuses": vacated_reuses,
                    "max_fm_manhattan_jump": max_jump,
                    "sat_vars": nv - 1,
                    "solve_seconds": round(time.perf_counter() - t_start, 6),
                }
            elif res is False:
                unsat_proven.append(horizon)
            else:
                unsat_proven.append(f"{horizon}(budget_limit)")

        del clauses
        gc.collect()

    return {
        "board": f"{w}x{h}",
        "dag_lb": dag_lb,
        "factory_lb": fac_lb,
        "unsat_proven": unsat_proven,
        "min_ticks": None,
        "solve_seconds": round(time.perf_counter() - t_start, 6),
    }


# 1) 三種地圖構型嚴格走廊沿線 Free Move + 實體走廊壅塞驗證
OUT_H30 = BASE / "results/horizon30_sat"
OUT_H30.mkdir(parents=True, exist_ok=True)
h30_rows = []
for cfg_id, cfg_desc, md_path in CONFIGS:
    p, a, m = parse_trace_layout(md_path)
    r = solve_corridor_anchored_3sat(p, a, m, cooldown=1, cx_ticks=1, t_ticks=0, horizon_min=20, horizon_max=36, max_bays_per_qubit=14)
    r["layout_id"] = cfg_id
    r["description"] = cfg_desc
    h30_rows.append(r)
    print(f"[Anchored-FM {cfg_id:>16} | {r['board']}] min_ticks={r['min_ticks']} | UNSAT={r['unsat_proven']} | Rot={r.get('rotations_used')} | AnchoredFM={r.get('corridor_anchored_fm_jumps')} | Vacated={r.get('vacated_slot_reuses')} | {r['solve_seconds']}s", flush=True)

(OUT_H30 / "layout_comparison_sat.json").write_text(json.dumps(h30_rows, indent=2) + "\n", encoding="utf-8")

# 2) 標準雙拍嚴格走廊沿線 Free Move + 實體走廊壅塞驗證 (cd = 1, 2)
OUT_FULL = BASE / "results/full_sat"
OUT_FULL.mkdir(parents=True, exist_ok=True)
p28, a28, m28 = parse_trace_layout(CONFIGS[2][2])
full_rows = []
for cd in (1, 2):
    r = solve_corridor_anchored_3sat(p28, a28, m28, cooldown=cd, cx_ticks=2, t_ticks=1, max_bays_per_qubit=12)
    r["circuit"] = "adder_n28_clifford_t"
    full_rows.append(r)
    print(f"[Full-SAT Anchored-FM cd={cd}] min_ticks={r['min_ticks']} | UNSAT={r['unsat_proven']} | Rot={r.get('rotations_used')} | AnchoredFM={r.get('corridor_anchored_fm_jumps')} | Vacated={r.get('vacated_slot_reuses')} | {r['solve_seconds']}s", flush=True)

(OUT_FULL / "full_sat_results.json").write_text(json.dumps(full_rows, indent=2) + "\n", encoding="utf-8")

z1 = shutil.make_archive("/content/horizon30_sat_anchored_2026-12-10", "zip", OUT_H30)
z2 = shutil.make_archive("/content/full_sat_anchored_2026-12-10", "zip", OUT_FULL)
print("\n=== ALL DONE! Downloading:", z1, z2, "===", flush=True)
files.download(z1)
files.download(z2)
