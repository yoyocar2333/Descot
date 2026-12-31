"""Frozen transfer study. Without --run, audit saved compilations only."""
import argparse
from importlib import import_module
import json
import lzma
from pathlib import Path
import random
import runpy
from shutil import copyfile
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter, process_time
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from qiskit import qasm2

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "placement_ties_2026-12-31"
ties = SimpleNamespace(**runpy.run_path(str(OLD / "run_ties.py")))
ex, require = ties.ex, ties.check
ROOT, ta, sha = ex.ROOT, ex.ta, ex.sha
PIN = HERE / "design.json"
require(sha(PIN.read_bytes()) == "860cdfd8dc5ca8b53f0ac6ef1017d690536235fe99c845b26cb93d2cdf246c04", "design")
PLAN = json.loads(PIN.read_text())
SPEC = PLAN["inherited"]["mapper"]
ARMS = SPEC["arms"]


def isolated_selector():
    # Retain the exact preceding selector, extending only its admission guard.
    with TemporaryDirectory() as tmp:
        dest = Path(tmp)/"placement.py"
        copyfile(OLD/"placement.py", dest)
        subprocess.run(["git", "apply", str(HERE/"allow.patch")], cwd=tmp, check=True)
        return SimpleNamespace(**runpy.run_path(str(dest))), sha(dest.read_bytes())


def inspect_sources():
    out = {}
    for item in PLAN["sources"]:
        src = ROOT / item["path"]
        require(sha(src.read_bytes()) == item["sha256"], str(src))
        program = ta.inspect_qasm(src)
        bad = sorted(set(program["operation_counts"]) - {"h","cx","s","sdg","x","measure","id"})
        if not bad:
            require(ta.admit(program) and program["all_unitaries_clifford"], "admission")
        require(("out_of_domain" if bad else "eligible") == item["expected"], "coverage changed")
        out[src.stem] = dict(path=item["path"], program=program, excluded_gates=bad)
    require(len(out)==17, "duplicate name")
    return out


def inputs():
    cases, old = ties.inputs()
    for key in ("summary","manifest"):
        require(sha((OLD/(key+".json")).read_bytes()) == PLAN["prior_"+key], key)
    require(json.loads((OLD/"manifest.json").read_text()) == old, "prior inputs")
    require(all(ties.PLAN[k]==v for k,v in PLAN["inherited"].items()), "inherited limits")
    require(PLAN["budgets"]["inner"] == ex.PLAN["acceptance"], "timing")
    selector, digest = isolated_selector()
    names = ["design.json","allow.patch","run_transfer.py","audit_transfer.py","test_portability.py"]
    manifest = dict(base=old,selector=digest,files={n:sha((HERE/n).read_bytes()) for n in names})
    return cases, selector, manifest, inspect_sources()


def tasks(sources):
    for name, source in sources.items():
        if not source["excluded_gates"]:
            for board in PLAN["boards"]:
                for shift in range(source["program"]["logical_qubits"]):
                    yield name, board, shift


def order(i):
    j = i % len(ARMS)
    return ARMS[j:]+ARMS[:j]


def reset():
    random.seed(SPEC["seed"])
    np.random.seed(SPEC["seed"])


def initial(mappers, layouts, src, board, shift, selector):
    circuit = qasm2.load(src, custom_instructions=qasm2.LEGACY_CUSTOM_INSTRUCTIONS)
    ids = list(range(circuit.num_qubits))
    arch = getattr(layouts,board+"_layout")(len(ids),"all_sides")
    depth = circuit.depth(filter_function=lambda o:o.operation.name=="cx")
    reset()
    sampled = [t for q,t in mappers[0].build_random_map(ids,arch)]
    start = sampled[shift:]+sampled[:shift]
    controls = []
    for mapper in mappers:
        layers = mapper.build_phased_connectivity_graph_fast(circuit,include_t=True)
        coords = selector.coordinates(start,arch["width"])
        reset()
        if shift == 0:
            mapping, returned = mapper.build_phased_map(ids,circuit,arch,100,.1/depth,1/depth,timeout=300)
            chosen = [int(dict(mapping)[q]) for q in ids]
        else:
            mapping, returned = mapper.sim_anneal(coords,layers,arch,False,100,.1/depth,1/depth,300)
            chosen = list(selector.flatten(mapping, arch["width"]))
        count = mapper.count_overlapping_fast
        controls.append(dict(sites=chosen,returned=returned,initial_B=count(coords,layers,arch),
                             final_B=count(selector.coordinates(chosen,arch["width"]),layers,arch)))
    require(controls[0]==controls[1], "map differs when hook disabled")
    return dict(arch=arch, start=start, sa=controls[0])


def key(name, board, sites):
    return name+"/"+board+"/"+",".join(map(str,sites))


def unit_pair(drivers, program, arch, sites):
    spec = dict(mapping=list(enumerate(sites)),architecture=arch,program=dict(
        routing_gates=[program["operations"][s]["qubits"] for s in ta.admit(program)]))
    a,b = [ta.reference_route(r,spec,PLAN["inherited"]["seed"],False) for r in drivers]
    other = b.pop("timing")
    require(a == dict(b,timing=a["timing"]), "unit control")
    return dict(a,off_timing=other)


def compile_one(selector, mappers, driver, src, base, arm, program):
    # Same complete native clock for every arm. Use the public compiler unchanged.
    with patch.dict(ex.compile_arm.__globals__, SOURCE=src):
        t,c = perf_counter(),process_time()
        sites, trace, score = selector.place(src,tuple(base["start"]),base["arch"],arm,
                                             mappers[int(arm!="sa")],driver,SPEC)
        pw,pc = perf_counter()-t,process_time()-c
        full, clock, _, proof, timing, search = ex.compile_arm(base["arch"],sites,driver,"native")
        wall,cpu = perf_counter()-t,process_time()-c
    if full != program or proof is not None:
        raise AssertionError("full source")
    timing.update(placement_s=pw,placement_cpu_s=pc,placement_score_s=score,
                  total_wall_s=wall,total_cpu_s=cpu,dispatch_s=wall-pw-timing["compile_wall_s"])
    reason = None
    if cpu > PLAN["budgets"]["cpu_s"] or wall > PLAN["budgets"]["wall_s"]:
        reason = "total budget"
    return dict(picked=sites, placement=trace, clock=clock, search=search, timing=timing, rejected=reason)


def run(out, work, cases, selector, manifest, sources):
    out.mkdir(exist_ok=False)
    save = ties.prior.save
    save(out/"manifest.json",manifest)
    save(out/"sources.json",sources)
    driver, mappers, _, control = ties.setup(work,cases,manifest["base"])
    drivers = [import_module(mappers[0].__package__+".sarouting"), driver]
    layouts = import_module(mappers[0].__package__+".architecture")
    starts, units = [], {}

    def ensure_unit(name, board, base, sites):
        tag = key(name,board,sites)
        if tag not in units:
            units[tag] = unit_pair(drivers,sources[name]["program"],base["arch"],sites)
        return units[tag]

    before = perf_counter()
    for name,board,k in tasks(sources):
        src = ROOT / sources[name]["path"]
        base = initial(mappers,layouts,src,board,k,selector)
        starts.append(dict(name=name,board=board,shift=k,**base))
        ensure_unit(name,board,base,base["start"])
        u = ensure_unit(name,board,base,base["sa"]["sites"])
        if name=="error_correctiond3_n5" and k==0:
            require(u["schedule_sha256"] == cases[board]["reference"]["1"],"archived correction hash")
    save(out/"starts.json",dict(controls=control,preflight_s=perf_counter()-before,
                                initial_units=len(units),starts=starts))
    print("Starts, distinct unit controls",len(starts),len(units),flush=True)
    with lzma.open(out/"trials.jsonl.xz","wt",preset=3) as f:
        for i,base in enumerate(starts):
            name,board = base["name"],base["board"]
            src = ROOT / sources[name]["path"]
            if base["shift"]==0:
                print(i,name,board,flush=True)
            for arm in order(i):
                t,c = perf_counter(),process_time()
                try:
                    row = compile_one(selector,mappers,driver,src,base,arm,sources[name]["program"])
                except (RuntimeError,ValueError,TimeoutError) as exc:
                    row = dict(rejected=repr(exc),elapsed_s=perf_counter()-t,cpu_s=process_time()-c)
                if "picked" in row:
                    u = ensure_unit(name,board,base,row["picked"])
                    row.update(unit_sha256=u["schedule_sha256"],scmr_slots=len(u["steps"]))
                    for field in ("clock","search","placement"):
                        row[field+"_sha256"] = ex.digest(json.loads(json.dumps(row[field])))
                f.write(json.dumps([i,arm,row])+"\n")
    with lzma.open(out/"units.json.xz","wt",preset=3) as f:
        json.dump(units,f)


def main():
    from audit_transfer import review
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--run",type=Path,nargs=2,metavar=("FRESH_OUT","NEW_WORKTREE"))
    modes.add_argument("--replay",type=Path,default=HERE)
    opts = parser.parse_args()
    cases, selector, manifest, sources = inputs()
    out = opts.run[0] if opts.run else opts.replay
    if opts.run:
        run(*opts.run,cases,selector,manifest,sources)
    t = perf_counter()
    report = review(out,sys.modules[__name__],manifest,sources,cases)
    if opts.run:
        ties.prior.save(out/"summary.json",dict(report=report,verification_s=perf_counter()-t))
    else:
        require(json.loads((out/"summary.json").read_text())["report"]==report,"summary")
    print(report["accepted"],report["rejections"])
    print(report["original"]["all"]["comparisons"])


if __name__=="__main__":
    main()
