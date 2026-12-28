"""One native compile per arm, paired on every permutation of the occupied sites."""
import argparse
from collections import Counter
from importlib.metadata import distribution
from itertools import permutations
import json
import lzma
from pathlib import Path
import runpy
from statistics import median
import subprocess
import sys
from time import perf_counter, process_time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = HERE.parent / "ta_complete_2026-12-09"
UP = ROOT.parent / "external/wisq"
sys.path[:0] = [str(HERE), str(ROOT)]
from native_trace import ROUTER, load_router, prepare_worktree, sha, bend_count
from ta_cost import run as ta
from validation import validate
import flow
from windows import improve, check

PIN = HERE / "design.json"
check(sha(PIN.read_bytes()) == "ada460862afe64b37fe61feb9a697dbb55e9afc62417853d5d5b02fe368d3d60", "design")
PLAN = json.loads(PIN.read_text())
SOURCE = ROOT / PLAN["source"]
ARMS = PLAN["arms"]
logical = runpy.run_path(str(BASE / "run.py"))["logical_certificate"]


def digest(data):
    return sha(json.dumps(data, sort_keys=True).encode())


def inputs():
    env = ta.environment()
    tqec = json.loads(distribution("tqec").read_text("direct_url.json"))
    env["tqec"] = tqec["vcs_info"]["commit_id"]
    check(env["tqec"] in (ROOT / "requirements-lock.txt").read_text(), "TQEC lock")
    check(sha(SOURCE.read_bytes()) == PLAN["source_sha256"] and
          sha((ROOT/"ta_cost/profile.json").read_bytes()) == PLAN["profile_sha256"], "input hash")
    cases = {}
    for layout, h in PLAN["protocols"].items():
        f = BASE/layout/"protocol.json"
        check(sha(f.read_bytes()) == h, "protocol")
        p = json.loads(f.read_text())
        for name, expected in p["code_sha256"].items():
            check(sha((ROOT/name).read_bytes()) == expected, name)
        check(p["source_sha256"] == PLAN["source_sha256"] and p["time_profile"] == ta.PROFILE, "profile")
        cases[layout] = p["native_input"]
    files = [PIN, HERE/"experiment.py", HERE/"flow.py", HERE/"windows.py", HERE/"test_windows.py",
             ROOT/"validation.py", ROOT/"core.py", ROOT/"run_original_objective.py"]
    return cases, dict(environment=env, files={str(f.relative_to(ROOT)):sha(f.read_bytes()) for f in files},
                       profile=PLAN["profile_sha256"], source=PLAN["source_sha256"],
                       upstream=PLAN["wisq"], patched=p["patched_router_sha256"])


def setup(work, manifest):
    check(subprocess.check_output(["git","-C",str(UP),"rev-parse","HEAD"], text=True).strip()
          == PLAN["wisq"], "wisq revision")
    w = prepare_worktree(UP, work)
    subprocess.run(["git","-C",str(w),"apply",str(ta.PATCH)], check=True)
    check(sha((w/ROUTER).read_bytes()) == manifest["patched"], "patched router")
    return load_router(UP, "original_window"), load_router(w, "patched_window")


def controls(cases, upstream, patched):
    """Check both original mappings first, then every relabeling, before timing."""
    result = {}
    start = perf_counter()
    for layout, case in cases.items():
        orig = tuple(dict(case["mapping"])[q] for q in range(5))
        others = list(permutations(sorted(orig)))
        others.remove(orig)
        for sites in [orig, *others]:
            spec = {**case, "mapping": list(enumerate(sites))}
            a, b = [ta.reference_route(r, spec, PLAN["seed"], False) for r in (upstream, patched)]
            for key in a:
                if key != "timing":
                    check(a[key] == b[key], "unit control " + key)
            if sites == orig:
                check(a["schedule_sha256"] == case["reference"]["1"], "original schedule")
            check(validate(spec["program"]["routing_gates"], spec["architecture"], spec["mapping"],
                           a["steps"])["valid"], "unit route")
            a["off_timing"] = b["timing"]
            result[layout, sites] = a
    return result, perf_counter() - start


def compile_arm(arch, sites, router, arm):
    started, cpu = perf_counter(), process_time()
    program = ta.inspect_qasm(SOURCE)
    gates = [program["operations"][i]["qubits"] for i in ta.admit(program)]
    mapping = list(enumerate(sites))
    clock = ta.TileClock(program, arch, mapping, router, PLAN["search"]["model_steps"])
    observed = []
    old_score, score_s = router.criticality_fast, 0.

    def timed(*args):
        nonlocal score_s
        t = perf_counter()
        try:
            return old_score(*args)
        finally:
            score_s += perf_counter() - t

    router.criticality_fast = timed
    try:
        with ta.routing_hooks(router, "original", PLAN["seed"]) as stats:
            t = perf_counter()
            steps, orders, interrupted = router.sim_anneal_route(
                gates, arch, mapping, 10, .1, .1, 1, 300, "random", "criticality", False,
                trace=observed, tile_clock=clock)
            driver = perf_counter() - t
    finally:
        router.criticality_fast = old_score
    check(not interrupted, "driver timeout")
    before = clock.record()
    after = before
    proof, solve, emission = None, 0., 0.
    if arm == ARMS[1]:
        t = perf_counter()
        after, proof, emission = improve(program, arch, mapping, router, before)
        solve = perf_counter() - t - emission
    wall, used = perf_counter()-started, process_time()-cpu
    limit = PLAN["acceptance"]
    check(used <= limit["cpu_seconds_per_arm"] and wall <= limit["wall_seconds_per_arm"],
          f"over budget cpu {used} wall {wall}")
    timing = dict(compile_wall_s=wall, compile_cpu_s=used, driver_inclusive_s=driver,
                  native_routing_exclusive_s=driver-clock.seconds-score_s, scorer_s=score_s,
                  native_clock_s=clock.seconds, pair_analysis_s=solve, witness_lowering_s=emission,
                  lowering_s=clock.seconds+emission, other_s=wall-driver-solve-emission)
    native = dict(orders=orders, fronts=observed, steps=steps,
                  order_evaluations=stats["order_evaluations"], gate_calls=stats["gate_route_calls"])
    return program, before, after, proof, timing, native


def verify_record(program, arch, sites, rec):
    mapping = list(enumerate(sites))
    checked = ta.verify(program, arch, mapping, rec)
    cert = logical(program, rec)
    check(checked["outputs"] == 5 and checked["complete_source_operations"] == 119 and
          cert["signed_generators_checked"] == 10 and len(cert["exact_output_probabilities"]) == 32,
          "logical certificate")
    check(len(sites) == 5 and rec["time_profile"] == ta.PROFILE and not rec["physical_coded_circuit"]
          and rec["shots"] == rec["mu"] == 0, "model")
    check(set(rec["action_counts"]) == {"initialize","commit","cx","h","id","sdg","measure","release"},
          "non-static action")
    check(all(life["initial_tile"] == life["final_tile"] == sites[q]
              for q,life in enumerate(rec["data_lifetimes"])), "site moved")
    check(rec["factory_tiles_live"] == [dict(tile=f,start=0,end=rec["time_step"])
          for f in arch["magic_states"]], "reserved sites")
    occupied = set(arch["magic_states"])
    check(rec["time_step"] == max(e["end"] for e in rec["complete_source_events"]), "makespan")
    for e in rec["events"]:
        check(not occupied.intersection(e["tiles"]), "factory used")
        if "source_id" in e:
            s = rec["complete_source_events"][e["source_id"]]
            check(s["start"] == e["start"] and s["end"] == e["end"] and
                  {sites[q] for q in s["qubits"]} <= set(e["tiles"]), "source footprint/time")
    return digest(cert)


def features(rec, width):
    paths = [e["native_path"] for e in rec["events"] if e["action"]=="cx"]
    return dict(time_step=rec["time_step"], event_sha256=digest(rec),
                bends=sum(bend_count(p,width) for p in paths), vertices=sum(map(len,paths)),
                protected_idle=sum(len(l["protected_idle_steps"]) for l in rec["data_lifetimes"]))


def verify_pair(case, sites, program, record):
    arch = case["architecture"]
    native, proof = record["baseline"], record["proof"]
    out = record.get("replacement", native)
    check(96 <= out["time_step"] == proof["bound"] <= native["time_step"], "witness or lower bound")
    check(("replacement" in record) == (out["time_step"] < native["time_step"]), "keep ties")
    blocked = flow.audit(program, arch, sites, proof)
    for t in record["timing"].values():
        check(0 < t["compile_wall_s"] <= PLAN["acceptance"]["wall_seconds_per_arm"]
              and 0 < t["compile_cpu_s"] <= PLAN["acceptance"]["cpu_seconds_per_arm"],"budget")
        check(abs(sum(t[k] for k in ("native_routing_exclusive_s","scorer_s","lowering_s",
                      "pair_analysis_s","other_s")) - t["compile_wall_s"]) < 1.e-8, "nested timers")
    hashes = [verify_record(program, arch, sites, r) for r in (native,out)]
    original = tuple(dict(case["mapping"])[i] for i in range(5)) == sites
    unit = record["unit"]
    check(sha(json.dumps(unit["steps"]).encode()) == unit["schedule_sha256"] and
          validate(case["program"]["routing_gates"],arch,dict(enumerate(sites)),unit["steps"])["valid"],
          "unit data")
    baseline = features(native,arch["width"])
    return dict(sites=sites, original=original, scmr_slots=len(unit["steps"]),
                unit_sha256=unit["schedule_sha256"], logical_hashes=hashes, blocked=blocked,
                baseline=baseline, certified=features(out,arch["width"]), timing=record["timing"])


def pairs(cases):
    for layout,c in cases.items():
        for sites in permutations(sorted(dict(c["mapping"]).values())):
            yield layout,sites


def paired(case, sites, index, router, unit):
    order = ARMS[::-1] if index%2 else ARMS
    runs = {arm:compile_arm(case["architecture"],sites,router,arm) for arm in order}
    program, baseline, _, _, _, search = runs[ARMS[0]]
    p, control, out, proof, _, other_search = runs[ARMS[1]]
    check(program == p and control == baseline and search == other_search, "native arms differ")
    record = dict(unit=unit, baseline=baseline, native_search=search, proof=proof,
                  timing={arm:runs[arm][4] for arm in order})
    if out["time_step"] < baseline["time_step"]:
        record["replacement"] = out
    return program,record


def summarize(rows):
    wtl = Counter()
    hist = Counter()
    for row in rows:
        before, after = (row[name]["time_step"] for name in ("baseline","certified"))
        wtl["win" if before>after else "tie" if before==after else "loss"] += 1
        hist[f"{before}->{after}"] += 1
    return dict(blocked_patterns=dict(Counter(str(row["blocked"]) for row in rows)),
                by_unit_and_model=dict(sorted(Counter(
                    f"{r['scmr_slots']}:{r['baseline']['time_step']}->{r['certified']['time_step']}"
                    for r in rows).items())),
                median_cpu_ms=[1000*median(r["timing"][arm]["compile_cpu_s"] for r in rows)
                               for arm in ARMS],
                wtl=[wtl[s] for s in ("win","tie","loss")], transitions=dict(sorted(hist.items())),
                median_compile_ms=[1000*median(r["timing"][arm]["compile_wall_s"] for r in rows)
                                   for arm in ARMS],
                mean_steps=[sum(r[a]["time_step"] for r in rows)/len(rows) for a in ("baseline","certified")],
                original=next(r for r in rows if r["original"]))


def prior_check(rows,cases):
    table = [[cases[k]["id"], " ".join(map(str,r["sites"])), r["scmr_slots"],
              r["baseline"]["time_step"],r["baseline"]["event_sha256"]] for k in cases for r in rows[k]]
    check(sha(json.dumps(table).encode()) == PLAN["prior_table_sha256"], "prior 240 full event hashes")


def execute(target,work,cases,manifest):
    target.mkdir(exist_ok=False)
    (target/"manifest.json").write_text(json.dumps(manifest,indent=2)+"\n")
    upstream, patched = setup(work,manifest)
    units, elapsed = controls(cases,upstream,patched)
    print("All unit controls passed:",len(units),flush=True)
    rows = {k:[] for k in cases}
    verification = 0.
    with lzma.open(target/"raw.jsonl.xz","xt",preset=3) as raw:
        for idx,(layout,sites) in enumerate(pairs(cases)):
            try:
                p,record = paired(cases[layout],sites,idx,patched,units[layout,sites])
                raw.write(json.dumps([layout,sites,record])+"\n")
                t = perf_counter()
                check(p == json.loads((BASE/layout/"program.json").read_text()),"full source")
                row = verify_pair(cases[layout],sites,p,record)
                if row["original"]:
                    check(json.loads(json.dumps(record["baseline"])) ==
                          json.loads((BASE/layout/"timeline.json").read_text()),"old native event clock")
                rows[layout].append(row)
                verification += perf_counter()-t
            except Exception as exc:
                (target/"rejection.json").write_text(json.dumps([idx,layout,sites,repr(exc)])+"\n")
                raise
            if (idx+1)%40 == 0:
                print(idx+1,layout,flush=True)
    prior_check(rows,cases)
    summary = dict(accepted=len(units), rejected=0, rows_sha256=digest(rows), results={k:summarize(v) for k,v in rows.items()},
                   controls_wall_s=elapsed, independent_audit_s=verification,
                   uncalibrated=dict(ls_tau=None,h_layers=None,template_blocks_z=None,qec_rounds=None,
                                     stim_ticks=None,nanoseconds=None,physical_makespan=None),
                   new_shots=0,mu=0, manifest_sha256=digest(manifest),
                   raw_sha256=sha((target/"raw.jsonl.xz").read_bytes()))
    (target/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    return summary


def replay(target,cases,manifest):
    check(json.loads((target/"manifest.json").read_text()) == manifest,"manifest")
    saved = json.loads((target/"summary.json").read_text())
    check(saved["manifest_sha256"] == digest(manifest) and
          saved["raw_sha256"] == sha((target/"raw.jsonl.xz").read_bytes()), "run digest")
    program = ta.inspect_qasm(SOURCE)
    rows = {k:[] for k in cases}
    with lzma.open(target/"raw.jsonl.xz","rt") as raw:
        for (k,sites),line in zip(pairs(cases),raw,strict=True):
            layout,m,record = json.loads(line)
            check(k==layout and list(sites)==m,"pair order")
            for tag in ("baseline","replacement"):
                if tag in record:
                    r = record[tag]
                    r["factory_states"] = {int(f):s for f,s in r["factory_states"].items()}
            rows[k].append(verify_pair(cases[k],sites,program,record))
    prior_check(rows,cases)
    report = {k:summarize(v) for k,v in rows.items()}
    check(digest(rows) == saved["rows_sha256"] and json.loads(json.dumps(report)) == saved["results"],"readback")
    return saved


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", nargs=2, type=Path, metavar=("FRESH_OUTPUT","NEW_WISQ_WORKTREE"))
    args = parser.parse_args()
    data, manifest = inputs()
    report = execute(*args.run,data,manifest) if args.run else replay(HERE,data,manifest)
    for k,v in report["results"].items():
        print(k,v["wtl"],v["transitions"],v["median_compile_ms"],v["mean_steps"])
