"""
Streaming DIMACS CNF encoder for adder_n28 SAT lower-bound & schedule verification.

Streams clauses directly to disk via buffered f.write() (never stores all clauses in RAM).
Features:
  - ASAP + ALAP time-window pruning: t in [op.asap, T - op.rem_ticks]
  - H-gate orientation flip (0 <-> 1)
  - Strict tile-disjointness across 1-tick 2x2 CNOT, 2-tick 1x1 CNOT, T-port paths, and 2-tick Rotations
  - Strict per-port factory exclusivity & cooldown [t, t + tp - 1]
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, TextIO, Tuple

from core.physical_rules import (
    GateCandidate,
    find_1tick_cnot_candidates,
    find_2tick_cnot_candidates,
    find_t_candidates,
)
from core.qasm_dag import GateOp
from placements.layouts import Coord, PlacementLayout


@dataclass
class EncodedProblem:
    T: int
    n_vars: int
    n_clauses: int
    cnf_path: Path
    ops: List[GateOp]
    layout: PlacementLayout
    gate_cands: Dict[int, List[GateCandidate]]
    x_vars: Dict[Tuple[int, int, int], int]
    rot_vars: Dict[Tuple[int, int, Coord], int]
    ori_vars: Dict[Tuple[int, int], int]


class StreamingCNFWriter:
    HEADER_LEN = 64

    def __init__(self, path: Path) -> None:
        self.path = path
        self.n_vars = 0
        self.n_clauses = 0
        self._f: Optional[TextIO] = None

    def __enter__(self) -> "StreamingCNFWriter":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._f = open(self.path, "w+", encoding="ascii", buffering=1024 * 1024)
        self._f.write("c " + " " * (self.HEADER_LEN - 3) + "\n")
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        if self._f is not None:
            header = f"p cnf {self.n_vars} {self.n_clauses}"
            if len(header) >= self.HEADER_LEN:
                raise RuntimeError("CNF header overflow")
            self._f.seek(0)
            self._f.write(header.ljust(self.HEADER_LEN - 1) + "\n")
            self._f.close()
            self._f = None

    def new_var(self) -> int:
        self.n_vars += 1
        return self.n_vars

    def add_clause(self, lits: Sequence[int]) -> None:
        assert self._f is not None
        self._f.write(" ".join(str(x) for x in lits) + " 0\n")
        self.n_clauses += 1

    def add_amo(self, lits: Sequence[int]) -> None:
        n = len(lits)
        if n <= 1:
            return
        if n <= 5:
            for i in range(n):
                for j in range(i + 1, n):
                    self.add_clause((-lits[i], -lits[j]))
            return
        s = [self.new_var() for _ in range(n - 1)]
        self.add_clause((-lits[0], s[0]))
        for i in range(1, n - 1):
            self.add_clause((-lits[i], s[i]))
            self.add_clause((-s[i - 1], s[i]))
            self.add_clause((-lits[i], -s[i - 1]))
        self.add_clause((-lits[n - 1], -s[n - 2]))

    def add_exactly_one(self, lits: Sequence[int]) -> None:
        if not lits:
            self.add_clause(())
            return
        self.add_clause(lits)
        self.add_amo(lits)


def build_cnf(
    cnf_path: Path,
    T: int,
    ops: List[GateOp],
    layout: PlacementLayout,
    phase: str = "A",
    factory_mode: str = "ports",
    tp_cooldown: int = 1,
    allow_1tick_cnot: bool = True,
    max_2tick_paths: int = 8,
    max_t_paths: int = 6,
) -> EncodedProblem:
    """Stream CNF for makespan T to `cnf_path`."""
    gate_cands: Dict[int, List[GateCandidate]] = {}
    for op in ops:
        if op.name == "cx":
            cands: List[GateCandidate] = []
            if allow_1tick_cnot:
                cands.extend(find_1tick_cnot_candidates(layout, op.qubits[0], op.qubits[1], start_cid=0))
            cands.extend(
                find_2tick_cnot_candidates(
                    layout, op.qubits[0], op.qubits[1], max_paths_per_pair=max_2tick_paths, start_cid=len(cands)
                )
            )
            gate_cands[op.gid] = cands
        elif op.name in ("t", "tdg", "s", "sdg"):
            gate_cands[op.gid] = find_t_candidates(
                layout, op.qubits[0], factory_mode=factory_mode, max_t_paths=max_t_paths, start_cid=0
            )
        elif op.name == "h":
            gate_cands[op.gid] = [
                GateCandidate(cid=0, mode="h_1", duration=max(1, op.duration), tiles=(), ctrl_ori=None, tgt_ori=None)
            ]
        else:
            gate_cands[op.gid] = [
                GateCandidate(cid=0, mode="clifford_0", duration=0, tiles=(), ctrl_ori=None, tgt_ori=None)
            ]

    x_vars: Dict[Tuple[int, int, int], int] = {}
    rot_vars: Dict[Tuple[int, int, Coord], int] = {}
    ori_vars: Dict[Tuple[int, int], int] = {}

    with StreamingCNFWriter(cnf_path) as w:
        for q in layout.qubit_pos:
            for t in range(T + 1):
                ori_vars[(q, t)] = w.new_var()

        if phase == "A":
            for q, o0 in layout.init_ori.items():
                w.add_clause((ori_vars[(q, 0)],) if o0 == 1 else (-ori_vars[(q, 0)],))
        else:
            o0 = layout.init_ori[layout.anchor_qubit]
            w.add_clause((ori_vars[(layout.anchor_qubit, 0)],) if o0 == 1 else (-ori_vars[(layout.anchor_qubit, 0)],))

        rot_by_qt: Dict[Tuple[int, int], List[int]] = defaultdict(list)
        rot_by_tile_t: Dict[Tuple[Coord, int], List[int]] = defaultdict(list)

        for q, rtiles in layout.rot_tiles.items():
            if not rtiles:
                continue
            for t in range(max(0, T - 1)):
                for rtile in rtiles:
                    v = w.new_var()
                    rot_vars[(q, t, rtile)] = v
                    rot_by_qt[(q, t)].append(v)
                    for dt in range(2):
                        rot_by_tile_t[(rtile, t + dt)].append(v)

        # Gate-candidate variables with ASAP + ALAP pruning
        start_at: Dict[Tuple[int, int], int] = {}
        fin_at_lits: Dict[Tuple[int, int], List[int]] = defaultdict(list)
        q_busy_lits: Dict[Tuple[int, int], List[int]] = defaultdict(list)
        tile_busy_lits: Dict[Tuple[Coord, int], List[int]] = defaultdict(list)
        port_busy_lits: Dict[Tuple[Coord, int], List[int]] = defaultdict(list)
        h_at_qt: Dict[Tuple[int, int], List[int]] = defaultdict(list)

        for op in ops:
            cands = gate_cands[op.gid]
            all_x_for_gate: List[int] = []
            t_hi = T - op.rem_ticks
            for t in range(op.asap, t_hi + 1):
                lits_at_t: List[int] = []
                for cand in cands:
                    if t + cand.duration > T:
                        continue
                    xv = w.new_var()
                    x_vars[(op.gid, t, cand.cid)] = xv
                    all_x_for_gate.append(xv)
                    lits_at_t.append(xv)
                    fin_at_lits[(op.gid, t + cand.duration)].append(xv)

                    if op.name == "h":
                        h_at_qt[(op.qubits[0], t)].append(xv)

                    if cand.ctrl_ori is not None:
                        lit_o = ori_vars[(op.qubits[0], t)] if cand.ctrl_ori == 1 else -ori_vars[(op.qubits[0], t)]
                        w.add_clause((-xv, lit_o))
                    if cand.tgt_ori is not None and len(op.qubits) > 1:
                        lit_o = ori_vars[(op.qubits[1], t)] if cand.tgt_ori == 1 else -ori_vars[(op.qubits[1], t)]
                        w.add_clause((-xv, lit_o))

                    for dt in range(cand.duration):
                        for q in op.qubits:
                            q_busy_lits[(q, t + dt)].append(xv)
                        for tile in cand.tiles:
                            tile_busy_lits[(tile, t + dt)].append(xv)
                    if cand.port is not None:
                        for dt in range(tp_cooldown):
                            if t + dt < T:
                                port_busy_lits[(cand.port, t + dt)].append(xv)

                if lits_at_t:
                    if len(lits_at_t) == 1:
                        start_at[(op.gid, t)] = lits_at_t[0]
                    else:
                        sv = w.new_var()
                        start_at[(op.gid, t)] = sv
                        for xv in lits_at_t:
                            w.add_clause((-xv, sv))
                        w.add_clause((-sv,) + tuple(lits_at_t))

            w.add_exactly_one(all_x_for_gate)

        # Orientation dynamics:
        # - H-gate at t flips ori[q, t+1] != ori[q, t]
        # - 2-tick rotation at t flips ori[q, t+2] != ori[q, t]
        # - Otherwise ori[q, t+1] == ori[q, t]
        for q in layout.qubit_pos:
            for t in range(T):
                r_now = rot_by_qt.get((q, t), [])
                r_prev = rot_by_qt.get((q, t - 1), []) if t >= 1 else []
                h_now = h_at_qt.get((q, t), [])
                guards = r_now + r_prev + h_now

                w.add_clause(tuple(guards) + (-ori_vars[(q, t)], ori_vars[(q, t + 1)]))
                w.add_clause(tuple(guards) + (ori_vars[(q, t)], -ori_vars[(q, t + 1)]))

                for hv in h_now:
                    w.add_clause((-hv, -ori_vars[(q, t)], -ori_vars[(q, t + 1)]))
                    w.add_clause((-hv, ori_vars[(q, t)], ori_vars[(q, t + 1)]))

                if t + 2 <= T:
                    for rv in r_now:
                        w.add_clause((-rv, -ori_vars[(q, t)], -ori_vars[(q, t + 2)]))
                        w.add_clause((-rv, ori_vars[(q, t)], ori_vars[(q, t + 2)]))

        # DAG causality via done_by[gid, t]
        done_by: Dict[Tuple[int, int], int] = {}
        for op in ops:
            for t in range(T + 1):
                dv = w.new_var()
                done_by[(op.gid, t)] = dv
                flits = fin_at_lits.get((op.gid, t), [])
                if t == 0:
                    for fv in flits:
                        w.add_clause((-fv, dv))
                    w.add_clause((-dv,) + tuple(flits))
                else:
                    prev_dv = done_by[(op.gid, t - 1)]
                    w.add_clause((-prev_dv, dv))
                    for fv in flits:
                        w.add_clause((-fv, dv))
                    w.add_clause((-dv, prev_dv) + tuple(flits))

        for op in ops:
            t_hi = T - op.rem_ticks
            for t in range(op.asap, t_hi + 1):
                sv = start_at.get((op.gid, t))
                if sv is None:
                    continue
                for p in op.preds:
                    w.add_clause((-sv, done_by[(p, t)]))

        # Single-qubit exclusivity
        for q in layout.qubit_pos:
            for t in range(T):
                lits = list(q_busy_lits.get((q, t), []))
                lits.extend(rot_by_qt.get((q, t), []))
                if t >= 1:
                    lits.extend(rot_by_qt.get((q, t - 1), []))
                w.add_amo(lits)

        # Strict per-tile exclusivity
        for (tile, t), lits in tile_busy_lits.items():
            all_t_lits = list(lits) + list(rot_by_tile_t.get((tile, t), []))
            w.add_amo(all_t_lits)
        for (tile, t), rlits in rot_by_tile_t.items():
            if (tile, t) not in tile_busy_lits:
                w.add_amo(rlits)

        # Strict per-port factory exclusivity & cooldown
        for (_, _), plits in port_busy_lits.items():
            w.add_amo(plits)

    return EncodedProblem(
        T=T,
        n_vars=w.n_vars,
        n_clauses=w.n_clauses,
        cnf_path=cnf_path,
        ops=ops,
        layout=layout,
        gate_cands=gate_cands,
        x_vars=x_vars,
        rot_vars=rot_vars,
        ori_vars=ori_vars,
    )
