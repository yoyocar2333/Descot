"""
TQEC 3D Spacetime Decoding Classification (d=3, d=5) for adder28_sat_benchmark.
Classifies geometric & temporal lattice-surgery combinations into:
  - PASS_D3_D5: Compiles cleanly in TQEC 3D, maintains full graphlike distance 2k+1 & low LER.
  - NEEDS_OPT: Compiles with distance < 2k+1 or elevated LER under default schedule/decoder.
  - IMPOSSIBLE: Fails TQEC correlation-surface / boundary-matching / DEM determinism.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Dict, List, Tuple

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / ".pylibs"))

import numpy as np
import pymatching
from tqec import BlockGraph, NoiseModel, compile_block_graph
from tqec.gallery import cnot as tqec_cnot
from tqec.utils.position import Position3D


def eval_block_graph(name: str, builder_fn, ks: Tuple[int, ...] = (1, 2), p: float = 0.001, shots: int = 5000) -> Dict:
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
        try:
            circ = compiled.generate_stim_circuit(k=k, noise_model=NoiseModel.uniform_depolarizing(p))
            dem = circ.detector_error_model(decompose_errors=True)
            errs = circ.shortest_graphlike_error(ignore_ungraphlike_errors=True)
            d_graph = len(errs)
            matcher = pymatching.Matching.from_detector_error_model(dem)
            dets, obs = circ.compile_detector_sampler(seed=42).sample(shots=shots, separate_observables=True)
            ler = float(np.mean(np.any(matcher.decode_batch(dets) != obs, axis=1)))
            cls = "PASS" if d_graph >= d_target else "NEEDS_OPT_OR_DROP"
            out["results"][f"d{d_target}"] = {
                "status": cls,
                "d_graph": d_graph,
                "d_target": d_target,
                "ler": round(ler, 6),
                "num_qubits": circ.num_qubits,
                "num_detectors": circ.num_detectors,
            }
        except Exception as e:
            out["results"][f"d{d_target}"] = {
                "status": "DEM_OR_CIRCUIT_FAIL",
                "error": f"{type(e).__name__}: {str(e).splitlines()[0]}",
            }
    return out


def build_standard_cnot_3d() -> BlockGraph:
    """Official TQEC 3D CNOT (uses 90-degree spatial bend across z=1->z=2)."""
    return tqec_cnot()


def build_lturn_corridor_3d() -> BlockGraph:
    """Valid 3D L-turn with 1 temporal step at the corner: PORT -> ZXX(y) -> ZXO(z) -> ZXZ(x) -> PORT."""
    g = BlockGraph("lturn_1beat_step_3d")
    p0 = g.add_cube(Position3D(0, 0, 0), "PORT", label="in")
    p1 = g.add_cube(Position3D(0, 0, 1), "ZXX")
    p2 = g.add_cube(Position3D(0, 1, 1), "ZXX")
    p3 = g.add_cube(Position3D(0, 1, 2), "ZXZ")
    p4 = g.add_cube(Position3D(1, 1, 2), "ZXZ")
    p5 = g.add_cube(Position3D(1, 1, 3), "PORT", label="out")
    g.add_pipe(p0, p1)
    g.add_pipe(p1, p2)
    g.add_pipe(p2, p3)
    g.add_pipe(p3, p4)
    g.add_pipe(p4, p5)
    return g


def build_lturn_with_idle_inner_corner_3d() -> BlockGraph:
    """Valid 3D L-turn with an independent idle qubit at inner corner (1,0,0..3)."""
    g = build_lturn_corridor_3d()
    g.name = "lturn_with_idle_inner_corner_3d"
    i0 = g.add_cube(Position3D(1, 0, 0), "PORT", label="idle_in")
    i1 = g.add_cube(Position3D(1, 0, 1), "ZXX")
    i2 = g.add_cube(Position3D(1, 0, 2), "ZXX")
    i3 = g.add_cube(Position3D(1, 0, 3), "PORT", label="idle_out")
    g.add_pipe(i0, i1)
    g.add_pipe(i1, i2)
    g.add_pipe(i2, i3)
    return g


def build_h_flip_temporal_transition_3d() -> BlockGraph:
    """Valid temporal Hadamard pipe connecting ZXX -> XZZ along z-axis."""
    g = BlockGraph("h_flip_temporal_3d")
    p0 = g.add_cube(Position3D(0, 0, 0), "ZXX")
    p1 = g.add_cube(Position3D(0, 0, 1), "XZZ")
    p2 = g.add_cube(Position3D(0, 0, 2), "XZZ")
    g.add_pipe(p0, p1)
    g.add_pipe(p1, p2)
    return g


def build_invalid_boundary_mismatch_3d() -> BlockGraph:
    """Impossible: 0-time spatial L-turn at the same z=1 without temporal step or H."""
    g = BlockGraph("same_z_lturn_impossible_3d")
    p0 = g.add_cube(Position3D(0, 0, 1), "ZXX")
    p1 = g.add_cube(Position3D(0, 1, 1), "ZXX")
    p2 = g.add_cube(Position3D(1, 1, 1), "ZXZ")
    g.add_pipe(p0, p1)
    g.add_pipe(p1, p2)
    return g


def main() -> None:
    cases = [
        ("standard_cnot_3d", build_standard_cnot_3d),
        ("lturn_corridor_3d", build_lturn_corridor_3d),
        ("lturn_with_idle_inner_corner_3d", build_lturn_with_idle_inner_corner_3d),
        ("h_flip_temporal_3d", build_h_flip_temporal_transition_3d),
        ("invalid_boundary_mismatch_3d", build_invalid_boundary_mismatch_3d),
    ]
    out = []
    for name, fn in cases:
        res = eval_block_graph(name, fn, ks=(1, 2), p=0.001, shots=5000)
        print(json.dumps(res, ensure_ascii=False), flush=True)
        out.append(res)
    out_path = Path(__file__).parent / "tqec_3d_summary.json"
    out_path.write_text(json.dumps(out, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
