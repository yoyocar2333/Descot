"""Run Phase 1 complete combination matrix: Circuits A-E and simon_n6 9-grid / XZ permutations."""
from __future__ import annotations

import itertools
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from tactical_scheduler import GateOp, TacticalConfig, run_tactical_schedule


def _circuit_a_rot_cnot() -> tuple[list[GateOp], dict[int, tuple[int, int]], dict[int, str]]:
    """Circuit A: Rotation -> CNOT (q0=(1,1) needs Z on E, q1=(3,1) needs X on W;
    initially q0 is 'V' so E is Z? Wait: 'V' has E/W='Z', 'H' has E/W='X'.
    Give q0='H' (E=X, blocked!) and q1='V' (W=Z, blocked!) so rotation unlocks CNOT."""
    ops = [GateOp(0, "cx", (0, 1))]
    pos = {0: (1, 1), 1: (3, 1)}
    ori = {0: "H", 1: "H"}  # q0 E=X (needs Z!), q1 W=X (OK). Rotating q0 fixes it!
    return ops, pos, ori


def _circuit_b_cnot_cnot() -> tuple[list[GateOp], dict[int, tuple[int, int]], dict[int, str]]:
    """Circuit B: CNOT -> CNOT sharing ancilla/corridor."""
    ops = [
        GateOp(0, "cx", (0, 2)),
        GateOp(1, "cx", (1, 3)),
    ]
    pos = {0: (1, 1), 1: (1, 3), 2: (3, 1), 3: (3, 3)}
    ori = {0: "V", 1: "V", 2: "H", 3: "H"}
    return ops, pos, ori


def _circuit_c_rot_move_cnot() -> tuple[list[GateOp], dict[int, tuple[int, int]], dict[int, str]]:
    """Circuit C: Rotation -> Move -> CNOT (q0 boxed on E/W by neighbor, must move or rotate)."""
    ops = [
        GateOp(0, "h", (0,)),
        GateOp(1, "cx", (0, 1), predecessors=(0,)),
    ]
    pos = {0: (1, 2), 1: (3, 2)}
    ori = {0: "V", 1: "H"}  # After H, q0 becomes 'H' (E=X), needs rotate or move to N/S Z-edge
    return ops, pos, ori


def _circuit_d_cnot_move() -> tuple[list[GateOp], dict[int, tuple[int, int]], dict[int, str]]:
    """Circuit D: CNOT + Move tactical overlap test."""
    ops = [
        GateOp(0, "cx", (0, 1)),
        GateOp(1, "cx", (0, 2), predecessors=(0,)),
    ]
    pos = {0: (1, 2), 1: (3, 2), 2: (1, 4)}
    ori = {0: "V", 1: "H", 2: "H"}
    return ops, pos, ori


def _simon_n6_ops() -> list[GateOp]:
    """Exact lowered simon_n6 (6 qubits, 2 CCX -> 6 CX each + H/X/barrier/measure)."""
    # Exact gate sequence from benchmarks/public_2026-11-02/qasmbench/simon_n6.qasm
    # Lowered CCX(a, b, c) = 6 CX + T/Tdg/H (where T/Tdg/X are 0-tick in this Phase 1 model)
    raw = [
        ("h", (0,)), ("h", (1,)), ("h", (2,)),
        ("cx", (2, 4)), ("x", (3,)), ("cx", (2, 3)),
        # CCX(0, 1, 3) lowered to 6 CX + 2 H
        ("h", (3,)), ("cx", (1, 3)), ("cx", (0, 3)), ("cx", (1, 3)),
        ("cx", (0, 3)), ("cx", (0, 1)), ("cx", (0, 1)), ("h", (3,)),
        ("x", (0,)), ("x", (1,)),
        # CCX(0, 1, 3)
        ("h", (3,)), ("cx", (1, 3)), ("cx", (0, 3)), ("cx", (1, 3)),
        ("cx", (0, 3)), ("cx", (0, 1)), ("cx", (0, 1)), ("h", (3,)),
        ("x", (0,)), ("x", (1,)), ("x", (3,)),
        ("h", (0,)), ("h", (1,)), ("h", (2,)),
        ("measure", (0,)), ("measure", (1,)), ("measure", (2,)),
        ("measure", (3,)), ("measure", (4,)), ("measure", (5,)),
    ]
    ops: list[GateOp] = []
    last_q: dict[int, int] = {}
    for idx, (name, qs) in enumerate(raw):
        preds = tuple(sorted({last_q[q] for q in qs if q in last_q}))
        ops.append(GateOp(idx, name, qs, preds))
        for q in qs:
            last_q[q] = idx
    return ops


def main() -> None:
    out_dir = Path(__file__).resolve().parent
    records: list[dict] = []

    # Part 1: Circuits A-D across all 4 tactical feature configs x 4 search modes
    micro_circuits = {
        "Circuit_A_Rot_CNOT": _circuit_a_rot_cnot(),
        "Circuit_B_CNOT_CNOT": _circuit_b_cnot_cnot(),
        "Circuit_C_Rot_Move_CNOT": _circuit_c_rot_move_cnot(),
        "Circuit_D_CNOT_Move": _circuit_d_cnot_move(),
    }
    feature_sets = [
        ("Static_Base", False, False, False),
        ("1T_CX_2T_Rot", True, True, False),
        ("1T_CX_2T_Rot_FreeMove", True, True, True),
    ]
    modes = [(0, "Mode0_Greedy"), (1, "Mode1_OneStep"), (2, "Mode2_TwoStep"), (3, "Mode3_TwoTick")]

    for cname, (ops, pos, ori) in micro_circuits.items():
        for fname, c1, r2, fm in feature_sets:
            for mode_id, mname in modes:
                cfg = TacticalConfig(
                    width=5, height=5,
                    allow_1tick_cnot=c1,
                    allow_2tick_rotate=r2,
                    allow_free_move=fm,
                    search_mode=mode_id,
                    max_ticks=40,
                )
                res = run_tactical_schedule(ops, pos, ori, cfg)
                records.append({
                    "circuit": cname,
                    "feature_set": fname,
                    "scheduler": mname,
                    "placement": {str(k): list(v) for k, v in pos.items()},
                    "init_ori": ori,
                    **{k: v for k, v in res.items() if k != "operations"},
                })

    # Part 2: Circuit E (simon_n6) on 9x9 SquareSparse 9-grid (6-of-9 positions x XZ initializations)
    simon_ops = _simon_n6_ops()
    # 9-grid coordinates from user's uploaded image:
    # (2,2), (4,2), (6,2), (2,4), (4,4), (6,4), (2,6), (4,6), (6,6)
    placements_9grid = {
        "Image_Exact_Placement": {0: (2, 2), 1: (2, 4), 2: (2, 6), 3: (6, 6), 4: (4, 4), 5: (4, 6)},
        "Compact_2x3_Cluster":   {0: (2, 2), 1: (4, 2), 2: (2, 4), 3: (4, 4), 4: (2, 6), 5: (4, 6)},
        "Diagonal_Spread":       {0: (2, 2), 1: (4, 4), 2: (6, 6), 3: (6, 2), 4: (2, 6), 5: (4, 2)},
    }
    xz_inits = {
        "Image_XZ_Mixed":  {0: "H", 1: "H", 2: "H", 3: "H", 4: "V", 5: "V"},
        "Uniform_H":       {q: "H" for q in range(6)},
        "Uniform_V":       {q: "V" for q in range(6)},
        "Alternating_HV":  {q: ("H" if q % 2 == 0 else "V") for q in range(6)},
        "EdgeAware_Simon": {0: "V", 1: "V", 2: "V", 3: "H", 4: "H", 5: "H"},  # q0,q1,q2 after H become H (Z on N/S, X on E/W)
    }

    for pname, pos in placements_9grid.items():
        for xname, ori in xz_inits.items():
            for fname, c1, r2, fm in feature_sets:
                for mode_id, mname in [(0, "Mode0_Greedy"), (2, "Mode2_TwoStep"), (3, "Mode3_TwoTick")]:
                    cfg = TacticalConfig(
                        width=9, height=9,
                        allow_1tick_cnot=c1,
                        allow_2tick_rotate=r2,
                        allow_free_move=fm,
                        search_mode=mode_id,
                        max_ticks=80,
                        beam_width=8,
                    )
                    res = run_tactical_schedule(simon_ops, pos, ori, cfg)
                    records.append({
                        "circuit": "Circuit_E_simon_n6",
                        "placement_name": pname,
                        "xz_init_name": xname,
                        "feature_set": fname,
                        "scheduler": mname,
                        **{k: v for k, v in res.items() if k != "operations"},
                    })

    (out_dir / "phase1_summary.json").write_text(json.dumps(records, indent=2), encoding="utf-8")

    # Render Markdown comparison tables
    md = ["# Phase 1 實驗全組合對照表（Circuit A–E + `simon_n6` 9 宮格／XZ 初始化排列）\n"]
    md.append("## 1. Circuit A–D 微單元測試對照表\n")
    md.append("| Circuit | Feature Set | Scheduler | Status | Ticks | Total Vol | Peak WS | Search Nodes |\n|---|---|---|---|---:|---:|---:|---:|")
    for r in records:
        if r["circuit"] == "Circuit_E_simon_n6":
            continue
        vol = r.get("volume", {}).get("total", "-")
        pws = r.get("peak_workspace", "-")
        nodes = r.get("search_cost", {}).get("nodes", "-")
        md.append(f"| {r['circuit']} | {r['feature_set']} | {r['scheduler']} | {r['status']} | {r['ticks']} | {vol} | {pws} | {nodes} |")

    md.append("\n## 2. Circuit E (`simon_n6`) 9 宮格 Placement × X/Z 初始化排列對照表\n")
    md.append("| Placement | XZ Init | Feature Set | Scheduler | Status | Ticks | Total Vol | V_op / V_ws / V_rt / V_wait | Peak WS |\n|---|---|---|---|---|---:|---:|---|---:|")
    for r in records:
        if r["circuit"] != "Circuit_E_simon_n6":
            continue
        v = r.get("volume", {})
        v_str = f"{v.get('V_operation','-')}/{v.get('V_workspace','-')}/{v.get('V_routing','-')}/{v.get('V_waiting','-')}" if v else "-"
        md.append(
            f"| {r['placement_name']} | {r['xz_init_name']} | {r['feature_set']} | {r['scheduler']} | "
            f"{r['status']} | {r['ticks']} | {v.get('total', '-')} | {v_str} | {r.get('peak_workspace', '-')} |"
        )

    (out_dir / "phase1_summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"Completed {len(records)} Phase 1 runs -> phase1_summary.md")


if __name__ == "__main__":
    main()
