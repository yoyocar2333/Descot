"""Bounded, stdlib-only review of an immutable teammate model; no FT claim."""
from collections import Counter
from dataclasses import asdict
from pathlib import Path
import argparse
import hashlib
import json
import platform
import re
import subprocess
import sys
import time
import zipfile

HERE = Path(__file__).resolve().parent
PEER_SHA = "55d85e4385d5ebb3f6f455d96f97e97910079192"
MAIN_SHA = "b514361a1f578c647364642e628934ef8e384ab4"
CONFIGS = {
    "compact": dict(mode="move_plus_freemove", layout_mode="compact_quad", center_width=1),
    "throughput": dict(mode="move_plus_freemove", layout_mode="quad_island", center_width=3),
    "current_pure2_compact": dict(mode="pure_2step", layout_mode="compact_quad", center_width=1),
}


def binary(value):
    return (json.dumps(value, sort_keys=True, indent=2) + "\n").encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def complete_schedule(circuit, result):
    """Fail closed on cap returns, missing/duplicate ops or dependency breaches."""
    records = [r for r in result.op_records if r.kind in {"cx", "t", "tdg"}]
    counts = Counter(r.gate_id for r in records)
    missing = sorted(set(circuit.routable_ops) - set(counts))
    unexpected = sorted(set(counts) - set(circuit.routable_ops))
    duplicate = sorted(k for k, n in counts.items() if n != 1)
    times = {r.gate_id: r for r in records}
    dependency = [(r.gate_id, p) for r in records for p in circuit.routable_ops[r.gate_id].predecessors
                  if p not in times or times[p].tick_end > r.tick_start] if not unexpected else []
    return dict(complete=not (missing or unexpected or duplicate or dependency), missing=missing,
                unexpected=unexpected, duplicates=duplicate, dependency_violations=dependency,
                expected=len(circuit.routable_ops), completed=len(counts),
                at_tick_cap=result.total_ticks == len(circuit.routable_ops) * 6 + 30)


def require_complete(circuit, result):
    v = complete_schedule(circuit, result)
    if not v["complete"]:
        raise ValueError("Incomplete parsed DAG; do not publish ticks as a completed circuit: " + str(v))
    return v


def prepare(peer):
    if (HERE / "protocol.json").exists():
        raise FileExistsError("Frozen review already exists")
    assert subprocess.check_output(["git", "-C", str(peer), "rev-parse", "HEAD"], text=True).strip() == PEER_SHA
    final = json.loads((peer / "clean/final_deliverable/final_4way_summary.json").read_text())
    names = [r["name"] for r in final["circuits"]]
    present = [n for n in names if (peer / f"clean/benchmarks/{n}.qasm").exists()]
    files = ["clean/preprocessor.py", "clean/scheduler.py", "clean/results_summary.json",
             "clean/final_deliverable/final_4way_summary.json", "clean/HANDOVER_SUMMARY.md",
             "clean/ablation_runs/exp0_baseline/summary.json", "clean/ablation_runs/exp6_orig_w3/summary.json"]
    files += [f"clean/benchmarks/{n}.qasm" for n in present]
    with zipfile.ZipFile(HERE / "source.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for name in files:
            z.writestr(name, (peer / name).read_bytes())
    p = dict(peer_sha=PEER_SHA, main_sha=MAIN_SHA, python=platform.python_version(), dependencies="stdlib only",
             source_sha256={f: sha((peer/f).read_bytes()) for f in files}, cases=present,
             missing_sources=[n for n in names if n not in present], configs=CONFIGS,
             configurations_inferred_from_handover=True, no_parameter_rescue=True,
             planned_model_calls=len(present) * len(CONFIGS), prior_exploratory_calls=4,
             source_parser_unchanged_from_peer_base="6e311db5b41d98be59c12f4528af4f98a4e22f75",
             missing_report_input="recycle/pure2_missing4.json",
             stop="One run per available source/config; retain mismatch/incomplete records; do not invent missing QASM or tune flags.",
             native_routing_calls=0, physical_compilations=0, new_shots=0, mu=0,
             semantic_and_protocol_scope="Peer abstract parsed CX/T DAG only; no full-source/FT/time conversion/decoder claim",
             script_sha256=sha(Path(__file__).read_bytes()), source_zip_sha256=sha((HERE/"source.zip").read_bytes()))
    (HERE/"protocol.json").write_bytes(binary(p))
    (HERE/"freeze.json").write_bytes(binary(dict(protocol_sha256=sha(binary(p)))))


def run():
    p = json.loads((HERE/"protocol.json").read_text())
    assert sha((HERE/"protocol.json").read_bytes()) == json.loads((HERE/"freeze.json").read_text())["protocol_sha256"]
    assert sha(Path(__file__).read_bytes()) == p["script_sha256"] and platform.python_version() == p["python"]
    assert sha((HERE/"source.zip").read_bytes()) == p["source_zip_sha256"]
    source = HERE / "materialized_source"
    with zipfile.ZipFile(HERE/"source.zip") as z:
        for name, h in p["source_sha256"].items():
            data = z.read(name); assert sha(data) == h
            path = source/name; path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(data)
    sys.path.insert(0, str(source/"clean"))
    from preprocessor import parse_qasm_file, preprocess_circuit
    from scheduler import run_scheduler, allowed_dirs
    published = {r["name"]:r for r in json.loads((source/"clean/final_deliverable/final_4way_summary.json").read_text())["circuits"]}
    raw = HERE / "raw"; raw.mkdir(exist_ok=False)
    rows = []; source_audit = []
    journal = (HERE/"journal.jsonl").open("x")
    for name in p["cases"]:
        path = source/f"clean/benchmarks/{name}.qasm"
        c = preprocess_circuit(*parse_qasm_file(path))
        text = re.sub(r"//[^\n]*", "", path.read_text())
        statements = [s.strip() for s in text.split(";") if s.strip()]
        gates = [s for s in statements if not s.startswith(("OPENQASM", "include", "qreg", "creg"))]
        ignored = [s for s in gates if s.startswith(("measure", "barrier")) or re.match(r"\w+", s).group() not in {"x","z","s","sdg","h","cx","t","tdg"}]
        source_audit.append(dict(name=name,source_statements=len(gates),parsed_operations=len(c.all_gates),
                                 routable_operations=len(c.routable_ops),ignored_statements=ignored,output_measurements_retained=False))
        for key, config in p["configs"].items():
            journal.write(json.dumps(dict(case=name,config=key,status="start"))+"\n");journal.flush()
            began=time.perf_counter();r=run_scheduler(c,**config);seconds=time.perf_counter()-began
            (raw/f"{name}_{key}.json").write_bytes(binary(asdict(r)))
            valid=complete_schedule(c,r)
            endpoints=[]
            for snap in r.snapshots:
                for e in snap.events:
                    if e.kind not in {"cx","t","tdg"}:continue
                    q=e.qubits[0];d=tuple(b-a for a,b in zip(e.path[0],e.path[1]))
                    if d not in allowed_dirs(q,e.req_basis[q],snap.orient_after):endpoints.append([e.gate_id,"start"])
                    if e.kind=="cx":
                        q=e.qubits[1];d=tuple(b-a for a,b in zip(e.path[-1],e.path[-2]))
                        if d not in allowed_dirs(q,e.req_basis[q],snap.orient_after):endpoints.append([e.gate_id,"end"])
            col={"compact":"ours_compact","throughput":"ours_throughput","current_pure2_compact":"pure2"}[key]
            pub=published[name][col]
            metrics=dict(ticks=r.total_ticks,rotations=r.rotation_count,free_moves=r.free_move_count,pure_moves=r.pure_move_count,
                         grid=f"{r.width}x{r.height}",tiles=r.width*r.height,volume=r.width*r.height*r.total_ticks)
            mismatch={k:dict(replay=v,published=pub.get(k)) for k,v in metrics.items() if k in pub and pub[k]!=v}
            rows.append(dict(case=name,config=key,metrics=metrics,completion=valid,endpoint_violations=endpoints,
                             published_differences=mismatch,elapsed_seconds=seconds))
            journal.write(json.dumps(dict(case=name,config=key,status="complete",parsed_complete=valid["complete"]))+"\n");journal.flush()
            (HERE/"partial.json").write_bytes(binary(rows))
            print(name,key,r.total_ticks,"complete",valid["complete"],"differences",mismatch,flush=True)
    journal.close()
    (HERE/"summary.json").write_bytes(binary(dict(cases=rows,source_audit=source_audit,model_calls=len(rows),
             exploratory_calls=4,physical_compilations=0,native_routing_calls=0,new_shots=0,mu=0)))
    (HERE/"artifact_hashes.json").write_bytes(binary({f.name:sha(f.read_bytes()) for f in sorted(raw.glob("*.json"))}))


if __name__ == "__main__":
    parser=argparse.ArgumentParser(__doc__);parser.add_argument("action",choices=["prepare","run"])
    parser.add_argument("--peer",type=Path);args=parser.parse_args()
    prepare(args.peer) if args.action=="prepare" else run()
