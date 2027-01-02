"""Closed, source-specific hs4_n4 check. Default mode verifies the saved evidence."""
import argparse
from collections import Counter
from importlib import import_module
from itertools import permutations, product
import json
import lzma
from pathlib import Path
from statistics import median
import sys
from time import perf_counter, process_time

from qiskit import qasm2

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "placement_transfer_2027-01-01"
sys.path.insert(0, str(OLD))
import run_transfer as rt
import audit_transfer as audit
from phase_audit import edges, require

DESIGN = HERE / "design.json"
PIN = "9b0bf2051394fec7831bbb8d2b405a01c51a8a12655f0083d9c928e65f6c3a22"
require(rt.sha(DESIGN.read_bytes()) == PIN, "frozen plan")
PLAN = json.loads(DESIGN.read_text())
BASE = PLAN["anchor"]
ARCH = BASE["arch"]
SRC = rt.ROOT / PLAN["source"]["path"]
MAPS = list(map(list, permutations(sorted(ARCH["alg_qubits"]))))
IDS = (8, 9, 20, 21)
PAIRS = ((8, 9), (8, 21), (9, 20), (20, 21))


def inputs():
    for path, digest in PLAN["pins"].items():
        require(rt.sha((rt.ROOT / path).read_bytes()) == digest, path)
    cases, selector, manifest, sources = rt.inputs()
    require(manifest == json.loads((OLD / "manifest.json").read_text()), "locked environment")
    require(BASE == json.loads((OLD / "starts.json").read_text())["starts"][PLAN["anchor_index"]],
            "original map")
    require(PLAN["wisq"] == rt.ex.PLAN["wisq"] and PLAN["routing_seed"] == rt.ex.PLAN["seed"]
            and PLAN["mapper_seed"] == rt.SPEC["seed"] and PLAN["budgets"] == rt.PLAN["budgets"],
            "inherited settings")
    prog = sources[BASE["name"]]["program"]
    require(rt.sha(SRC.read_bytes()) == PLAN["source"]["sha256"] and
            prog["operation_counts"] == dict(h=20, x=4, cx=4, measure=4), "full circuit")
    pairs, cx = selector.dependencies(qasm2.load(SRC, custom_instructions=qasm2.LEGACY_CUSTOM_INSTRUCTIONS))
    require(tuple(pairs) == PAIRS and pairs == list(map(tuple, prog["incomparable_cx_pairs"]))
            and tuple(cx) == IDS and [list(cx[i]) for i in IDS] == [[0, 1], [2, 3]] * 2,
            "must be two independent two-CX chains")
    with lzma.open(OLD / "units.json.xz", "rt") as f:
        units = json.load(f)
    with lzma.open(OLD / "trials.jsonl.xz", "rt") as f:
        anchor = next(r for i, a, r in map(json.loads, f) if i == PLAN["anchor_index"] and a == "sa")
    return cases, selector, manifest, prog, cx, units, anchor


def paths(sites, gate):
    """All simple paths, including a single shared contact. Only free grid cells."""
    w, h = ARCH["width"], ARCH["height"]
    free = set(range(w*h)) - set(sites) - set(ARCH["magic_states"])
    (a, pa), (b, pb) = gate.items()
    starts = free.intersection(edges(sites[a], w, h, not pa))
    ends = free.intersection(edges(sites[b], w, h, bool(pb)))
    stack = [[v] for v in sorted(starts)]
    while stack:
        path = stack.pop()
        if path[-1] in ends:
            yield path
        for v in edges(path[-1], w, h):
            if v in free and v not in path:
                stack.append(path + [v])


def optimum(compatible):
    """Try integer start times including odd offsets, up to the serial bound 8."""
    legal = []
    for a, b, c, d in product(range(7), repeat=4):
        if c < a+2 or d < b+2:
            continue
        starts = dict(zip(IDS, (a, b, c, d)))
        if all(abs(starts[i]-starts[j]) >= 2 or (i, j) in compatible for i, j in PAIRS):
            legal.append((max(c, d)+2, [a, b, c, d]))
    finish, starts = min(legal)
    return dict(steps=finish, starts=starts)


def exact(sites, cx):
    routes = {i:list(paths(sites, cx[i])) for i in IDS}
    require(all(routes.values()), "missing individual path")
    parallel = {(i, j) for i, j in PAIRS if any(set(p).isdisjoint(q)
                for p, q in product(routes[i], routes[j]))}
    return dict(paths=[routes[i] for i in IDS], parallel=list(map(list, sorted(parallel))),
                **optimum(parallel))


def unit_check(prog, sites, unit, old):
    audit.unit(rt.ex, prog, ARCH, sites, unit)
    key = rt.key(BASE["name"], BASE["board"], sites)
    if key in old:
        def stable(u):
            return {k:v for k,v in u.items() if k not in ("timing", "off_timing")}
        require(stable(unit) == stable(old[key]), "historical native control")


def timed(fn, *args):
    w, c = perf_counter(), process_time()
    value = fn(*args)
    return value, dict(wall_s=perf_counter()-w, cpu_s=process_time()-c)


def run(work, cases, selector, manifest, prog, cx, old, anchor):
    driver, mappers, _, controls = rt.ties.setup(work, cases, manifest["base"])
    package = mappers[0].__package__
    initial = rt.initial(mappers, import_module(package+".architecture"), SRC, "compact", 0, selector)
    require(all(json.loads(json.dumps(v)) == BASE[k] for k, v in initial.items()), "mapper")
    drivers = [import_module(package+".sarouting"), driver]
    rows = []
    for sites in MAPS:
        unit = json.loads(json.dumps(rt.unit_pair(drivers, prog, ARCH, sites)))
        unit_check(prog, sites, unit, old)
        rows.append(dict(sites=sites, unit=unit, scmr_slots=len(unit["steps"])))
    for row in rows:
        base = dict(start=row["sites"], arch=ARCH)
        try:
            trial = rt.compile_one(selector, mappers, driver, SRC, base, "stay", prog)
        except (RuntimeError, ValueError, TimeoutError) as exc:
            trial = dict(rejected=repr(exc))
        row["trial"] = json.loads(json.dumps(trial))
        if "clock" in trial:
            row["hashes"] = {k:rt.ex.digest(row["trial"][k]) for k in ("clock", "placement", "search")}
    # Keep the oracle and the two-order probes outside all compiler timings.
    for row in rows:
        sites = row["sites"]
        row["exact"], row["exact_time"] = timed(exact, sites, cx)
        (_, traces), row["probe_time"] = timed(selector.probe, prog, ARCH, sites, driver, PAIRS, cx, True)
        row["probes"] = traces
        row["unknown"] = dict.fromkeys(PLAN["unknown"])
    return dict(design=PIN, code=rt.sha(Path(__file__).read_bytes()), controls=controls, rows=rows)


def verify(data, prog, cx, old, anchor):
    require(data["design"] == PIN and data["code"] == rt.sha(Path(__file__).read_bytes()), "version")
    counts, times, rejections = Counter(), [], []
    for sites, row in zip(MAPS, data["rows"], strict=True):
        require(row["sites"] == sites and row["unknown"] == dict.fromkeys(PLAN["unknown"]), "scope")
        unit_check(prog, sites, row["unit"], old)
        require(row["scmr_slots"] == len(row["unit"]["steps"]), "unit slots")
        proof = row["exact"]
        require(exact(sites, cx) == proof, "path census")
        available = set()
        for pair, (i, j, paths_by_order) in zip(PAIRS, row["probes"], strict=True):
            require((i, j) == pair, "pair changed")
            if audit.check_pair(prog, ARCH, sites, True, list(pair), paths_by_order):
                available.add(pair)
        require(available <= set(map(tuple, proof["parallel"])), "inconsistent native paths")
        trial = row["trial"]
        if trial["rejected"] is not None:
            rejections.append((sites, trial["rejected"]))
            continue
        require(audit.timing(trial["timing"], PLAN["budgets"]), "timing")
        require(trial["picked"] == sites, "assignment changed")
        audit.event_check(rt.ex, prog, ARCH, sites, trial["clock"])
        for k in ("clock", "placement", "search"):
            require(row["hashes"][k] == rt.ex.digest(trial[k]), "trial hash")
        if sites == BASE["sa"]["sites"]:
            require(all(trial[k] == anchor[k] for k in ("clock", "search")), "anchor mismatch")
        clock = trial["clock"]
        result = clock["time_step"]
        require(not clock["action_counts"].get("rotate"), "compare recovery separately")
        require(result >= proof["steps"], "impossible speedup")
        counts[proof["steps"], optimum(available)["steps"], result] += 1
        times.append(trial["timing"]["total_wall_s"])
    print("rejections", rejections)
    require(not rejections, "no partial comparison")
    print("exact, native-pair bound, full", counts)
    print("median fixed-site compile wall (s)", median(times))


def main():
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--run", type=Path, nargs=2, metavar=("NEW_XZ", "NEW_WORKTREE"))
    modes.add_argument("--replay", type=Path, default=HERE / "records.json.xz")
    args = parser.parse_args()
    params = inputs()
    path = args.replay
    if args.run:
        path, work = args.run
        require(not path.exists() and not work.exists(), "use fresh paths")
        data = run(work.resolve(), *params)
        with lzma.open(path, "xt") as f:
            json.dump(data, f, separators=(",", ":"))
    with lzma.open(path, "rt") as f:
        verify(json.load(f), *params[3:])


if __name__ == "__main__":
    main()
