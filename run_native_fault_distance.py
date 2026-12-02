"""Frozen deterministic geometry qualification on the five existing ideal files.

No route, lowering, compilation, stochastic noise, DEM, sampler or decoder call.
Prepare refuses changed source artifacts; run never overwrites frozen results.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import time

import stim

from native_fault_distance import PROFILE, certify
from run_native_trace import environment


ROOT = Path(__file__).resolve().parent
PRIOR = ROOT / "results/native_port_state_2026-12-02"
OUT = ROOT / "results/native_fault_distance_2026-12-03"
CASES = ["original_z", "conjugate_x0", "conjugate_x1", "conjugate_x2", "conjugate_x3"]
CODE = sorted({p.name for p in ROOT.glob("*.py")} | {"tests/test_native_fault_distance.py", "requirements-lock.txt"})


def sha(data):
    return hashlib.sha256(data).hexdigest()


def binary(value):
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()


def save(path, value):
    path.write_bytes(binary(value))


def prepare(out):
    if out.exists():
        raise FileExistsError("Fresh directory required")
    old = json.loads((PRIOR / "summary.json").read_text())
    originals = json.loads((PRIOR / "artifact_hashes.json").read_text())
    source = json.loads((PRIOR / "protocol.json").read_text())
    cases = []
    for label in CASES:
        paths = {}
        for filename in ["ideal.stim", "meta.json", "qualification.json", "timeline.json"]:
            path = PRIOR / "artifacts" / label / filename
            h = sha(path.read_bytes())
            if h != originals[label + "/" + filename]:
                raise ValueError("Frozen prior artifact changed: " + str(path))
            paths[str(path.relative_to(ROOT))] = h
        circuit = stim.Circuit((PRIOR / "artifacts" / label / "ideal.stim").read_text())
        previous = next(row for row in old["physical_cases"] if row["id"] == label)
        assert sha(str(circuit).encode()) == previous["ideal_sha256"]
        assert circuit.num_observables == 4
        ticks = sorted({0, 1, 2, circuit.num_ticks // 2, circuit.num_ticks - 3, circuit.num_ticks - 2, circuit.num_ticks - 1})
        cases.append(dict(id=label, files_sha256=paths, ideal_sha256=previous["ideal_sha256"],
                          independent_region_ticks=ticks, original_metrics=previous["metrics"]))
    protocol = dict(id="native_actual_xy_structural_distance_v1", prepared_utc=datetime.now(timezone.utc).isoformat(),
                    base_commit=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
                    prior_source_raw_commit="1e60df8b42f7e73a434135a3ed603e10a267bd3f", environment=environment(),
                    code_sha256={name: sha((ROOT / name).read_bytes()) for name in CODE},
                    source_sha256=source["source_sha256"], plan_sha256=old["plan_sha256"],
                    time_profile_sha256=sha((PRIOR / "timing_profile.json").read_bytes()),
                    prior_protocol_sha256=sha((PRIOR / "protocol.json").read_bytes()),
                    fault_support=PROFILE, cases=cases, cohort="seen_development_geometry_qualification",
                    stopping="Exactly5 fixed existing circuits. Enumerate all declared singles; exhaust all pairs by syndrome equality. Seek weight3 witnesses only in final measurement reports. Record any failure, do not repair geometry/tune/resample.",
                    criterion="Within declared fault support: d=3 iff no undetected-logical weight1/2 and an independently forward-replayed weight3 witness exists. Without upper witness report only lower bound. Complete declared4-observable basis per case.",
                    planned_structural_scans=5, routing_executions=0, lowering_calls=0, physical_compilations=0,
                    new_shots=0, sampler_calls=0, noisy_compilations=0, dem_calls=0, calibration_calls=0,
                    noise=None, decoder=None, seeds=None, counts=None, ci=None, mu=0,
                    interpretation="Protocol/geometry qualification for the primary FT-time gate, not a DEM cost, risk selector or noisy pilot. Existing secondary experiments remain archived.")
    out.mkdir(parents=True)
    save(out / "protocol.json", protocol)
    save(out / "freeze.json", dict(protocol_sha256=sha((out / "protocol.json").read_bytes())))


def frozen(out):
    protocol = json.loads((out / "protocol.json").read_text())
    assert sha((out / "protocol.json").read_bytes()) == json.loads((out / "freeze.json").read_text())["protocol_sha256"]
    assert environment() == protocol["environment"]
    assert protocol["fault_support"] == PROFILE
    for path, h in protocol["code_sha256"].items():
        assert sha((ROOT / path).read_bytes()) == h, path
    for case in protocol["cases"]:
        for path, h in case["files_sha256"].items():
            assert sha((ROOT / path).read_bytes()) == h, path
    return protocol


def run(out):
    protocol = frozen(out)
    raw = out / "artifacts"
    raw.mkdir(exist_ok=False)
    results = []
    timing = []
    journal = out / "journal.jsonl"
    with journal.open("x") as log:
        for case in protocol["cases"]:
            label = case["id"]
            circuit = stim.Circuit((PRIOR / "artifacts" / label / "ideal.stim").read_text())
            log.write(json.dumps(dict(stage="structural_scan", case=label, status="start", utc=datetime.now(timezone.utc).isoformat())) + "\n")
            log.flush()
            began = time.perf_counter()
            result, catalog = certify(circuit, crosscheck_ticks=case["independent_region_ticks"])
            elapsed = time.perf_counter() - began
            save(raw / (label + ".json"), result)
            (raw / (label + "_signature_classes.json.gz")).write_bytes(gzip.compress(binary(catalog), mtime=0))
            timing.append(dict(case=label, structural_qualification_seconds=elapsed,
                               note="Inclusive enumeration/pair grouping/upper-witness search/independent forward and Stim-region checks; not compile or MonteCarlo time."))
            results.append(dict(id=label, **result, ideal_sha256=case["ideal_sha256"],
                                source_sha256=protocol["source_sha256"], plan_sha256=protocol["plan_sha256"],
                                original_metrics=case["original_metrics"]))
            log.write(json.dumps(dict(stage="structural_scan", case=label, status="complete", distance=result["exact_distance_in_declared_fault_set"], utc=datetime.now(timezone.utc).isoformat())) + "\n")
            log.flush()
            print(label, "distance", result["exact_distance_in_declared_fault_set"], "channels", result["fault_channels"], "seconds", round(elapsed, 6), flush=True)
    save(out / "timing.json", dict(cases=timing, routing_seconds=0, scorer_seconds=0, lowering_seconds=0,
                                   physical_compile_seconds=0, calibration_seconds=0, monte_carlo_seconds=0,
                                   decode_seconds=0, artifact_io_seconds=None))
    save(out / "summary.json", dict(status="complete", cases=results,
                                    all_five_declared_distances_three=all(c["exact_distance_in_declared_fault_set"] == 3 for c in results),
                                    research_structural_scans=5, nominal_distance=3,
                                    fault_support_id=PROFILE["id"], new_shots=0, counts=None, ci=None,
                                    routing_executions=0, physical_compilations=0, noisy_sha256=None, dem_sha256=None,
                                    sampler_calls=0, dem_calls=0, mu=0,
                                    interpretation="Scoped exact circuit-fault distance, not a generic FT theorem, decoder result, new risk cost or time-aware gain. Prior files remain immutable."))
    save(out / "artifact_hashes.json", {str(p.relative_to(raw)): sha(p.read_bytes()) for p in sorted(raw.iterdir())})


def verify(out):
    protocol = frozen(out)
    raw = out / "artifacts"
    for path, h in json.loads((out / "artifact_hashes.json").read_text()).items():
        assert sha((raw / path).read_bytes()) == h, path
    for case in protocol["cases"]:
        label = case["id"]
        circuit = stim.Circuit((PRIOR / "artifacts" / label / "ideal.stim").read_text())
        result, catalog = certify(circuit, crosscheck_ticks=case["independent_region_ticks"])
        assert binary(result) == (raw / (label + ".json")).read_bytes()
        assert binary(catalog) == gzip.decompress((raw / (label + "_signature_classes.json.gz")).read_bytes())
    print("PASS: all5 full-fault catalogs, pair bounds, witnesses and independent checks replay;0 route/compile/DEM/sampler/newshots.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("action", choices=["prepare", "run", "verify"])
    parser.add_argument("--output", type=Path, default=OUT)
    args = parser.parse_args()
    {"prepare": prepare, "run": run, "verify": verify}[args.action](args.output)
