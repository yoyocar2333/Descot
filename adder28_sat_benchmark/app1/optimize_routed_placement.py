"""
Hybrid Surrogate-Guided Tabu-SA + AutoBraid Spectral Init + LNS Routed Placement Optimizer
with complete Leave-One-Out A/B Ablation Matrix.

Evaluates exact rollouts using the frozen 2-step lookahead scheduler (`decay_c`) ranked by:
  (Idl/Par [excluding rot_center_tiles], T_heur, rot_penalty_decay)
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
import time
from collections import defaultdict, deque
from dataclasses import replace
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Set, Tuple

import numpy as np

BENCH = Path(__file__).resolve().parent
if str(BENCH) not in sys.path:
    sys.path.insert(0, str(BENCH))

from core.auditor import AuditReport
from core.qasm_dag import GateOp, parse_qasm_dag
from placements.layouts import (
    Coord,
    PlacementLayout,
    build_corridor_10x10_8668,
    build_cross_island_8_25,
)
import heuristic_upper_bound as hub


def apply_mapping_to_layout(layout: PlacementLayout, q_to_slot: Dict[int, Coord]) -> PlacementLayout:
    """Return a new PlacementLayout with qubits permuted onto slots `q_to_slot`."""
    slot_meta: Dict[Coord, Tuple[str, Tuple[Coord, ...]]] = {}
    for q, pos in layout.qubit_pos.items():
        slot_meta[pos] = (layout.qubit_role[q], layout.rot_tiles[q])

    new_qpos = dict(q_to_slot)
    new_pos_to_q = {pos: q for q, pos in new_qpos.items()}
    new_role = {q: slot_meta[pos][0] for q, pos in new_qpos.items()}
    new_rot = {q: slot_meta[pos][1] for q, pos in new_qpos.items()}
    new_init_ori = {q: (pos[0] + pos[1]) % 2 for q, pos in new_qpos.items()}
    return replace(
        layout,
        qubit_pos=new_qpos,
        pos_to_qubit=new_pos_to_q,
        qubit_role=new_role,
        rot_tiles=new_rot,
        init_ori=new_init_ori,
    )


def precompute_topology(layout: PlacementLayout) -> Dict:
    """Precompute O(1) slot-to-slot BFS distance, Bell-zone proximity, T-factory dist, and single-edge slots."""
    slots = sorted(layout.qubit_pos.values())
    walkable = set(layout.corridor_tiles) | set(layout.rot_center_tiles)
    port_set = set(layout.factory_ports)

    # 1. BFS distance between all 28x28 slot pairs through walkable tiles
    dist_mat: Dict[Tuple[Coord, Coord], int] = {}
    for s in slots:
        q: deque[Tuple[Coord, int]] = deque([(s, 0)])
        vis = {s}
        while q:
            cur, d = q.popleft()
            for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                nb = (cur[0] + dr, cur[1] + dc)
                if nb in slot_meta_set(slots) and nb != s:
                    if (s, nb) not in dist_mat or d + 1 < dist_mat[(s, nb)]:
                        dist_mat[(s, nb)] = d + 1
                if nb in walkable and nb not in vis:
                    vis.add(nb)
                    q.append((nb, d + 1))
        for t in slots:
            if (s, t) not in dist_mat:
                dist_mat[(s, t)] = abs(s[0] - t[0]) + abs(s[1] - t[1]) if s != t else 0

    # 2. 2x2 Bell-zone centers (all 2x2 blocks fully inside corridor_tiles)
    bell_centers: List[Tuple[float, float]] = []
    for r in range(layout.rows - 1):
        for c in range(layout.cols - 1):
            blk = ((r, c), (r + 1, c), (r, c + 1), (r + 1, c + 1))
            if all(b in layout.corridor_tiles for b in blk):
                bell_centers.append((r + 0.5, c + 0.5))

    bell_dist: Dict[Coord, float] = {}
    for s in slots:
        if bell_centers:
            bell_dist[s] = min(abs(s[0] - br) + abs(s[1] - bc) for br, bc in bell_centers)
        else:
            bell_dist[s] = 10.0

    # 3. Distance to nearest T-factory port
    t_dist: Dict[Coord, int] = {}
    for s in slots:
        q = deque([(s, 0)])
        vis = {s}
        best_td = layout.rows + layout.cols
        while q:
            cur, d = q.popleft()
            if cur in port_set:
                best_td = min(best_td, d)
                break
            for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                nb = (cur[0] + dr, cur[1] + dc)
                if nb in port_set:
                    best_td = min(best_td, d + 1)
                    break
                if nb in walkable and nb not in vis:
                    vis.add(nb)
                    q.append((nb, d + 1))
        t_dist[s] = best_td

    # 4. Single-edge slots (only 1 adjacent corridor tile -> needs rotation when switching X<->Z)
    single_edge_slots: Set[Coord] = set()
    for s in slots:
        adj_c = sum(1 for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)) if (s[0] + dr, s[1] + dc) in layout.corridor_tiles)
        if adj_c <= 1:
            single_edge_slots.add(s)

    # 5. Island / zone grouping per slot (quadrant or 5x5 island)
    slot_zone: Dict[Coord, int] = {}
    for s in slots:
        zr = 0 if s[0] < layout.rows // 2 else 1
        zc = 0 if s[1] < layout.cols // 2 else 1
        slot_zone[s] = zr * 2 + zc

    return {
        "slots": slots,
        "dist_mat": dist_mat,
        "bell_dist": bell_dist,
        "t_dist": t_dist,
        "single_edge_slots": single_edge_slots,
        "double_edge_slots": [s for s in slots if s not in single_edge_slots],
        "slot_zone": slot_zone,
    }


def slot_meta_set(slots: List[Coord]) -> Set[Coord]:
    return set(slots)


def analyze_circuit(ops: List[GateOp], n_qubits: int, decay: float = 0.94) -> Dict:
    """Extract decay-weighted CX interaction pairs, rotation switch demand, and T demand."""
    pair_w: Dict[Tuple[int, int], float] = defaultdict(float)
    q_deg: Dict[int, float] = defaultdict(float)
    t_demand: Dict[int, float] = defaultdict(float)
    q_reqs: Dict[int, List[Tuple[str, int]]] = defaultdict(list)
    q_h_par: Dict[int, int] = defaultdict(int)
    layer_pairs: Dict[int, List[Tuple[int, int]]] = defaultdict(list)

    for op in ops:
        w = decay ** op.asap
        if op.name == "h":
            q_h_par[op.qubits[0]] ^= 1
        elif op.name == "cx":
            u, v = op.qubits
            key = (min(u, v), max(u, v))
            pair_w[key] += w
            q_deg[u] += w
            q_deg[v] += w
            layer_pairs[op.asap].append(key)
            q_reqs[u].append(("X" if q_h_par[u] == 0 else "Z", op.asap))
            q_reqs[v].append(("Z" if q_h_par[v] == 0 else "X", op.asap))
        elif op.name in ("t", "tdg", "s", "sdg"):
            q = op.qubits[0]
            t_demand[q] += w
            q_reqs[q].append(("X" if q_h_par[q] == 0 else "Z", op.asap))

    rot_demand: Dict[int, float] = {q: 0.0 for q in range(n_qubits)}
    for q, reqs in q_reqs.items():
        for i in range(1, len(reqs)):
            if reqs[i][0] != reqs[i - 1][0]:
                gap = max(1, reqs[i][1] - reqs[i - 1][1])
                rot_demand[q] += 1.0 + (2.0 / gap if gap <= 3 else 0.0)

    return {
        "pair_w": dict(pair_w),
        "q_deg": dict(q_deg),
        "t_demand": dict(t_demand),
        "rot_demand": rot_demand,
        "layer_pairs": dict(layer_pairs),
    }


def spectral_cluster_and_assign(
    n_qubits: int,
    topo: Dict,
    feats: Dict,
) -> Dict[int, Coord]:
    """AutoBraid-inspired Fiedler spectral ordering + zone/role-aware slot assignment."""
    A = np.zeros((n_qubits, n_qubits), dtype=float)
    for (u, v), w in feats["pair_w"].items():
        A[u, v] = w
        A[v, u] = w
    # Small regularization so disconnected components stay connected
    A += 1e-4 * (1.0 - np.eye(n_qubits))
    D = np.diag(A.sum(axis=1))
    L = D - A
    _, eigvecs = np.linalg.eigh(L)
    fiedler = eigvecs[:, 1]
    v3 = eigvecs[:, 2] if n_qubits > 2 else fiedler

    # Sort qubits by Fiedler vector -> split into 4 zones matching the 4 layout quadrants
    q_order = sorted(range(n_qubits), key=lambda q: (fiedler[q], v3[q]))
    slots_by_zone: Dict[int, List[Coord]] = defaultdict(list)
    for s in topo["slots"]:
        slots_by_zone[topo["slot_zone"][s]].append(s)

    zones = sorted(slots_by_zone.keys())
    # Order zones in snake order (0, 1, 3, 2) for Fiedler continuity
    if len(zones) == 4:
        zones = [0, 1, 3, 2]

    q_to_slot: Dict[int, Coord] = {}
    idx = 0
    for z in zones:
        z_slots = slots_by_zone[z]
        chunk = q_order[idx : idx + len(z_slots)]
        idx += len(z_slots)
        # Role assignment within zone:
        # Lowest rot_demand -> single_edge_slots; highest t_demand -> closest to factory
        s_single = [s for s in z_slots if s in topo["single_edge_slots"]]
        s_double = [s for s in z_slots if s not in topo["single_edge_slots"]]
        s_double.sort(key=lambda s: topo["t_dist"][s])

        chunk_by_rot = sorted(chunk, key=lambda q: feats["rot_demand"].get(q, 0.0))
        for q, s in zip(chunk_by_rot[: len(s_single)], s_single):
            q_to_slot[q] = s
        rem_q = sorted(chunk_by_rot[len(s_single) :], key=lambda q: -feats["t_demand"].get(q, 0.0))
        for q, s in zip(rem_q, s_double):
            q_to_slot[q] = s

    return q_to_slot


def eval_surrogate(q_to_slot: Dict[int, Coord], topo: Dict, feats: Dict) -> float:
    """Fast surrogate cost combining decay distance, single-edge rotation risk, Bell proximity, congestion, T-dist."""
    dist_mat = topo["dist_mat"]
    bell_dist = topo["bell_dist"]
    t_dist = topo["t_dist"]
    single_slots = topo["single_edge_slots"]
    slot_zone = topo["slot_zone"]

    c_dist = 0.0
    c_bell = 0.0
    for (u, v), w in feats["pair_w"].items():
        su, sv = q_to_slot[u], q_to_slot[v]
        c_dist += w * dist_mat[(su, sv)]
        c_bell += w * (bell_dist[su] + bell_dist[sv])

    c_rot = 0.0
    zone_rot: Dict[int, float] = defaultdict(float)
    for q, s in q_to_slot.items():
        if s in single_slots:
            rd = feats["rot_demand"].get(q, 0.0)
            c_rot += rd
            zone_rot[slot_zone[s]] += rd
    # Penalize two high-rot qubits sharing same island center
    c_rot += 0.5 * sum(v * v for v in zone_rot.values())

    # Congestion proxy: penalize high-load ASAP layers crossing same zones
    c_cong = 0.0
    for _, pairs in feats["layer_pairs"].items():
        if len(pairs) <= 1:
            continue
        z_load: Dict[int, int] = defaultdict(int)
        for u, v in pairs:
            z_load[slot_zone[q_to_slot[u]]] += 1
            z_load[slot_zone[q_to_slot[v]]] += 1
        c_cong += sum(max(0, l - 2) ** 2 for l in z_load.values())

    c_t = sum(w * t_dist[q_to_slot[q]] for q, w in feats["t_demand"].items())
    return 1.0 * c_dist + 2.5 * c_rot + 0.35 * c_bell + 0.4 * c_cong + 0.6 * c_t


def exact_rollout(
    ops: List[GateOp],
    base_layout: PlacementLayout,
    q_to_slot: Dict[int, Coord],
    n_iters: int = 120,
    patience: int = 50,
    seed: int = 42,
) -> Tuple[Tuple[float, int, float], int, AuditReport]:
    L = apply_mapping_to_layout(base_layout, q_to_slot)
    T_h, rep = hub.solve_heuristic_upper_bound(
        ops, L, factory_mode="ports", tp_cooldown=1,
        n_iters=n_iters, seed=seed, objective="decay_c", patience=patience,
    )
    score = (rep.idle_to_par_ratio, T_h, rep.rot_penalty_decay)
    return score, T_h, rep


def run_placement_ablation_case(
    name: str,
    ops: List[GateOp],
    base_layout: PlacementLayout,
    n_qubits: int,
    topo: Dict,
    feats: Dict,
    spectral_init: bool,
    surrogate_sa: bool,
    domain_ops: bool,
    lns_polish: bool,
    sa_steps: int = 20000,
    rollout_k: int = 6,
    seed: int = 42,
) -> Dict:
    t0 = time.perf_counter()
    rng = random.Random(seed)
    slots = topo["slots"]
    q_list = list(range(n_qubits))

    # Stage 1: Initial mapping
    if spectral_init:
        pi_init = spectral_cluster_and_assign(n_qubits, topo, feats)
    else:
        pi_init = {q: base_layout.qubit_pos[q] for q in q_list}

    # Precompute pair list for operators
    sorted_pairs = sorted(feats["pair_w"].items(), key=lambda kv: -kv[1])[:40]
    pair_weights = [w for _, w in sorted_pairs]

    # Stage 2: Candidate generation via Surrogate Tabu-SA (or random perturbations if surrogate_sa=False)
    elite_pool: List[Tuple[float, Dict[int, Coord]]] = [(eval_surrogate(pi_init, topo, feats), dict(pi_init))]

    if surrogate_sa:
        curr_pi = dict(pi_init)
        curr_s = elite_pool[0][0]
        # Calibrate T0
        deltas = []
        for _ in range(150):
            qa, qb = rng.sample(q_list, 2)
            cand = dict(curr_pi)
            cand[qa], cand[qb] = cand[qb], cand[qa]
            d = eval_surrogate(cand, topo, feats) - curr_s
            if d > 0:
                deltas.append(d)
        T0 = (sum(deltas) / len(deltas)) / 0.22 if deltas else 5.0
        T = max(0.5, T0)
        tabu: deque[Tuple[int, int]] = deque(maxlen=10)
        stagnant = 0

        for step in range(sa_steps):
            # Sample move operator
            if domain_ops:
                r = rng.random()
                if r < 0.30 and sorted_pairs:
                    (qa, qb), _ = rng.choices(sorted_pairs, weights=pair_weights, k=1)[0]
                    sa = curr_pi[qa]
                    nbs = [s for s in slots if abs(s[0] - sa[0]) + abs(s[1] - sa[1]) <= 2 and s != sa]
                    if nbs:
                        target_s = rng.choice(nbs)
                        qc = next(q for q, s in curr_pi.items() if s == target_s)
                        qa, qb = qb, qc
                elif r < 0.55 and topo["single_edge_slots"] and topo["double_edge_slots"]:
                    q_s = [q for q, s in curr_pi.items() if s in topo["single_edge_slots"]]
                    q_d = [q for q, s in curr_pi.items() if s in topo["double_edge_slots"]]
                    qa = max(q_s, key=lambda q: feats["rot_demand"].get(q, 0.0) + rng.random() * 0.5)
                    qb = min(q_d, key=lambda q: feats["rot_demand"].get(q, 0.0) - rng.random() * 0.5)
                elif r < 0.75:
                    qa, qb = rng.sample(q_list, 2)
                elif r < 0.90:
                    q_hi_t = sorted(q_list, key=lambda q: -feats["t_demand"].get(q, 0.0))[:6]
                    q_lo_t = sorted(q_list, key=lambda q: feats["t_demand"].get(q, 0.0))[:8]
                    qa, qb = rng.choice(q_hi_t), rng.choice(q_lo_t)
                else:
                    qa, qb = rng.sample(q_list, 2)
            else:
                qa, qb = rng.sample(q_list, 2)

            if qa == qb:
                continue
            sig = (min(qa, qb), max(qa, qb))
            if sig in tabu:
                continue

            cand_pi = dict(curr_pi)
            cand_pi[qa], cand_pi[qb] = cand_pi[qb], cand_pi[qa]
            cand_s = eval_surrogate(cand_pi, topo, feats)
            delta = cand_s - curr_s
            if delta < 0 or rng.random() < math.exp(-delta / max(1e-6, T)):
                curr_pi, curr_s = cand_pi, cand_s
                tabu.append(sig)
                stagnant = 0
                # Insert into diverse elite pool (Hamming >= 4)
                if len(elite_pool) < 15 or cand_s < elite_pool[-1][0]:
                    if all(sum(1 for q in q_list if cand_pi[q] != ep[1][q]) >= 4 for ep in elite_pool):
                        elite_pool.append((cand_s, dict(cand_pi)))
                        elite_pool.sort(key=lambda x: x[0])
                        elite_pool = elite_pool[:15]
            else:
                stagnant += 1

            T *= 0.9992
            if stagnant > 1500:
                T = min(max(T * 4.0, 0.5), T0 * 0.3)
                tabu.clear()
                curr_pi = dict(rng.choice(elite_pool)[1])
                curr_s = eval_surrogate(curr_pi, topo, feats)
                stagnant = 0
    else:
        # No surrogate SA: generate diverse random swaps from pi_init
        for _ in range(rollout_k - 1):
            cand_pi = dict(pi_init)
            for _ in range(6):
                qa, qb = rng.sample(q_list, 2)
                cand_pi[qa], cand_pi[qb] = cand_pi[qb], cand_pi[qa]
            elite_pool.append((0.0, cand_pi))

    # Stage 3: Exact 2-step lookahead rollout on Top-K candidates ranked by Idl/Par
    best_score: Optional[Tuple[float, int, float]] = None
    best_T = 10**9
    best_rep: Optional[AuditReport] = None
    best_pi: Dict[int, Coord] = dict(pi_init)

    for _, cand_pi in elite_pool[:rollout_k]:
        sc, T_h, rep = exact_rollout(ops, base_layout, cand_pi, n_iters=120, patience=50, seed=seed)
        if best_score is None or sc < best_score:
            best_score, best_T, best_rep, best_pi = sc, T_h, rep, dict(cand_pi)

    # Optional Stage 4: LNS Hotspot Polish (targeted swaps among high-degree / high-rot / far-pair qubits)
    if lns_polish and best_score is not None:
        hot_qs = sorted(
            q_list,
            key=lambda q: -(
                feats["rot_demand"].get(q, 0.0) * (2.0 if best_pi[q] in topo["single_edge_slots"] else 0.5)
                + sum(w * topo["dist_mat"][(best_pi[q], best_pi[v if u == q else u])] for (u, v), w in sorted_pairs if u == q or v == q)
            ),
        )[:6]
        tried_lns = 0
        for i in range(len(hot_qs)):
            for j in range(i + 1, len(hot_qs)):
                if tried_lns >= 8:
                    break
                tried_lns += 1
                qa, qb = hot_qs[i], hot_qs[j]
                cand_pi = dict(best_pi)
                cand_pi[qa], cand_pi[qb] = cand_pi[qb], cand_pi[qa]
                sc, T_h, rep = exact_rollout(ops, base_layout, cand_pi, n_iters=120, patience=50, seed=seed)
                if sc < best_score:
                    best_score, best_T, best_rep, best_pi = sc, T_h, rep, cand_pi

    assert best_rep is not None
    return {
        "name": name,
        "flags": {
            "spectral_init": spectral_init,
            "surrogate_sa": surrogate_sa,
            "domain_ops": domain_ops,
            "lns_polish": lns_polish,
        },
        "Idl_Par": best_rep.idle_to_par_ratio,
        "T_heur": best_T,
        "STV": best_rep.stv,
        "1t_CX": best_rep.cnot_1tick_count,
        "2t_CX": best_rep.cnot_2tick_count,
        "Rot": best_rep.rotation_count,
        "OutRot": best_rep.outer_rot_count,
        "RotPen": best_rep.rot_penalty_decay,
        "EffPar": best_rep.avg_eff_parallelism,
        "Idle_pct": round(best_rep.avg_idle_rate * 100, 1),
        "Viol": best_rep.violations,
        "time_s": round(time.perf_counter() - t0, 2),
        "mapping": {str(q): list(best_pi[q]) for q in range(n_qubits)},
    }


def main() -> None:
    p = argparse.ArgumentParser(description="Placement A/B Ablation Optimizer")
    p.add_argument("--qasm", type=Path, default=BENCH / "adder_n28_clifford_t.qasm")
    p.add_argument("--layout", choices=["cross_island", "corridor_10x10_8668"], default="cross_island")
    p.add_argument("--apply-best", action="store_true", help="Write winning mapping to optimized_cross_island_mapping.json (when layout=cross_island)")
    args = p.parse_args()

    nq, ops = parse_qasm_dag(args.qasm, h_duration=1)
    if args.layout == "cross_island":
        base_L = build_cross_island_8_25(nq, 4, allow_outer_rot=True, use_routed_mapping=True)
    else:
        base_L = build_corridor_10x10_8668(nq, 4)

    topo = precompute_topology(base_L)
    feats = analyze_circuit(ops, nq, decay=0.94)

    # 0. Frozen baseline evaluation
    t0 = time.perf_counter()
    sc0, T0, rep0 = exact_rollout(ops, base_L, base_L.qubit_pos, n_iters=150, patience=60, seed=42)
    baseline = {
        "name": "0_Baseline_Frozen",
        "flags": {"spectral_init": False, "surrogate_sa": False, "domain_ops": False, "lns_polish": False},
        "Idl_Par": rep0.idle_to_par_ratio,
        "T_heur": T0,
        "STV": rep0.stv,
        "1t_CX": rep0.cnot_1tick_count,
        "2t_CX": rep0.cnot_2tick_count,
        "Rot": rep0.rotation_count,
        "OutRot": rep0.outer_rot_count,
        "RotPen": rep0.rot_penalty_decay,
        "EffPar": rep0.avg_eff_parallelism,
        "Idle_pct": round(rep0.avg_idle_rate * 100, 1),
        "Viol": rep0.violations,
        "time_s": round(time.perf_counter() - t0, 2),
        "mapping": {str(q): list(base_L.qubit_pos[q]) for q in range(nq)},
    }

    configs = [
        ("1_Full_AllOn", True, True, True, True),
        ("2_Ablate_NoSpectral", False, True, True, True),
        ("3_Ablate_NoSurrogate", True, False, True, True),
        ("4_Ablate_NoDomainOps", True, True, False, True),
        ("5_Ablate_NoLNS", True, True, True, False),
    ]

    results = [baseline]
    for cname, f_sp, f_su, f_do, f_ln in configs:
        res = run_placement_ablation_case(
            cname, ops, base_L, nq, topo, feats,
            spectral_init=f_sp, surrogate_sa=f_su, domain_ops=f_do, lns_polish=f_ln,
        )
        results.append(res)

    print(f"\n=== PLACEMENT A/B ABLATION ({args.qasm.name} | {base_L.name}) ===")
    print(f"{'Config':<22} {'Idl/Par':>7} {'T':>4} {'STV':>6} {'1tCX':>5} {'2tCX':>5} {'Rot':>4} {'EffPar':>6} {'Idle%':>6} {'Time':>6}")
    for r in results:
        print(
            f"{r['name']:<22} {r['Idl_Par']:>7.4f} {r['T_heur']:>4} {r['STV']:>6} "
            f"{r['1t_CX']:>5} {r['2t_CX']:>5} {r['Rot']:>4} {r['EffPar']:>6.2f} {r['Idle_pct']:>5.1f}% {r['time_s']:>5.1f}s"
        )

    out_json = BENCH / f"placement_ablation_{args.layout}_{args.qasm.stem}.json"
    out_json.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"Saved full ablation report -> {out_json}")

    if args.apply_best and args.layout == "cross_island":
        winner = min(results, key=lambda r: (r["Idl_Par"], r["T_heur"], r["RotPen"]))
        (BENCH / "optimized_cross_island_mapping.json").write_text(
            json.dumps(winner["mapping"], indent=2), encoding="utf-8"
        )
        print(f"Applied winning mapping ({winner['name']}: Idl/Par={winner['Idl_Par']}, T={winner['T_heur']}) -> optimized_cross_island_mapping.json")


if __name__ == "__main__":
    main()
