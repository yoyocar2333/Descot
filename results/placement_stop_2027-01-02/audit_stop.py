"""Reconstruct exact slices from the independently verified Jan 1 full-scan archive."""
import hashlib
import json
from collections import defaultdict
from statistics import median

from audit_transfer import max_pairs, timing
from phase_audit import require


def expected(previous, program, arm):
    p = previous["placement"]
    pairs = program["incomparable_cx_pairs"]
    visited = len(p["pool"])
    skipped = []
    upper = None
    if arm in ("bound","prune"):
        # This is a subset DP, independent of the online matching implementation.
        upper = max_pairs(pairs)
        require(all(c["matches"]<=upper for c in p["pool"]), "invalid upper bound")
        visited = next((j+1 for j,c in enumerate(p["pool"])
                        if (c["boxes"],c["matches"]) == (0,upper)), visited)
        pool = p["pool"][:visited]
        if arm == "prune":
            skipped = [j for j in range(1,visited)
                       if any(c["boxes"] < pool[j]["boxes"] for c in pool[:j])]
            for j in skipped:
                pool[j] = dict(pool[j],matches=None,paths=None)
        require(p["index"] < visited and p["index"] not in skipped, "winner omitted")
        p = dict(p,pool=pool,upper=upper)
    digest = hashlib.sha256(json.dumps(p,sort_keys=True).encode()).hexdigest()
    return dict(index=p["index"],picked=previous["picked"],visited=visited,upper=upper,
                skipped=skipped,orders=2*len(pairs)*(visited-len(skipped)),
                steps=previous["clock"]["time_step"],
                hashes=dict(placement=digest,clock=previous["clock_sha256"],search=previous["search_sha256"]))


def verify(i,arm,row,reference,rng,limits):
    if "timing" not in row:
        require(bool(row["rejected"]) and row["cpu_s"]>=0 and row["elapsed_s"]>=0, "missing run")
        return
    t = row["timing"]
    require(timing(t,limits) == (not row["rejected"]), "budget")
    require(0<=t["bound_s"]<=t["placement_score_s"] and
            (t["bound_s"]>0)==(arm in ("bound","prune")), "bound cost")
    for k,v in reference.items():
        require(row[k]==v, f"case {i} {arm} differs in {k}")
    for key,value in (((i,"placement"),row["rng_map"]), ((i,arm=="sa"),row["rng_route"])):
        require(len(value)==64 and rng.setdefault(key,value)==value, "RNG state")


METRICS = dict(cpu="total_cpu_s",wall="total_wall_s",placement="placement_s",
               placement_cpu="placement_cpu_s",score="placement_score_s",bound="bound_s",
               routing="native_routing_exclusive_s",reward="scorer_s",lowering="lowering_s")
PAIRS = [("full","bound"),("full","prune"),("bound","prune"),
         ("sa","full"),("sa","bound"),("sa","prune")]


def group(rows,arms):
    stats = {}
    for arm in arms:
        s = [r["arms"][arm] for r in rows if arm in r["arms"]]
        if not s:
            continue
        stats[arm] = dict(n=len(s),total_steps=sum(v["steps"] for v in s),
                          orders=sum(v["orders"] for v in s),
                          visited=sum(v["visited"] for v in s),
                          skipped=sum(v["skipped"] for v in s),
                          median_ms={k:1000*median(v[k] for v in s) for k in METRICS},
                          total_s={k:sum(v[k] for v in s) for k in METRICS})
    comparisons = {}
    for a,b in PAIRS:
        pairs = [(r["arms"][a],r["arms"][b]) for r in rows if {a,b}<=r["arms"].keys()]
        data = {}
        for k in ("cpu","wall","steps"):
            deltas = [x[k]-y[k] for x,y in pairs]
            data[k] = dict(wtl=[sum((d>0)-(d<0)==v for d in deltas) for v in (1,0,-1)],
                           total_saved=sum(deltas),
                           fraction_saved=sum(deltas)/sum(x[k] for x,_ in pairs) if pairs else None)
        comparisons[a+"_to_"+b] = dict(excluded=len(rows)-len(pairs), **data)
    return dict(n=len(rows),arms=stats,comparisons=comparisons)


def summarize(starts,trials,old,arms):
    measured = defaultdict(list)
    failures = []
    for i,rep,arm,r in trials:
        if r["rejected"]:
            failures.append([i,rep,arm,r["rejected"]])
        else:
            measured[i,arm].append(r)
    rows = []
    for i,s in enumerate(starts):
        row = dict(name=s["name"],board=s["board"],shift=s["shift"],initial_B=s["sa"]["initial_B"],arms={})
        for a in arms:
            values = measured[i,a]
            if len(values)!=4:
                continue
            first = values[0]
            ref = old["cases"][i]["arms"]["sa" if a=="sa" else "xz"]
            med = {k:median(r["timing"][col] for r in values) for k,col in METRICS.items()}
            row["arms"][a] = dict(steps=first["steps"],scmr_slots=ref["scmr"],index=first["index"],
                                  visited=first["visited"],skipped=len(first["skipped"]),
                                  orders=first["orders"],**med)
        rows.append(row)
    result = dict(trials=len(trials),accepted=len(trials)-len(failures),rejections=failures,
                  sources=old["sources"], eligible=old["eligible"],unit_controls=old["unit_controls"],
                  uncalibrated=old["uncalibrated"],new_shots=0,mu=0,cases=rows)
    for g,primary in (("original",True),("shifted",False)):
        s = [r for r in rows if (r["shift"]==0)==primary]
        result[g] = dict(all=group(s,arms))
        for board in ("compact","square_sparse"):
            result[g][board] = group([r for r in s if r["board"]==board],arms)
    return result
