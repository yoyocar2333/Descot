"""Reproduce the pinned peer prototype without editing its branch or frozen outputs.

Only standard-library model replay and counterexamples. No physical compiler,
decoder, noise, sampler, or native DASCOT execution is invoked.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile
import zipfile


PEER_COMMIT = "6e311db5b41d98be59c12f4528af4f98a4e22f75"
MODES = ["sequential", "fixed_parallel", "pure_2step", "2step_plus_freemove"]
NAMES = ["spec_36gates_q3", "bell_n4", "cat_state_n4", "hs4_n4", "qec_en_n5",
         "parallel_t_n8", "t_factory_bottleneck_n8", "dense_cx_n12", "mixed_dense_n16", "dense_cx_n24"]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def save(path, value):
    path.write_bytes(encoded(value))


def components(positions, magic, width, height):
    free = {(x, y) for x in range(width) for y in range(height)} - set(positions.values()) - set(magic)
    count = 0
    while free:
        count += 1
        stack = [free.pop()]
        while stack:
            x, y = stack.pop()
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                cell = x + dx, y + dy
                if cell in free:
                    free.remove(cell)
                    stack.append(cell)
    return count


def source_inventory(path, parsed):
    # Statement counts are diagnostics for these flat supplied QASM files,
    # not a replacement for a full OpenQASM frontend.
    text = re.sub(r"//[^\n]*", "", path.read_text())
    counts = Counter()
    for statement in text.split(";"):
        match = re.match(r"\s*(\w+)", statement)
        if match and match[1] not in {"OPENQASM", "include", "qreg", "creg"}:
            counts[match[1].lower()] += 1
    retained = Counter(op for _, op, _ in parsed)
    return dict(source_statement_counts=dict(counts), parsed_counts=dict(retained),
                omitted_statement_counts=dict(counts - retained),
                source_sha256=digest(path.read_bytes()),
                note="Flat source statements; register-wide expansion must be interpreted separately.")


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--peer", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if sys.version_info[:2] != (3, 12):
        raise RuntimeError("Python3.12 is required")
    peer = args.peer.resolve()
    assert subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=peer, text=True).strip() == PEER_COMMIT
    assert not subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"], cwd=peer, text=True).strip()
    clean = peer / "clean"
    out = args.output.resolve()
    out.mkdir(exist_ok=False)
    tracked = subprocess.check_output(["git", "ls-files", "-z", "clean"], cwd=peer).decode().split("\0")
    inputs = {name: digest((peer / name).read_bytes()) for name in tracked if name}
    protocol = dict(peer_commit=PEER_COMMIT, base_research_commit="88a48162f329772d6b908ca23d5f57f020e0d406",
                    frozen_utc=datetime.now(timezone.utc).isoformat(), python=platform.python_version(),
                    platform=platform.platform(), dependencies="Python3.12 standard library only; no third-party imports",
                    reviewer_sha256=digest(Path(__file__).read_bytes()), peer_files_sha256=inputs,
                    benchmarks=NAMES, modes=MODES, trials=5, seeds=None,
                    stopping="Exactly200 unchanged model replays; any structural/tick mismatch is reported, no tuning or seed rescue.",
                    probes=["unsupported gates/measurement/feedback omission", "ignored S frame distinction",
                            "local connectivity false positive", "two-qubit default layout exception"],
                    native_dascot_executions=0, physical_compilations=0, new_shots=0, mu=0,
                    interpretation="Peer-model reproduction only, not FT timing, equal-CPU or decoded-error evidence.")
    save(out / "protocol.json", protocol)
    save(out / "freeze.json", {"protocol_sha256": digest((out / "protocol.json").read_bytes())})
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(clean))
    import preprocessor as pre
    import scheduler as sch
    reported = json.loads((clean / "results_summary.json").read_text())
    reported_by_name = {row["name"]: row for row in reported["circuits"]}
    rows = []
    archive_path = out / "model_replay_raw.zip"
    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name in NAMES:
            path = clean / "benchmarks" / (name + ".qasm")
            label, nq, raw = pre.parse_qasm_file(path)
            circuit = pre.preprocess_circuit(label, nq, raw)
            row = dict(name=name, inventory=source_inventory(path, raw), modes={})
            for mode in MODES:
                trials = []
                signatures = set()
                for trial in range(5):
                    result = sch.run_scheduler(circuit, mode=mode)
                    full = asdict(result)
                    elapsed = full.pop("routing_time_ms")
                    signature = digest(encoded(full))
                    signatures.add(signature)
                    records = [e for e in result.op_records if e.kind in ("cx", "t", "tdg")]
                    actual_ids = [e.gate_id for e in records]
                    complete = len(actual_ids) == len(set(actual_ids)) and set(actual_ids) == set(circuit.routable_ops)
                    full.update(routing_time_ms=elapsed, structural_sha256=signature,
                                all_parsed_routable_ids_once=complete, trial=trial)
                    archive.writestr(f"{name}/{mode}/trial{trial}.json", encoded(full))
                    trials.append(dict(trial=trial, total_ticks=result.total_ticks, rotation_count=result.rotation_count,
                                       free_move_count=result.free_move_count, pure_move_count=result.pure_move_count,
                                       routing_time_ms=elapsed, structural_sha256=signature,
                                       all_parsed_routable_ids_once=complete,
                                       lookahead_without_collision=sum(s.lookahead_triggered and not s.collision_detected for s in result.snapshots),
                                       lookahead_ticks=sum(s.lookahead_triggered for s in result.snapshots)))
                    if trial == 0:
                        disconnected = []
                        cycles = []
                        for snap in result.snapshots:
                            if snap.free_moves:
                                before = components(snap.positions_before, result.magic_factories, result.width, result.height)
                                after = components(snap.positions_after, result.magic_factories, result.width, result.height)
                                if after > before:
                                    disconnected.append(dict(tick=snap.tick, before=before, after=after))
                            for event in snap.events:
                                if event.free_move:
                                    cells = set(event.path) | {event.free_move[2]}
                                    edges = sum((x + dx, y + dy) in cells for x, y in cells for dx, dy in ((1, 0), (0, 1)))
                                    if edges >= len(cells):
                                        cycles.append(dict(tick=snap.tick, gate_id=event.gate_id, vertices=len(cells), edges=edges))
                        row.setdefault("geometry_diagnostics", {})[mode] = dict(corridor_component_increases=disconnected,
                                                                                 induced_union_cycles=cycles,
                                                                                 interpretation="Graph diagnostics only, neither sufficient nor necessary FT protocol qualification.")
                row["modes"][mode] = dict(trials=trials, deterministic_structure=len(signatures) == 1,
                                         matches_reported_ticks=all(t["total_ticks"] == reported_by_name[name]["modes"][mode]["total_ticks"] for t in trials))
                print(name, mode, trials[0]["total_ticks"], "complete", all(t["all_parsed_routable_ids_once"] for t in trials), flush=True)
            true_ratio = circuit.summary["cx_gates"] / max(1, circuit.summary["routable_gates"])
            row.update(actual_cx_ratio=true_ratio, reported_cx_ratio=reported_by_name[name]["cx_ratio"])
            rows.append(row)
        # These small probes expose implementation contracts; they do not tune the model.
        probes = {}
        samples = {"unsupported": 'rz(pi/4) q[0];',
                   "measurement_feedback": 'h q[0]; measure q[0] -> c[0]; if(c==1) x q[0];'}
        for name, body in samples.items():
            text = 'OPENQASM 2.0; include "qelib1.inc"; qreg q[3]; creg c[3]; ' + body
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / (name + ".qasm")
                path.write_text(text)
                parsed = pre.parse_qasm_file(path)
            probes[name] = dict(source=text, parser_returned_without_error=True, retained=parsed[2])
        a = pre.preprocess_circuit("with_s", 3, [(0, "s", (0,)), (1, "cx", (0, 1))])
        b = pre.preprocess_circuit("without_s", 3, [(1, "cx", (0, 1))])
        probes["s_frame"] = dict(routable_ops_identical=a.routable_ops == b.routable_ops,
                                 note="S recorded only as a zero-tick audit node; no frame state exported or consumed by scheduler.")
        pos = {q: (3, q) for q in range(5)} | {5: (0, 0), 6: (0, 2), 7: (6, 2), 8: (1, 5)}
        dst = (3, 5)
        trial_pos = pos | {8: dst}
        probes["local_connectivity"] = dict(positions=pos, move_qubit=8, destination=dst, width=7, height=6,
                                            local_checker_accepts=sch._corridor_connected(8, dst, pos, set(), 7, 6),
                                            global_components_before=components(pos, [], 7, 6),
                                            global_components_after=components(trial_pos, [], 7, 6),
                                            note="Helper accepts a move that partitions a previously connected corridor. Not a claim this specific move was selected in the ten runs.")
        two = pre.preprocess_circuit("two_qubit", 2, [(0, "cx", (0, 1))])
        try:
            sch.run_scheduler(two, mode="pure_2step")
            probes["two_qubit"] = dict(raised=None)
        except Exception as exc:
            probes["two_qubit"] = dict(raised=type(exc).__name__, message=str(exc))
        archive.writestr("counterexamples.json", encoded(probes))
    sums = {mode: sum(row["modes"][mode]["trials"][0]["total_ticks"] for row in rows) for mode in MODES}
    summary = dict(peer_commit=PEER_COMMIT, reviewed_model_executions=200, extra_probe_scheduler_calls=1,
                   ticks_sum=sums, circuits=rows, counterexamples=probes,
                   all_reported_ticks_reproduced=all(m["matches_reported_ticks"] for row in rows for m in row["modes"].values()),
                   all_repeated_structures_identical=all(m["deterministic_structure"] for row in rows for m in row["modes"].values()),
                   peer_reported_total_ms={mode: sum(row["modes"][mode]["routing_time_ms"] for row in reported["circuits"]) for mode in MODES},
                   raw_archive_sha256=digest(archive_path.read_bytes()), new_shots=0, native_dascot_executions=0,
                   physical_compilations=0, mu=0)
    save(out / "summary.json", summary)
    save(out / "artifact_hashes.json", {p.name: digest(p.read_bytes()) for p in sorted(out.iterdir()) if p.is_file()})
    for path, expected in inputs.items():
        assert digest((peer / path).read_bytes()) == expected, path
    print(json.dumps(dict(ticks_sum=sums, all_reported_ticks_reproduced=summary["all_reported_ticks_reproduced"],
                          model_executions=200, probe_scheduler_calls=1, new_shots=0)), flush=True)


if __name__ == "__main__":
    main()
