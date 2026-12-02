"""Freeze/run/replay a matched complete-source terminal identity transfer.

Exactly five basis cases x (memory hold, identity transfer), using immutable
native paths and a fixed hardware board. No new routing/search/noise/DEM/shots.
"""
from datetime import datetime, timezone
from pathlib import Path
import argparse
import gzip
import hashlib
import json
import shutil
import subprocess
import time
import traceback

import stim
from tqec import compile_block_graph
from tqec.utils.scale import LinearFunction

from native_identity_move import graph_transfer, qualify_transfer, transfer_timeline
from native_ft_timeline import observe_compiler_slices
from native_fault_distance import PROFILE, certify
from public_clifford import component_correlation_surfaces
from run_native_trace import environment
from run_native_port_state import backend_hashes


ROOT = Path(__file__).resolve().parent
PRIOR = ROOT / "results/native_port_state_2026-12-02"
OUT = ROOT / "results/native_identity_move_2026-12-03"
ATTEMPT = ROOT / "results/native_identity_move_2026-12-03_attempt1"
INTERRUPTED = ROOT / "results/native_identity_move_2026-12-03_attempt2"
MODES = [("hold", None), ("move", 0)]


def sha(value):
    return hashlib.sha256(value).hexdigest()


def binary(value):
    return (json.dumps(value, sort_keys=True, indent=2) + "\n").encode()


def save(path, value):
    path.write_bytes(binary(value))


def load_inputs():
    raw = PRIOR / "artifacts"
    hashes = json.loads((PRIOR / "artifact_hashes.json").read_text())
    files = ["input.json", "plan.json", "routes.json"]
    for path in files:
        assert sha((raw / path).read_bytes()) == hashes[path], path
    return [json.loads((raw / path).read_text()) for path in files]


def prepare(out):
    if out.exists():
        raise FileExistsError("Fresh output required")
    case, plan, routes = load_inputs()
    previous = json.loads((PRIOR / "protocol.json").read_text())
    code = sorted({p.name for p in ROOT.glob("*.py")} | {"requirements-lock.txt", "tests/test_native_identity_move.py", "tests/test_native_fault_distance.py"})
    specs = []
    for basis in previous["qualification_cases"]:
        for mode, q in MODES:
            graph, ports, meta = graph_transfer(case["program"], plan, routes, case["architecture"],
                                               basis["input_bases"], basis["output_bases"], move_qubit=q)
            label = mode + "_" + basis["id"]
            reused = INTERRUPTED / "artifacts" / mode / label
            if not (reused/"ideal.stim").exists():
                reused = ATTEMPT / "artifacts" / mode / label
            specs.append(dict(id=label, mode=mode, move_qubit=q, basis=basis,
                              reuse_compiled_artifact=str(reused.relative_to(ROOT)) if (reused/"ideal.stim").exists() else None,
                              reuse_qualification=(reused/"qualification.json").exists() and (reused/"distance.json").exists(),
                              graph_sha256=sha(binary(graph.to_dict())), compiler_transfer=meta["compiler_transfer"],
                              expected_source_operations=32, expected_original_outputs=4))
    old = json.loads((INTERRUPTED/"protocol.json").read_text())
    for name in ["native_identity_move.py", "native_port_validation.py", "native_fault_distance.py"]:
        assert old["code_sha256"][name] == sha((ROOT/name).read_bytes())
    for spec in specs:
        if spec["reuse_compiled_artifact"]:
            assert spec["graph_sha256"] == next(s["graph_sha256"] for s in old["cases"] if s["id"] == spec["id"])
    protocol = dict(id="full_source_terminal_identity_transfer_v3_interruption_resume", prepared_utc=datetime.now(timezone.utc).isoformat(),
                    base_commit=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
                    environment=environment(), backend_sha256=backend_hashes(), code_sha256={f:sha((ROOT/f).read_bytes()) for f in code},
                    input_artifact_sha256={f:sha((PRIOR/"artifacts"/f).read_bytes()) for f in ["input.json", "plan.json", "routes.json"]},
                    source_sha256=case["program"]["source_sha256"], plan_sha256=sha((PRIOR/"artifacts/plan.json").read_bytes()),
                    architecture=case["architecture"], initial_mapping=case["mapping"], source_native_seed=1,
                    base_time_profile=previous["timing_profile"], terminal_stage_blocks_z=3,
                    fault_support=PROFILE, compile_settings=dict(k=1,block_temporal_height=[2,-1],reschedule_measurements=True),
                    attempt1_sha256={str(f.relative_to(ATTEMPT)):sha(f.read_bytes()) for f in sorted(ATTEMPT.rglob("*")) if f.is_file()},
                    attempt2_sha256={str(f.relative_to(INTERRUPTED)):sha(f.read_bytes()) for f in sorted(INTERRUPTED.rglob("*")) if f.is_file()},
                    revision_reason="v1 terminal-epoch validator fix retained. v2 session interrupted after8 qualified/9 compiled cases. SAME graphs/validator; reuse9 exact compiles and8 qualified certificates; complete2 qualifications and1 compile. No geometry/seed alternatives.",
                    cases=specs, cohort="seen_development_protocol_qualification", planned_physical_compiles=1,
                    reused_physical_compiles=9, prior_attempt_physical_compiles=9,
                    planned_phase_qualifications=2, planned_structural_scans=2, reused_qualifications=8,
                    stopping="Fixed10 cases, no retries/alternate geometry/weights/seeds. Abort on graph/compile/full-source/basis/phase/distance mismatch; preserve journal and partial raw.",
                    routing_executions=0, search_calls=0, noise=None, decoder=None, new_shots=0,
                    new_noisy_compilations=0, dem_calls=0, sampler_calls=0, counts=None, ci=None, mu=0,
                    ls_makespan_tau=None, qec_rounds=None, nanoseconds=None, identity_rotation=None,
                    scope="Backend pure identity transfer after all source unitary gates, before complete terminal readout. Not native online movement, CNOT+free move, an equal-CPU method comparison or makespan improvement.")
    out.mkdir(parents=True)
    save(out/"protocol.json",protocol)
    save(out/"freeze.json",dict(protocol_sha256=sha((out/"protocol.json").read_bytes())))


def frozen(out):
    p=json.loads((out/"protocol.json").read_text())
    assert sha((out/"protocol.json").read_bytes())==json.loads((out/"freeze.json").read_text())["protocol_sha256"]
    assert environment()==p["environment"] and backend_hashes()==p["backend_sha256"] and PROFILE==p["fault_support"]
    for path,h in p["code_sha256"].items():assert sha((ROOT/path).read_bytes())==h,path
    for path,h in p["input_artifact_sha256"].items():assert sha((PRIOR/"artifacts"/path).read_bytes())==h,path
    for path,h in p["attempt1_sha256"].items():assert sha((ATTEMPT/path).read_bytes())==h,path
    for path,h in p["attempt2_sha256"].items():assert sha((INTERRUPTED/path).read_bytes())==h,path
    return p


def run(out):
    p=frozen(out);case,plan,routes=load_inputs();raw=out/"artifacts";raw.mkdir(exist_ok=False)
    rows=[];timing=[];log=(out/"journal.jsonl").open("x")
    def event(stage,status,**kw):
        log.write(json.dumps(dict(utc=datetime.now(timezone.utc).isoformat(),stage=stage,status=status,**kw))+"\n");log.flush()
    try:
        for spec in p["cases"]:
            label=spec["id"];folder=raw/spec["mode"]/label;folder.mkdir(parents=True,exist_ok=False)
            event("graph_lowering","start",case=label);began=time.perf_counter()
            g,ports,meta=graph_transfer(case["program"],plan,routes,case["architecture"],spec["basis"]["input_bases"],spec["basis"]["output_bases"],move_qubit=spec["move_qubit"])
            graph_seconds=time.perf_counter()-began
            assert sha(binary(g.to_dict()))==spec["graph_sha256"]
            event("graph_lowering","complete",case=label)
            if spec["reuse_compiled_artifact"]:
                old=ROOT/spec["reuse_compiled_artifact"]
                circuit=stim.Circuit((old/"ideal.stim").read_text());meta=json.loads((old/"meta.json").read_text())
                chunks={int(f.stem):[stim.Circuit(f.read_text())] for f in (old/"slices").glob("*.stim")}
                compile_seconds=0
                event("physical_compile_reuse","complete",case=label,source=spec["reuse_compiled_artifact"],new_compile=False)
            else:
                event("physical_compile","start",case=label);began=time.perf_counter()
                surfaces=component_correlation_surfaces(g)
                compiled=compile_block_graph(g,observables=surfaces,block_temporal_height=LinearFunction(2,-1));tree=compiled.to_layer_tree()
                with observe_compiler_slices(tree) as chunks:
                    circuit=tree.generate_circuit(k=1,database_path=None,reschedule_measurements=True)
                compile_seconds=time.perf_counter()-began
                meta.update(external_flows=[s.external_stabilizer(ports) for s in surfaces],num_qubits=circuit.num_qubits,
                            num_ticks=circuit.num_ticks,num_observables=circuit.num_observables,num_detectors=circuit.num_detectors)
            if circuit.num_observables!=4:raise ValueError("Incomplete observable basis")
            (folder/"ideal.stim").write_text(str(circuit)+"\n");save(folder/"meta.json",meta)
            (folder/"slices").mkdir()
            for z,parts in chunks.items():
                piece=stim.Circuit()
                for part in parts:piece+=part
                (folder/"slices"/f"{z:03}.stim").write_text(str(piece)+"\n")
            if not spec["reuse_compiled_artifact"]:
                event("physical_compile","complete",case=label,ideal_sha256=sha(str(circuit).encode()))
            began=time.perf_counter();timeline=transfer_timeline(case["program"],plan,g,meta,circuit,chunks);ledger_seconds=time.perf_counter()-began
            save(folder/"timeline.json",timeline)
            if spec["reuse_qualification"]:
                assert (old/"timeline.json").read_bytes() == binary(timeline)
                for name in ["qualification.json", "distance.json", "signature_classes.json.gz"]:
                    shutil.copyfile(old/name, folder/name)
                qualification=json.loads((folder/"qualification.json").read_text());distance=json.loads((folder/"distance.json").read_text())
                phase_seconds=distance_seconds=0
                event("qualification_reuse","complete",case=label,source=spec["reuse_compiled_artifact"],new_scan=False)
            else:
                event("phase_qualification","start",case=label);began=time.perf_counter()
                qualification=qualify_transfer(circuit,meta,case["program"],spec["basis"]["target_generator"])
                phase_seconds=time.perf_counter()-began;save(folder/"qualification.json",qualification);event("phase_qualification","complete",case=label)
                event("structural_distance","start",case=label);began=time.perf_counter()
                ticks=sorted({0,1,2,circuit.num_ticks//2,circuit.num_ticks-3,circuit.num_ticks-2,circuit.num_ticks-1})
                distance,catalog=certify(circuit,crosscheck_ticks=ticks)
                distance_seconds=time.perf_counter()-began;save(folder/"distance.json",distance)
                (folder/"signature_classes.json.gz").write_bytes(gzip.compress(binary(catalog),mtime=0))
                event("structural_distance","complete",case=label,distance=distance["exact_distance_in_declared_fault_set"])
            if distance["exact_distance_in_declared_fault_set"]!=3:raise ValueError("Transfer geometry did not retain scoped distance3")
            rows.append(dict(id=label,mode=spec["mode"],basis=spec["basis"]["id"],metrics=timeline["metrics"],
                             source_operations=len(timeline["source_events"]),original_outputs=len(meta["terminal_readout"]),
                             ideal_sha256=sha(str(circuit).encode()),input_xy=meta["input_block_xy"],output_xy=meta["output_block_xy"],
                             scoped_fault_distance=distance["exact_distance_in_declared_fault_set"],fault_channels=distance["fault_channels"],
                             observables=circuit.num_observables,detectors=circuit.num_detectors))
            timing.append(dict(case=label,graph_lowering_seconds=graph_seconds,physical_compile_seconds=compile_seconds,
                               timeline_validation_seconds=ledger_seconds,full_basis_phase_seconds=phase_seconds,
                               structural_distance_seconds=distance_seconds))
            save(out/"completed_cases.json",rows);save(out/"case_timing.json",timing)
            print(label,"ticks",circuit.num_ticks,"sites",circuit.num_qubits,"distance3",flush=True)
        save(out/"summary.json",dict(status="complete",cases=rows,physical_compilations=p["planned_physical_compiles"],
                                    reused_physical_circuits=9, prior_attempt_physical_compiles=9,total_new_physical_compiles_in_this_increment=10,
                                    phase_qualifications=2,structural_scans=2,reused_qualifications=8,source_sha256=p["source_sha256"],
                                    plan_sha256=p["plan_sha256"],new_routes=0,new_shots=0,new_noisy_compilations=0,
                                    noisy_sha256=None,dem_sha256=None,counts=None,ci=None,mu=0,
                                    interpretation=p["scope"]))
        save(out/"timing.json",dict(cases=timing,routing_seconds=0,scorer_seconds=0,calibration_seconds=0,monte_carlo_seconds=0,decode_seconds=0,artifact_io_seconds=None))
        save(out/"artifact_hashes.json",{str(f.relative_to(raw)):sha(f.read_bytes()) for f in sorted(raw.rglob("*")) if f.is_file()})
        event("run","complete")
    except Exception:
        save(out/"failure.json",dict(traceback=traceback.format_exc()));event("run","failed");raise
    finally:log.close()


def verify(out):
    p=frozen(out);case,plan,routes=load_inputs();raw=out/"artifacts"
    for path,h in json.loads((out/"artifact_hashes.json").read_text()).items():assert sha((raw/path).read_bytes())==h,path
    for spec in p["cases"]:
        folder=raw/spec["mode"]/spec["id"];c=stim.Circuit((folder/"ideal.stim").read_text());meta=json.loads((folder/"meta.json").read_text())
        g,_,_=graph_transfer(case["program"],plan,routes,case["architecture"],spec["basis"]["input_bases"],spec["basis"]["output_bases"],move_qubit=spec["move_qubit"])
        assert sha(binary(g.to_dict()))==spec["graph_sha256"]
        chunks={int(path.stem):[stim.Circuit(path.read_text())] for path in (folder/"slices").glob("*.stim")}
        assert binary(transfer_timeline(case["program"],plan,g,meta,c,chunks))==(folder/"timeline.json").read_bytes()
        assert binary(qualify_transfer(c,meta,case["program"],spec["basis"]["target_generator"]))==(folder/"qualification.json").read_bytes()
        ticks=sorted({0,1,2,c.num_ticks//2,c.num_ticks-3,c.num_ticks-2,c.num_ticks-1});d,cat=certify(c,crosscheck_ticks=ticks)
        assert binary(d)==(folder/"distance.json").read_bytes()
        assert binary(cat)==gzip.decompress((folder/"signature_classes.json.gz").read_bytes())
        print("PASS",spec["id"],"full source/position/slices/basis/distance;0compile/route/shots",flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(__doc__);parser.add_argument("action",choices=["prepare","run","verify"])
    parser.add_argument("--output",type=Path,default=OUT);args=parser.parse_args()
    {"prepare":prepare,"run":run,"verify":verify}[args.action](args.output)
