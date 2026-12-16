"""
Test CircLS Section 5.2 (arXiv:2608.23819v2 Fig. 8) L-Turn Stabilizer Rules
on the 1-Beat 2x2 + other_ancilla bent corridor in Stim + PyMatching (d=3).

Implements CircLS's 5 rules for the bent ancilla corridor:
1. Data patches keep interior + non-seam weight-2s; seam weight-2s removed.
2. Ancilla path body filled with weight-4 plaquettes.
3. Ancilla path edges: alternating weight-2 boundary stabilizers (no shared data foot).
4. Concave inward corners: add weight-3 stabilizer iff 2 gaps from neighboring boundary stabilizer.
5. Convex outer corners: if 1 gap from neighboring boundary stabilizer (shares foot with corner w4),
   cut the corner data qubit and reduce that w4 plaquette to w3!
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Dict, List, Set, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / ".pylibs"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import pymatching
import stim
import verify_2x2_plus_other_anc_1beat as base

D = base.D
N_DATA_RC = base.N_DATA_RC
q_idx = base.q_idx
plaquette_type = base.plaquette_type
tile_qubits = base.tile_qubits


def extract_circls_bent_stabilizers(
    active_qubits: Set[int],
    edge_types: Dict[Tuple[int, int, str], str],
    corridor_qubits: Set[int],
) -> Tuple[List[Tuple[str, List[int]]], List[Tuple[str, List[int]]], Set[int]]:
    """
    Apply CircLS Section 5.2 rules:
    - Collect all weight-4 bulk plaquettes.
    - Collect candidate weight-2 boundary plaquettes and weight-3 concave-corner plaquettes.
    - Apply Convex 1 outer-corner cut on `corridor_qubits` if a corner qubit has <=2 orthogonal
      neighbors in `active_qubits` and its weight-4 plaquette's type matches the corridor's
      outer boundary or a boundary stabilizer is 1 gap away (shares a foot with the w4 plaquette).
    - Select boundary stabilizers with NO shared foot (alternating 1-gap spacing).
    """
    active = set(active_qubits)
    w4_list: List[Tuple[str, List[int]]] = []
    w2_cands: List[Tuple[str, List[int]]] = []
    w3_concave_cands: List[Tuple[str, List[int]]] = []

    def scan_plaquettes(qset: Set[int]):
        w4s, w2s, w3s = [], [], []
        for r in range(-1, N_DATA_RC):
            for c in range(-1, N_DATA_RC):
                corners = [(r, c), (r, c + 1), (r + 1, c), (r + 1, c + 1)]
                in_qs = [
                    q_idx(rr, cc)
                    for (rr, cc) in corners
                    if 0 <= rr < N_DATA_RC and 0 <= cc < N_DATA_RC and q_idx(rr, cc) in qset
                ]
                ptype = plaquette_type(r, c)
                if len(in_qs) == 4:
                    w4s.append((ptype, in_qs))
                elif len(in_qs) == 2:
                    act = [
                        (rr, cc)
                        for (rr, cc) in corners
                        if 0 <= rr < N_DATA_RC and 0 <= cc < N_DATA_RC and q_idx(rr, cc) in qset
                    ]
                    (r1, c1), (r2, c2) = act
                    if r1 == r2:
                        tr = r1 // D
                        tc1, tc2 = c1 // D, c2 // D
                        side = "top" if r < r1 else "bottom"
                        if edge_types.get((tr, tc1, side)) == edge_types.get((tr, tc2, side)) == ptype:
                            w2s.append((ptype, in_qs))
                    elif c1 == c2:
                        tc = c1 // D
                        tr1, tr2 = r1 // D, r2 // D
                        side = "left" if c < c1 else "right"
                        if edge_types.get((tr1, tc, side)) == edge_types.get((tr2, tc, side)) == ptype:
                            w2s.append((ptype, in_qs))
                elif len(in_qs) == 3:
                    miss = [
                        (rr, cc)
                        for (rr, cc) in corners
                        if not (0 <= rr < N_DATA_RC and 0 <= cc < N_DATA_RC and q_idx(rr, cc) in qset)
                    ]
                    mr, mc = miss[0]
                    h_c = c if mc == c + 1 else c + 1
                    v_r = r if mr == r + 1 else r + 1
                    h_side = "top" if mr < v_r else "bottom"
                    v_side = "left" if mc < h_c else "right"
                    e1 = edge_types.get((v_r // D, mc // D, h_side))
                    e2 = edge_types.get((mr // D, h_c // D, v_side))
                    if e1 == e2 == ptype:
                        w3s.append((ptype, in_qs))
        return w4s, w2s, w3s

    w4_list, w2_cands, w3_concave_cands = scan_plaquettes(active)

    # Select non-overlapping boundary w2s (greedy no-shared-foot, matching CircLS spacing rule)
    used_feet: Set[int] = set()
    selected_boundary: List[Tuple[str, List[int]]] = []
    for t, qs in w2_cands:
        if not (set(qs) & used_feet):
            selected_boundary.append((t, qs))
            used_feet.update(qs)

    # Convex outer corner detection on corridor_qubits:
    # A qubit q in corridor_qubits with <= 2 orthogonal neighbors in active
    cut_qubits: Set[int] = set()
    for q in sorted(corridor_qubits):
        r, c = divmod(q, N_DATA_RC)
        nbrs = 0
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            rr, cc = r + dr, c + dc
            if 0 <= rr < N_DATA_RC and 0 <= cc < N_DATA_RC and q_idx(rr, cc) in active:
                nbrs += 1
        if nbrs <= 2:
            # Check if q is NOT owned by a selected boundary stabilizer, AND its w4 plaquette
            # shares a foot with an already-selected boundary stabilizer (1-gap spacing = Convex 1!)
            if q not in used_feet:
                for t, w4qs in w4_list:
                    if q in w4qs and (set(w4qs) & used_feet):
                        cut_qubits.add(q)
                        break

    if cut_qubits:
        active -= cut_qubits
        w4_list, w2_cands, w3_concave_cands = scan_plaquettes(active)
        # Re-select boundary w2s and concave w3s on the cut-reduced set
        used_feet = set()
        selected_boundary = []
        for t, qs in w2_cands:
            if not (set(qs) & used_feet):
                selected_boundary.append((t, qs))
                used_feet.update(qs)
        for t, qs in w3_concave_cands:
            if not (set(qs) & used_feet):
                selected_boundary.append((t, qs))
                used_feet.update(qs)
    else:
        for t, qs in w3_concave_cands:
            if not (set(qs) & used_feet):
                selected_boundary.append((t, qs))
                used_feet.update(qs)

    all_checks = w4_list + selected_boundary
    x_checks = [(t, qs) for t, qs in all_checks if t == "X"]
    z_checks = [(t, qs) for t, qs in all_checks if t == "Z"]
    return x_checks, z_checks, cut_qubits


def test_bent_with_circls(
    name: str,
    q0_pos: Tuple[int, int],
    anc_origin: Tuple[int, int],
    d2_pos: Tuple[int, int],
    d2_lr: str,
    d2_tb: str,
    ext_d2_tiles: List[Tuple[int, int]],
    custom_ext_edges: Dict[Tuple[int, int, str], str],
    shots: int = 5000,
) -> Dict[str, object]:
    r0, c0 = anc_origin
    anc_tiles = [(r0, c0), (r0, c0 + 1), (r0 + 1, c0), (r0 + 1, c0 + 1)]
    q0_qs = tile_qubits(*q0_pos)
    d2_qs = tile_qubits(*d2_pos)
    anc_top_qs = tile_qubits(r0, c0) | tile_qubits(r0, c0 + 1)
    anc_bot_qs = tile_qubits(r0 + 1, c0) | tile_qubits(r0 + 1, c0 + 1)
    anc_left_qs = tile_qubits(r0, c0) | tile_qubits(r0 + 1, c0)
    anc_right_qs = tile_qubits(r0, c0 + 1) | tile_qubits(r0 + 1, c0 + 1)
    ext_d2_qs: Set[int] = set()
    for t in ext_d2_tiles:
        ext_d2_qs |= tile_qubits(*t)

    anc_start = N_DATA_RC * N_DATA_RC

    merge_edges: Dict[Tuple[int, int, str], str] = {}
    merge_edges.update(base.data_patch_edges(*q0_pos, "Z", "X"))
    merge_edges.update(base.bell_ancilla_edges(r0, c0))
    merge_edges.update(base.data_patch_edges(*d2_pos, d2_lr, d2_tb))
    for t in ext_d2_tiles:
        merge_edges.update(base.data_patch_edges(*t, "Z", "X"))
    merge_edges.update(custom_ext_edges)

    all_tiles = {q0_pos, d2_pos} | set(anc_tiles) | set(ext_d2_tiles)
    for (tr, tc) in list(all_tiles):
        if (tr, tc + 1) in all_tiles:
            merge_edges.pop((tr, tc, "right"), None)
            merge_edges.pop((tr, tc + 1, "left"), None)
        if (tr + 1, tc) in all_tiles:
            merge_edges.pop((tr, tc, "bottom"), None)
            merge_edges.pop((tr + 1, tc, "top"), None)

    all_active = q0_qs | d2_qs | anc_top_qs | anc_bot_qs | ext_d2_qs
    mx, mz, cuts = extract_circls_bent_stabilizers(all_active, merge_edges, ext_d2_qs)
    merge_checks = mx + mz
    ext_d2_kept = ext_d2_qs - cuts

    def build_dem(p_noise: float) -> stim.Circuit:
        circ = stim.Circuit()
        circ.append("R", sorted(q0_qs | d2_qs))
        if p_noise > 0:
            circ.append("X_ERROR", sorted(q0_qs | d2_qs), p_noise)
        circ.append("TICK")

        pre_edges = {**base.data_patch_edges(*q0_pos, "Z", "X"), **base.data_patch_edges(*d2_pos, d2_lr, d2_tb)}
        px, pz = base.extract_patch_stabilizers(q0_qs | d2_qs, pre_edges)
        pre_checks = px + pz

        prev_map: Dict[Tuple[str, Tuple[int, ...]], int] = {}
        for r_idx in range(D):
            rmap = base.append_measure_round(circ, pre_checks, anc_start, p_noise)
            nm = len(pre_checks)
            for (t, qs), rel in rmap.items():
                if r_idx == 0:
                    if t == "Z":
                        circ.append("DETECTOR", [stim.target_rec(rel)])
                else:
                    circ.append("DETECTOR", [stim.target_rec(rel), stim.target_rec(prev_map[(t, qs)] - nm)])
            prev_map = rmap

        rx_qs = sorted(anc_top_qs | ext_d2_kept)
        rz_qs = sorted(anc_bot_qs)
        circ.append("RX", rx_qs)
        circ.append("R", rz_qs)
        if p_noise > 0:
            circ.append("Z_ERROR", rx_qs, p_noise)
            circ.append("X_ERROR", rz_qs, p_noise)
        circ.append("TICK")

        for r_idx in range(D):
            rmap = base.append_measure_round(circ, merge_checks, anc_start, p_noise)
            nm = len(merge_checks)
            for (t, qs), rel in rmap.items():
                if r_idx == 0:
                    if (t, qs) in prev_map:
                        circ.append("DETECTOR", [stim.target_rec(rel), stim.target_rec(prev_map[(t, qs)] - nm)])
                    else:
                        qset = set(qs)
                        if qset <= (anc_top_qs | ext_d2_kept) and t == "X":
                            circ.append("DETECTOR", [stim.target_rec(rel)])
                        elif qset <= anc_bot_qs and t == "Z":
                            circ.append("DETECTOR", [stim.target_rec(rel)])
                else:
                    circ.append("DETECTOR", [stim.target_rec(rel), stim.target_rec(prev_map[(t, qs)] - nm)])
            prev_map = rmap

        mz_qs = sorted(anc_left_qs)
        mx_qs = sorted(anc_right_qs | ext_d2_kept)
        if p_noise > 0:
            circ.append("X_ERROR", mz_qs, p_noise)
            circ.append("Z_ERROR", mx_qs, p_noise)
        circ.append("M", mz_qs)
        circ.append("MX", mx_qs)
        n_anc_m = len(mz_qs) + len(mx_qs)

        post_prev: Dict[Tuple[str, Tuple[int, ...]], int] = {}
        for (t, qs), rel in prev_map.items():
            if set(qs) <= (q0_qs | d2_qs):
                post_prev[(t, qs)] = rel - n_anc_m
        for _ in range(D):
            rmap = base.append_measure_round(circ, pre_checks, anc_start, p_noise)
            nm = len(pre_checks)
            for (t, qs), rel in rmap.items():
                if (t, qs) in post_prev:
                    circ.append("DETECTOR", [stim.target_rec(rel), stim.target_rec(post_prev[(t, qs)] - nm)])
            post_prev = rmap

        final_qs = sorted(q0_qs | d2_qs)
        if p_noise > 0:
            circ.append("X_ERROR", final_qs, p_noise)
        circ.append("M", final_qs)
        nf = len(final_qs)
        frec = {q: -(nf - i) for i, q in enumerate(final_qs)}
        for (t, qs), rel in post_prev.items():
            if t == "Z":
                circ.append("DETECTOR", [stim.target_rec(frec[q]) for q in qs] + [stim.target_rec(rel - nf)])
        d2_zl = [q_idx(d2_pos[0] * D + dr, d2_pos[1] * D) for dr in range(D)] if d2_lr == "X" else [q_idx(d2_pos[0] * D, d2_pos[1] * D + dc) for dc in range(D)]
        circ.append("OBSERVABLE_INCLUDE", [stim.target_rec(frec[q]) for q in d2_zl], 0)
        return circ

    res: Dict[str, object] = {"name": name, "cut_qubits": sorted(cuts)}
    try:
        _ = build_dem(0.0).detector_error_model(decompose_errors=True)
    except Exception as e:
        res["dem_status"] = f"DEM_FAIL: {str(e).splitlines()[0]}"
        return res

    c_noisy = build_dem(0.001)
    dem = c_noisy.detector_error_model(decompose_errors=True)
    res["dem_status"] = "DEM_OK"
    errs = c_noisy.shortest_graphlike_error()
    res["graphlike_distance"] = len(errs)
    res["err_coords"] = [
        [divmod(int(t.gate_target.value), N_DATA_RC) for t in e.circuit_error_locations[0].flipped_pauli_product if int(t.gate_target.value) < N_DATA_RC * N_DATA_RC]
        for e in errs
    ]
    matcher = pymatching.Matching.from_detector_error_model(dem)
    dets, obs = c_noisy.compile_detector_sampler(seed=42).sample(shots=shots, separate_observables=True)
    res["ler"] = float(np.mean(np.any(matcher.decode_batch(dets) != obs, axis=1)))

    # Func-SAT Bell entanglement check (D2=|+>, Q0=|0>)
    fc = stim.Circuit()
    fc.append("R", sorted(q0_qs))
    fc.append("RX", sorted(d2_qs))
    pre_edges = {**base.data_patch_edges(*q0_pos, "Z", "X"), **base.data_patch_edges(*d2_pos, d2_lr, d2_tb)}
    px, pz = base.extract_patch_stabilizers(q0_qs | d2_qs, pre_edges)
    base.append_measure_round(fc, px + pz, anc_start, 0.0)
    fc.append("RX", sorted(anc_top_qs | ext_d2_kept))
    fc.append("R", sorted(anc_bot_qs))
    base.append_measure_round(fc, merge_checks, anc_start, 0.0)
    fc.append("M", sorted(anc_left_qs))
    fc.append("MX", sorted(anc_right_qs | ext_d2_kept))
    sim = stim.TableauSimulator()
    sim.do(fc)
    q0_zl = [q_idx(q0_pos[0] * D + D - 1, q0_pos[1] * D + dc) for dc in range(D)]
    q0_xl = [q_idx(q0_pos[0] * D + dr, q0_pos[1] * D) for dr in range(D)]
    d2_zl_f = [q_idx(d2_pos[0] * D + dr, d2_pos[1] * D) for dr in range(D)] if d2_lr == "X" else [q_idx(d2_pos[0] * D, d2_pos[1] * D + dc) for dc in range(D)]
    d2_xl_f = [q_idx(d2_pos[0] * D, d2_pos[1] * D + dc) for dc in range(D)] if d2_lr == "X" else [q_idx(d2_pos[0] * D + dr, d2_pos[1] * D) for dr in range(D)]
    p_zz = stim.PauliString(anc_start + 10)
    for q in q0_zl + d2_zl_f:
        p_zz[q] = "Z"
    p_xx = stim.PauliString(anc_start + 10)
    for q in q0_xl + d2_xl_f:
        p_xx[q] = "X"
    zz = sim.peek_observable_expectation(p_zz)
    xx = sim.peek_observable_expectation(p_xx)
    res["func_sat"] = f"BELL_OK (ZZ={zz}, XX={xx})" if abs(zz) == 1 and abs(xx) == 1 else f"FUNC_FAIL (ZZ={zz}, XX={xx})"
    return res


def main() -> None:
    cases = [
        (
            "Q_mark_immediate_left_(2,2)(2,1)->(2,0)_lrX",
            (4, 0), (3, 1), (2, 0), "X", "Z", [(2, 2), (2, 1)],
            {(2, 2, "top"): "X", (2, 2, "right"): "X", (2, 1, "top"): "X", (2, 1, "bottom"): "Z"},
        ),
        (
            "Q_mark_immediate_right_(2,2)(2,3)->(2,4)_lrX",
            (4, 0), (3, 1), (2, 4), "X", "Z", [(2, 2), (2, 3)],
            {(2, 2, "top"): "X", (2, 2, "left"): "X", (2, 3, "top"): "X", (2, 3, "bottom"): "X"},
        ),
        (
            "Yellow_right_up_(2,2)(1,2)->(1,3)_lrX",
            (4, 0), (3, 1), (1, 3), "X", "Z", [(2, 2), (1, 2)],
            {(1, 2, "top"): "X", (1, 2, "left"): "X"},
        ),
        (
            "Yellow_left_up_(2,2)(1,2)->(1,1)_lrX",
            (4, 0), (3, 1), (1, 1), "X", "Z", [(2, 2), (1, 2)],
            {(1, 2, "top"): "X", (1, 2, "right"): "X"},
        ),
    ]
    for c in cases:
        print(json.dumps(test_bent_with_circls(*c), ensure_ascii=False))


if __name__ == "__main__":
    main()
