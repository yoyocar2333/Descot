"""
1-Beat (d=3 cycles) Stim + PyMatching Verification for 2x2 Bell-Ancilla + 1x1 other_ancilla
with straight and bent (L-turn / T-branch) extensions from (0,2) and (2,0).

Grid: 6 x 6 logical tiles (each d x d = 3 x 3 data qubits -> 18 x 18 = 324 data qubits).
- Q0 (Target) at (4, 0) [or (4, 0) with other_anc at (4, 1) and Anc at (3..4, 2..3)].
- Default layout:
    Q0 = (4, 0)
    2x2 Bell-Ancilla = (3..4, 1..2)
    other_anc starts at (2, 2) [above Anc (3,2) X-red top edge]
    D2 at various positions within 2 hops of (2, 2).

Strictly 1 Beat:
- Pre-round: d rounds on Q0 and D2 independently.
- Merge (1 Beat = d rounds): Q0 + 2x2 Bell-Ancilla + all other_anc + D2 merged SIMULTANEOUSLY.
- End of Beat: Anc_left measured in M_Z, Anc_right + M_ZZ-corridor other_anc measured in M_X.
- Post-split: d rounds on Q0 and D2 independently.
Checks:
1. Noiseless DEM determinism (no non-deterministic detectors/observables).
2. Noisy (p=0.001) shortest_graphlike_error() >= d (d=3) & PyMatching LER (5,000 shots).
3. Func-SAT TableauSimulator check (D2=|+>, Q0=|0> -> Bell state ZZ=+/-1, XX=+/-1).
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
GRID_TILES = 6
N_DATA_RC = GRID_TILES * D  # 18


def q_idx(r: int, c: int) -> int:
    return r * N_DATA_RC + c


def plaquette_type(r: int, c: int) -> str:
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
) -> Tuple[List[Tuple[str, List[int]]], List[Tuple[str, List[int]]]]:
    x_checks: List[Tuple[str, List[int]]] = []
    z_checks: List[Tuple[str, List[int]]] = []

    for r in range(-1, N_DATA_RC):
        for c in range(-1, N_DATA_RC):
            corners = [(r, c), (r, c + 1), (r + 1, c), (r + 1, c + 1)]
            in_qs = [
                q_idx(rr, cc)
                for (rr, cc) in corners
                if 0 <= rr < N_DATA_RC and 0 <= cc < N_DATA_RC and q_idx(rr, cc) in active_qubits
            ]
            if len(in_qs) == 4:
                ptype = plaquette_type(r, c)
                (x_checks if ptype == "X" else z_checks).append((ptype, in_qs))
            elif len(in_qs) == 2:
                ptype = plaquette_type(r, c)
                act = [
                    (rr, cc)
                    for (rr, cc) in corners
                    if 0 <= rr < N_DATA_RC and 0 <= cc < N_DATA_RC and q_idx(rr, cc) in active_qubits
                ]
                (r1, c1), (r2, c2) = act
                if r1 == r2:
                    tr = r1 // D
                    tc1, tc2 = c1 // D, c2 // D
                    side = "top" if r < r1 else "bottom"
                    if edge_types.get((tr, tc1, side)) == edge_types.get((tr, tc2, side)) == ptype:
                        (x_checks if ptype == "X" else z_checks).append((ptype, in_qs))
                elif c1 == c2:
                    tc = c1 // D
                    tr1, tr2 = r1 // D, r2 // D
                    side = "left" if c < c1 else "right"
                    if edge_types.get((tr1, tc, side)) == edge_types.get((tr2, tc, side)) == ptype:
                        (x_checks if ptype == "X" else z_checks).append((ptype, in_qs))
            elif len(in_qs) == 3:
                ptype = plaquette_type(r, c)
                miss = [
                    (rr, cc)
                    for (rr, cc) in corners
                    if not (0 <= rr < N_DATA_RC and 0 <= cc < N_DATA_RC and q_idx(rr, cc) in active_qubits)
                ]
                if len(miss) == 1:
                    mr, mc = miss[0]
                    h_c = c if mc == c + 1 else c + 1
                    v_r = r if mr == r + 1 else r + 1
                    h_side = "top" if mr < v_r else "bottom"
                    v_side = "left" if mc < h_c else "right"
                    e1 = edge_types.get((v_r // D, mc // D, h_side))
                    e2 = edge_types.get((mr // D, h_c // D, v_side))
                    if e1 == e2 == ptype:
                        (x_checks if ptype == "X" else z_checks).append((ptype, in_qs))
    return x_checks, z_checks


def append_measure_round(
    circuit: stim.Circuit,
    checks: List[Tuple[str, List[int]]],
    anc_start: int,
    p_noise: float,
) -> Dict[Tuple[str, Tuple[int, ...]], int]:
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
    return {(t, tuple(qs)): -(n_checks - i) for i, (t, qs) in enumerate(checks)}


def bell_ancilla_edges(r0: int = 3, c0: int = 1) -> Dict[Tuple[int, int, str], str]:
    return {
        (r0, c0, "left"): "X",
        (r0 + 1, c0, "left"): "Z",
        (r0, c0, "top"): "Z",
        (r0, c0 + 1, "top"): "X",
        (r0, c0 + 1, "right"): "Z",
        (r0 + 1, c0 + 1, "right"): "Z",
        (r0 + 1, c0, "bottom"): "X",
        (r0 + 1, c0 + 1, "bottom"): "X",
    }


def data_patch_edges(tr: int, tc: int, lr_type: str = "Z", tb_type: str = "X") -> Dict[Tuple[int, int, str], str]:
    return {
        (tr, tc, "left"): lr_type,
        (tr, tc, "right"): lr_type,
        (tr, tc, "top"): tb_type,
        (tr, tc, "bottom"): tb_type,
    }


def run_case(
    name: str,
    q0_pos: Tuple[int, int],
    anc_origin: Tuple[int, int],
    d2_pos: Tuple[int, int],
    d2_lr: str,
    d2_tb: str,
    ext_d2_tiles: List[Tuple[int, int]],
    ext_q0_tiles: List[Tuple[int, int]],
    custom_ext_edges: Optional[Dict[Tuple[int, int, str], str]] = None,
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
    ext_q0_qs: Set[int] = set()
    for t in ext_q0_tiles:
        ext_q0_qs |= tile_qubits(*t)

    anc_start = N_DATA_RC * N_DATA_RC

    def build_dem_circuit(p_noise: float) -> stim.Circuit:
        circ = stim.Circuit()
        circ.append("R", sorted(q0_qs | d2_qs))
        if p_noise > 0:
            circ.append("X_ERROR", sorted(q0_qs | d2_qs), p_noise)
        circ.append("TICK")

        pre_edges: Dict[Tuple[int, int, str], str] = {}
        pre_edges.update(data_patch_edges(*q0_pos, "Z", "X"))
        pre_edges.update(data_patch_edges(*d2_pos, d2_lr, d2_tb))
        px, pz = extract_patch_stabilizers(q0_qs | d2_qs, pre_edges)
        pre_checks = px + pz

        prev_map: Dict[Tuple[str, Tuple[int, ...]], int] = {}
        for r_idx in range(D):
            rmap = append_measure_round(circ, pre_checks, anc_start, p_noise)
            nm = len(pre_checks)
            for (t, qs), rel in rmap.items():
                if r_idx == 0:
                    if t == "Z":
                        circ.append("DETECTOR", [stim.target_rec(rel)])
                else:
                    circ.append("DETECTOR", [stim.target_rec(rel), stim.target_rec(prev_map[(t, qs)] - nm)])
            prev_map = rmap

        # Begin 1-Beat: initialize 2x2 Bell-Ancilla + ext_d2 (|+>) + ext_q0 (|0>)
        rx_qs = sorted(anc_top_qs | ext_d2_qs)
        rz_qs = sorted(anc_bot_qs | ext_q0_qs)
        circ.append("RX", rx_qs)
        circ.append("R", rz_qs)
        if p_noise > 0:
            circ.append("Z_ERROR", rx_qs, p_noise)
            circ.append("X_ERROR", rz_qs, p_noise)
        circ.append("TICK")

        merge_edges: Dict[Tuple[int, int, str], str] = {}
        merge_edges.update(data_patch_edges(*q0_pos, "Z", "X"))
        merge_edges.update(bell_ancilla_edges(r0, c0))
        merge_edges.update(data_patch_edges(*d2_pos, d2_lr, d2_tb))
        for t in ext_d2_tiles:
            merge_edges.update(data_patch_edges(*t, "Z", "X"))
        for t in ext_q0_tiles:
            merge_edges.update(data_patch_edges(*t, "Z", "X"))
        if custom_ext_edges:
            merge_edges.update(custom_ext_edges)

        all_tiles = {q0_pos, d2_pos} | set(anc_tiles) | set(ext_d2_tiles) | set(ext_q0_tiles)
        for (tr, tc) in list(all_tiles):
            if (tr, tc + 1) in all_tiles:
                merge_edges.pop((tr, tc, "right"), None)
                merge_edges.pop((tr, tc + 1, "left"), None)
            if (tr + 1, tc) in all_tiles:
                merge_edges.pop((tr, tc, "bottom"), None)
                merge_edges.pop((tr + 1, tc, "top"), None)

        all_active = q0_qs | d2_qs | anc_top_qs | anc_bot_qs | ext_d2_qs | ext_q0_qs
        mx, mz = extract_patch_stabilizers(all_active, merge_edges)
        merge_checks = mx + mz

        for r_idx in range(D):
            rmap = append_measure_round(circ, merge_checks, anc_start, p_noise)
            nm = len(merge_checks)
            for (t, qs), rel in rmap.items():
                if r_idx == 0:
                    if (t, qs) in prev_map:
                        circ.append("DETECTOR", [stim.target_rec(rel), stim.target_rec(prev_map[(t, qs)] - nm)])
                    else:
                        qset = set(qs)
                        if qset <= (anc_top_qs | ext_d2_qs) and t == "X":
                            circ.append("DETECTOR", [stim.target_rec(rel)])
                        elif qset <= (anc_bot_qs | ext_q0_qs) and t == "Z":
                            circ.append("DETECTOR", [stim.target_rec(rel)])
                else:
                    circ.append("DETECTOR", [stim.target_rec(rel), stim.target_rec(prev_map[(t, qs)] - nm)])
            prev_map = rmap

        # End 1-Beat: M_Z on anc_left + ext_q0, M_X on anc_right + ext_d2
        mz_qs = sorted(anc_left_qs | ext_q0_qs)
        mx_qs = sorted(anc_right_qs | ext_d2_qs)
        if p_noise > 0:
            circ.append("X_ERROR", mz_qs, p_noise)
            circ.append("Z_ERROR", mx_qs, p_noise)
        circ.append("M", mz_qs)
        circ.append("MX", mx_qs)
        n_anc_m = len(mz_qs) + len(mx_qs)

        # Post-split rounds on Q0 and D2
        post_prev: Dict[Tuple[str, Tuple[int, ...]], int] = {}
        for (t, qs), rel in prev_map.items():
            if set(qs) <= (q0_qs | d2_qs):
                post_prev[(t, qs)] = rel - n_anc_m

        for _ in range(D):
            rmap = append_measure_round(circ, pre_checks, anc_start, p_noise)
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

        if d2_lr == "Z":
            d2_zl = [q_idx(d2_pos[0] * D, d2_pos[1] * D + dc) for dc in range(D)]
        else:
            d2_zl = [q_idx(d2_pos[0] * D + dr, d2_pos[1] * D) for dr in range(D)]
        circ.append("OBSERVABLE_INCLUDE", [stim.target_rec(frec[q]) for q in d2_zl], 0)
        return circ

    def check_func_sat() -> str:
        circ = stim.Circuit()
        circ.append("R", sorted(q0_qs))
        circ.append("RX", sorted(d2_qs))
        pre_edges = {**data_patch_edges(*q0_pos, "Z", "X"), **data_patch_edges(*d2_pos, d2_lr, d2_tb)}
        px, pz = extract_patch_stabilizers(q0_qs | d2_qs, pre_edges)
        append_measure_round(circ, px + pz, anc_start, 0.0)
        circ.append("RX", sorted(anc_top_qs | ext_d2_qs))
        circ.append("R", sorted(anc_bot_qs | ext_q0_qs))

        merge_edges = {**pre_edges, **bell_ancilla_edges(r0, c0)}
        for t in ext_d2_tiles:
            merge_edges.update(data_patch_edges(*t, "Z", "X"))
        for t in ext_q0_tiles:
            merge_edges.update(data_patch_edges(*t, "Z", "X"))
        if custom_ext_edges:
            merge_edges.update(custom_ext_edges)
        all_tiles = {q0_pos, d2_pos} | set(anc_tiles) | set(ext_d2_tiles) | set(ext_q0_tiles)
        for (tr, tc) in list(all_tiles):
            if (tr, tc + 1) in all_tiles:
                merge_edges.pop((tr, tc, "right"), None)
                merge_edges.pop((tr, tc + 1, "left"), None)
            if (tr + 1, tc) in all_tiles:
                merge_edges.pop((tr, tc, "bottom"), None)
                merge_edges.pop((tr + 1, tc, "top"), None)
        mx, mz = extract_patch_stabilizers(q0_qs | d2_qs | anc_top_qs | anc_bot_qs | ext_d2_qs | ext_q0_qs, merge_edges)
        append_measure_round(circ, mx + mz, anc_start, 0.0)
        circ.append("M", sorted(anc_left_qs | ext_q0_qs))
        circ.append("MX", sorted(anc_right_qs | ext_d2_qs))

        sim = stim.TableauSimulator()
        sim.do(circ)
        q0_zl = [q_idx(q0_pos[0] * D + D - 1, q0_pos[1] * D + dc) for dc in range(D)]
        q0_xl = [q_idx(q0_pos[0] * D + dr, q0_pos[1] * D) for dr in range(D)]
        if d2_lr == "Z":
            d2_zl = [q_idx(d2_pos[0] * D, d2_pos[1] * D + dc) for dc in range(D)]
            d2_xl = [q_idx(d2_pos[0] * D + dr, d2_pos[1] * D) for dr in range(D)]
        else:
            d2_zl = [q_idx(d2_pos[0] * D + dr, d2_pos[1] * D) for dr in range(D)]
            d2_xl = [q_idx(d2_pos[0] * D, d2_pos[1] * D + dc) for dc in range(D)]

        p_zz = stim.PauliString(anc_start + 10)
        for q in q0_zl + d2_zl:
            p_zz[q] = "Z"
        p_xx = stim.PauliString(anc_start + 10)
        for q in q0_xl + d2_xl:
            p_xx[q] = "X"
        zz = sim.peek_observable_expectation(p_zz)
        xx = sim.peek_observable_expectation(p_xx)
        if abs(zz) == 1 and abs(xx) == 1:
            return f"BELL_OK (ZZ={zz}, XX={xx})"
        return f"FUNC_FAIL (ZZ={zz}, XX={xx})"

    res: Dict[str, object] = {"name": name, "d2_pos": d2_pos, "ext_d2": ext_d2_tiles, "ext_q0": ext_q0_tiles}
    try:
        c0_circ = build_dem_circuit(0.0)
        _ = c0_circ.detector_error_model(decompose_errors=True)
    except Exception as e:
        res["dem_status"] = f"DEM_FAIL: {str(e).splitlines()[0]}"
        res["func_sat"] = check_func_sat()
        return res

    c_noisy = build_dem_circuit(0.001)
    dem = c_noisy.detector_error_model(decompose_errors=True)
    g_dist = len(c_noisy.shortest_graphlike_error())
    matcher = pymatching.Matching.from_detector_error_model(dem)
    sampler = c_noisy.compile_detector_sampler(seed=42)
    dets, obs = sampler.sample(shots=shots, separate_observables=True)
    ler = float(np.mean(np.any(matcher.decode_batch(dets) != obs, axis=1)))

    res["dem_status"] = "DEM_OK"
    res["graphlike_distance"] = g_dist
    res["ler"] = ler
    res["func_sat"] = check_func_sat()
    return res


def main() -> None:
    # Default: Q0=(4,0), 2x2 Anc=(3..4, 1..2), ext_d2 starts at (2,2)
    cases = [
        # 1. Straight 1-hop other_anc (2,2) -> D2=(1,2)
        ("1hop_straight_(2,2)->(1,2)_tbX", (4, 0), (3, 1), (1, 2), "Z", "X", [(2, 2)], [], None),
        # 2. Straight 2-hop other_anc (2,2),(1,2) -> D2=(0,2)
        ("2hop_straight_(2,2)(1,2)->(0,2)_tbX", (4, 0), (3, 1), (0, 2), "Z", "X", [(2, 2), (1, 2)], [], None),
        # 3. 1-hop turn left: other_anc=(2,2) -> D2=(2,1) [also touches Anc(3,1) top Z]
        ("1hop_left_(2,2)->(2,1)_lrZ", (4, 0), (3, 1), (2, 1), "Z", "X", [(2, 2)], [], None),
        ("1hop_left_(2,2)->(2,1)_lrX", (4, 0), (3, 1), (2, 1), "X", "Z", [(2, 2)], [], None),
        # 4. 2-hop L-turn left with bent X-corridor edges on (2,2): D2=(2,1) or (1,1) or (2,0)
        (
            "2hop_L_left_bent_(2,2)(2,1)->(2,0)_lrX",
            (4, 0), (3, 1), (2, 0), "X", "Z", [(2, 2), (2, 1)], [],
            # Bent X-corridor: (2,2) top=X, right=X; (2,1) top=X, bottom=Z(touches Anc(3,1) top=Z!)
            {(2, 2, "top"): "X", (2, 2, "right"): "X", (2, 1, "top"): "X", (2, 1, "bottom"): "Z"},
        ),
        (
            "2hop_L_right_bent_(2,2)(2,3)->(2,4)_lrX",
            (4, 0), (3, 1), (2, 4), "X", "Z", [(2, 2), (2, 3)], [],
            # Bent X-corridor turning right at (2,2) into (2,3) -> D2(2,4) left=X
            {(2, 2, "top"): "X", (2, 2, "left"): "X", (2, 3, "top"): "X", (2, 3, "bottom"): "X"},
        ),
        (
            "2hop_L_right_up_bent_(2,2)(1,2)->(1,3)_lrX",
            (4, 0), (3, 1), (1, 3), "X", "Z", [(2, 2), (1, 2)], [],
            # Straight to (1,2), then turn right to D2(1,3) left=X
            {(1, 2, "top"): "X", (1, 2, "left"): "X"},
        ),
        (
            "2hop_L_left_up_bent_(2,2)(1,2)->(1,1)_lrX",
            (4, 0), (3, 1), (1, 1), "X", "Z", [(2, 2), (1, 2)], [],
            # Straight to (1,2), then turn left to D2(1,1) right=X
            {(1, 2, "top"): "X", (1, 2, "right"): "X"},
        ),
        (
            "2hop_right_down_(2,2)(2,3)->(3,3)_tbX",
            (4, 0), (3, 1), (3, 3), "Z", "X", [(2, 2), (2, 3)], [],
            {(2, 2, "top"): "X", (2, 2, "left"): "X", (2, 3, "top"): "X", (2, 3, "right"): "X"},
        ),
        # 5. Both Q0 and D2 straight 1-hop extensions simultaneously:
        #    Q0=(4,0), ext_q0=(4,1), Anc=(3..4, 2..3), ext_d2=(2,3), D2=(1,3)
        ("both_straight_1hop_Q0(4,0)_D2(1,3)", (4, 0), (3, 2), (1, 3), "Z", "X", [(2, 3)], [(4, 1)], None),
    ]

    for c in cases:
        r = run_case(*c)
        print(json.dumps(r, ensure_ascii=False))


if __name__ == "__main__":
    main()
