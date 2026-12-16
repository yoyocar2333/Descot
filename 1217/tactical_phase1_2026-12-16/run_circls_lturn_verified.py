"""
Run CircLS's actual full-stack compiler (RoutedMultiPatchLSExperiment with seam=True)
on L-turn, 2-hop L-turn around a 2x2 obstacle, and T-junction geometries at d=3, p=0.001.
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "1217" / "pdfs" / "CircLS-main"))
sys.path.insert(0, str(ROOT / ".pylibs"))

import numpy as np
import pymatching
from lightstim.noise.config import NoiseConfig
from circls.core.routed_multi_patch_ls import (
    RoutedMultiPatchLSExperiment,
    PatchSpec,
    origin_of,
)

D = 3
NP = NoiseConfig(p_1q=1e-3, p_2q=1e-3, p_meas=1e-3, p_reset=1e-3, p_idle=1e-3)


def _spec(nm: str, a: int, b: int, orient: str) -> PatchSpec:
    return PatchSpec(nm, origin_of(a, b, D, seam=True), D, orient)


def run_circls_case(name: str, patches: list[PatchSpec], target: list[tuple[str, str]], shots: int = 5000):
    init = {p.name: "Z" for p in patches}
    meas = {p.name: "Z" for p in patches}
    # For M_ZZ, state channel Z1*Z2 requires one patch in X or Z; use Z1=X, Z2=Z as in test_seam_routing.py
    init[patches[0].name] = "X"
    meas[patches[0].name] = "X"

    with contextlib.redirect_stdout(io.StringIO()):
        exp = RoutedMultiPatchLSExperiment(
            patches, target,
            initial_states=init,
            measure_states=meas,
            rounds_init=D,
            rounds=D,
            noise_params=NP,
        )
        circ = exp.build()

    errs = circ.search_for_undetectable_logical_errors(
        dont_explore_detection_event_sets_with_size_above=6,
        dont_explore_edges_with_degree_above=6,
        dont_explore_edges_increasing_symptom_degree=True,
    )
    g_dist = len(errs)

    dem = circ.detector_error_model(decompose_errors=True)
    matcher = pymatching.Matching.from_detector_error_model(dem)
    dets, obs = circ.compile_detector_sampler(seed=42).sample(shots=shots, separate_observables=True)
    ler = float(np.mean(np.any(matcher.decode_batch(dets) != obs, axis=1)))

    return {
        "name": name,
        "num_qubits": circ.num_qubits,
        "num_observables": circ.num_observables,
        "graphlike_distance": g_dist,
        "ler": ler,
        "status": "PASS_FULL_D3" if g_dist >= D else f"DISTANCE_DROP (d={g_dist})",
    }


def main() -> None:
    cases = [
        (
            "1_Straight_M_ZZ_(0,0)->(2,0)",
            [_spec("Z1", 0, 0, "X_horizontal"), _spec("Z2", 2, 0, "X_horizontal")],
            [("Z1", "Z"), ("Z2", "Z")],
        ),
        (
            "2_Yellow_L_turn_right_M_ZZ_(0,0)->(1,1)",
            [_spec("Z1", 0, 0, "X_horizontal"), _spec("Z2", 1, 1, "X_vertical")],
            [("Z1", "Z"), ("Z2", "Z")],
        ),
        (
            "3_Yellow_L_turn_left_M_ZZ_(1,0)->(0,1)",
            [_spec("Z1", 1, 0, "X_vertical"), _spec("Z2", 0, 1, "X_horizontal")],
            [("Z1", "Z"), ("Z2", "Z")],
        ),
        (
            "4_L_turn_with_2x2_obstacle_detour",
            [
                _spec("Z1", 0, 0, "X_horizontal"),
                _spec("OBS1", 1, 0, "X_horizontal"),  # obstacle blocking direct (1,0)
                _spec("Z2", 2, 1, "X_vertical"),
            ],
            [("Z1", "Z"), ("Z2", "Z")],
        ),
        (
            "5_T_junction_M_ZZZ_(0,0)_(1,1)_(2,0)",
            [
                _spec("Z1", 0, 0, "X_horizontal"),
                _spec("Z2", 1, 1, "X_vertical"),
                _spec("Z3", 2, 0, "X_horizontal"),
            ],
            [("Z1", "Z"), ("Z2", "Z"), ("Z3", "Z")],
        ),
    ]
    for name, patches, target in cases:
        print(json.dumps(run_circls_case(name, patches, target), ensure_ascii=False))


if __name__ == "__main__":
    main()
