"""Run the isolated, reproducible multi-circuit Triad geometry-adapter POC."""
from __future__ import annotations

import json
import shutil
import statistics
import subprocess
import time
from pathlib import Path
from typing import Any

from poc_triad_router import (
    DEFAULT_OUTPUT,
    ROOT,
    HamadaOracle,
    _gated_adapter,
    _two_step_fixed,
    load_program,
    schedule_metrics,
    sha256_file,
)

RUNS = 10
SEED = 1
SPACING = 3
BUDGET = 48
TOP_K = 8
SYNTHETIC_GATES = [
    ((0, 2), (1, 3)),
    ((0, 2), (1, 4)),
    ((0, 3), (1, 4)),
    ((0, 3), (2, 4)),
    ((1, 3), (2, 4)),
]
OUTPUT_JSON = DEFAULT_OUTPUT / "benchmark_summary.json"
OUTPUT_MARKDOWN = DEFAULT_OUTPUT / "benchmark_summary.md"
GENERATED_INPUTS = DEFAULT_OUTPUT / "generated_inputs"


def _write_generated_inputs(count: int) -> list[Path]:
    GENERATED_INPUTS.mkdir(parents=True, exist_ok=True)
    paths = []
    for seed, gates in enumerate(SYNTHETIC_GATES[:count], start=41001):
        path = GENERATED_INPUTS / f"synthetic_collision_seed_{seed}.qasm"
        lines = [
            "OPENQASM 2.0;",
            'include "qelib1.inc";',
            "qreg q[5];",
        ]
        phase_gates = ("t", "tdg", "s", "sdg", "t")
        lines.extend(
            f"{gate} q[{qubit}];"
            for qubit, gate in enumerate(phase_gates)
        )
        lines.extend(f"cx q[{control}],q[{target}];" for control, target in gates)
        content = "\n".join(lines) + "\n"
        if path.exists():
            if path.read_text(encoding="utf-8") != content:
                raise FileExistsError(
                    f"Refusing to overwrite changed POC input: {path}"
                )
        else:
            path.write_text(content, encoding="utf-8")
        paths.append(path)
    return paths


def _eligible_program(path: Path) -> tuple[dict[str, Any] | None, str | None]:
    try:
        program = load_program(path)
        fixed = _two_step_fixed(program, SPACING, SEED, BUDGET, None)
        return ({**program, "_fixed_schedule": fixed}, None)
    except (ValueError, AssertionError, RuntimeError) as error:
        return None, f"{type(error).__name__}: {error}"


def _scan_local_qasms() -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    paths = sorted(
        {
            *((ROOT / "benchmarks").rglob("*.qasm")),
            *((ROOT / "results").rglob("*.qasm")),
        }
    )
    excluded = GENERATED_INPUTS.resolve()
    scanned = []
    eligible = []
    for path in paths:
        if path.resolve().is_relative_to(excluded):
            continue
        program, reason = _eligible_program(path)
        record = {
            "path": str(path.relative_to(ROOT)),
            "sha256": sha256_file(path),
            "eligible_for_adapter": program is not None,
            "reason": reason,
        }
        scanned.append(record)
        if program is not None:
            fixed = program["_fixed_schedule"]
            collision_fronts = [
                front
                for front in fixed["fronts"]
                if front["fixed_collision_pairs"]
            ]
            record["fixed_collision_fronts"] = len(collision_fronts)
            eligible.append(
                {
                    "path": path,
                    "program": program,
                    "fixed": fixed,
                    "fixed_collision_fronts": len(collision_fronts),
                }
            )
    return eligible, scanned


def _load_cases() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    eligible, scanned = _scan_local_qasms()
    actual_collisions = sum(
        item["fixed_collision_fronts"] > 0 for item in eligible
    )
    supplement_count = max(0, 5 - actual_collisions)
    generated = _write_generated_inputs(supplement_count)
    for path in generated:
        program, reason = _eligible_program(path)
        if program is None:
            raise RuntimeError(f"Generated POC input is not eligible: {reason}")
        fixed = program["_fixed_schedule"]
        collision_fronts = [
            front
            for front in fixed["fronts"]
            if front["fixed_collision_pairs"]
        ]
        if not collision_fronts:
            raise AssertionError(f"Generated input has no fixed collision: {path}")
        eligible.append(
            {
                "path": path,
                "program": program,
                "fixed": fixed,
                "fixed_collision_fronts": len(collision_fronts),
            }
        )
        scanned.append(
            {
                "path": str(path.relative_to(ROOT)),
                "sha256": sha256_file(path),
                "eligible_for_adapter": True,
                "reason": None,
                "fixed_collision_fronts": len(collision_fronts),
                "generated": True,
            }
        )
    eligible.sort(key=lambda item: str(item["path"]))
    if sum(item["fixed_collision_fronts"] > 0 for item in eligible) < 5:
        raise AssertionError("The collision benchmark set must contain five cases")
    return eligible, scanned


def _compile_oracle() -> tuple[Path, dict[str, str]]:
    DEFAULT_OUTPUT.mkdir(parents=True, exist_ok=True)
    binary = DEFAULT_OUTPUT / "poc_triad_path_oracle.exe"
    source = ROOT / "poc_triad_path_oracle.cpp"
    build = {"compiler": "existing_binary", "stdout": "", "stderr": ""}
    if binary.exists():
        return binary, build
    compiler = shutil.which("g++")
    if compiler is None:
        raise RuntimeError(
            "Hamada oracle binary is absent and g++ is unavailable; "
            "no external dependencies were installed."
        )
    result = subprocess.run(
        [
            compiler,
            "-std=c++17",
            "-O2",
            "-Wall",
            "-Wextra",
            str(source),
            "-o",
            str(binary),
        ],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    build = {
        "compiler": compiler,
        "stdout": result.stdout,
        "stderr": result.stderr,
    }
    return binary, build


def _time_once(
    program: dict[str, Any],
    fixed: dict[str, Any],
    oracle: HamadaOracle,
) -> dict[str, Any]:
    started = time.perf_counter()
    gated = _gated_adapter(
        program,
        fixed,
        SPACING,
        SEED,
        BUDGET,
        TOP_K,
        oracle=oracle,
    )
    elapsed = time.perf_counter() - started
    if not gated["complete"]:
        raise RuntimeError("The gated POC did not complete the source DAG")
    return {
        "wall_seconds": elapsed,
        "oracle_kernel_seconds": gated["dynamic_kernel_seconds"],
        "python_and_ipc_seconds": max(
            0.0, elapsed - gated["dynamic_kernel_seconds"]
        ),
        "dynamic_route_calls": gated["dynamic_route_calls"],
        "schedule": gated,
    }


def _benchmark_case(
    case: dict[str, Any], oracle: HamadaOracle
) -> dict[str, Any]:
    program = case["program"]
    fixed = case["fixed"]
    fixed_samples = []
    for _ in range(RUNS):
        started = time.perf_counter()
        repeated = _two_step_fixed(program, SPACING, SEED, BUDGET, None)
        fixed_samples.append(time.perf_counter() - started)
        if not repeated["complete"]:
            raise RuntimeError("Fixed lookahead baseline did not complete")
    gated_samples = [
        _time_once(program, fixed, oracle) for _ in range(RUNS)
    ]
    fixed_metrics = schedule_metrics(program, fixed)
    gated_metrics = schedule_metrics(program, gated_samples[0]["schedule"])
    if fixed_metrics is None or gated_metrics is None:
        raise RuntimeError("Missing complete schedule metrics")
    selected_fronts = gated_samples[0]["schedule"]["fronts"]
    operation_counts = program["operation_counts"]
    return {
        "name": case["path"].stem,
        "source": str(case["path"].relative_to(ROOT)),
        "source_sha256": sha256_file(case["path"]),
        "logical_qubits": program["logical_qubits"],
        "gate_count": len(program["operations"]),
        "cx_count": operation_counts.get("cx", 0),
        "t_count_t_plus_tdg": (
            operation_counts.get("t", 0) + operation_counts.get("tdg", 0)
        ),
        "phase_gate_counts": {
            name: operation_counts.get(name, 0)
            for name in ("t", "tdg", "s", "sdg")
        },
        "fixed_collision_fronts": case["fixed_collision_fronts"],
        "fixed_collision_pair_count": sum(
            len(front["fixed_collision_pairs"])
            for front in fixed["fronts"]
        ),
        "dynamic_route_calls": gated_samples[0]["dynamic_route_calls"],
        "l_turn_used_count": sum(
            front["l_turn_used_count"] or 0 for front in selected_fronts
        ),
        "fixed_two_step": {
            "cx_routing_steps": fixed_metrics["cx_routing_steps"],
            "protected_idle_volume_block_z": fixed_metrics[
                "protected_idle_volume_block_z"
            ],
            "scheduler_only_median_ms": (
                statistics.median(fixed_samples) * 1000
            ),
        },
        "gated_triad": {
            "cx_routing_steps": gated_metrics["cx_routing_steps"],
            "protected_idle_volume_block_z": gated_metrics[
                "protected_idle_volume_block_z"
            ],
            "scheduler_only_median_ms": statistics.median(
                sample["wall_seconds"] for sample in gated_samples
            )
            * 1000,
            "hamada_kernel_median_ms": statistics.median(
                sample["oracle_kernel_seconds"] for sample in gated_samples
            )
            * 1000,
            "python_and_ipc_overhead_median_ms": statistics.median(
                sample["python_and_ipc_seconds"] for sample in gated_samples
            )
            * 1000,
        },
        "change": {
            "cx_routing_steps": (
                gated_metrics["cx_routing_steps"]
                - fixed_metrics["cx_routing_steps"]
            ),
            "protected_idle_volume_block_z": (
                gated_metrics["protected_idle_volume_block_z"]
                - fixed_metrics["protected_idle_volume_block_z"]
            ),
        },
        "front_decisions": selected_fronts,
    }


def _render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# 獨立幾何 Adapter POC 補充實驗",
        "",
        f"- 固定 seed：`{SEED}`；spacing：`{SPACING}`；Top-K：`{TOP_K}`；每案重複：`{RUNS}` 次。",
        "- 此為隔離 POC 結果，不屬於、亦不更改凍結簡報的 One48 / Two48 / Author + Two 數據。",
        "- 排程時間排除 oracle 子程序啟動與編譯；Hamada C++ 內部 kernel 時間另列。Python+IPC 時間為 scheduler wall time 減去 C++ kernel 內部計時。",
        "- protected idle 是 H/CX=3 block-z 的邏輯 data-patch profile，不是實體編譯量。`dynamic_route_calls` 包含當前候選及下一 front rollout 的所有 Hamada 路徑查詢；`turned detours` 是實際選用、XY 至少轉向一次的路徑數。",
        "",
        "## 實測比較",
        "",
        "| 電路 | gates | CX | T+Tdg | collision fronts | dynamic calls | turned detours | Fixed steps | Gated steps | Δ steps | Fixed idle (block-z) | Gated idle (block-z) | Δ idle | Fixed ms | Gated ms | Hamada kernel ms | Python+IPC ms |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for item in report["circuits"]:
        fixed = item["fixed_two_step"]
        gated = item["gated_triad"]
        lines.append(
            "| {name} | {gates} | {cx} | {t} | {collisions} | {calls} | {turns} | {fixed_steps} | {gated_steps} | {step_delta:+d} | {fixed_idle} | {gated_idle} | {idle_delta:+d} | {fixed_ms:.4f} | {gated_ms:.4f} | {kernel_ms:.4f} | {python_ms:.4f} |".format(
                name=item["name"],
                gates=item["gate_count"],
                cx=item["cx_count"],
                t=item["t_count_t_plus_tdg"],
                collisions=item["fixed_collision_fronts"],
                calls=item["dynamic_route_calls"],
                turns=item["l_turn_used_count"],
                fixed_steps=fixed["cx_routing_steps"],
                gated_steps=gated["cx_routing_steps"],
                step_delta=item["change"]["cx_routing_steps"],
                fixed_idle=fixed["protected_idle_volume_block_z"],
                gated_idle=gated["protected_idle_volume_block_z"],
                idle_delta=item["change"]["protected_idle_volume_block_z"],
                fixed_ms=fixed["scheduler_only_median_ms"],
                gated_ms=gated["scheduler_only_median_ms"],
                kernel_ms=gated["hamada_kernel_median_ms"],
                python_ms=gated["python_and_ipc_overhead_median_ms"],
            )
        )
    lines.extend(
        [
            "",
            "## 掃描與相容性",
            "",
            f"- 掃描 `.qasm`：{report['scan']['qasm_files_scanned']} 個；固定 POC 模型可排程：{report['scan']['eligible_files']} 個；掃描到既有碰撞案例：{report['scan']['existing_collision_circuits']} 個。",
            f"- 固定 seed 合成補充：{report['scan']['generated_collision_circuits']} 個；完整碰撞案例：{report['scan']['collision_test_circuits']} 個。",
            "- 幾何檢查是明確 2D abstract geometric/turn adapter：投影後四連通且不重複頂點、避開其他活體 patch 與已保留路徑、檢查 Hamada XY 整數格的 checkerboard bipartite parity，並記錄 XY 轉角數。XY→CircLS coarse-cell 只是假設 identity scale、未校準；這不是 CircLS 原生 boundary/X-Z orientation 規則，也不證明 Hamada CNOT 與 joint-Pauli 物理語義等價。",
            "- 已支援並保留 `t`, `tdg`, `s`, `sdg` 操作；此 POC 將它們建模為零 routing-time 的單量子位元操作，沒有執行完整物理編譯。",
            "",
            "## 重播資料",
            "",
            "- 每個 source path、SHA-256、逐 front 決策、候選 R1/R2、動態路徑與 timing 元件均記錄在本 JSON 的 `circuits` 與 `scan` 欄位。",
            f"- 預先已存在的 Hamada binary：`{report['oracle_build']['compiler']}`；編譯／程序啟動時間不計入 scheduler-only timing。",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    cases, scanned = _load_cases()
    binary, build = _compile_oracle()
    results = []
    with HamadaOracle(binary) as oracle:
        for case in cases:
            results.append(_benchmark_case(case, oracle))
    collision_count = sum(
        case["fixed_collision_fronts"] > 0 for case in cases
    )
    report = {
        "study_label": "獨立幾何 Adapter POC 補充實驗",
        "poc_only_not_frozen_presentation_data": True,
        "protocol": {
            "runs_per_circuit": RUNS,
            "seed": SEED,
            "spacing": SPACING,
            "fixed_lookahead_budget": BUDGET,
            "dynamic_top_k": TOP_K,
            "oracle_algorithm": "Hamada MeetInTheMiddle",
            "phase_gates": {
                "supported": ["t", "tdg", "s", "sdg"],
                "time_policy": "zero routing-time, retained in source DAG",
            },
            "geometry_adapter": {
                "projection": "XYZ to XY; collapse consecutive duplicate XY",
                "xy_to_circls_coarse_cell": (
                    "identity scale is an explicit uncalibrated adapter "
                    "assumption; not a verified CircLS coordinate mapping"
                ),
                "coordinate_scale_calibrated": False,
                "connectivity": "four-connected",
                "live_patch_collision": "reject except own endpoints",
                "route_collision": "vertex-disjoint within a time slice",
                "checkerboard_parity": (
                    "projected path edge-count parity equals endpoint "
                    "checkerboard parity"
                ),
                "simple_orthogonal_polyline_required": True,
                "l_turn_used_count_definition": (
                    "selected routes with at least one XY direction change"
                ),
                "native_circls_equivalence_claimed": False,
            },
            "timing_scope": (
                "Python scheduler wall time with a prestarted oracle process; "
                "C++ internal setup+find_path timer reported separately; "
                "oracle process startup and compilation excluded."
            ),
        },
        "scan": {
            "qasm_files_scanned": len(scanned),
            "eligible_files": sum(
                bool(item["eligible_for_adapter"]) for item in scanned
            ),
            "existing_collision_circuits": sum(
                bool(item.get("fixed_collision_fronts", 0))
                and not item.get("generated", False)
                for item in scanned
            ),
            "generated_collision_circuits": sum(
                bool(item.get("generated")) for item in scanned
            ),
            "collision_test_circuits": collision_count,
            "records": scanned,
        },
        "oracle_build": build,
        "source_manifest": {
            "poc_triad_router.py": sha256_file(
                ROOT / "poc_triad_router.py"
            ),
            "poc_triad_path_oracle.cpp": sha256_file(
                ROOT / "poc_triad_path_oracle.cpp"
            ),
            "run_poc_triad_benchmark.py": sha256_file(
                ROOT / "run_poc_triad_benchmark.py"
            ),
        },
        "circuits": results,
        "boundary": {
            "frozen_baseline_files_modified": False,
            "frozen_presentation_data_modified": False,
            "external_heavy_dependencies_installed": False,
            "physical_compile_performed": False,
            "research_shots": 0,
        },
    }
    DEFAULT_OUTPUT.mkdir(parents=True, exist_ok=True)
    OUTPUT_JSON.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    OUTPUT_MARKDOWN.write_text(_render_markdown(report), encoding="utf-8")
    print(OUTPUT_MARKDOWN)
    print(f"Circuits={len(results)} collision_cases={collision_count}")
    for item in results:
        print(
            item["name"],
            item["fixed_two_step"]["cx_routing_steps"],
            item["gated_triad"]["cx_routing_steps"],
            item["dynamic_route_calls"],
        )


if __name__ == "__main__":
    main()
