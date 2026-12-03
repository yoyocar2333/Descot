"""Run comparative scheduling experiments across all 10 Tier A/B/C benchmarks."""
from __future__ import annotations

import json
from pathlib import Path
import statistics
import sys

CLEAN_DIR = Path(__file__).resolve().parent
BENCH_DIR = CLEAN_DIR / "benchmarks"
if str(CLEAN_DIR) not in sys.path:
    sys.path.insert(0, str(CLEAN_DIR))

from preprocessor import parse_qasm_file, preprocess_circuit
from scheduler import ScheduleResult, run_scheduler


MODES = ["sequential", "fixed_parallel", "pure_2step", "2step_plus_freemove"]
TRIALS = 5

BENCHMARK_ORDER = [
    ("A", "spec_36gates_q3.qasm"),
    ("B", "bell_n4.qasm"),
    ("B", "cat_state_n4.qasm"),
    ("B", "hs4_n4.qasm"),
    ("B", "qec_en_n5.qasm"),
    ("C", "t_factory_bottleneck_n8.qasm"),
    ("C", "dense_cx_n12.qasm"),
    ("C", "mixed_dense_n16.qasm"),
    ("C", "dense_cx_n24.qasm"),
    ("C", "adder_n28_clifford_t.qasm"),
]


def _serialize_result(res: ScheduleResult, median_ms: float) -> dict:
    return {
        "circuit_name": res.circuit_name,
        "mode": res.mode,
        "width": res.width,
        "height": res.height,
        "magic_factories": [list(m) for m in res.magic_factories],
        "total_ticks": res.total_ticks,
        "routing_time_ms": round(median_ms, 4),
        "rotation_count": res.rotation_count,
        "free_move_count": res.free_move_count,
        "pure_move_count": res.pure_move_count,
        "lookahead_triggers": res.lookahead_triggers,
        "total_turns": res.total_turns,
        "squared_idle_penalty": res.squared_idle_penalty,
    }


def main() -> None:
    summary: dict[str, list] = {"circuits": []}

    for tier, fname in BENCHMARK_ORDER:
        qpath = BENCH_DIR / fname
        name, nq, raw_gates = parse_qasm_file(qpath)
        circ = preprocess_circuit(name, nq, raw_gates)
        cx_ratio = circ.summary["cx_gates"] / max(1, circ.summary["routable_gates"])
        entry = {
            "tier": tier,
            "name": name,
            "num_qubits": nq,
            "cx_ratio": round(cx_ratio, 3),
            "summary": circ.summary,
            "modes": {},
        }
        print(
            f"[{tier}] {name:24s} (q={nq:2d}, routable={circ.summary['routable_gates']:2d}, "
            f"CX={cx_ratio:.0%})"
        )
        for mode in MODES:
            times = []
            last_res: ScheduleResult | None = None
            for _ in range(TRIALS):
                res = run_scheduler(circ, mode=mode)
                times.append(res.routing_time_ms)
                last_res = res
            assert last_res is not None
            med_ms = statistics.median(times)
            entry["modes"][mode] = _serialize_result(last_res, med_ms)
            print(
                f"  {mode:15s} | ticks={last_res.total_ticks:3d} | time={med_ms:7.3f} ms | "
                f"rots={last_res.rotation_count:2d} | fm={last_res.free_move_count:2d} | "
                f"trig={last_res.lookahead_triggers:2d} | turns={last_res.total_turns:2d}"
            )
        summary["circuits"].append(entry)

    out_path = CLEAN_DIR / "results_summary.json"
    out_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nSaved summary to {out_path}")


if __name__ == "__main__":
    main()
