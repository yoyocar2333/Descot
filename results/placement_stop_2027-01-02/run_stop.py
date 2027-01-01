"""Replay by default. --run requires new result and wisq directories."""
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

import numpy as np

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "placement_transfer_2027-01-01"
sys.path.insert(0, str(OLD))
import run_transfer as rt
import audit_transfer as prior
from audit_stop import expected, verify, summarize

require, sha = rt.require, rt.sha
PIN = HERE / "design.json"
require(sha(PIN.read_bytes()) == "e355f991ac6b8250bc48b055f6bee8ec03a972df9e551ac88b18912a252d44a8", "frozen design")
PLAN = json.loads(PIN.read_text())


def normalize(x):
    return json.loads(json.dumps(x))


def patched():
    with TemporaryDirectory() as temp:
        path = Path(temp)/"placement.py"
        copyfile(rt.OLD/"placement.py", path)
        for diff in (OLD/"allow.patch", HERE/"stop.patch"):
            subprocess.run(["git", "apply", str(diff)], cwd=temp, check=True)
        return SimpleNamespace(**runpy.run_path(str(path))), sha(path.read_bytes())


def jobs(n):
    for i in range(n):
        for rep in range(4):
            for arm in PLAN["order"][(i+rep)%4]:
                yield i, rep, arm


def inputs():
    require(PLAN["fixed"] == rt.PLAN["inherited"] and PLAN["budgets"] == rt.PLAN["budgets"], "protocol")
    for name,digest in PLAN["prior_sha256"].items():
        require(sha((OLD/name).read_bytes()) == digest, name)
    cases, full, origin, sources = rt.inputs()
    # Validate the complete old pool by independent BFS, matching DP and event checks.
    old_report = prior.review(OLD, rt, origin, sources, cases)
    require(old_report == json.loads((OLD/"summary.json").read_text())["report"]
            and old_report["accepted"] == 490 and not old_report["rejections"], "prior archive")
    early, digest = patched()
    files = ["design.json", "run_stop.py", "stop.patch", "audit_stop.py", "test_stop.py"]
    manifest = dict(inherited=origin, prior_raw=old_report["raw"], patched=digest,
                    files={n:sha((HERE/n).read_bytes()) for n in files})
    starts = json.loads((OLD/"starts.json").read_text())["starts"]
    # Record digests of the exact old slices for the new offline reader.
    references = {}
    with lzma.open(OLD/"trials.jsonl.xz","rt") as stream:
        for line in stream:
            i, a, previous = json.loads(line)
            if a not in ("sa", "xz"):
                continue
            program = sources[starts[i]["name"]]["program"]
            for arm in (["sa"] if a == "sa" else ["full", "bound", "prune"]):
                references[i,arm] = expected(previous, program, arm)
    return cases, full, early, manifest, sources, starts, references, old_report


def preflight(work, cases, full, manifest, sources, starts):
    begin = perf_counter()
    driver, mappers, _, tests = rt.ties.setup(work,cases,manifest["inherited"]["base"])
    clean = mappers[0].__package__
    layouts = import_module(clean+".architecture")
    for s in starts:
        src = rt.ROOT / sources[s["name"]]["path"]
        base = rt.initial(mappers, layouts, src, s["board"], s["shift"], full)
        require(all(normalize(v) == s[k] for k,v in base.items()), "changed native start")
    drivers = [import_module(clean+".sarouting"), driver]
    with lzma.open(OLD/"units.json.xz","rt") as f:
        archived = json.load(f)
    boards = {(s["name"],s["board"]):s["arch"] for s in starts}
    checked = {}
    for key, rec in archived.items():
        name, board, sites = key.split("/")
        u = rt.unit_pair(drivers,sources[name]["program"],boards[name,board],list(map(int,sites.split(","))))
        durations = [u.pop(k) for k in ("timing","off_timing")]
        require(normalize(u) == {k:v for k,v in rec.items() if k not in ("timing","off_timing")}, key)
        checked[key] = [rt.ex.digest(normalize(u)), durations]
    return driver, mappers, dict(elapsed_s=perf_counter()-begin, controls=tests, units=checked)


def snapshot():
    return random.getstate(), np.random.get_state()


def fingerprint(state):
    py, (gen, keys, pos, gauss, cached) = state
    return rt.ex.digest([py, gen, keys.tolist(), pos, gauss, cached])


def measure(arm, base, source, full, early, mappers, driver):
    # Neither selector receives the archive, the target score, or any completion times.
    stopping = arm in ("bound","prune")
    selector = early if stopping else full
    mapped = None

    def place(src, sites, arch, strategy, mapper, router, spec):
        nonlocal mapped
        answer = selector.place(src, sites, arch, strategy, mapper, router,
                                spec | {"stop":arm} if stopping else spec)
        mapped = snapshot()
        return answer

    start, cpu = perf_counter(), process_time()
    try:
        r = rt.compile_one(SimpleNamespace(place=place), mappers, driver, rt.ROOT/source["path"],
                           base, "sa" if arm=="sa" else "xz", source["program"])
    except (RuntimeError, ValueError, TimeoutError) as exc:
        return dict(rejected=repr(exc), elapsed_s=perf_counter()-start, cpu_s=process_time()-cpu)
    final = snapshot()
    timing = r["timing"]
    placement = r["placement"]
    timing["bound_s"] = placement.pop("upper_s", 0.)
    return dict(rejected=r["rejected"], timing=timing, rng_map=fingerprint(mapped),
                rng_route=fingerprint(final), picked=list(r["picked"]), index=placement["index"],
                visited=len(placement["pool"]), upper=placement.get("upper"),
                skipped=[j for j,c in enumerate(placement["pool"]) if c["paths"] is None],
                orders=sum(2*len(c["paths"] or []) for c in placement["pool"]),
                steps=r["clock"]["time_step"],
                hashes={k:rt.ex.digest(normalize(r[k])) for k in ("placement","clock","search")})


def run(out, work, cases, full, early, manifest, sources, starts, references, _):
    out.mkdir(exist_ok=False)
    driver, mappers, controls = preflight(work,cases,full,manifest,sources,starts)
    save = rt.ties.prior.save
    save(out/"manifest.json",dict(inputs=manifest,preflight=controls))
    print("Preflight",len(controls["units"]),len(starts),flush=True)
    rng = {}
    with lzma.open(out/"trials.jsonl.xz","wt",preset=3) as stream:
        for i,rep,arm in jobs(len(starts)):
            base = starts[i]
            if rep == 0 and arm == PLAN["order"][i%4][0] and base["shift"] == 0:
                print(i,base["name"],base["board"],flush=True)
            row = measure(arm,base,sources[base["name"]],full,early,mappers,driver)
            stream.write(json.dumps([i,rep,arm,row])+"\n")
            verify(i,arm,row,references[i,arm],rng,PLAN["budgets"])


def review(out, data):
    _,_,_,manifest,_,starts,references,old = data
    meta = json.loads((out/"manifest.json").read_text())
    require(meta["inputs"] == manifest, "inputs")
    with lzma.open(OLD/"units.json.xz","rt") as f:
        units = json.load(f)
    control = meta["preflight"]
    require(control["units"].keys()==units.keys() and len(units)==148,"control coverage")
    for key,u in units.items():
        ref = {k:v for k,v in u.items() if k not in ("timing","off_timing")}
        require(control["units"][key][0] == rt.ex.digest(ref), "unit replay")
    saved = json.loads((OLD/"starts.json").read_text())["controls"]
    for k in ("layers","original","depth","patched_mapper"):
        require(control["controls"][k]==saved[k], "mapper replay")
    rng, trials = {}, []
    with lzma.open(out/"trials.jsonl.xz","rt") as stream:
        for job in jobs(len(starts)):
            i,rep,arm,row = json.loads(next(stream))
            require(job==(i,rep,arm), "trial order")
            verify(i,arm,row,references[i,arm],rng,PLAN["budgets"])
            trials.append((i,rep,arm,row))
        require(not stream.readline(), "unexpected trailing trial")
    report = summarize(starts,trials,old,list(PLAN["arms"]))
    report["raw"] = {n:sha((out/n).read_bytes()) for n in ("manifest.json","trials.jsonl.xz")}
    return report


def main():
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--run",type=Path,nargs=2,metavar=("FRESH_OUT","NEW_WORKTREE"))
    group.add_argument("--replay",type=Path,default=HERE)
    args = parser.parse_args()
    data = inputs()
    out = args.run[0] if args.run else args.replay
    if args.run:
        run(*args.run,*data)
    report = review(out,data)
    if args.run:
        rt.ties.prior.save(out/"summary.json", report)
    else:
        require(json.loads((out/"summary.json").read_text()) == report, "summary")
    print(report["accepted"],report["rejections"])
    for g in ("original","shifted"):
        print(g,report[g]["all"]["arms"])


if __name__ == "__main__":
    main()
