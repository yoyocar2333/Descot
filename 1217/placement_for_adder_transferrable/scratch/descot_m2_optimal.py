from __future__ import annotations
import importlib
import inspect
from pathlib import Path
import sys
import numpy as np


def ensure_repo_and_load(repo_dir: Path, workspace_dir: Path | None = None):
    candidates = [
        Path("/content/clean_restored"),
        repo_dir / "clean",
        repo_dir,
    ]
    pkg_dir = None
    for base in candidates:
        if base.exists():
            found = list(base.rglob("scheduler.py"))
            if found:
                pkg_dir = found[0].parent
                break
    if pkg_dir is None:
        raise FileNotFoundError("找不到 clean/scheduler.py")

    if str(pkg_dir) not in sys.path:
        sys.path.insert(0, str(pkg_dir))

    import preprocessor
    import scheduler as orig_sched
    importlib.reload(preprocessor)
    importlib.reload(orig_sched)

    qasm_list = (
        list(Path("/content").glob("adder_n28_clifford_t.qasm"))
        + list(pkg_dir.rglob("adder_n28_clifford_t.qasm"))
        + list(repo_dir.rglob("adder_n28_clifford_t.qasm"))
    )
    if not qasm_list:
        raise FileNotFoundError("找不到 adder_n28_clifford_t.qasm")
    qasm_path = qasm_list[0]

    raw_out = preprocessor.parse_qasm_file(str(qasm_path))
    if isinstance(raw_out, preprocessor.PreprocessedCircuit):
        circuit = raw_out
    elif isinstance(raw_out, tuple) and any(isinstance(x, preprocessor.PreprocessedCircuit) for x in raw_out):
        circuit = next(x for x in raw_out if isinstance(x, preprocessor.PreprocessedCircuit))
    else:
        circuit = None
        for name, fn in inspect.getmembers(preprocessor, inspect.isfunction):
            if fn.__module__ != preprocessor.__name__ or name == "parse_qasm_file":
                continue
            for args in [(raw_out,), raw_out if isinstance(raw_out, tuple) else (), (qasm_path.stem, *raw_out) if isinstance(raw_out, tuple) else ()]:
                try:
                    cand = fn(*args)
                    if isinstance(cand, preprocessor.PreprocessedCircuit):
                        circuit = cand
                        break
                except Exception:
                    pass
            if circuit is not None:
                break
    assert isinstance(circuit, preprocessor.PreprocessedCircuit), "無法解析 PreprocessedCircuit"
    return orig_sched, circuit


def opening_deliberate_yield_mapping(orig_sched, circuit, islands, magic_list, w, h):
    return orig_sched.dag_aware_island_mapping(circuit, islands, magic_list, max_per_island=4)


def build_heat_grid_from_baseline(orig_sched, circuit, w, h, init_pos, magic_list, cell_roles):
    heat = np.zeros((h, w), dtype=float)
    cx_ops = [op for op in circuit.routable_ops.values() if op.op == "cx"]
    for op in cx_ops:
        c, t = op.qubits
        x0, y0 = init_pos[c]
        x1, y1 = init_pos[t]
        for x in range(min(x0, x1), max(x0, x1) + 1):
            heat[y0, x] += 0.5
        for y in range(min(y0, y1), max(y0, y1) + 1):
            heat[y, x1] += 0.5
    if heat.max() > 0:
        heat /= heat.max()
    return heat


def strict_audit_trace(sched_mod, circ, tick_records, op_exec_log, m_list, p_ticks, f_per_port, *args, **kwargs):
    violations = []
    n_q = circ.num_qubits
    magic_set = set(m_list)

    if len(op_exec_log) != len(circ.routable_ops):
        violations.append(f"Incomplete ops: {len(op_exec_log)}/{len(circ.routable_ops)}")

    for gid, op in circ.routable_ops.items():
        if gid not in op_exec_log:
            continue
        ts = op_exec_log[gid]["t_start"]
        for p in op.predecessors:
            if p in op_exec_log and op_exec_log[p]["t_end"] > ts:
                violations.append(f"DAG causality error: g{p} -> g{gid}")

    for idx, rec in enumerate(tick_records):
        pos_a = rec.get("positions_after", {})
        if len(set(pos_a.values())) != n_q:
            violations.append(f"Tick {idx}: Qubit overlap")
        if set(pos_a.values()) & magic_set:
            violations.append(f"Tick {idx}: Qubit stepped on factory")

        used_tiles = set()
        for ev in rec.get("events", []):
            path = ev.get("path", [])
            for tile in path[1:-1]:
                if tile in used_tiles:
                    violations.append(f"Tick {idx}: Corridor double-booked at {tile}")
                used_tiles.add(tile)
    return violations
