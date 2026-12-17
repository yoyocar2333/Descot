"""
Progressive TQEC 3D Spacetime Verification (d=3, d=5) for:
  Step 1: qubit - 1x1 - CNOT(2x2/3D) - 1x1 - qubit (straight extensions)
  Step 2: qubit - LturnOverIdle - 1x1 - CNOT - 1x1 - qubit (1-side L-turn + idle)
  Step 3: qubit - LturnOverIdle - 1x1 - CNOT - 1x1 - LturnOverIdle - qubit (both sides)
Verifies graphlike distance (no chained error dropping d < 3 or d < 5) and LER scaling.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Dict, Tuple

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / ".pylibs"))

import numpy as np
import pymatching
from tqec import BlockGraph, NoiseModel, compile_block_graph
from tqec.utils.position import Position3D


def eval_chain(name: str, builder_fn, ks: Tuple[int, ...] = (1, 2), p: float = 0.001, shots: int = 5000) -> Dict:
    out: Dict = {"name": name, "results": {}}
    try:
        g = builder_fn()
        if g.num_ports > 0:
            g = g.fill_ports_for_minimal_simulation()[0].graph
        compiled = compile_block_graph(g)
    except Exception as e:
        out["status"] = "COMPILE_IMPOSSIBLE"
        out["error"] = f"{type(e).__name__}: {str(e).splitlines()[0]}"
        return out

    for k in ks:
        d_target = 2 * k + 1
        circ = compiled.generate_stim_circuit(k=k, noise_model=NoiseModel.uniform_depolarizing(p))
        dem = circ.detector_error_model(decompose_errors=True)
        errs = circ.shortest_graphlike_error(ignore_ungraphlike_errors=True)
        d_graph = len(errs)
        matcher = pymatching.Matching.from_detector_error_model(dem)
        dets, obs = circ.compile_detector_sampler(seed=42).sample(shots=shots, separate_observables=True)
        ler = float(np.mean(np.any(matcher.decode_batch(dets) != obs, axis=1)))
        out["results"][f"d{d_target}"] = {
            "status": "PASS" if d_graph >= d_target else "DISTANCE_DROP",
            "d_graph": d_graph,
            "d_target": d_target,
            "ler": round(ler, 6),
            "num_qubits": circ.num_qubits,
            "num_detectors": circ.num_detectors,
        }
    return out


def step1_straight_ext_cnot() -> BlockGraph:
    """Step 1: qubit -> 1x1 -> CNOT -> 1x1 -> qubit."""
    g = BlockGraph("step1_straight_ext_cnot")
    # Control wire at (0, -1, z) -> (0, 0, 1) -> (0, 1, 1) -> (0, 1, 2)
    c_in = g.add_cube(Position3D(0, -1, 0), "PORT", label="c_in")
    c_s1 = g.add_cube(Position3D(0, -1, 1), "ZXX")
    c_out = g.add_cube(Position3D(0, -1, 2), "PORT", label="c_out")
    g.add_pipe(c_in, c_s1)
    g.add_pipe(c_s1, c_out)

    c_mid = g.add_cube(Position3D(0, 0, 1), "ZXX")
    c_junc = g.add_cube(Position3D(0, 1, 1), "ZXX")
    c_junc2 = g.add_cube(Position3D(0, 1, 2), "ZXZ")
    g.add_pipe(c_s1, c_mid)
    g.add_pipe(c_mid, c_junc)
    g.add_pipe(c_junc, c_junc2)

    # Target wire at (2, 1, z) <- (1, 1, 2) <- (0, 1, 2)
    t_mid = g.add_cube(Position3D(1, 1, 2), "ZXZ")
    t_in = g.add_cube(Position3D(2, 1, 0), "PORT", label="t_in")
    t_1 = g.add_cube(Position3D(2, 1, 1), "ZXZ")
    t_2 = g.add_cube(Position3D(2, 1, 2), "ZXZ")
    t_out = g.add_cube(Position3D(2, 1, 3), "PORT", label="t_out")
    g.add_pipe(c_junc2, t_mid)
    g.add_pipe(t_mid, t_2)
    g.add_pipe(t_in, t_1)
    g.add_pipe(t_1, t_2)
    g.add_pipe(t_2, t_out)
    return g


def step2_one_lturn_idle_cnot() -> BlockGraph:
    """Step 2: qubit -> LturnOverIdle -> 1x1 -> CNOT -> 1x1 -> qubit."""
    g = BlockGraph("step2_one_lturn_idle_cnot")
    # Control starts at (1, -1, 0..1)[ZXZ] -> (0, -1, 1)[ZXZ] -> (0, -1, 2)[ZXX] -> (0, 0, 2)[ZXX] -> (0, 1, 2)[ZXX] -> (0, 1, 3)[ZXZ]
    c_in = g.add_cube(Position3D(1, -1, 0), "PORT", label="c_in")
    c_0 = g.add_cube(Position3D(1, -1, 1), "ZXZ")
    c_b1 = g.add_cube(Position3D(0, -1, 1), "ZXZ")
    c_b2 = g.add_cube(Position3D(0, -1, 2), "ZXX")
    c_b3 = g.add_cube(Position3D(0, -1, 3), "PORT", label="c_out")
    g.add_pipe(c_in, c_0)
    g.add_pipe(c_0, c_b1)
    g.add_pipe(c_b1, c_b2)
    g.add_pipe(c_b2, c_b3)

    c_mid = g.add_cube(Position3D(0, 0, 2), "ZXX")
    c_j1 = g.add_cube(Position3D(0, 1, 2), "ZXX")
    c_j2 = g.add_cube(Position3D(0, 1, 3), "ZXZ")
    g.add_pipe(c_b2, c_mid)
    g.add_pipe(c_mid, c_j1)
    g.add_pipe(c_j1, c_j2)

    # Idle qubit at inner corner (1, 0, 0..4)
    i0 = g.add_cube(Position3D(1, 0, 0), "PORT", label="idle1_in")
    i1 = g.add_cube(Position3D(1, 0, 1), "ZXX")
    i2 = g.add_cube(Position3D(1, 0, 2), "ZXX")
    i3 = g.add_cube(Position3D(1, 0, 3), "ZXX")
    i4 = g.add_cube(Position3D(1, 0, 4), "PORT", label="idle1_out")
    g.add_pipe(i0, i1)
    g.add_pipe(i1, i2)
    g.add_pipe(i2, i3)
    g.add_pipe(i3, i4)

    # Target straight extension (1, 1, 3) -> (2, 1, 3)
    t_mid = g.add_cube(Position3D(1, 1, 3), "ZXZ")
    t_in = g.add_cube(Position3D(2, 1, 0), "PORT", label="t_in")
    t_1 = g.add_cube(Position3D(2, 1, 1), "ZXZ")
    t_2 = g.add_cube(Position3D(2, 1, 2), "ZXZ")
    t_3 = g.add_cube(Position3D(2, 1, 3), "ZXZ")
    t_out = g.add_cube(Position3D(2, 1, 4), "PORT", label="t_out")
    g.add_pipe(c_j2, t_mid)
    g.add_pipe(t_mid, t_3)
    g.add_pipe(t_in, t_1)
    g.add_pipe(t_1, t_2)
    g.add_pipe(t_2, t_3)
    g.add_pipe(t_3, t_out)
    return g


def step3_both_lturn_idle_cnot() -> BlockGraph:
    """Step 3: qubit -> LturnOverIdle -> 1x1 -> CNOT -> 1x1 -> LturnOverIdle -> qubit."""
    g = BlockGraph("step3_both_lturn_idle_cnot")
    # Control side (same as Step 2)
    c_in = g.add_cube(Position3D(1, -1, 0), "PORT", label="c_in")
    c_0 = g.add_cube(Position3D(1, -1, 1), "ZXZ")
    c_b1 = g.add_cube(Position3D(0, -1, 1), "ZXZ")
    c_b2 = g.add_cube(Position3D(0, -1, 2), "ZXX")
    c_b3 = g.add_cube(Position3D(0, -1, 3), "PORT", label="c_out")
    g.add_pipe(c_in, c_0)
    g.add_pipe(c_0, c_b1)
    g.add_pipe(c_b1, c_b2)
    g.add_pipe(c_b2, c_b3)

    c_mid = g.add_cube(Position3D(0, 0, 2), "ZXX")
    c_j1 = g.add_cube(Position3D(0, 1, 2), "ZXX")
    c_j2 = g.add_cube(Position3D(0, 1, 3), "ZXZ")
    g.add_pipe(c_b2, c_mid)
    g.add_pipe(c_mid, c_j1)
    g.add_pipe(c_j1, c_j2)

    # Idle 1 at Control inner corner (1, 0, 0..5)
    for idx in range(5):
        pass
    i1_0 = g.add_cube(Position3D(1, 0, 0), "PORT", label="idle1_in")
    i1_1 = g.add_cube(Position3D(1, 0, 1), "ZXX")
    i1_2 = g.add_cube(Position3D(1, 0, 2), "ZXX")
    i1_3 = g.add_cube(Position3D(1, 0, 3), "ZXX")
    i1_4 = g.add_cube(Position3D(1, 0, 4), "ZXX")
    i1_5 = g.add_cube(Position3D(1, 0, 5), "PORT", label="idle1_out")
    g.add_pipe(i1_0, i1_1); g.add_pipe(i1_1, i1_2); g.add_pipe(i1_2, i1_3); g.add_pipe(i1_3, i1_4); g.add_pipe(i1_4, i1_5)

    # Target side with 2nd L-turn: (1,1,3)[ZXZ] -> (2,1,3)[ZXZ] -> (2,1,4)[ZXX] -> (2,2,4)[ZXX]
    t_mid = g.add_cube(Position3D(1, 1, 3), "ZXZ")
    t_b1 = g.add_cube(Position3D(2, 1, 3), "ZXZ")
    t_b2 = g.add_cube(Position3D(2, 1, 4), "ZXX")
    t_end = g.add_cube(Position3D(2, 2, 4), "ZXX")
    t_in = g.add_cube(Position3D(2, 2, 0), "PORT", label="t_in")
    t_z1 = g.add_cube(Position3D(2, 2, 1), "ZXX")
    t_z2 = g.add_cube(Position3D(2, 2, 2), "ZXX")
    t_z3 = g.add_cube(Position3D(2, 2, 3), "ZXX")
    t_out = g.add_cube(Position3D(2, 2, 5), "PORT", label="t_out")
    g.add_pipe(c_j2, t_mid)
    g.add_pipe(t_mid, t_b1)
    g.add_pipe(t_b1, t_b2)
    g.add_pipe(t_b2, t_end)
    g.add_pipe(t_in, t_z1); g.add_pipe(t_z1, t_z2); g.add_pipe(t_z2, t_z3); g.add_pipe(t_z3, t_end); g.add_pipe(t_end, t_out)

    # Idle 2 at Target inner corner (1, 2, 0..5)
    i2_0 = g.add_cube(Position3D(1, 2, 0), "PORT", label="idle2_in")
    i2_1 = g.add_cube(Position3D(1, 2, 1), "ZXX")
    i2_2 = g.add_cube(Position3D(1, 2, 2), "ZXX")
    i2_3 = g.add_cube(Position3D(1, 2, 3), "ZXX")
    i2_4 = g.add_cube(Position3D(1, 2, 4), "ZXX")
    i2_5 = g.add_cube(Position3D(1, 2, 5), "PORT", label="idle2_out")
    g.add_pipe(i2_0, i2_1); g.add_pipe(i2_1, i2_2); g.add_pipe(i2_2, i2_3); g.add_pipe(i2_3, i2_4); g.add_pipe(i2_4, i2_5)
    return g


def main() -> None:
    out = []
    for name, fn in [
        ("step1_straight_ext_cnot", step1_straight_ext_cnot),
        ("step2_one_lturn_idle_cnot", step2_one_lturn_idle_cnot),
        ("step3_both_lturn_idle_cnot", step3_both_lturn_idle_cnot),
    ]:
        res = eval_chain(name, fn, ks=(1, 2), p=0.001, shots=5000)
        print(json.dumps(res, ensure_ascii=False), flush=True)
        out.append(res)
    (Path(__file__).parent / "tqec_chain_summary.json").write_text(json.dumps(out, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
