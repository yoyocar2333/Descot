"""Plot the measured seed-41001 fixed-collision and dynamic-route witness."""
from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any

import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle


ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results" / "poc_triad_2026-11-28"
SUMMARY_PATH = RESULTS / "benchmark_summary.json"
QASM_PATH = RESULTS / "generated_inputs" / "synthetic_collision_seed_41001.qasm"
OUTPUT_PATH = RESULTS / "seed_41001_comparison.png"
POSITIONS = [(0, 0), (3, 3), (6, 6), (9, 9), (12, 12)]

FIXED_COLORS = ("#315A7D", "#73558C")
TEAL = "#159A9C"
AMBER = "#E69F24"
PATCH_COLOR = "#263746"
CONFLICT_COLOR = "#D62728"


def _read_witness() -> tuple[dict[str, Any], list[list[int]], list[list[int]]]:
    summary = json.loads(SUMMARY_PATH.read_text(encoding="utf-8"))
    source = QASM_PATH.read_text(encoding="utf-8")
    gates = [
        tuple(map(int, match))
        for match in re.findall(r"^\s*cx\s+q\[(\d+)\]\s*,\s*q\[(\d+)\]\s*;", source, re.M)
    ]
    if gates != [(0, 2), (1, 3)]:
        raise ValueError(f"Unexpected seed-41001 CNOT sequence: {gates}")

    circuit = next(
        item
        for item in summary["circuits"]
        if item["name"] == "synthetic_collision_seed_41001"
    )
    if circuit["source_sha256"] != _sha256(QASM_PATH):
        raise ValueError("QASM hash does not match the benchmark record")
    if circuit["fixed_two_step"]["cx_routing_steps"] != 2:
        raise ValueError("The fixed witness no longer has two routing steps")
    if circuit["gated_triad"]["cx_routing_steps"] != 1:
        raise ValueError("The dynamic witness no longer has one routing step")

    front = next(
        item
        for item in circuit["front_decisions"]
        if item["ready_ids"] == [5, 6]
    )
    if front["fixed_collision_pairs"] != [[5, 6]]:
        raise ValueError("The expected fixed-footprint collision is absent")
    routes = {
        record["operation_id"]: record["geometry"]["xy_cells"]
        for record in front["route_records"]
        if record["accepted"]
    }
    if set(routes) != {5, 6}:
        raise ValueError(f"Expected accepted dynamic paths for ops 5 and 6; got {set(routes)}")
    if set(map(tuple, routes[5])) & set(map(tuple, routes[6])):
        raise ValueError("Recorded dynamic routes are not vertex-disjoint")
    return circuit, routes[5], routes[6]


def _sha256(path: Path) -> str:
    import hashlib

    return hashlib.sha256(path.read_bytes()).hexdigest()


def _fixed_l_path(control: int, target: int) -> list[tuple[int, int]]:
    start = POSITIONS[control]
    end = POSITIONS[target]
    control_orientation = 0
    target_orientation = 0
    if not (start[0] < end[0] and start[1] < end[1]):
        raise ValueError("This witness plot expects forward diagonal CNOTs")
    pivot = (
        (start[0] + 1, end[1])
        if not target_orientation
        else (end[0], start[1] if control_orientation else start[1] + 1)
    )
    path = [start]
    for axis in (1 if not control_orientation else 0,):
        while path[-1][axis] != pivot[axis]:
            point = list(path[-1])
            point[axis] += 1 if pivot[axis] > point[axis] else -1
            path.append(tuple(point))
    for axis in (0,):
        while path[-1][axis] != pivot[axis]:
            point = list(path[-1])
            point[axis] += 1 if pivot[axis] > point[axis] else -1
            path.append(tuple(point))
    for axis in (0, 1):
        while path[-1][axis] != end[axis]:
            point = list(path[-1])
            point[axis] += 1 if end[axis] > point[axis] else -1
            path.append(tuple(point))
    return path


def _draw_grid(ax: Any, title: str) -> None:
    ax.set_title(title, fontsize=14, fontweight="bold", pad=14)
    ax.set_xlim(-0.7, 13.2)
    ax.set_ylim(-0.7, 13.2)
    ax.set_aspect("equal", adjustable="box")
    ax.set_xticks(range(14))
    ax.set_yticks(range(14))
    ax.tick_params(labelsize=8)
    ax.set_xlabel("X coordinate")
    ax.set_ylabel("Y coordinate")
    ax.set_axisbelow(True)
    ax.add_patch(
        Rectangle(
            (-0.5, -0.5),
            11,
            11,
            facecolor="#F7F9FA",
            edgecolor="#AAB4BC",
            linewidth=1.0,
            zorder=0,
        )
    )
    for coordinate in range(11):
        ax.axvline(coordinate, color="#D9DEE3", linewidth=0.65, zorder=0.5)
        ax.axhline(coordinate, color="#D9DEE3", linewidth=0.65, zorder=0.5)
    for qubit, (x, y) in enumerate(POSITIONS):
        ax.scatter(
            [x],
            [y],
            marker="s",
            s=155,
            color=PATCH_COLOR,
            edgecolor="white",
            linewidth=0.8,
            zorder=5,
        )
        ax.annotate(
            f"q{qubit} ({x},{y})",
            (x, y),
            xytext=(7, 8),
            textcoords="offset points",
            fontsize=8,
            color=PATCH_COLOR,
            fontweight="bold",
            zorder=7,
        )
    ax.text(
        0.02,
        0.98,
        "Grid shown: 0–10; q4 is outside this grid",
        transform=ax.transAxes,
        va="top",
        fontsize=8,
        color="#59636D",
    )


def _draw_path(
    ax: Any,
    cells: list[tuple[int, int]] | list[list[int]],
    color: str,
    label: str,
    linewidth: float = 2.6,
) -> None:
    points = [(int(x), int(y)) for x, y in cells]
    ax.plot(
        [point[0] for point in points],
        [point[1] for point in points],
        color=color,
        linewidth=linewidth,
        marker="o",
        markersize=3.1,
        label=label,
        zorder=3,
    )


def main() -> None:
    circuit, dynamic_route_5, dynamic_route_6 = _read_witness()
    fixed_5 = _fixed_l_path(0, 2)
    fixed_6 = _fixed_l_path(1, 3)
    overlap = set(fixed_5) & set(fixed_6)
    if len(overlap) != 1:
        raise ValueError(f"Expected a single fixed-path crossing; got {overlap}")
    conflict = next(iter(overlap))

    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "axes.titlecolor": "#24313B",
            "axes.labelcolor": "#34414B",
        }
    )
    figure, axes = plt.subplots(1, 2, figsize=(16, 8), constrained_layout=True)
    _draw_grid(axes[0], "Fixed-Footprint Two-Step (Collision → 2 Steps)")
    _draw_path(
        axes[0],
        fixed_5,
        FIXED_COLORS[0],
        r"$CX_{0,2}$ fixed L-path",
    )
    _draw_path(
        axes[0],
        fixed_6,
        FIXED_COLORS[1],
        r"$CX_{1,3}$ fixed L-path",
    )
    axes[0].scatter(
        [conflict[0]],
        [conflict[1]],
        marker="*",
        s=330,
        color=CONFLICT_COLOR,
        edgecolor="white",
        linewidth=1.0,
        zorder=8,
    )
    axes[0].scatter(
        [conflict[0]],
        [conflict[1]],
        marker="o",
        s=560,
        facecolors="none",
        edgecolors=CONFLICT_COLOR,
        linewidths=2.0,
        zorder=7,
    )
    axes[0].annotate(
        f"shared vertex {conflict}",
        conflict,
        xytext=(14, -24),
        textcoords="offset points",
        color=CONFLICT_COLOR,
        fontsize=9,
        fontweight="bold",
        arrowprops={"arrowstyle": "->", "color": CONFLICT_COLOR},
        zorder=9,
    )
    axes[0].text(
        0.5,
        0.025,
        "Fixed paths collide at one vertex; serialize into 2 steps\n"
        "Protected idle = 18 block-z",
        transform=axes[0].transAxes,
        ha="center",
        va="bottom",
        fontsize=10,
        fontweight="bold",
        color="#24313B",
        bbox={"boxstyle": "round,pad=0.45", "facecolor": "white", "alpha": 0.92},
        zorder=10,
    )
    axes[0].legend(loc="upper left", bbox_to_anchor=(0, 0.93), fontsize=9)

    _draw_grid(
        axes[1],
        "Gated Triad POC: Hamada Detour (Disjoint → 1 Step)",
    )
    _draw_path(
        axes[1],
        dynamic_route_5,
        TEAL,
        r"op 5: $CX_{0,2}$ dynamic XY route",
        linewidth=2.8,
    )
    _draw_path(
        axes[1],
        dynamic_route_6,
        AMBER,
        r"op 6: $CX_{1,3}$ dynamic XY route",
        linewidth=2.8,
    )
    axes[1].text(
        0.5,
        0.025,
        "Both CNOTs routed simultaneously in 1 step\n"
        "(idle: 18 → 3 block-z)",
        transform=axes[1].transAxes,
        ha="center",
        va="bottom",
        fontsize=10,
        fontweight="bold",
        color="#24313B",
        bbox={"boxstyle": "round,pad=0.45", "facecolor": "white", "alpha": 0.92},
        zorder=10,
    )
    axes[1].legend(loc="upper left", bbox_to_anchor=(0, 0.93), fontsize=9)

    figure.suptitle(
        "Seed 41001 Routing Witness | Independent Abstract Geometry Adapter POC",
        fontsize=16,
        fontweight="bold",
        color="#1F2D38",
    )
    figure.text(
        0.5,
        -0.005,
        "Abstract 2D XY projection only; not a calibrated CircLS physical-routing equivalence.",
        ha="center",
        fontsize=9,
        color="#59636D",
    )
    figure.savefig(OUTPUT_PATH, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(figure)
    print(
        f"Saved {OUTPUT_PATH} ({OUTPUT_PATH.stat().st_size} bytes); "
        f"source hash verified for {circuit['name']}."
    )


if __name__ == "__main__":
    main()
