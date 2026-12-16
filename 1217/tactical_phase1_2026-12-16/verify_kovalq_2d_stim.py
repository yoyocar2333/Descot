"""
2D Surface-Code (d=3) Verification of KOVAL-Q Fig. 13a/13b 1-Beat CNOT
and Invalid Candidate / Boundary Mismatch Failure Modes in Stim + PyMatching.

Color / Boundary Convention:
- Red  = X-boundary (weight-2 X stabilizers along edge; M_ZZ when two X-boundaries merge)
- Blue = Z-boundary (weight-2 Z stabilizers along edge; M_XX when two Z-boundaries merge)

4x4 logical tile grid (each tile = d x d = 3 x 3 data qubits, total 12 x 12 = 144 data qubits):
- Fixed Q0 (Control) at tile (2, 0): r in 6..8, c in 0..2. Right edge = Z (Blue).
- Fixed 2x2 Bell-Ancilla at tiles (1..2, 1..2): r in 3..8, c in 3..8.
  6-segment boundary (clockwise):
    Left-top (1,1)   : X (Red)
    Top-left (1,1)   : Z (Blue)
    Top-right (1,2)  : X (Red)
    Right (1..2, 2)  : Z (Blue)
    Bottom (2, 1..2) : X (Red)
    Left-bottom (2,1): Z (Blue)
  Initialization:
    Top half (r in 3..5, c in 3..8)    -> |+> (RX)
    Bottom half (r in 6..8, c in 3..8) -> |0> (R)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / ".pylibs"))

import numpy as np
import pymatching
import stim


D = 3
GRID_TILES = 4
N_DATA_RC = GRID_TILES * D  # 12


def q_idx(r: int, c: int) -> int:
    return r * N_DATA_RC + c


def plaquette_type(r: int, c: int) -> str:
    """Checkerboard: (r + c) % 2 == 0 -> Z, == 1 -> X."""
    return "Z" if (r + c) % 2 == 0 else "X"


def tile_qubits(tr: int, tc: int) -> Set[int]:
    return {
        q_idx(r, c)
        for r in range(tr * D, (tr + 1) * D)
        for c in range(tc * D, (tc + 1) * D)
    }


def extract_patch_stabilizers(
    active_qubits: Set[int],
    edge_types: Dict[Tuple[int, int, str], str],
    # edge_types maps (tr, tc, side) -> "X" or "Z" for outer boundary sides of active tiles
) -> Tuple[List[Tuple[str, List[int]]], List[Tuple[str, List[int]]]]:
    """
    Build all interior weight-4 and boundary weight-2 stabilizers for a connected
    or multi-component set of tiles, given outer boundary edge types ("X" or "Z").
    Returns (x_checks, z_checks), each a list of (type, [qubit_indices]).
    """
    x_checks: List[Tuple[str, List[int]]] = []
    z_checks: List[Tuple[str, List[int]]] = []

    # Scan all possible 2x2 plaquettes in the 12x12 grid, including 1-cell border outside
    for r in range(-1, N_DATA_RC):
        for c in range(-1, N_DATA_RC):
            corners = [
                (r, c),
                (r, c + 1),
                (r + 1, c),
                (r + 1, c + 1),
            ]
            in_qs = [
                q_idx(rr, cc)
                for (rr, cc) in corners
                if 0 <= rr < N_DATA_RC and 0 <= cc < N_DATA_RC and q_idx(rr, cc) in active_qubits
            ]
            if len(in_qs) == 4:
                ptype = plaquette_type(r, c)
                if ptype == "X":
                    x_checks.append(("X", in_qs))
                else:
                    z_checks.append(("Z", in_qs))
            elif len(in_qs) == 2:
                # Boundary weight-2 plaquette. Determine which tile side it belongs to.
                ptype = plaquette_type(r, c)
                # Find the two active coordinates
                act_coords = [
                    (rr, cc)
                    for (rr, cc) in corners
                    if 0 <= rr < N_DATA_RC and 0 <= cc < N_DATA_RC and q_idx(rr, cc) in active_qubits
                ]
                (r1, c1), (r2, c2) = act_coords
                if r1 == r2:
                    # Horizontal boundary (top or bottom of a tile)
                    tr = r1 // D
                    tc1, tc2 = c1 // D, c2 // D
                    if tc1 != tc2:
                        # Straddles two tiles horizontally: only include if both tiles share the same boundary type on that side
                        pass
                    # Check if the outside is above (r < r1) or below (r + 1 > r1)
                    side = "top" if r < r1 else "bottom"
                    t1_type = edge_types.get((tr, tc1, side))
                    t2_type = edge_types.get((tr, tc2, side))
                    if t1_type == t2_type == ptype:
                        if ptype == "X":
                            x_checks.append(("X", in_qs))
                        else:
                            z_checks.append(("Z", in_qs))
                elif c1 == c2:
                    # Vertical boundary (left or right of a tile)
                    tc = c1 // D
                    tr1, tr2 = r1 // D, r2 // D
                    side = "left" if c < c1 else "right"
                    t1_type = edge_types.get((tr1, tc, side))
                    t2_type = edge_types.get((tr2, tc, side))
                    if t1_type == t2_type == ptype:
                        if ptype == "X":
                            x_checks.append(("X", in_qs))
                        else:
                            z_checks.append(("Z", in_qs))
            elif len(in_qs) == 3:
                # 270-degree concave corner: include weight-3 plaquette if both adjacent outer edges match ptype
                ptype = plaquette_type(r, c)
                miss = [
                    (rr, cc)
                    for (rr, cc) in corners
                    if not (0 <= rr < N_DATA_RC and 0 <= cc < N_DATA_RC and q_idx(rr, cc) in active_qubits)
                ]
                if len(miss) == 1:
                    mr, mc = miss[0]
                    # Adjacent active cells in the 2x2 plaquette:
                    # One shares row mr (horizontal neighbor), one shares col mc (vertical neighbor)
                    h_c = c if mc == c + 1 else c + 1
                    v_r = r if mr == r + 1 else r + 1
                    # Outer edge on the vertical-neighbor tile facing mr:
                    h_side = "top" if mr < v_r else "bottom"
                    # Outer edge on the horizontal-neighbor tile facing mc:
                    v_side = "left" if mc < h_c else "right"
                    e1 = edge_types.get((v_r // D, mc // D, h_side))
                    e2 = edge_types.get((mr // D, h_c // D, v_side))
                    if e1 == e2 == ptype:
                        if ptype == "X":
                            x_checks.append(("X", in_qs))
                        else:
                            z_checks.append(("Z", in_qs))
    return x_checks, z_checks


def append_measure_round(
    circuit: stim.Circuit,
    checks: List[Tuple[str, List[int]]],
    anc_start: int,
    p_noise: float,
) -> Dict[Tuple[str, Tuple[int, ...]], int]:
    """Measure X-stabilizers then Z-stabilizers using fresh/reset ancillas."""
    n_checks = len(checks)
    if n_checks == 0:
        return {}
    ancs = list(range(anc_start, anc_start + n_checks))
    circuit.append("R", ancs)
    if p_noise > 0:
        circuit.append("X_ERROR", ancs, p_noise)
    circuit.append("TICK")

    x_items = [(i, qs) for i, (t, qs) in enumerate(checks) if t == "X"]
    z_items = [(i, qs) for i, (t, qs) in enumerate(checks) if t == "Z"]

    # Measure all X stabilizers first
    if x_items:
        x_ancs = [anc_start + i for i, _ in x_items]
        circuit.append("H", x_ancs)
        circuit.append("TICK")
        max_wx = max(len(qs) for _, qs in x_items)
        for step in range(max_wx):
            cx_pairs: List[int] = []
            for i, qs in x_items:
                if step < len(qs):
                    cx_pairs.extend([anc_start + i, qs[step]])
            if cx_pairs:
                circuit.append("CX", cx_pairs)
                if p_noise > 0:
                    circuit.append("DEPOLARIZE2", cx_pairs, p_noise)
                circuit.append("TICK")
        circuit.append("H", x_ancs)
        circuit.append("TICK")

    # Measure all Z stabilizers second
    if z_items:
        max_wz = max(len(qs) for _, qs in z_items)
        for step in range(max_wz):
            cx_pairs = []
            for i, qs in z_items:
                if step < len(qs):
                    cx_pairs.extend([qs[step], anc_start + i])
            if cx_pairs:
                circuit.append("CX", cx_pairs)
                if p_noise > 0:
                    circuit.append("DEPOLARIZE2", cx_pairs, p_noise)
                circuit.append("TICK")

    if p_noise > 0:
        circuit.append("X_ERROR", ancs, p_noise)
    circuit.append("M", ancs)

    rec_map: Dict[Tuple[str, Tuple[int, ...]], int] = {}
    for i, (t, qs) in enumerate(checks):
        rec_map[(t, tuple(qs))] = -(n_checks - i)
    return rec_map


def bell_ancilla_edges() -> Dict[Tuple[int, int, str], str]:
    return {
        (1, 1, "left"): "X",
        (2, 1, "left"): "Z",
        (1, 1, "top"): "Z",
        (1, 2, "top"): "X",
        (1, 2, "right"): "Z",
        (2, 2, "right"): "Z",
        (2, 1, "bottom"): "X",
        (2, 2, "bottom"): "X",
    }


def data_patch_edges(tr: int, tc: int, lr_type: str = "Z", tb_type: str = "X") -> Dict[Tuple[int, int, str], str]:
    return {
        (tr, tc, "left"): lr_type,
        (tr, tc, "right"): lr_type,
        (tr, tc, "top"): tb_type,
        (tr, tc, "bottom"): tb_type,
    }


def build_kovalq_1beat_circuit(
    d2_pos: Tuple[int, int],
    d2_lr: str = "Z",
    d2_tb: str = "X",
    extra_anc_pos: Optional[Tuple[int, int]] = None,
    p_noise: float = 0.001,
    rounds_pre: int = D,
    rounds_merge: int = D,
) -> Tuple[stim.Circuit, str]:
    """
    Build a 2D d=3 Stim circuit for:
      - Q0 fixed at (2, 0) with lr="Z", tb="X", initialized in |0> (testing Z_L(Q0) propagation or X_L).
      - 2x2 Bell-Ancilla at (1..2, 1..2)
      - D2 at d2_pos with (d2_lr, d2_tb), initialized in |0>
      - Optional 1x1 extra_anc_pos bridging 2x2 to D2.
    For CNOT(Q0 -> D2):
      Z_0(in) -> Z_0(out)   (Z_0 commutes with M_XX on Q0-Anc and M_ZZ on D2-Anc!)
      Z_3(in) -> Z_0(out) * Z_3(out)
    Here we test Z_0(in) = +1 (Q0=|0>, D2=|0>), which after CNOT must preserve Z_0(out) = +1 AND Z_3(out) = +1!
    Specifically, Z_3(out) = Z_3(in) * Z_0(in) = (+1)*(+1) = +1, and if Q0 is |0> and D2 is |0>,
    both Z_0 and Z_3 are deterministic +1 at the end (no Pauli frame flip needed on Z, or tracked via M_X/M_Z)!
    Wait: in Fig. 13b, CNOT output Pauli frame is:
      X_0 -> X_0 * X^{b+c}, Z_0 -> Z_0 * Z^{a+d}  (Wait: let's check which outcome flips Z_0/Z_3!)
    In Fig. 13b:
      Q0 measures M_XX (a), Bell top measures M_Z (c), Bell bottom measures M_X (d), D2 measures M_ZZ (b).
      If Q0=|0>, D2=|0>, then Z_0(out) = Z_0(in) * Z^{a+d}? Wait: M_XX (a) anticommutes with Z_0, so Z_0(out) = (-1)^{a+d} Z_0(in) (wait: or Z_0(in) -> Z_0 * Z_3? No, CNOT maps Z_c -> Z_c, Z_t -> Z_c Z_t!).
      Let's include the exact classical Pauli-frame corrections or test Z_L(Q0) & Z_L(D2) preservation!
    """
    circuit = stim.Circuit()
    q0_pos = (2, 0)
    anc_tiles = [(1, 1), (1, 2), (2, 1), (2, 2)]

    q0_qs = tile_qubits(*q0_pos)
    d2_qs = tile_qubits(*d2_pos)
    anc_top_qs = tile_qubits(1, 1) | tile_qubits(1, 2)
    anc_bot_qs = tile_qubits(2, 1) | tile_qubits(2, 2)
    anc_qs = anc_top_qs | anc_bot_qs
    extra_qs = tile_qubits(*extra_anc_pos) if extra_anc_pos else set()

    all_data_qs = sorted(q0_qs | d2_qs | anc_qs | extra_qs)
    anc_start = N_DATA_RC * N_DATA_RC

    # 1. Pre-round: Initialize Q0 and D2 in |0> (and extra_anc if used, in |0>)
    init_z_qs = sorted(q0_qs | d2_qs | extra_qs)
    circuit.append("R", init_z_qs)
    if p_noise > 0:
        circuit.append("X_ERROR", init_z_qs, p_noise)
    circuit.append("TICK")

    # Build pre-merge edges (Q0 and D2 separate)
    pre_edges: Dict[Tuple[int, int, str], str] = {}
    pre_edges.update(data_patch_edges(*q0_pos, lr_type="Z", tb_type="X"))
    pre_edges.update(data_patch_edges(*d2_pos, lr_type=d2_lr, tb_type=d2_tb))
    pre_active = q0_qs | d2_qs
    pre_x, pre_z = extract_patch_stabilizers(pre_active, pre_edges)
    pre_checks = pre_x + pre_z

    prev_rec_map: Dict[Tuple[str, Tuple[int, ...]], int] = {}
    total_meas = 0

    for r_idx in range(rounds_pre):
        rmap = append_measure_round(circuit, pre_checks, anc_start, p_noise)
        n_m = len(pre_checks)
        for (t, qs), rel_idx in rmap.items():
            if r_idx == 0:
                if t == "Z":
                    circuit.append("DETECTOR", [stim.target_rec(rel_idx)])
            else:
                prev_rel = prev_rec_map[(t, qs)] - n_m
                circuit.append("DETECTOR", [stim.target_rec(rel_idx), stim.target_rec(prev_rel)])
        prev_rec_map = rmap
        total_meas += n_m

    # 2. Initialize 2x2 Bell-Ancilla: top half in |+>, bottom half in |0>
    circuit.append("RX", sorted(anc_top_qs))
    circuit.append("R", sorted(anc_bot_qs))
    if p_noise > 0:
        circuit.append("Z_ERROR", sorted(anc_top_qs), p_noise)
        circuit.append("X_ERROR", sorted(anc_bot_qs), p_noise)
    circuit.append("TICK")

    # 3. Merge phase (1-Beat CNOT: d rounds)
    # Remove touching edges between Q0-(2,0) & Anc-(2,1), and between Anc & D2 (or extra_anc)
    merge_edges: Dict[Tuple[int, int, str], str] = {}
    merge_edges.update(data_patch_edges(*q0_pos, lr_type="Z", tb_type="X"))
    merge_edges.update(bell_ancilla_edges())
    merge_edges.update(data_patch_edges(*d2_pos, lr_type=d2_lr, tb_type=d2_tb))
    if extra_anc_pos:
        merge_edges.update(data_patch_edges(*extra_anc_pos, lr_type=d2_lr, tb_type=d2_tb))

    all_tiles = {q0_pos, d2_pos} | set(anc_tiles)
    if extra_anc_pos:
        all_tiles.add(extra_anc_pos)

    # Delete internal touching edges so extract_patch_stabilizers merges across them
    for (tr, tc) in list(all_tiles):
        if (tr, tc + 1) in all_tiles:
            merge_edges.pop((tr, tc, "right"), None)
            merge_edges.pop((tr, tc + 1, "left"), None)
        if (tr + 1, tc) in all_tiles:
            merge_edges.pop((tr, tc, "bottom"), None)
            merge_edges.pop((tr + 1, tc, "top"), None)

    merge_active = q0_qs | d2_qs | anc_qs | extra_qs
    merge_x, merge_z = extract_patch_stabilizers(merge_active, merge_edges)
    merge_checks = merge_x + merge_z

    # Track which checks are purely inside Q0 or D2 (for time-like continuity across merge start)
    for r_idx in range(rounds_merge):
        rmap = append_measure_round(circuit, merge_checks, anc_start, p_noise)
        n_m = len(merge_checks)
        for (t, qs), rel_idx in rmap.items():
            if r_idx == 0:
                if (t, qs) in prev_rec_map:
                    prev_rel = prev_rec_map[(t, qs)] - n_m
                    circuit.append("DETECTOR", [stim.target_rec(rel_idx), stim.target_rec(prev_rel)])
                else:
                    # Check if all qubits in qs are in anc_top_qs (RX -> X det) or anc_bot_qs (R -> Z det)
                    qset = set(qs)
                    if qset <= anc_top_qs and t == "X":
                        circuit.append("DETECTOR", [stim.target_rec(rel_idx)])
                    elif qset <= anc_bot_qs and t == "Z":
                        circuit.append("DETECTOR", [stim.target_rec(rel_idx)])
            else:
                prev_rel = prev_rec_map[(t, qs)] - n_m
                circuit.append("DETECTOR", [stim.target_rec(rel_idx), stim.target_rec(prev_rel)])
        prev_rec_map = rmap
        total_meas += n_m

    # 4. Split & Measure out Ancilla:
    #    - Ancilla top half (1, 1..2): M_Z^c
    #    - Ancilla bottom half (2, 1..2): M_X^d
    if p_noise > 0:
        circuit.append("X_ERROR", sorted(anc_top_qs), p_noise)
        circuit.append("Z_ERROR", sorted(anc_bot_qs), p_noise)
    circuit.append("M", sorted(anc_top_qs))
    circuit.append("MX", sorted(anc_bot_qs))

    anc_top_list = sorted(anc_top_qs)
    anc_bot_list = sorted(anc_bot_qs)
    n_anc_meas = len(anc_top_list) + len(anc_bot_list)
    anc_final_rec: Dict[int, int] = {}
    for i, q in enumerate(anc_top_list):
        anc_final_rec[q] = -(n_anc_meas - i)
    for i, q in enumerate(anc_bot_list):
        anc_final_rec[q] = -(len(anc_bot_list) - i)

    for (t, qs), prev_rel in prev_rec_map.items():
        qset = set(qs)
        if t == "Z" and qset <= anc_top_qs:
            recs = [stim.target_rec(anc_final_rec[q]) for q in qs] + [stim.target_rec(prev_rel - n_anc_meas)]
            circuit.append("DETECTOR", recs)
        elif t == "X" and qset <= anc_bot_qs:
            recs = [stim.target_rec(anc_final_rec[q]) for q in qs] + [stim.target_rec(prev_rel - n_anc_meas)]
            circuit.append("DETECTOR", recs)

    # 5. Post-split rounds on Q0 and D2 (so split boundary stabilizers are fault-tolerantly measured)
    post_prev_map: Dict[Tuple[str, Tuple[int, ...]], int] = {}
    for (t, qs), prev_rel in prev_rec_map.items():
        if set(qs) <= (q0_qs | d2_qs):
            post_prev_map[(t, qs)] = prev_rel - n_anc_meas

    for r_idx in range(D):
        rmap = append_measure_round(circuit, pre_checks, anc_start, p_noise)
        n_m = len(pre_checks)
        for (t, qs), rel_idx in rmap.items():
            if (t, qs) in post_prev_map:
                prev_rel = post_prev_map[(t, qs)] - n_m
                circuit.append("DETECTOR", [stim.target_rec(rel_idx), stim.target_rec(prev_rel)])
        post_prev_map = rmap

    # 6. Final readout of Q0 and D2 in Z
    final_data_qs = sorted(q0_qs | d2_qs)
    if p_noise > 0:
        circuit.append("X_ERROR", final_data_qs, p_noise)
    circuit.append("M", final_data_qs)

    total_final = len(final_data_qs)
    final_rec: Dict[int, int] = {q: -(total_final - i) for i, q in enumerate(final_data_qs)}

    for (t, qs), prev_rel in post_prev_map.items():
        if t == "Z":
            recs = [stim.target_rec(final_rec[q]) for q in qs] + [stim.target_rec(prev_rel - total_final)]
            circuit.append("DETECTOR", recs)

    q0_zl = [q_idx(2 * D + D - 1, 0 * D + dc) for dc in range(D)]
    if d2_lr == "Z":
        d2_zl = [q_idx(d2_pos[0] * D, d2_pos[1] * D + dc) for dc in range(D)]
    else:
        d2_zl = [q_idx(d2_pos[0] * D + dr, d2_pos[1] * D) for dr in range(D)]

    obs_recs = [stim.target_rec(final_rec[q]) for q in d2_zl]
    circuit.append("OBSERVABLE_INCLUDE", obs_recs, 0)

    return circuit, "built"


def test_case(
    name: str,
    d2_pos: Tuple[int, int],
    d2_lr: str = "Z",
    d2_tb: str = "X",
    extra_anc_pos: Optional[Tuple[int, int]] = None,
    shots: int = 10000,
) -> Dict[str, object]:
    res: Dict[str, object] = {
        "name": name,
        "d2_pos": d2_pos,
        "d2_lr": d2_lr,
        "d2_tb": d2_tb,
        "extra_anc_pos": extra_anc_pos,
    }
    try:
        circ, _ = build_kovalq_1beat_circuit(
            d2_pos=d2_pos,
            d2_lr=d2_lr,
            d2_tb=d2_tb,
            extra_anc_pos=extra_anc_pos,
            p_noise=0.001,
        )
    except Exception as e:
        res["status"] = "BUILD_ERROR"
        res["error"] = f"{type(e).__name__}: {e}"
        return res

    # Stage 1: Noiseless DEM check (non-deterministic detectors/observables)
    try:
        circ_noiseless, _ = build_kovalq_1beat_circuit(
            d2_pos=d2_pos,
            d2_lr=d2_lr,
            d2_tb=d2_tb,
            extra_anc_pos=extra_anc_pos,
            p_noise=0.0,
        )
        _ = circ_noiseless.detector_error_model(decompose_errors=True)
    except Exception as e:
        res["status"] = "DEM_NON_DETERMINISTIC_ERROR"
        res["error"] = str(e).splitlines()[0]
        return res

    # Stage 2: Noisy DEM + PyMatching + Graphlike distance
    try:
        dem = circ.detector_error_model(decompose_errors=True)
    except Exception as e:
        res["status"] = "NOISY_DEM_ERROR"
        res["error"] = str(e).splitlines()[0]
        return res

    try:
        err = circ.shortest_graphlike_error()
        g_dist = len(err)
    except Exception as e:
        g_dist = -1

    matcher = pymatching.Matching.from_detector_error_model(dem)
    sampler = circ.compile_detector_sampler(seed=42)
    dets, obs = sampler.sample(shots=shots, separate_observables=True)
    preds = matcher.decode_batch(dets)
    ler = float(np.mean(np.any(preds != obs, axis=1)))

    res["graphlike_distance"] = g_dist
    res["ler"] = ler
    if g_dist < D:
        res["status"] = f"DISTANCE_DROP (d={g_dist} < {D})"
    elif ler > 0.05:
        res["status"] = "HIGH_LER_FAIL"
    else:
        res["status"] = "PASS_Z_MEMORY"

    # Stage 3: Func-SAT check — does the merge actually entangle Q0 and D2 as CNOT(D2 -> Q0)?
    # Test with D2=|0>, Q0=|0> -> Z_L(Q0) & Z_L(D2) vs D2=|+>, Q0=|0> -> X_L(D2) & Z_L(Q0) correlation
    # Specifically, check in TableauSimulator whether Z_L(Q0) * Z_L(D2) is deterministic (up to Pauli frame)
    # when D2=|+> and Q0=|0> (Bell state |Phi+>, where Z_0*Z_3 = +/-1 deterministically,
    # whereas if D2 is NOT coupled to Q0 via Bell ancilla, Z_3 is independent random and Z_0*Z_3 has variance!).
    res["func_sat_bell_corr"] = check_func_sat_cnot(d2_pos, d2_lr, d2_tb, extra_anc_pos)
    return res


def check_func_sat_cnot(
    d2_pos: Tuple[int, int],
    d2_lr: str,
    d2_tb: str,
    extra_anc_pos: Optional[Tuple[int, int]] = None,
) -> str:
    """
    Initialize D2 in |+> (Control) and Q0 in |0> (Target).
    Run the 1-beat merge + ancilla readout (M_Z on anc_top, M_X on anc_bot).
    If the circuit implements CNOT(D2 -> Q0), the output state on (D2, Q0) MUST have
    deterministic Z_0 * Z_3 correlation (fixed by the measurement outcomes), i.e.,
    Z_0 * Z_3 must NOT be maximally mixed (50/50 random conditioned on measurement outcomes)!
    We check this directly by sampling 64 shots in TableauSimulator? No, in TableauSimulator
    we can check expectation / commutation, or simply project and check if Z_0 * Z_3
    commutes with all post-measurement stabilizers (i.e. peek_z or measure_observable)!
    """
    q0_pos = (2, 0)
    anc_tiles = [(1, 1), (1, 2), (2, 1), (2, 2)]
    q0_qs = tile_qubits(*q0_pos)
    d2_qs = tile_qubits(*d2_pos)
    anc_top_qs = tile_qubits(1, 1) | tile_qubits(1, 2)
    anc_bot_qs = tile_qubits(2, 1) | tile_qubits(2, 2)
    anc_qs = anc_top_qs | anc_bot_qs
    extra_qs = tile_qubits(*extra_anc_pos) if extra_anc_pos else set()
    anc_start = N_DATA_RC * N_DATA_RC

    circ = stim.Circuit()
    # Q0=|0>, D2=|+>, extra_anc=|0>
    circ.append("R", sorted(q0_qs | extra_qs))
    circ.append("RX", sorted(d2_qs))
    pre_edges: Dict[Tuple[int, int, str], str] = {}
    pre_edges.update(data_patch_edges(*q0_pos, lr_type="Z", tb_type="X"))
    pre_edges.update(data_patch_edges(*d2_pos, lr_type=d2_lr, tb_type=d2_tb))
    pre_x, pre_z = extract_patch_stabilizers(q0_qs | d2_qs, pre_edges)
    pre_checks = pre_x + pre_z
    for _ in range(1):
        append_measure_round(circ, pre_checks, anc_start, 0.0)

    # Bell ancilla
    circ.append("RX", sorted(anc_top_qs))
    circ.append("R", sorted(anc_bot_qs))

    merge_edges: Dict[Tuple[int, int, str], str] = {}
    merge_edges.update(data_patch_edges(*q0_pos, lr_type="Z", tb_type="X"))
    merge_edges.update(bell_ancilla_edges())
    merge_edges.update(data_patch_edges(*d2_pos, lr_type=d2_lr, tb_type=d2_tb))
    if extra_anc_pos:
        merge_edges.update(data_patch_edges(*extra_anc_pos, lr_type=d2_lr, tb_type=d2_tb))
    all_tiles = {q0_pos, d2_pos} | set(anc_tiles)
    if extra_anc_pos:
        all_tiles.add(extra_anc_pos)
    for (tr, tc) in list(all_tiles):
        if (tr, tc + 1) in all_tiles:
            merge_edges.pop((tr, tc, "right"), None)
            merge_edges.pop((tr, tc + 1, "left"), None)
        if (tr + 1, tc) in all_tiles:
            merge_edges.pop((tr, tc, "bottom"), None)
            merge_edges.pop((tr + 1, tc, "top"), None)
    merge_x, merge_z = extract_patch_stabilizers(q0_qs | d2_qs | anc_qs | extra_qs, merge_edges)
    append_measure_round(circ, merge_x + merge_z, anc_start, 0.0)

    # Measure out left column (1,1)|(2,1) in Z (M_Z^c), right column (1,2)|(2,2) in X (M_X^d)
    anc_left_qs = tile_qubits(1, 1) | tile_qubits(2, 1)
    anc_right_qs = tile_qubits(1, 2) | tile_qubits(2, 2)
    circ.append("M", sorted(anc_left_qs | extra_qs))
    circ.append("MX", sorted(anc_right_qs))
    append_measure_round(circ, pre_checks, anc_start, 0.0)

    sim = stim.TableauSimulator()
    sim.do(circ)

    q0_zl = [q_idx(2 * D + D - 1, 0 * D + dc) for dc in range(D)]
    if d2_lr == "Z":
        d2_zl = [q_idx(d2_pos[0] * D, d2_pos[1] * D + dc) for dc in range(D)]
    else:
        d2_zl = [q_idx(d2_pos[0] * D + dr, d2_pos[1] * D) for dr in range(D)]

    pauli_zz = stim.PauliString(N_DATA_RC * N_DATA_RC + len(merge_x + merge_z) + 5)
    for q in q0_zl + d2_zl:
        pauli_zz[q] = "Z"

    # peek_observable_expectation returns +1 or -1 if deterministic (entangled!), 0 if random (not entangled!)
    exp_zz = sim.peek_observable_expectation(pauli_zz)
    # Also check X_L(Q0) * X_L(D2)
    q0_xl = [q_idx(2 * D + dr, 0 * D) for dr in range(D)]
    if d2_lr == "Z":
        d2_xl = [q_idx(d2_pos[0] * D + dr, d2_pos[1] * D) for dr in range(D)]
    else:
        d2_xl = [q_idx(d2_pos[0] * D, d2_pos[1] * D + dc) for dc in range(D)]
    pauli_xx = stim.PauliString(len(pauli_zz))
    for q in q0_xl + d2_xl:
        pauli_xx[q] = "X"
    exp_xx = sim.peek_observable_expectation(pauli_xx)

    if abs(exp_zz) == 1 and abs(exp_xx) == 1:
        return f"ENTANGLED_BELL_OK (ZZ={exp_zz}, XX={exp_xx})"
    return f"FUNC_SAT_FAIL (ZZ={exp_zz}, XX={exp_xx})"


def main() -> None:
    cases = [
        # Canonical Fig. 13b: Q0=(2,0) [lr=Z, tb=X], D2=(0,2) [lr=Z, tb=X -> bottom=X matches Anc (1,2) top=X]
        ("Fig13b_canonical_(0,2)_tbX", (0, 2), "Z", "X", None),
        # Wrong orientation at (0,2): D2 bottom=Z against Anc (1,2) top=X
        ("Wrong_orient_(0,2)_tbZ", (0, 2), "X", "Z", None),
        # Candidate (0,1): touches Anc (1,1) top=Z. Try D2 bottom=Z (matches color) vs bottom=X (mismatches)
        ("Candidate_(0,1)_tbZ", (0, 1), "X", "Z", None),
        ("Candidate_(0,1)_tbX", (0, 1), "Z", "X", None),
        # Candidate (2,3): touches Anc (2,2) right=Z
        ("Candidate_(2,3)_lrZ", (2, 3), "Z", "X", None),
        ("Candidate_(2,3)_lrX", (2, 3), "X", "Z", None),
        # Candidate (3,2): touches Anc (2,2) bottom=X
        ("Candidate_(3,2)_tbX", (3, 2), "Z", "X", None),
        ("Candidate_(3,2)_tbZ", (3, 2), "X", "Z", None),
        # Candidate (3,1): touches Anc (2,1) bottom=X and diagonal to Q0=(2,0)
        ("Candidate_(3,1)_tbX", (3, 1), "Z", "X", None),
        # Candidate (1,3): touches Anc (1,2) right=Z
        ("Candidate_(1,3)_lrZ", (1, 3), "Z", "X", None),
        # 2x2 + other_anc starting from non-(0,2): e.g. extra_anc at (0,2) -> D2 at (0,3)
        ("2x2+other_anc_(0,2)->(0,3)", (0, 3), "Z", "X", (0, 2)),
        # 2x2 + other_anc starting from (1,3) -> D2 at (0,3) or (2,3)
        ("2x2+other_anc_(1,3)->(0,3)", (0, 3), "Z", "X", (1, 3)),
    ]

    results = []
    for name, pos, lr, tb, ext in cases:
        r = test_case(name, pos, lr, tb, ext)
        results.append(r)
        print(json.dumps(r, ensure_ascii=False))


if __name__ == "__main__":
    main()
