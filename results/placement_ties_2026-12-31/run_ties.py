"""Run only with --run FRESH_DIR NEW_WORKTREE. Default is strict readback."""
import argparse
from collections import Counter
from importlib import import_module
from itertools import product
import json
import lzma
from pathlib import Path
import random
import runpy
import subprocess
import sys
from time import perf_counter, process_time
from types import SimpleNamespace

import numpy as np
from qiskit import qasm2

HERE = Path(__file__).resolve().parent
OLD = HERE.parent/"causal_helper_2026-12-30"
prior = SimpleNamespace(**runpy.run_path(str(OLD/"run_helper.py")))
ex, check = prior.ex, prior.require
sys.path.insert(0, str(HERE))
from placement import place

PIN = HERE/"design.json"
check(ex.sha(PIN.read_bytes()) == "2129affcc4c4c3d9ddb9686020d016f4a4522b9e7c44306f5bc354a8d3138949", "design")
PLAN = json.loads(PIN.read_text())
ARMS = list(product(PLAN["mapper"]["arms"], PLAN["clocks"]))
PATCH = HERE/"mapper.patch"
PG = Path("src/wisq/phased_graph.py")


def inputs():
    cases, reader = prior.inputs()
    check(ex.digest(reader)==json.loads((OLD/"readback.json").read_text())["reader"], "inherited harness")
    for k,h in PLAN["prior"].items():
        check(ex.sha((OLD/k).read_bytes())==h, k)
    for k,h in PLAN["original_files"].items():
        check(ex.sha((ex.UP/PG.parent/k).read_bytes())==h, k)
    for key in ("source","source_sha256","profile_sha256","protocols","wisq","seed","search"):
        check(PLAN[key]==ex.PLAN[key], key)
    check(PLAN["limits"]["inner"]==ex.PLAN["acceptance"], "inner limits")
    names = ["mapper.patch","placement.py","run_ties.py","check_ties.py","test_ties.py","design.json"]
    return cases, dict(inherited=reader, files={k:ex.sha((HERE/k).read_bytes()) for k in names})


def order(i):
    j = i % len(ARMS)
    return ARMS[j:]+ARMS[:j]


def setup(work, cases, manifest):
    clean, router = ex.setup(work,manifest["inherited"]["base"])
    subprocess.run(["git","-C",str(work),"apply",str(PATCH)],check=True)
    subprocess.run(["git","-C",str(work),"diff","--check"],check=True)
    names = subprocess.check_output(["git","-C",str(work),"diff","--name-only"],text=True)
    check(set(names.splitlines())=={str(PG),ex.ROUTER}, "patch footprint")
    mappers = [import_module(r.__package__+".phased_graph") for r in (clean,router)]
    start = perf_counter()
    circuit = qasm2.load(ex.SOURCE, custom_instructions=qasm2.LEGACY_CUSTOM_INSTRUCTIONS)
    depth = circuit.depth(filter_function=lambda op:op.operation.name=="cx")
    boards = {}
    for name,c in cases.items():
        controls = []
        for mapper in mappers:
            random.seed(PLAN["mapper"]["seed"])
            np.random.seed(PLAN["mapper"]["seed"])
            mapping, cost = mapper.build_phased_map(c["program"]["routed_active_qubits"],circuit,
                c["architecture"],100,.1/depth,1/depth,timeout=300,include_t=True)
            check(dict(mapping)==dict(c["mapping"]), "original map")
            controls.append([mapping,cost])
        check(controls[0]==controls[1],"patch-off placement")
        boards[name] = controls
    layers = mappers[0].build_phased_connectivity_graph_fast(circuit)
    hist = Counter(str(len(set().union(*g.values()))) for g in layers.values())
    unit, elapsed = ex.controls(cases,clean,router)
    checks = dict(map_and_unit_wall_s=perf_counter()-start, unit_wall_s=elapsed, layers=dict(hist),
                  original=boards, depth=depth, patched_mapper=ex.sha((work/PG).read_bytes()))
    return router,mappers,unit,checks


def compile_trial(clock_type, router, mappers, arch, sites, arm, clock):
    start,cpu = perf_counter(),process_time()
    selected, trace, scoring = place(ex.SOURCE, sites, arch, arm, mappers[int(arm!="sa")],
                                     router, PLAN["mapper"])
    place_wall,place_cpu = perf_counter()-start,process_time()-cpu
    program, data = prior.compile_one(clock_type, router, arch, selected, clock)
    wall,used = perf_counter()-start, process_time()-cpu
    check(wall<=PLAN["limits"]["wall_s"] and used<=PLAN["limits"]["cpu_s"],
          f"total budget exceeded: {wall} {used}")
    timing = data.pop("timing")
    row = dict(arm=arm,clock=clock,picked=selected,placement=trace,placement_s=place_wall,
               placement_cpu_s=place_cpu,placement_score_s=scoring,compile_wall_s=wall,compile_cpu_s=used,
               dispatch_s=wall-place_wall-timing["compile_wall_s"],route_and_clock=timing,
               ta_steps=data["clock"]["time_step"],event_sha256=ex.digest(json.loads(json.dumps(data["clock"]))),
               issued_sha256=ex.digest(json.loads(json.dumps(data))))
    return row,program,data


def run(target,work,cases,manifest):
    target.mkdir(exist_ok=False)
    prior.save(target/"manifest.json",manifest)
    router,mappers,units,checks = setup(work,cases,manifest)
    prior.save(target/"controls.json",checks)
    print(len(units),"unit controls; phased histogram",checks["layers"],flush=True)

    class Clock(prior.LivePhase,prior.isolated_clock(ex.ROOT)):
        pass

    # A fresh full schedule on every call. Deduplicate only after timing, by its
    # content hash, and include the unmodified unit record for each destination.
    seen = {}
    with lzma.open(target/"trials.jsonl.xz","xt",preset=3) as rows, \
         lzma.open(target/"events.jsonl.xz","xt",preset=3) as events:
        for i,(board,sites) in enumerate(ex.pairs(cases)):
            case = cases[board]
            for arm,clock in order(i):
                try:
                    row,program,data = compile_trial(Clock,router,mappers,case["architecture"],sites,arm,clock)
                    check(program==case["full"],"incomplete source")
                    picked = row["picked"]
                    key = (board,picked,clock)
                    if key not in seen:
                        seen[key] = row["issued_sha256"]
                        events.write(json.dumps([*key,data,units[board,picked]])+"\n")
                    check(seen[key]==row["issued_sha256"],"schedule divergence")
                    rows.write(json.dumps([board,sites,row])+"\n")
                except Exception as exc:
                    prior.save(target/"rejection.json",dict(board=board,initial=sites,index=i,
                                                           arm=arm,clock=clock,reason=repr(exc)))
                    raise
            if (i+1)%40==0:
                print(i+1,board,flush=True)


if __name__=="__main__":
    from check_ties import review
    ap = argparse.ArgumentParser()
    modes = ap.add_mutually_exclusive_group()
    modes.add_argument("--run",type=Path,nargs=2,metavar=("FRESH_OUTPUT","NEW_WISQ"))
    modes.add_argument("--replay",type=Path,default=HERE)
    opts = ap.parse_args()
    cases, manifest = inputs()
    dest = opts.run[0] if opts.run else opts.replay
    if opts.run:
        run(*opts.run,cases,manifest)
    start = perf_counter()
    result = review(dest,cases,manifest,prior,PLAN,order)
    if opts.run:
        prior.save(dest/"summary.json",dict(report=result,audit_wall_s=perf_counter()-start))
    else:
        check(result==json.loads((dest/"summary.json").read_text())["report"],"summary mismatch")
    print(result["accepted"],result["rejected"])
    for board,clocks in result["boards"].items():
        for clock,stats in clocks.items():
            print(board,clock,stats["sa_to_xz"],stats["fixed_to_xz"])
