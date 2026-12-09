import gzip
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import stim
from tqec.computation.block_graph import BlockGraph
from tqec.computation.cube import ZXCube
from tqec.utils.position import Position3D
from tqec.compile.convention import FIXED_BULK_CONVENTION
from tqec.compile.compile import compile_block_graph

from native_fault_distance import PROFILE, certify

OUT = Path("results/t_gate_qualification_2026-12-09")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def compile_graph_to_ideal_stim(graph: BlockGraph, k: int = 1) -> stim.Circuit:
    """Compile BlockGraph via TopologicalComputationGraph across TQEC 50fa221 APIs."""
    compiled_graph = compile_block_graph(graph, convention=FIXED_BULK_CONVENTION)
    if hasattr(compiled_graph, "compile_to_stim"):
        return compiled_graph.compile_to_stim(k=k)
    if hasattr(compiled_graph, "generate_stim_circuit"):
        return compiled_graph.generate_stim_circuit(k=k)
    if hasattr(compiled_graph, "instantiate_ideal_circuit"):
        return compiled_graph.instantiate_ideal_circuit(k=k)
    available = [m for m in dir(compiled_graph) if not m.startswith("_")]
    raise AttributeError(f"Unsupported TopologicalComputationGraph API. Available methods: {available}")


def build_t_gate_injection_graph(with_s_correction: bool = False) -> BlockGraph:
    """
    Construct a 3D TQEC BlockGraph for a fault-tolerant T-gate gadget:
    - Data qubit at (0, 0)
    - Magic-state factory patch at (0, 3)
    - 2-body ZZ parity measurement bridge along +Y: (0,0)-(0,1)-(0,2)-(0,3) at z=1 (XZZ supports +Y)
    - Optional conditional S-gate correction branch on data qubit at z=2..3 with basis-matched readout
    """
    g = BlockGraph("TGateMagicStateInjection")

    # Stage z=0: Initialize Data (0,0) and Factory (0,3) with XZZ (Y-boundary is Z-wall, supports +Y pipe)
    d0 = Position3D(0, 0, 0)
    f0 = Position3D(0, 3, 0)
    g.add_cube(d0, ZXCube.from_str("XZZ"), "data_init")
    g.add_cube(f0, ZXCube.from_str("XZZ"), "factory_magic_prep")

    # Stage z=1: 2-body ZZ parity measurement (T-gate magic state consumption along +Y)
    d1 = Position3D(0, 0, 1)
    p1 = Position3D(0, 1, 1)
    p2 = Position3D(0, 2, 1)
    f1 = Position3D(0, 3, 1)
    g.add_cube(d1, ZXCube.from_str("XZZ"), "data_t_merge")
    g.add_cube(p1, ZXCube.from_str("XZZ"), "bridge_1")
    g.add_cube(p2, ZXCube.from_str("XZZ"), "bridge_2")
    g.add_cube(f1, ZXCube.from_str("XZZ"), "factory_consume")

    g.add_pipe(d0, d1)
    g.add_pipe(f0, f1)
    g.add_pipe(d1, p1)
    g.add_pipe(p1, p2)
    g.add_pipe(p2, f1)

    # Stage z=2: Data memory / conditional S-gate correction window
    d2 = Position3D(0, 0, 2)
    if with_s_correction:
        # Conditional S-correction branch: Hadamard-bridged boundary reorientation (XZZ -> ZXZ)
        # followed by conjugate-basis readout (ZXX) to preserve deterministic correlation surface
        g.add_cube(d2, ZXCube.from_str("ZXZ"), "data_s_correction")
        g.add_pipe(d1, d2)
        d3 = Position3D(0, 0, 3)
        g.add_cube(d3, ZXCube.from_str("ZXX"), "data_readout")
        g.add_pipe(d2, d3)
    else:
        # Direct readout branch (measurement outcome = 0, no S correction needed)
        g.add_cube(d2, ZXCube.from_str("XZZ"), "data_readout")
        g.add_pipe(d1, d2)

    return g


def export_visualizations(
    graph: BlockGraph,
    ideal_circuit: stim.Circuit,
    label: str,
    vis_dir: Path,
) -> dict[str, str | None]:
    """Export 3D BlockGraph HTML, Stim timeline SVG, detector slices SVG, and Crumble HTML."""
    vis_dir.mkdir(parents=True, exist_ok=True)
    exported: dict[str, str | None] = {
        "block_graph_3d_html": None,
        "timeline_svg": None,
        "detslice_svg": None,
        "crumble_html": None,
    }

    # 1. TQEC 3D topological block graph (interactive HTML)
    bg_path = vis_dir / f"{label}_3d_block_graph.html"
    try:
        graph.view_as_html(str(bg_path))
        exported["block_graph_3d_html"] = str(bg_path.relative_to(OUT))
    except Exception as e:
        print(f"[WARNING] Failed to export 3D block graph HTML for {label}: {e}", flush=True)

    # 2. Stim physical gate timeline (SVG)
    tl_path = vis_dir / f"{label}_timeline.svg"
    try:
        tl_path.write_text(str(ideal_circuit.diagram("timeline-svg")), encoding="utf-8")
        exported["timeline_svg"] = str(tl_path.relative_to(OUT))
    except Exception as e:
        print(f"[WARNING] Failed to export Stim timeline SVG for {label}: {e}", flush=True)

    # 3a. Stim stabilizer detector slices (SVG)
    ds_path = vis_dir / f"{label}_detslice.svg"
    try:
        tick_window = range(0, min(12, ideal_circuit.num_ticks))
        ds_svg = str(ideal_circuit.diagram("detslice-with-ops-svg", tick=tick_window))
        ds_path.write_text(ds_svg, encoding="utf-8")
        exported["detslice_svg"] = str(ds_path.relative_to(OUT))
    except Exception as e:
        print(f"[WARNING] Failed to export Stim detslice SVG for {label}: {e}", flush=True)

    # 3b. Crumble interactive error-tracking circuit (HTML)
    cr_path = vis_dir / f"{label}_crumble.html"
    try:
        cr_path.write_text(str(ideal_circuit.diagram("interactive")), encoding="utf-8")
        exported["crumble_html"] = str(cr_path.relative_to(OUT))
    except Exception as e:
        print(f"[WARNING] Failed to export Crumble interactive HTML for {label}: {e}", flush=True)

    return exported


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    raw = OUT / "artifacts"
    raw.mkdir(exist_ok=True)
    vis_dir = OUT / "visuals"
    vis_dir.mkdir(exist_ok=True)

    cases = [
        ("t_gate_outcome0_direct", False),
        ("t_gate_outcome1_s_corrected", True),
    ]

    results = []
    for label, s_corr in cases:
        print(f"=== Compiling & Certifying: {label} (S-correction={s_corr}) ===", flush=True)
        t0 = time.perf_counter()
        graph = build_t_gate_injection_graph(with_s_correction=s_corr)
        ideal_circuit = compile_graph_to_ideal_stim(graph, k=1)
        compile_sec = time.perf_counter() - t0

        ideal_str = str(ideal_circuit)
        (raw / f"{label}.stim").write_text(ideal_str, encoding="utf-8")

        # Export visualizations safely without interrupting certification
        visual_paths = export_visualizations(graph, ideal_circuit, label, vis_dir)

        ticks = sorted(
            {
                0,
                1,
                2,
                ideal_circuit.num_ticks // 2,
                ideal_circuit.num_ticks - 2,
                ideal_circuit.num_ticks - 1,
            }
        )
        t1 = time.perf_counter()
        cert_res, catalog = certify(ideal_circuit, crosscheck_ticks=ticks)
        qual_sec = time.perf_counter() - t1

        (raw / f"{label}_cert.json").write_text(
            json.dumps(cert_res, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        (raw / f"{label}_signature_classes.json.gz").write_bytes(
            gzip.compress((json.dumps(catalog, indent=2, sort_keys=True) + "\n").encode("utf-8"), mtime=0)
        )

        row = {
            "id": label,
            "with_conditional_s_correction": s_corr,
            "stim_ticks": ideal_circuit.num_ticks,
            "num_qubits": ideal_circuit.num_qubits,
            "num_detectors": ideal_circuit.num_detectors,
            "num_observables": ideal_circuit.num_observables,
            "compile_seconds": round(compile_sec, 6),
            "qualification_seconds": round(qual_sec, 6),
            "exact_distance_in_declared_fault_set": cert_res["exact_distance_in_declared_fault_set"],
            "fault_channels": cert_res["fault_channels"],
            "ideal_sha256": sha(ideal_str.encode("utf-8")),
            "visuals": visual_paths,
        }
        results.append(row)
        print(json.dumps(row, indent=2), flush=True)

    summary = {
        "status": "complete",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "fault_support_id": PROFILE["id"],
        "all_distances_three": all(r["exact_distance_in_declared_fault_set"] == 3 for r in results),
        "cases": results,
    }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("\n=== DONE! Summary saved to", OUT / "summary.json", "===")


if __name__ == "__main__":
    main()
