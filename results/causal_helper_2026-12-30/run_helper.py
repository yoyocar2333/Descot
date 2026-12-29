"""Fixed placements, one full native compile per policy. See design.json."""
import argparse
from collections import Counter
import json
import lzma
from pathlib import Path
import runpy
from statistics import median
import sys
from time import perf_counter
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
OLD = HERE.parent/"placement_windows_2026-12-29"
ex = SimpleNamespace(**runpy.run_path(str(OLD/"experiment.py")))
sys.path.insert(0, str(HERE))
from phase_audit import audit, require
from helper import LivePhase, isolated_clock

PIN = HERE/"design.json"
require(ex.sha(PIN.read_bytes()) == "df51206c4757c69a6dd57beade257f0c1b9a448d8fa1c2e1c551a9c1638d85ca", "design")
PLAN = json.loads(PIN.read_text())
ARMS = PLAN["arms"]


def inputs():
    cases, base = ex.inputs()
    require(base == json.loads((OLD/"manifest.json").read_text()), "frozen runner or environment")
    require(all(PLAN[k] == ex.PLAN[k] for k in ("wisq","seed","search","acceptance","assignments",
                "prior_table_sha256","source","source_sha256","profile_sha256","protocols")), "contract")
    for f,h in PLAN["prior_files"].items():
        require(ex.sha((OLD/f).read_bytes()) == h, f)
    program = ex.ta.inspect_qasm(ex.SOURCE)
    for k,c in cases.items():
        require(program == json.loads((ex.BASE/k/"program.json").read_text())
                and program["operations"] == c["program"]["operations"], "complete DAG")
        c["full"] = program
    files = ["design.json","helper.py","local.patch","phase_audit.py","run_helper.py","test_helper.py"]
    return cases, dict(base=base, files={f:ex.sha((HERE/f).read_bytes()) for f in files},
                       inherited=ex.ta.code_hashes(), trace=ex.sha((ex.ROOT/"patches/wisq-native-trace-v1.patch").read_bytes()))


def compile_one(clock_type, router, arch, sites, arm):
    # Reuse exactly the timed native arm, never the offline solver in the old runner.
    clocks = []

    def build(*args):
        clock = clock_type(*args, allow_yield=arm=="yield_once")
        clocks.append(clock)
        return clock

    with patch.object(ex.ta, "TileClock", ex.ta.TileClock if arm=="native" else build):
        program, rec, _, proof, timing, search = ex.compile_arm(arch, sites, router, "native")
    require(proof is None and len(clocks) == int(arm!="native"), "wrong clock")
    cost = clocks[0].phase_seconds if clocks else 0.
    timing["helper_s"] = cost
    timing["lowering_s"] -= cost
    return program, dict(clock=rec, search=search, timing=timing,
                         decisions=clocks[0].decisions if clocks else [])


def order(i):
    shift = i % len(ARMS)
    return ARMS[shift:] + ARMS[:shift]


def execute(target, work, cases, manifest):
    target.mkdir(exist_ok=False)
    save(target/"manifest.json", manifest)
    upstream, router = ex.setup(work, manifest["base"])
    units, elapsed = ex.controls(cases, upstream, router)
    print(len(units), "unit controls passed", flush=True)

    class Clock(LivePhase, isolated_clock(ex.ROOT)):
        pass

    with lzma.open(target/"raw.jsonl.xz", "xt", preset=3) as out:
        for i,(layout,sites) in enumerate(ex.pairs(cases)):
            try:
                case = cases[layout]
                runs = {}
                for arm in order(i):
                    program, runs[arm] = compile_one(Clock, router, case["architecture"], sites, arm)
                    require(program == case["full"], "complete source")
                # Only after timing, share exact duplicates with the baseline in storage.
                for label in ARMS[1:]:
                    for key in ("clock","search"):
                        if runs[label][key] == runs["native"][key]:
                            runs[label][key] = "native"
                out.write(json.dumps([layout,sites,units[layout,sites],runs])+"\n")
            except Exception as error:
                save(target/"rejection.json", dict(index=i, board=layout, sites=sites, arm=arm,
                                                   reason=repr(error)))
                raise
            if (i+1)%40 == 0:
                print(i+1, layout, flush=True)
    return elapsed


def verify_row(case, sites, unit, runs, previous):
    arch = case["architecture"]
    prog = case["full"]
    require(ex.sha(json.dumps(unit["steps"]).encode()) == unit["schedule_sha256"] ==
            previous["unit"]["schedule_sha256"] and unit["steps"] == previous["unit"]["steps"], "unit control")
    require(runs["native"]["clock"] == previous["baseline"] and
            runs["native"]["search"] == previous["native_search"], "old native schedule")
    bound = previous["proof"]["bound"]
    row = dict(sites=list(sites), original=tuple(dict(case["mapping"])[q] for q in range(len(sites)))==sites,
               scmr_slots=len(unit["steps"]), unit_sha256=unit["schedule_sha256"], certified=bound)
    for arm in ARMS:
        data = runs[arm]
        rec, search = [runs["native"][k] if data[k]=="native" else data[k] for k in ("clock","search")]
        rec["factory_states"] = {int(f):s for f,s in rec["factory_states"].items()}
        logical = ex.verify_record(prog, arch, sites, rec)
        require(rec["time_step"] >= bound and len(rec["fronts"]) == len(search["steps"]), "bound/fronts")
        starts = {e["source_id"]:e for e in rec["events"] if e["action"]=="cx"}
        ids = ex.ta.admit(prog)
        launched = set()
        for front, step in zip(rec["fronts"],search["steps"],strict=True):
            for rid,qs,path in step:
                e = starts[ids[rid]]
                require(rid not in launched and rid in front["feasible"] and e["start"] == front["time"]
                        and qs == prog["operations"][ids[rid]]["qubits"] and e["native_path"] == path,
                        "native launch mismatch")
                launched.add(rid)
        require(len(launched) == len(ids), "missing CX")
        choices = data["decisions"]
        if arm == "native":
            require(not choices, "control intervention")
        else:
            audit(prog["operations"], arch, sites, rec, choices, arm=="yield_once")
        t = data["timing"]
        fields = ("native_routing_exclusive_s","scorer_s","lowering_s","helper_s","other_s")
        require(all(t[k]>=0 for k in fields) and abs(sum(t[k] for k in fields)-t["compile_wall_s"])<1e-8
                and 0 < t["compile_cpu_s"] <= PLAN["acceptance"]["cpu_seconds_per_arm"]
                and 0 < t["compile_wall_s"] <= PLAN["acceptance"]["wall_seconds_per_arm"], "timing")
        row[arm] = dict(**ex.features(rec, arch["width"]), timing=t, logical=logical, search_sha256=ex.digest(search),
                        routes=ex.digest([starts[i]["native_path"] for i in ids]),
                        orders=search["order_evaluations"], gate_calls=search["gate_calls"],
                        probes=sum(len(c["probes"]) for c in choices), choices=len(choices),
                        swaps=sum(c["chosen"] not in (c["free"][0],None) for c in choices),
                        yields=sum(c["chosen"] is None for c in choices))
    return row


def summarize(rows):
    native,alt,both = ARMS
    result = dict(original=next(r for r in rows if r["original"]), n=len(rows))
    for arm in ARMS:
        seq = [r[arm] for r in rows]
        result[arm] = dict(mean_steps=sum(s["time_step"] for s in seq)/len(seq),
            gap_hist=dict(Counter(str(r[arm]["time_step"]-r["certified"]) for r in rows)),
            path_changed=sum(r[arm]["routes"]!=r[native]["routes"] for r in rows),
            totals={k:sum(s[k] for s in seq) for k in ("orders","gate_calls","probes","choices","swaps","yields")},
            median_ms={k:1000*median(s["timing"][k] for s in seq) for k in
                       ("compile_wall_s","compile_cpu_s","native_routing_exclusive_s","scorer_s","helper_s","lowering_s")})
    for a,b in ((native,alt),(native,both),(alt,both)):
        steps = [(r[a]["time_step"],r[b]["time_step"]) for r in rows]
        result[a+"_to_"+b] = dict(wtl=[sum((x>y)-(x<y)==s for x,y in steps) for s in (1,0,-1)],
            transitions=dict(sorted(Counter(f"{x}->{y}" for x,y in steps).items())))
    return result


def verify(target, cases, manifest):
    recorded = json.loads((target/"manifest.json").read_text())
    if recorded != manifest:
        # Only the archived run predates the namespace and JSON reader fixes.
        versions = json.loads((HERE/"readback.json").read_text())
        require(ex.digest(recorded) == versions["as_run"] and ex.digest(manifest) == versions["reader"],
                "code manifest")
    rows = {k:[] for k in cases}
    raw = target/"raw.jsonl.xz"
    with lzma.open(raw,"rt") as new, lzma.open(OLD/"raw.jsonl.xz","rt") as old:
        for i,((layout,sites),a,b) in enumerate(zip(ex.pairs(cases),new,old,strict=True)):
            k,m,unit,runs = json.loads(a)
            label,coords,previous = json.loads(b)
            require(layout == k == label and list(sites)==m==coords and list(runs)==order(i), "denominator")
            rows[k].append(verify_row(cases[k],sites,unit,runs,previous))
    require(all(len(group)==120 for group in rows.values()), "incomplete")
    return dict(accepted=sum(map(len,rows.values())), rejected=0, rows_sha256=ex.digest(rows),
                raw_sha256=ex.sha(raw.read_bytes()), manifest_sha256=ex.digest(recorded),
                results={k:summarize(v) for k,v in rows.items()}, mu=0, new_shots=0,
                uncalibrated=dict(ls_tau=None,h_layers=None,template_blocks_z=None,qec_rounds=None,
                                  stim_ticks=None,nanoseconds=None,physical_makespan=None))


def save(path,data):
    with path.open("x") as f:
        json.dump(data,f,indent=2)
        f.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", nargs=2, type=Path, metavar=("FRESH_OUTPUT","FRESH_WISQ"))
    parser.add_argument("--replay", type=Path, default=HERE)
    args = parser.parse_args()
    cases, manifest = inputs()
    target = args.run[0] if args.run else args.replay
    if not args.run and target.resolve() == HERE:
        require(ex.sha((target/"summary.json").read_bytes()) ==
                json.loads((HERE/"readback.json").read_text())["summary_sha256"], "archive digest")
    if args.run:
        elapsed = execute(*args.run,cases,manifest)
    start = perf_counter()
    report = verify(target,cases,manifest)
    if args.run:
        save(target/"summary.json",dict(results_and_hashes=report, unit_wall_s=elapsed,
                                         independent_audit_wall_s=perf_counter()-start))
    else:
        require(report == json.loads((target/"summary.json").read_text())["results_and_hashes"], "replay")
    for k,v in report["results"].items():
        print(k, v["native_to_alternate"], v["native_to_yield_once"],
              [round(v[a]["median_ms"]["compile_wall_s"],3) for a in ARMS])
