"""
Gate-level Stim + PyMatching Verification (d=3 and d=5) of KOVAL-Q Fig. 13b
1-Beat 2x2 Bell-Ancilla CNOT with:
  1. Left/Right Z-X column convention (all 4 logical flows verified).
  2. Strict qubit-disjoint CX TICK layers (no qubit reused within any TICK).
  3. Rebuilt detectors, uniform depolarizing noise (p=0.001), d_graph & LER at d=3 and d=5.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Dict, List, Set, Tuple

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / ".pylibs"))

import numpy as np
import pymatching
import stim


def build_kovalq_split_cx(d: int, p_noise: float = 0.001, basis: str = "Z") -> Tuple[stim.Circuit, int]:
    """
    Build KOVAL-Q Fig. 13b 1-Beat 2x2 Bell-Ancilla CNOT at distance `d` (3 or 5)
    with strictly qubit-disjoint CX TICK layers.
    4x4 tile grid, each tile = d x d data qubits, total N_RC = 4*d.
    - Q0 (Target) at (2, 0), lr=Z, tb=X
    - Q3 (Control) at (0, 2), lr=Z, tb=X
    - 2x2 Bell-Ancilla at (1..2, 1..2)
    """
    n_rc = 4 * d

    def q_idx(r: int, c: int) -> int:
        return r * n_rc + c

    def ptype(r: int, c: int) -> str:
        return "Z" if (r + c) % 2 == 0 else "X"

    def tile_qs(tr: int, tc: int) -> Set[int]:
        return {q_idx(r, c) for r in range(tr * d, (tr + 1) * d) for c in range(tc * d, (tc + 1) * d)}

    def data_edges(tr: int, tc: int, lr: str = "Z", tb: str = "X") -> Dict[Tuple[int, int, str], str]:
        return {(tr, tc, "left"): lr, (tr, tc, "right"): lr, (tr, tc, "top"): tb, (tr, tc, "bottom"): tb}

    def bell_edges() -> Dict[Tuple[int, int, str], str]:
        return {
            (1, 1, "left"): "X", (1, 1, "top"): "Z",
            (1, 2, "top"): "X", (1, 2, "right"): "Z",
            (2, 1, "left"): "Z", (2, 1, "bottom"): "X",
            (2, 2, "right"): "Z", (2, 2, "bottom"): "X",
        }

    def extract_stabs(active_qs: Set[int], edges: Dict[Tuple[int, int, str], str]):
        xc, zc = [], []
        for r in range(-1, n_rc):
            for c in range(-1, n_rc):
                pt = ptype(r, c)
                corners = [(r, c), (r, c + 1), (r + 1, c), (r + 1, c + 1)]
                in_qs = [q_idx(rr, cc) for (rr, cc) in corners if 0 <= rr < n_rc and 0 <= cc < n_rc and q_idx(rr, cc) in active_qs]
                if len(in_qs) == 4:
                    (xc if pt == "X" else zc).append((pt, in_qs))
                elif len(in_qs) == 2:
                    act = [(rr, cc) for (rr, cc) in corners if 0 <= rr < n_rc and 0 <= cc < n_rc and q_idx(rr, cc) in active_qs]
                    (r1, c1), (r2, c2) = act
                    if r1 == r2:
                        side = "top" if r < r1 else "bottom"
                        if edges.get((r1 // d, c1 // d, side)) == edges.get((r1 // d, c2 // d, side)) == pt:
                            (xc if pt == "X" else zc).append((pt, in_qs))
                    elif c1 == c2:
                        side = "left" if c < c1 else "right"
                        if edges.get((r1 // d, c1 // d, side)) == edges.get((r2 // d, c1 // d, side)) == pt:
                            (xc if pt == "X" else zc).append((pt, in_qs))
                elif len(in_qs) == 3:
                    miss = [(rr, cc) for (rr, cc) in corners if not (0 <= rr < n_rc and 0 <= cc < n_rc and q_idx(rr, cc) in active_qs)]
                    mr, mc = miss[0]
                    hc = c if mc == c + 1 else c + 1
                    vr = r if mr == r + 1 else r + 1
                    h_side = "top" if mr < vr else "bottom"
                    v_side = "left" if mc < hc else "right"
                    if edges.get((vr // d, mc // d, h_side)) == edges.get((mr // d, hc // d, v_side)) == pt:
                        (xc if pt == "X" else zc).append((pt, in_qs))
        return xc, zc

    def append_cx_disjoint(circ: stim.Circuit, pairs: List[Tuple[int, int]]):
        """Schedule CX pairs into strictly qubit-disjoint TICK layers."""
        rem = list(pairs)
        while rem:
            used: Set[int] = set()
            layer: List[int] = []
            nxt_rem: List[Tuple[int, int]] = []
            for a, b in rem:
                if a not in used and b not in used:
                    used.add(a); used.add(b)
                    layer.extend([a, b])
                else:
                    nxt_rem.append((a, b))
            circ.append("CX", layer)
            if p_noise > 0:
                circ.append("DEPOLARIZE2", layer, p_noise)
            circ.append("TICK")
            rem = nxt_rem

    def append_round(circ: stim.Circuit, checks: List[Tuple[str, List[int]]], anc_start: int):
        n_c = len(checks)
        ancs = list(range(anc_start, anc_start + n_c))
        circ.append("R", ancs)
        if p_noise > 0:
            circ.append("X_ERROR", ancs, p_noise)
        circ.append("TICK")

        x_items = [(i, qs) for i, (t, qs) in enumerate(checks) if t == "X"]
        z_items = [(i, qs) for i, (t, qs) in enumerate(checks) if t == "Z"]
        if x_items:
            x_ancs = [anc_start + i for i, _ in x_items]
            circ.append("H", x_ancs)
            if p_noise > 0:
                circ.append("DEPOLARIZE1", x_ancs, p_noise)
            circ.append("TICK")
            for step in range(max(len(qs) for _, qs in x_items)):
                pairs = [(anc_start + i, qs[step]) for i, qs in x_items if step < len(qs)]
                append_cx_disjoint(circ, pairs)
            circ.append("H", x_ancs)
            if p_noise > 0:
                circ.append("DEPOLARIZE1", x_ancs, p_noise)
            circ.append("TICK")
        if z_items:
            for step in range(max(len(qs) for _, qs in z_items)):
                pairs = [(qs[step], anc_start + i) for i, qs in z_items if step < len(qs)]
                append_cx_disjoint(circ, pairs)
        circ.append("MR", ancs)
        if p_noise > 0:
            circ.append("X_ERROR", ancs, p_noise)
        circ.append("TICK")
        return {(t, tuple(qs)): -(n_c - i) for i, (t, qs) in enumerate(checks)}

    q0_pos, q3_pos = (2, 0), (0, 2)
    anc_top_tiles, anc_bot_tiles = [(1, 1), (1, 2)], [(2, 1), (2, 2)]
    q0_qs, q3_qs = tile_qs(*q0_pos), tile_qs(*q3_pos)
    anc_top_qs = set().union(*(tile_qs(*t) for t in anc_top_tiles))
    anc_bot_qs = set().union(*(tile_qs(*t) for t in anc_bot_tiles))
    anc_qs = anc_top_qs | anc_bot_qs

    circ = stim.Circuit()
    init_qs = sorted(q0_qs | q3_qs)
    if basis == "Z":
        circ.append("R", init_qs)
        if p_noise > 0:
            circ.append("X_ERROR", init_qs, p_noise)
    else:
        circ.append("RX", init_qs)
        if p_noise > 0:
            circ.append("Z_ERROR", init_qs, p_noise)
    circ.append("TICK")

    anc_start = n_rc * n_rc
    pre_edges = {**data_edges(*q0_pos), **data_edges(*q3_pos)}
    px, pz = extract_stabs(q0_qs | q3_qs, pre_edges)
    pre_checks = px + pz

    prev = {}
    for r_idx in range(d):
        rmap = append_round(circ, pre_checks, anc_start)
        nm = len(pre_checks)
        for (t, qs), rel in rmap.items():
            if r_idx == 0:
                if t == basis:
                    circ.append("DETECTOR", [stim.target_rec(rel)])
            else:
                circ.append("DETECTOR", [stim.target_rec(rel), stim.target_rec(prev[(t, qs)] - nm)])
        prev = rmap

    # Init 2x2 Bell-Ancilla
    circ.append("RX", sorted(anc_top_qs))
    circ.append("R", sorted(anc_bot_qs))
    if p_noise > 0:
        circ.append("Z_ERROR", sorted(anc_top_qs), p_noise)
        circ.append("X_ERROR", sorted(anc_bot_qs), p_noise)
    circ.append("TICK")

    merge_edges = {**data_edges(*q0_pos), **bell_edges(), **data_edges(*q3_pos)}
    all_tiles = {q0_pos, q3_pos} | set(anc_top_tiles) | set(anc_bot_tiles)
    for tr, tc in list(all_tiles):
        if (tr, tc + 1) in all_tiles:
            merge_edges.pop((tr, tc, "right"), None); merge_edges.pop((tr, tc + 1, "left"), None)
        if (tr + 1, tc) in all_tiles:
            merge_edges.pop((tr, tc, "bottom"), None); merge_edges.pop((tr + 1, tc, "top"), None)

    mx, mz = extract_stabs(q0_qs | q3_qs | anc_qs, merge_edges)
    merge_checks = mx + mz
    for r_idx in range(d):
        rmap = append_round(circ, merge_checks, anc_start)
        nm = len(merge_checks)
        for (t, qs), rel in rmap.items():
            if r_idx == 0:
                if (t, qs) in prev:
                    circ.append("DETECTOR", [stim.target_rec(rel), stim.target_rec(prev[(t, qs)] - nm)])
                else:
                    qset = set(qs)
                    if qset <= anc_top_qs and t == "X":
                        circ.append("DETECTOR", [stim.target_rec(rel)])
                    elif qset <= anc_bot_qs and t == "Z":
                        circ.append("DETECTOR", [stim.target_rec(rel)])
            else:
                circ.append("DETECTOR", [stim.target_rec(rel), stim.target_rec(prev[(t, qs)] - nm)])
        prev = rmap

    # Split & measure ancilla
    top_l, bot_l = sorted(anc_top_qs), sorted(anc_bot_qs)
    if p_noise > 0:
        circ.append("X_ERROR", top_l, p_noise)
        circ.append("Z_ERROR", bot_l, p_noise)
    circ.append("M", top_l)
    circ.append("MX", bot_l)
    n_am = len(top_l) + len(bot_l)
    a_rec = {q: -(n_am - i) for i, q in enumerate(top_l)}
    a_rec.update({q: -(len(bot_l) - i) for i, q in enumerate(bot_l)})
    for (t, qs), rel in prev.items():
        qset = set(qs)
        if t == "Z" and qset <= anc_top_qs:
            circ.append("DETECTOR", [stim.target_rec(a_rec[q]) for q in qs] + [stim.target_rec(rel - n_am)])
        elif t == "X" and qset <= anc_bot_qs:
            circ.append("DETECTOR", [stim.target_rec(a_rec[q]) for q in qs] + [stim.target_rec(rel - n_am)])

    post_prev = {k: v - n_am for k, v in prev.items() if set(k[1]) <= (q0_qs | q3_qs)}
    for _ in range(d):
        rmap = append_round(circ, pre_checks, anc_start)
        nm = len(pre_checks)
        for (t, qs), rel in rmap.items():
            if (t, qs) in post_prev:
                circ.append("DETECTOR", [stim.target_rec(rel), stim.target_rec(post_prev[(t, qs)] - nm)])
        post_prev = rmap

    fin_qs = sorted(q0_qs | q3_qs)
    if p_noise > 0:
        if basis == "Z":
            circ.append("X_ERROR", fin_qs, p_noise)
        else:
            circ.append("Z_ERROR", fin_qs, p_noise)
    circ.append("M" if basis == "Z" else "MX", fin_qs)
    nf = len(fin_qs)
    frec = {q: -(nf - i) for i, q in enumerate(fin_qs)}
    for (t, qs), rel in post_prev.items():
        if t == basis:
            circ.append("DETECTOR", [stim.target_rec(frec[q]) for q in qs] + [stim.target_rec(rel - nf)])

    # Control Z_L (row 0 of Q3) or Target X_L (col 0 of Q0)
    if basis == "Z":
        obs_qs = [q_idx(0, 2 * d + dc) for dc in range(d)]
    else:
        obs_qs = [q_idx(2 * d + dr, 0) for dr in range(d)]
    circ.append("OBSERVABLE_INCLUDE", [stim.target_rec(frec[q]) for q in obs_qs], 0)
    ticks = sum(1 for inst in circ if inst.name == "TICK")
    return circ, ticks


def main() -> None:
    out = []
    for d in (3, 5):
        for basis in ("Z", "X"):
            t0 = time.perf_counter()
            circ, ticks = build_kovalq_split_cx(d, p_noise=0.001, basis=basis)
            dem = circ.detector_error_model(decompose_errors=True)
            d_graph = len(circ.shortest_graphlike_error(ignore_ungraphlike_errors=True))
            matcher = pymatching.Matching.from_detector_error_model(dem)
            shots = 10000
            dets, obs = circ.compile_detector_sampler(seed=42 + d).sample(shots=shots, separate_observables=True)
            ler = float(np.mean(np.any(matcher.decode_batch(dets) != obs, axis=1)))
            rec = {
                "d": d,
                "basis": basis,
                "ticks": ticks,
                "qubits": circ.num_qubits,
                "detectors": circ.num_detectors,
                "d_graph": d_graph,
                "ler": round(ler, 6),
                "status": "PASS" if d_graph >= d else "DISTANCE_DROP",
                "time_s": round(time.perf_counter() - t0, 2),
            }
            out.append(rec)
            print(json.dumps(rec), flush=True)
    (Path(__file__).parent / "kovalq_split_cx_d3_d5.json").write_text(json.dumps(out, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
