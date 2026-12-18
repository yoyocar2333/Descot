"""
Kissat SAT runner with binary/linear horizon search, per-T timeout,
80% RAM guard (MEMOUT), immediate JSON checkpointing/resume, and independent viol=0 auditing.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from core.auditor import AuditReport, audit_schedule
from core.physical_rules import GateCandidate
from core.qasm_dag import parse_qasm_dag
from placements.layouts import (
    Coord,
    PlacementLayout,
    build_corridor_10x10_8668,
    build_corridor_16x7_1aisle,
    build_corridor_16x7_3aisle,
    build_corridor_18x6,
    build_corridor_equal_density,
    build_cross_island_8_25,
)
from sat_encoder import EncodedProblem, build_cnf


def read_mem_used_pct() -> float:
    meminfo = Path("/proc/meminfo")
    if not meminfo.exists():
        return 0.0
    total = avail = 0
    for line in meminfo.read_text().splitlines():
        if line.startswith("MemTotal:"):
            total = int(line.split()[1])
        elif line.startswith("MemAvailable:"):
            avail = int(line.split()[1])
    if total <= 0:
        return 0.0
    return 100.0 * (total - avail) / total


def run_kissat_with_guards(
    kissat_bin: str,
    cnf_path: Path,
    timeout_s: int,
    ram_limit_pct: float,
    progress_interval_s: int = 300,
) -> Tuple[str, Set[int], float]:
    t0 = time.perf_counter()
    # Run without -q so Kissat emits periodic 'c ' search progress (conflicts, decisions, remaining)
    proc = subprocess.Popen(
        [kissat_bin, str(cnf_path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    v_lines: List[str] = []
    latest_c_line: List[str] = ["(starting kissat search...)"]
    lock = threading.Lock()

    def _reader() -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            s = line.strip()
            if s.startswith("v "):
                with lock:
                    v_lines.append(s)
            elif s.startswith("c ") and len(s) > 3:
                # Filter out static header/banner noise; keep search/progress lines
                if any(k in s for k in ("[", "conflicts", "decisions", "switched", "probing", "search", "eliminated", "variables")):
                    with lock:
                        latest_c_line[0] = s

    reader_thr = threading.Thread(target=_reader, daemon=True)
    reader_thr.start()
    status = "ERROR"
    last_report = t0

    try:
        while True:
            ret = proc.poll()
            if ret is not None:
                reader_thr.join(timeout=5.0)
                if ret == 10:
                    status = "SAT"
                elif ret == 20:
                    status = "UNSAT"
                else:
                    status = f"ERROR_{ret}"
                break

            now = time.perf_counter()
            if progress_interval_s > 0 and now - last_report >= progress_interval_s:
                ram = read_mem_used_pct()
                with lock:
                    msg = latest_c_line[0]
                print(f"  [kissat +{now - t0:.0f}s] RAM={ram:.1f}% | {msg}", flush=True)
                last_report = now

            if timeout_s > 0 and now - t0 > timeout_s:
                proc.kill()
                proc.wait()
                status = "TIMEOUT"
                break

            if read_mem_used_pct() > ram_limit_pct:
                proc.kill()
                proc.wait()
                status = "MEMOUT"
                break

            time.sleep(0.25)
    except Exception:
        proc.kill()
        proc.wait()
        raise

    elapsed = time.perf_counter() - t0
    true_vars: Set[int] = set()
    if status == "SAT":
        for line in v_lines:
            for tok in line[2:].split():
                val = int(tok)
                if val > 0:
                    true_vars.add(val)
    return status, true_vars, elapsed


def decode_and_audit(
    prob: EncodedProblem,
    true_vars: Set[int],
    tp_cooldown: int,
) -> AuditReport:
    gate_choice: Dict[int, Tuple[int, GateCandidate]] = {}
    for (gid, t, cid), var in prob.x_vars.items():
        if var in true_vars:
            gate_choice[gid] = (t, prob.gate_cands[gid][cid])

    rotations: List[Tuple[int, int, Coord]] = []
    for (qid, t, rtile), var in prob.rot_vars.items():
        if var in true_vars:
            rotations.append((qid, t, rtile))

    init_oris = {
        q: (1 if prob.ori_vars[(q, 0)] in true_vars else 0)
        for q in prob.layout.qubit_pos
    }
    return audit_schedule(
        T=prob.T,
        ops=prob.ops,
        layout=prob.layout,
        gate_choice=gate_choice,
        rotations=rotations,
        init_oris=init_oris,
        tp_cooldown=tp_cooldown,
    )


def get_layout(name: str, n_qubits: int, factory_count: int) -> PlacementLayout:
    if name == "cross_island":
        return build_cross_island_8_25(n_qubits, factory_count=factory_count)
    if name in ("corridor", "corridor_17x6"):
        return build_corridor_equal_density(n_qubits, factory_count=factory_count)
    if name == "corridor_16x7_1aisle":
        return build_corridor_16x7_1aisle(n_qubits, factory_count=factory_count)
    if name == "corridor_16x7_3aisle":
        return build_corridor_16x7_3aisle(n_qubits, factory_count=factory_count)
    if name == "corridor_10x10_8668":
        return build_corridor_10x10_8668(n_qubits, factory_count=factory_count)
    if name == "corridor_18x6":
        return build_corridor_18x6(n_qubits, factory_count=factory_count)
    raise ValueError(f"Unknown layout: {name}")


def run_layout_scan(
    layout_name: str,
    qasm_path: Path,
    kissat_bin: str,
    out_dir: Path,
    phase: str,
    factory_mode: str,
    factory_count: int,
    tp: int,
    h_ticks: int,
    search_mode: str,
    max_2tick_paths: int,
    t_min: Optional[int],
    t_max: Optional[int],
    timeout_s: int,
    ram_limit_pct: float,
    max_gates: Optional[int],
    keep_cnf: bool,
    render_figs: bool = True,
    max_t_paths: int = 4,
    tight_sat: bool = False,
    max_2tick_per_tick: int = 5,
    max_2tick_5_ticks: int = 1,
    max_2tick_4_ticks: int = 13,
    progress_interval_s: int = 300,
    seed_heur_oris: bool = False,
) -> Dict[str, object]:
    n_qubits, ops = parse_qasm_dag(qasm_path, h_duration=h_ticks, max_gates=max_gates)
    layout = get_layout(layout_name, n_qubits, factory_count=factory_count)

    init_ori_overrides: Optional[Dict[int, int]] = None
    dag_lb = max((op.asap + op.duration for op in ops), default=1)
    start_T = t_min if t_min is not None else dag_lb
    if t_max is not None and not seed_heur_oris:
        end_T = t_max
    else:
        from heuristic_upper_bound import solve_heuristic_upper_bound
        det: Dict = {}
        t_heur, h_rep = solve_heuristic_upper_bound(
            ops, layout, factory_mode=factory_mode, tp_cooldown=tp,
            max_2tick_paths=max_2tick_paths, n_iters=100, objective="decay_c", patience=50,
            out_details=det if seed_heur_oris else None,
        )
        if seed_heur_oris:
            init_ori_overrides = det["init_oris"]
        end_T = t_max if t_max is not None else max(start_T, t_heur)
        print(f"[{layout.name}] 2-step lookahead heuristic UB: T_heur={t_heur} (STV={h_rep.stv}, Rot={h_rep.rotation_count}, Viol={h_rep.violations})")

    ckpt_path = out_dir / f"{layout.name}_phase{phase}_{factory_mode}_fc{factory_count}_tp{tp}_checkpoint.json"
    out_dir.mkdir(parents=True, exist_ok=True)

    history: Dict[str, Dict[str, object]] = {}
    if ckpt_path.exists():
        data = json.loads(ckpt_path.read_text(encoding="utf-8"))
        history = data.get("history", {})

    def save_ckpt(best_sat: Optional[Dict[str, object]]) -> None:
        summary_doc = {
            "layout": layout.name,
            "phase": phase,
            "factory_mode": factory_mode,
            "factory_count": factory_count,
            "tp": tp,
            "n_qubits": n_qubits,
            "n_gates": len(ops),
            "total_tiles": layout.total_tiles,
            "area_density": round(layout.area_density, 4),
            "dag_lower_bound": dag_lb,
            "best_sat": best_sat,
            "history": history,
        }
        ckpt_path.write_text(json.dumps(summary_doc, indent=2), encoding="utf-8")

    def eval_T(T: int, best_sat_ref: List[Optional[Dict[str, object]]]) -> Dict[str, object]:
        t_key = str(T)
        if t_key in history:
            rec = history[t_key]
            print(f"[{layout.name} | Phase {phase}] T={T} cached -> {rec['status']}")
            if rec["status"] == "SAT":
                if best_sat_ref[0] is None or T < int(best_sat_ref[0]["T"]):
                    best_sat_ref[0] = rec
            return rec

        cnf_path = out_dir / f"{layout.name}_phase{phase}_T{T}.cnf"
        t_enc0 = time.perf_counter()
        prob = build_cnf(
            cnf_path=cnf_path,
            T=T,
            ops=ops,
            layout=layout,
            phase=phase,
            factory_mode=factory_mode,
            tp_cooldown=tp,
            max_2tick_paths=max_2tick_paths,
            max_t_paths=max_t_paths,
            tight_sat=tight_sat,
            max_2tick_per_tick=max_2tick_per_tick,
            max_2tick_5_ticks=max_2tick_5_ticks,
            max_2tick_4_ticks=max_2tick_4_ticks,
            init_ori_overrides=init_ori_overrides,
        )
        t_enc = time.perf_counter() - t_enc0

        status, true_vars, t_solve = run_kissat_with_guards(
            kissat_bin=kissat_bin,
            cnf_path=cnf_path,
            timeout_s=timeout_s,
            ram_limit_pct=ram_limit_pct,
            progress_interval_s=progress_interval_s,
        )
        if not keep_cnf and cnf_path.exists():
            cnf_path.unlink()

        rec: Dict[str, object] = {
            "T": T,
            "status": status,
            "n_vars": prob.n_vars,
            "n_clauses": prob.n_clauses,
            "encode_sec": round(t_enc, 3),
            "solve_sec": round(t_solve, 3),
        }

        if status == "SAT":
            rep = decode_and_audit(prob, true_vars, tp_cooldown=tp)
            if rep.violations != 0:
                raise RuntimeError(f"Audit failed at T={T}: {rep.violation_reasons}")
            rec.update({
                "violations": rep.violations,
                "total_tiles": rep.total_tiles,
                "stv": rep.stv,
                "cnot_1tick": rep.cnot_1tick_count,
                "cnot_2tick": rep.cnot_2tick_count,
                "t_gates": rep.t_gate_count,
                "h_gates": rep.h_gate_count,
                "rotations": rep.rotation_count,
                "rot_blocking_ticks": rep.rotation_blocking_ticks,
                "init_oris": {str(k): v for k, v in sorted(rep.init_oris.items())},
            })
            if best_sat_ref[0] is None or T < int(best_sat_ref[0]["T"]):
                best_sat_ref[0] = rec
                best_model_ref[0] = (prob, true_vars)

        history[t_key] = rec
        save_ckpt(best_sat_ref[0])
        print(
            f"[{layout.name} | Phase {phase}] T={T} -> {status} "
            f"(vars={prob.n_vars}, clauses={prob.n_clauses}, enc={t_enc:.2f}s, solve={t_solve:.2f}s)"
        )
        return rec

    best_sat_ref: List[Optional[Dict[str, object]]] = [None]
    best_model_ref: List[Optional[Tuple[EncodedProblem, Set[int]]]] = [None]
    for rec in history.values():
        if rec.get("status") == "SAT":
            if best_sat_ref[0] is None or int(rec["T"]) < int(best_sat_ref[0]["T"]):
                best_sat_ref[0] = rec

    if search_mode == "linear":
        for T in range(start_T, end_T + 1):
            rec = eval_T(T, best_sat_ref)
            if rec["status"] in ("SAT", "TIMEOUT", "MEMOUT"):
                break
    elif search_mode == "descending":
        for T in range(end_T, start_T - 1, -1):
            rec = eval_T(T, best_sat_ref)
            if rec["status"] != "SAT":
                b_t = best_sat_ref[0]["T"] if best_sat_ref[0] else None
                print(
                    f"[{layout.name} | Phase {phase}] Descending stopped at T={T} "
                    f"({rec['status']} treated as UNSAT bound); best_sat={b_t}",
                    flush=True,
                )
                break
    else:
        # Binary search:
        # 1) Find an upper SAT bound `hi` starting from min(end_T, max(start_T + 8, start_T * 2))
        lo = start_T
        probe = min(end_T, max(start_T + 8, start_T * 2))
        hi: Optional[int] = None
        while probe <= end_T:
            rec = eval_T(probe, best_sat_ref)
            if rec["status"] == "SAT":
                hi = probe
                break
            if rec["status"] == "UNSAT":
                lo = probe + 1
                if probe == end_T:
                    break
                probe = min(end_T, probe * 2)
            else:
                # TIMEOUT / MEMOUT on upper probe -> stop probing higher
                break

        if hi is not None:
            while lo < hi:
                mid = (lo + hi) // 2
                rec = eval_T(mid, best_sat_ref)
                if rec["status"] == "SAT":
                    hi = mid
                elif rec["status"] == "UNSAT":
                    lo = mid + 1
                else:
                    # TIMEOUT / MEMOUT at mid -> cannot tighten lower bound past mid safely
                    lo = mid + 1

    save_ckpt(best_sat_ref[0])

    # Render ceil(T* / 4) 4-panel square-wedge figures for the optimal SAT model
    if render_figs and best_model_ref[0] is not None:
        from core.visualizer import render_schedule_figures
        b_prob, b_tv = best_model_ref[0]
        g_choice = {
            gid: (t, b_prob.gate_cands[gid][cid])
            for (gid, t, cid), var in b_prob.x_vars.items()
            if var in b_tv
        }
        rots = [
            (qid, t, rtile)
            for (qid, t, rtile), var in b_prob.rot_vars.items()
            if var in b_tv
        ]
        i_oris = {
            q: (1 if b_prob.ori_vars[(q, 0)] in b_tv else 0)
            for q in b_prob.layout.qubit_pos
        }
        prefix = f"{layout.name}_T{b_prob.T}_phase{phase}_{factory_mode}_fc{factory_count}_tp{tp}"
        sched_path = out_dir / f"{prefix}_schedule.json"
        sched_path.write_text(
            json.dumps(
                {
                    "T": b_prob.T,
                    "init_oris": {str(k): v for k, v in sorted(i_oris.items())},
                    "rotations": [{"q": q, "t": t, "tile": list(rt)} for q, t, rt in rots],
                    "gates": [
                        {
                            "gid": op.gid,
                            "op": op.name,
                            "qubits": list(op.qubits),
                            "t_start": g_choice[op.gid][0],
                            "t_end": g_choice[op.gid][0] + g_choice[op.gid][1].duration,
                            "mode": g_choice[op.gid][1].mode,
                            "tiles": [list(tl) for tl in g_choice[op.gid][1].tiles],
                        }
                        for op in b_prob.ops
                    ],
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        figs_zip = render_schedule_figures(
            T_opt=b_prob.T,
            ops=b_prob.ops,
            layout=b_prob.layout,
            gate_choice=g_choice,
            rotations=rots,
            init_oris=i_oris,
            out_dir=out_dir,
            prefix=prefix,
        )
        print(f"[{layout.name}] Rendered figures -> {figs_zip}")

    return json.loads(ckpt_path.read_text(encoding="utf-8"))


def main() -> None:
    p = argparse.ArgumentParser(description="adder_n28 SAT lower-bound & verification")
    p.add_argument("--qasm", type=Path, default=Path(__file__).parent / "adder_n28_clifford_t.qasm")
    p.add_argument("--kissat", type=str, default="kissat")
    p.add_argument(
        "--layout",
        choices=[
            "cross_island",
            "corridor",
            "corridor_17x6",
            "corridor_16x7_1aisle",
            "corridor_16x7_3aisle",
            "corridor_10x10_8668",
            "corridor_18x6",
            "both",
            "all",
        ],
        default="all",
    )
    p.add_argument("--phase", choices=["A", "B"], default="B")
    p.add_argument("--factory-mode", choices=["ports", "always_supply"], default="ports")
    p.add_argument("--factory-count", type=int, choices=[4, 6, 8], default=4)
    p.add_argument("--tp", type=int, default=1)
    p.add_argument("--h-ticks", type=int, default=1)
    p.add_argument("--search", choices=["binary", "linear", "descending"], default="binary")
    p.add_argument("--max-2tick-paths", type=int, default=8)
    p.add_argument("--max-t-paths", type=int, default=4)
    p.add_argument("--tight-sat", action="store_true", help="Enable central-edge rot, back-to-back rot guard, non-rot lock, and 2-tick CX cumulative caps")
    p.add_argument("--max-2tick-per-tick", type=int, default=5)
    p.add_argument("--max-2tick-5-ticks", type=int, default=1)
    p.add_argument("--max-2tick-4-ticks", type=int, default=13)
    p.add_argument("--seed-heur-oris", action="store_true", help="Lock t=0 orientations to heuristic_upper_bound best_oris")
    p.add_argument("--progress-interval", type=int, default=300, help="Seconds between live Kissat progress heartbeats (default 300s)")
    p.add_argument("--t-min", type=int, default=None)
    p.add_argument("--t-max", type=int, default=None)
    p.add_argument("--timeout", type=int, default=0, help="Per-T timeout in seconds (0 = unlimited)")
    p.add_argument("--ram-limit-pct", type=float, default=80.0)
    p.add_argument("--out-dir", type=Path, default=Path(__file__).parent / "checkpoints")
    p.add_argument("--smoke", action="store_true", help="Run tiny 4-gate smoke test")
    p.add_argument("--keep-cnf", action="store_true")
    p.add_argument("--no-render", action="store_true", help="Skip PNG figure rendering")
    args = p.parse_args()

    max_gates = 4 if args.smoke else None
    if args.layout == "both":
        layouts = ["cross_island", "corridor_10x10_8668"]
    elif args.layout == "all":
        layouts = [
            "cross_island",
            "corridor_18x6",
            "corridor_10x10_8668",
        ]
    else:
        layouts = [args.layout]
    results = []
    for lname in layouts:
        res = run_layout_scan(
            layout_name=lname,
            qasm_path=args.qasm,
            kissat_bin=args.kissat,
            out_dir=args.out_dir,
            phase=args.phase,
            factory_mode=args.factory_mode,
            factory_count=args.factory_count,
            tp=args.tp,
            h_ticks=args.h_ticks,
            search_mode=args.search,
            max_2tick_paths=args.max_2tick_paths,
            t_min=args.t_min,
            t_max=args.t_max,
            timeout_s=args.timeout,
            ram_limit_pct=args.ram_limit_pct,
            max_gates=max_gates,
            keep_cnf=args.keep_cnf,
            render_figs=not args.no_render,
            max_t_paths=args.max_t_paths,
            tight_sat=args.tight_sat,
            max_2tick_per_tick=args.max_2tick_per_tick,
            max_2tick_5_ticks=args.max_2tick_5_ticks,
            max_2tick_4_ticks=args.max_2tick_4_ticks,
            progress_interval_s=args.progress_interval,
            seed_heur_oris=args.seed_heur_oris,
        )
        results.append(res)

    print("\n=== SUMMARY COMPARISON ===")
    print(f"{'Layout':<25} {'T*':>4} {'Tiles':>6} {'STV':>7} {'1t-CX':>6} {'2t-CX':>6} {'Rot':>5} {'RotBlk':>7} {'Viol':>5}")
    for r in results:
        b = r.get("best_sat")
        if b:
            print(
                f"{r['layout']:<25} {b['T']:>4} {b['total_tiles']:>6} {b['stv']:>7} "
                f"{b['cnot_1tick']:>6} {b['cnot_2tick']:>6} {b['rotations']:>5} {b['rot_blocking_ticks']:>7} {b['violations']:>5}"
            )
        else:
            print(f"{r['layout']:<25} {'UNRESOLVED':>4}")


if __name__ == "__main__":
    main()
