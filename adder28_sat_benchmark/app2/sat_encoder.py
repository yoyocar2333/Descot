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


def add_sinz_at_most_k(
    w: StreamingCNFWriter,
    lits: Sequence[int],
    k: int,
) -> List[int]:
    """
    Sinz sequential counter enforcing sum(lits) <= k.
    Returns indicator literals [ge_1, ge_2, ..., ge_k] where ge_j is true if sum >= j.
    """
    n = len(lits)
    if n == 0 or k <= 0:
        if k <= 0:
            for l in lits:
                w.add_clause((-l,))
        return []
    if n <= k:
        # Still build indicators if needed? Caller checks len, or just build up to min(n, k)
        pass
    # s[i][j] for j in 0..k-1: at least j+1 of lits[0..i] are true
    prev_s: List[int] = []
    for i, x in enumerate(lits):
        cols = min(i + 1, k)
        cur_s = [w.new_var() for _ in range(cols)]
        w.add_clause((-x, cur_s[0]))
        if i > 0:
            for j in range(min(i, k)):
                w.add_clause((-prev_s[j], cur_s[j]))
            for j in range(1, cols):
                w.add_clause((-x, -prev_s[j - 1], cur_s[j]))
            if len(prev_s) == k:
                w.add_clause((-x, -prev_s[k - 1]))
        prev_s = cur_s
    return prev_s


def detect_central_edge_qubits(layout: PlacementLayout) -> set[int]:
    """
    Dynamically detect qubits pinched on two opposite sides (up+down OR left+right occupied)
    and adjacent to an internal rotation center (no hardcoded coordinates/roles).
    """
    occupied = set(layout.pos_to_qubit.keys()) | set(layout.factory_ports)
    central: set[int] = set()
    for q, (r, c) in layout.qubit_pos.items():
        pinched_v = ((r - 1, c) in occupied and (r + 1, c) in occupied)
        pinched_h = ((r, c - 1) in occupied and (r, c + 1) in occupied)
        has_center_nb = any(
            (r + dr, c + dc) in layout.rot_center_tiles
            for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1))
        )
        if (pinched_v or pinched_h) and has_center_nb:
            central.add(q)
    return central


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
    max_t_paths: int = 4,
    tight_sat: bool = False,
    max_2tick_per_tick: int = 5,
    max_2tick_5_ticks: int = 1,
    max_2tick_4_ticks: int = 13,
    init_ori_overrides: Optional[Dict[int, int]] = None,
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

    # When tight_sat=True on cross_island (rot_center_tiles non-empty),
    # only allow central-edge qubits (pinched on opposite sides & adjacent to island center) to rotate.
    rotatable_qubits = (
        detect_central_edge_qubits(layout)
        if (tight_sat and layout.rot_center_tiles)
        else {q for q, rtiles in layout.rot_tiles.items() if rtiles}
    )

    # Precompute per-qubit operation timeline for deterministic rotation pruning
    q_ops: Dict[int, List[GateOp]] = defaultdict(list)
    for op in ops:
        for q in op.qubits:
            q_ops[q].append(op)
    last_ori_gate_t_hi: Dict[int, int] = {}
    for q, oplist in q_ops.items():
        ori_gates = [o for o in oplist if o.name in ("cx", "t", "tdg", "s", "sdg")]
        last_ori_gate_t_hi[q] = max((T - o.rem_ticks for o in ori_gates), default=-1)

    x_vars: Dict[Tuple[int, int, int], int] = {}
    rot_vars: Dict[Tuple[int, int, Coord], int] = {}
    ori_vars: Dict[Tuple[int, int], int] = {}

    with StreamingCNFWriter(cnf_path) as w:
        for q in layout.qubit_pos:
            for t in range(T + 1):
                ori_vars[(q, t)] = w.new_var()

        if phase == "A":
            src_oris = init_ori_overrides if init_ori_overrides is not None else layout.init_ori
            for q, o0 in src_oris.items():
                w.add_clause((ori_vars[(q, 0)],) if o0 == 1 else (-ori_vars[(q, 0)],))
        elif tight_sat:
            # Lock non-rotatable qubits (and optionally overrides) to reduce 2^28 blind branching
            src_oris = init_ori_overrides if init_ori_overrides is not None else layout.init_ori
            for q, o0 in src_oris.items():
                if q not in rotatable_qubits or init_ori_overrides is not None:
                    w.add_clause((ori_vars[(q, 0)],) if o0 == 1 else (-ori_vars[(q, 0)],))

        rot_by_qt: Dict[Tuple[int, int], List[int]] = defaultdict(list)
        rot_by_tile_t: Dict[Tuple[Coord, int], List[int]] = defaultdict(list)

        for q, rtiles in layout.rot_tiles.items():
            if not rtiles or q not in rotatable_qubits:
                continue
            # Filter rtiles to center-only if tight_sat and rot_center_tiles is non-empty
            allowed_rtiles = (
                [rt for rt in rtiles if rt in layout.rot_center_tiles]
                if (tight_sat and layout.rot_center_tiles)
                else list(rtiles)
            )
            if not allowed_rtiles:
                continue
            t_rot_max = max(0, T - 1)
            if tight_sat and last_ori_gate_t_hi.get(q, -1) >= 0:
                t_rot_max = min(t_rot_max, max(0, last_ori_gate_t_hi[q] - 1))
            for t in range(t_rot_max):
                for rtile in allowed_rtiles:
                    v = w.new_var()
                    rot_vars[(q, t, rtile)] = v
                    rot_by_qt[(q, t)].append(v)
                    for dt in range(2):
                        rot_by_tile_t[(rtile, t + dt)].append(v)

        # Deterministic useful-rotation rule: forbid back-to-back rotations on the same qubit
        if tight_sat:
            for q in rotatable_qubits:
                for t in range(max(0, T - 3)):
                    r_now = rot_by_qt.get((q, t), [])
                    r_next = rot_by_qt.get((q, t + 2), [])
                    if r_now and r_next:
                        for v1 in r_now:
                            for v2 in r_next:
                                w.add_clause((-v1, -v2))

        # Gate-candidate variables with ASAP + ALAP pruning
        start_at: Dict[Tuple[int, int], int] = {}
        fin_at_lits: Dict[Tuple[int, int], List[int]] = defaultdict(list)
        q_busy_lits: Dict[Tuple[int, int], List[int]] = defaultdict(list)
        tile_busy_lits: Dict[Tuple[Coord, int], List[int]] = defaultdict(list)
        port_busy_lits: Dict[Tuple[Coord, int], List[int]] = defaultdict(list)
        h_at_qt: Dict[Tuple[int, int], List[int]] = defaultdict(list)
        cx2_active_t: Dict[int, List[int]] = defaultdict(list)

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
                    if cand.mode == "2tick_corridor":
                        for dt in range(cand.duration):
                            if t + dt < T:
                                cx2_active_t[t + dt].append(xv)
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

        # Cumulative 2-tick CX concurrency caps (when tight_sat=True):
        #   - Per-tick active 2-tick CX <= max_2tick_per_tick (default 5)
        #   - Count of ticks with == 5 active <= max_2tick_5_ticks (default 1)
        #   - Count of ticks with >= 4 active <= max_2tick_4_ticks (default 13)
        if tight_sat and max_2tick_per_tick > 0:
            ge4_lits: List[int] = []
            ge5_lits: List[int] = []
            for t in range(T):
                lits_t = cx2_active_t.get(t, [])
                if len(lits_t) > max_2tick_per_tick:
                    inds = add_sinz_at_most_k(w, lits_t, max_2tick_per_tick)
                    if len(inds) >= 4:
                        ge4_lits.append(inds[3])
                    if len(inds) >= 5:
                        ge5_lits.append(inds[4])
            if ge5_lits and max_2tick_5_ticks >= 0:
                add_sinz_at_most_k(w, ge5_lits, max_2tick_5_ticks)
            if ge4_lits and max_2tick_4_ticks >= 0:
                add_sinz_at_most_k(w, ge4_lits, max_2tick_4_ticks)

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
