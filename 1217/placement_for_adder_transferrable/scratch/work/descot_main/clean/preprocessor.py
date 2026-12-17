"""Python Preprocessor for Boundary-Aligned 2D Surface Code Dynamic Routing.

Implements the deterministic 5-rule tick & boundary mapping specification:
1. X / Z / S / Sdg local gates = 0 ticks (tracked in Pauli Frame).
2. H (Hadamard) gate = flips boundary requirement `req_basis` ('X' <-> 'Z'), 0 ticks.
3. Standard CX or T/Tdg = 1 tick (vertex-disjoint ancilla path).
4. Boundary mismatch (`exposed_basis != req_basis`) = 3-tick in-place Patch Rotation.
5. Herzog Free Move = 0 extra ticks (merged into CX 1-tick routing tree).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re
from typing import Iterable


ZERO_TICK_PAULI_GATES = {"x", "z", "s", "sdg"}
ROUTABLE_GATES = {"cx", "t", "tdg"}


@dataclass(frozen=True)
class PreprocessedOp:
    """A gate node annotated with boundary requirements and DAG dependencies."""

    gate_id: int
    op: str
    qubits: tuple[int, ...]
    is_routable: bool
    base_ticks: int
    req_basis: dict[int, str]
    predecessors: tuple[int, ...] = ()
    note: str = ""


@dataclass
class PreprocessedCircuit:
    """Complete preprocessed circuit with 0-tick audit and routable DAG."""

    name: str
    num_qubits: int
    all_gates: list[PreprocessedOp]
    routable_ops: dict[int, PreprocessedOp]
    zero_tick_gates: list[PreprocessedOp]
    summary: dict[str, int] = field(default_factory=dict)


def flip_basis(basis: str) -> str:
    """Flip X <-> Z boundary."""
    return "X" if basis == "Z" else "Z"


def build_spec_36_circuit() -> tuple[str, int, list[tuple[int, str, tuple[int, ...]]]]:
    """Return the exact 36-gate (Index 0~35) 3-qubit circuit from 規劃1202.docx."""
    gates: list[tuple[int, str, tuple[int, ...]]] = [
        (0, "x", (2,)),
        (1, "cx", (0, 2)),
        (2, "cx", (2, 1)),
        (3, "h", (0,)),
        (4, "t", (1,)),
        (5, "t", (2,)),
        (6, "t", (0,)),
        (7, "cx", (2, 1)),
        (8, "cx", (0, 2)),
        (9, "cx", (1, 0)),
        (10, "tdg", (2,)),
        (11, "cx", (1, 2)),
        (12, "tdg", (1,)),
        (13, "tdg", (2,)),
        (14, "t", (0,)),
        (15, "cx", (0, 2)),
        (16, "cx", (1, 0)),
        (17, "cx", (2, 1)),
        (18, "h", (0,)),
        (19, "h", (2,)),
        (20, "t", (0,)),
        (21, "t", (1,)),
        (22, "t", (2,)),
        (23, "cx", (1, 0)),
        (24, "cx", (2, 1)),
        (25, "cx", (0, 2)),
        (26, "tdg", (1,)),
        (27, "cx", (0, 1)),
        (28, "tdg", (0,)),
        (29, "tdg", (1,)),
        (30, "t", (2,)),
        (31, "cx", (2, 1)),
        (32, "cx", (0, 2)),
        (33, "cx", (1, 0)),
        (34, "h", (2,)),
        (35, "cx", (1, 2)),
    ]
    return "spec_36gates_q3", 3, gates


def parse_qasm_file(path: Path) -> tuple[str, int, list[tuple[int, str, tuple[int, ...]]]]:
    """Lightweight OpenQASM 2.0 parser for Clifford+T circuits."""
    raw = Path(path).read_text(encoding="utf-8")
    lines = [re.sub(r"//.*", "", ln).strip() for ln in raw.splitlines()]
    text = " ".join(ln for ln in lines if ln)

    qreg_offsets: dict[str, tuple[int, int]] = {}
    total_qubits = 0
    raw_gates: list[tuple[int, str, tuple[int, ...]]] = []

    def resolve_arg(token: str) -> list[int]:
        token = token.strip()
        m = re.match(r"^(\w+)\[(\d+)\]$", token)
        if m:
            reg, idx = m.group(1), int(m.group(2))
            base, size = qreg_offsets[reg]
            if idx >= size:
                raise ValueError(f"Qubit index out of range: {token}")
            return [base + idx]
        if token in qreg_offsets:
            base, size = qreg_offsets[token]
            return list(range(base, base + size))
        raise ValueError(f"Unknown qubit argument: {token}")

    for stmt in [s.strip() for s in text.split(";") if s.strip()]:
        if stmt.startswith(("OPENQASM", "include", "creg", "barrier", "measure")):
            continue
        m_qreg = re.match(r"^qreg\s+(\w+)\[(\d+)\]$", stmt)
        if m_qreg:
            name, size = m_qreg.group(1), int(m_qreg.group(2))
            qreg_offsets[name] = (total_qubits, size)
            total_qubits += size
            continue
        m_gate = re.match(r"^(\w+)(?:\([^)]*\))?\s+(.+)$", stmt)
        if not m_gate:
            continue
        gname = m_gate.group(1).lower()
        if gname not in ZERO_TICK_PAULI_GATES | {"h"} | ROUTABLE_GATES:
            continue
        args = [resolve_arg(a) for a in m_gate.group(2).split(",")]
        length = max(len(a) for a in args)
        for i in range(length):
            q_tuple = tuple(a[i] if len(a) > 1 else a[0] for a in args)
            raw_gates.append((len(raw_gates), gname, q_tuple))

    return Path(path).stem, total_qubits, raw_gates


def preprocess_circuit(
    name: str,
    num_qubits: int,
    raw_gates: Iterable[tuple[int, str, tuple[int, ...]]],
) -> PreprocessedCircuit:
    """Annotate every gate with 0-tick Pauli/H tracking and `req_basis`."""
    h_flipped = {q: False for q in range(num_qubits)}
    last_routable_on_q: dict[int, int] = {}

    all_gates: list[PreprocessedOp] = []
    routable_ops: dict[int, PreprocessedOp] = {}
    zero_tick_gates: list[PreprocessedOp] = []

    for gid, op, qubits in raw_gates:
        op_l = op.lower()
        if op_l in ZERO_TICK_PAULI_GATES:
            node = PreprocessedOp(
                gate_id=gid,
                op=op_l,
                qubits=qubits,
                is_routable=False,
                base_ticks=0,
                req_basis={},
                predecessors=(),
                note=f"0-tick Pauli/Clifford frame ({op_l.upper()})",
            )
            all_gates.append(node)
            zero_tick_gates.append(node)
        elif op_l == "h":
            q = qubits[0]
            h_flipped[q] = not h_flipped[q]
            node = PreprocessedOp(
                gate_id=gid,
                op="h",
                qubits=qubits,
                is_routable=False,
                base_ticks=0,
                req_basis={q: "X" if h_flipped[q] else "Z"},
                predecessors=(),
                note=f"0-tick H flip (h_flipped={h_flipped[q]})",
            )
            all_gates.append(node)
            zero_tick_gates.append(node)
        elif op_l in ROUTABLE_GATES:
            if op_l == "cx":
                c, t = qubits
                base_req = {c: "Z", t: "X"}
            else:
                # T / Tdg magic-state consumption uses Z-basis boundary by default
                base_req = {qubits[0]: "Z"}

            req_basis = {
                q: (flip_basis(b) if h_flipped[q] else b)
                for q, b in base_req.items()
            }
            preds = tuple(sorted({last_routable_on_q[q] for q in qubits if q in last_routable_on_q}))
            flipped_qs = [q for q in qubits if h_flipped[q]]
            note = (
                f"H-flipped req_basis on q{flipped_qs}"
                if flipped_qs
                else "Direct req_basis"
            )
            node = PreprocessedOp(
                gate_id=gid,
                op=op_l,
                qubits=qubits,
                is_routable=True,
                base_ticks=1,
                req_basis=req_basis,
                predecessors=preds,
                note=note,
            )
            all_gates.append(node)
            routable_ops[gid] = node
            for q in qubits:
                last_routable_on_q[q] = gid
        else:
            raise ValueError(f"Unsupported gate in preprocessor: {op}")

    summary = {
        "total_gates": len(all_gates),
        "zero_tick_gates": len(zero_tick_gates),
        "routable_gates": len(routable_ops),
        "cx_gates": sum(1 for g in routable_ops.values() if g.op == "cx"),
        "t_gates": sum(1 for g in routable_ops.values() if g.op in {"t", "tdg"}),
        "h_gates": sum(1 for g in zero_tick_gates if g.op == "h"),
        "pauli_gates": sum(1 for g in zero_tick_gates if g.op in ZERO_TICK_PAULI_GATES),
    }
    return PreprocessedCircuit(
        name=name,
        num_qubits=num_qubits,
        all_gates=all_gates,
        routable_ops=routable_ops,
        zero_tick_gates=zero_tick_gates,
        summary=summary,
    )
