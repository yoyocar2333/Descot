"""QASM parser, DAG builder, ASAP earliest-start and ALAP remaining-depth bounds."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple


@dataclass(frozen=True)
class GateOp:
    gid: int
    name: str              # "cx", "t", "tdg", "h", etc.
    qubits: Tuple[int, ...]
    duration: int          # nominal minimum duration (1 for cx/t/h)
    preds: Tuple[int, ...]
    succs: Tuple[int, ...]
    asap: int              # earliest possible start tick (0-indexed)
    rem_ticks: int         # minimum ticks from start of this gate to circuit end (ALAP bound: t <= T - rem_ticks)


def parse_qasm_dag(
    qasm_path: str | Path,
    h_duration: int = 1,
    max_gates: int | None = None,
) -> Tuple[int, List[GateOp]]:
    """
    Parse OpenQASM 2.0 into a list of GateOps with exact qubit-order DAG edges,
    ASAP earliest-start lower bounds, and ALAP remaining-tick bounds.
    """
    n_qubits = 0
    raw_ops: List[Tuple[str, Tuple[int, ...]]] = []

    with open(qasm_path, "r", encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if not s or s.startswith("//"):
                continue
            if s.startswith(("OPENQASM", "include", "creg", "barrier")):
                continue
            if s.startswith("qreg"):
                lb = s.index("[") + 1
                rb = s.index("]")
                n_qubits = int(s[lb:rb])
                continue
            s = s.rstrip(";").strip()
            parts = s.replace(",", " ").split()
            if not parts:
                continue
            gname = parts[0].lower()
            qs = []
            for tok in parts[1:]:
                if "[" in tok and "]" in tok:
                    qs.append(int(tok[tok.index("[") + 1 : tok.index("]")]))
            if gname == "ccx" and len(qs) == 3:
                a, b, c = qs
                # Exact Qiskit 2.5.2 7-T / 6-CX Toffoli decomposition
                raw_ops.extend([
                    ("h", (c,)), ("cx", (b, c)), ("tdg", (c,)), ("cx", (a, c)),
                    ("t", (c,)), ("cx", (b, c)), ("tdg", (c,)), ("cx", (a, c)),
                    ("t", (b,)), ("t", (c,)), ("h", (c,)), ("cx", (a, b)),
                    ("t", (a,)), ("tdg", (b,)), ("cx", (a, b)),
                ])
                if max_gates is not None and len(raw_ops) >= max_gates:
                    raw_ops = raw_ops[:max_gates]
                    break
                continue
            if gname == "measure" and qs:
                raw_ops.append(("measure", (qs[0],)))
                if max_gates is not None and len(raw_ops) >= max_gates:
                    break
                continue
            if qs:
                raw_ops.append((gname, tuple(qs)))
                if max_gates is not None and len(raw_ops) >= max_gates:
                    break

    last_on_qubit: Dict[int, int] = {}
    preds_map: List[List[int]] = [[] for _ in raw_ops]
    succs_map: List[List[int]] = [[] for _ in raw_ops]

    for gid, (_, qs) in enumerate(raw_ops):
        seen_p = set()
        for q in qs:
            if q in last_on_qubit:
                p = last_on_qubit[q]
                if p not in seen_p:
                    preds_map[gid].append(p)
                    succs_map[p].append(gid)
                    seen_p.add(p)
            last_on_qubit[q] = gid

    n_ops = len(raw_ops)
    asap_vals: List[int] = [0] * n_ops
    durations: List[int] = []
    for gid, (gname, _) in enumerate(raw_ops):
        if gname == "cx":
            dur = 1  # minimum possible (1-tick Bell-ancilla CNOT)
        elif gname in ("t", "tdg", "s", "sdg"):
            dur = 1
        elif gname == "h":
            dur = h_duration
        else:
            dur = 0
        durations.append(dur)

        if preds_map[gid]:
            asap_vals[gid] = max(asap_vals[p] + durations[p] for p in preds_map[gid])

    # Reverse topological pass for ALAP remaining ticks (including this gate's own min duration)
    rem_ticks: List[int] = [0] * n_ops
    for gid in range(n_ops - 1, -1, -1):
        if succs_map[gid]:
            rem_ticks[gid] = durations[gid] + max(rem_ticks[s] for s in succs_map[gid])
        else:
            rem_ticks[gid] = durations[gid]

    ops = [
        GateOp(
            gid=gid,
            name=raw_ops[gid][0],
            qubits=raw_ops[gid][1],
            duration=durations[gid],
            preds=tuple(preds_map[gid]),
            succs=tuple(succs_map[gid]),
            asap=asap_vals[gid],
            rem_ticks=rem_ticks[gid],
        )
        for gid in range(n_ops)
    ]
    return n_qubits, ops
