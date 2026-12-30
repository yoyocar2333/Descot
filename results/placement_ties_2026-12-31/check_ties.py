"""Independent readback: no mapper, router or offline label used for selection."""
from collections import Counter
from itertools import combinations
import json
import lzma
from statistics import median

from phase_audit import edges, distance, require


def matching(pairs):
    """Small independent exhaustive matching check for this bounded experiment."""
    if not pairs:
        return 0
    first,rest = pairs[0],pairs[1:]
    return max(matching(rest),1+matching([p for p in rest if set(p).isdisjoint(first)]))


def check_pair(prog, arch, sites, dynamic, pair, paths):
    w,h = arch["width"],arch["height"]
    free = set(range(w*h))-set(sites)-set(arch["magic_states"])
    ops = prog["operations"]
    ports = {}
    for i in pair:
        a,b = ops[i]["qubits"]
        def contact(q,z):
            parity = sum(o["name"]=="h" and q in o["qubits"] for o in ops[:i]) % 2 if dynamic else 0
            return set(edges(sites[q],w,h,z ^ parity))
        ports[i] = contact(a,1),contact(b,0)
    for order,step in zip((pair,pair[::-1]),paths,strict=True):
        available = free.copy()
        cursor = 0
        for i in order:
            start,end = ports[i]
            length = distance(w,h,available,start,end)
            if length:
                require(cursor<len(step),"missed path")
                sid,route = step[cursor]
                require(sid==i and len(set(route))==len(route)==length and route[0] in start
                        and route[-1] in end and set(route)<=available and
                        all(b in edges(a,w,h) for a,b in zip(route,route[1:])), "probe path")
                available.difference_update(route)
                cursor += 1
        require(cursor==len(step),"false path")
    return any(len(step)==2 for step in paths)


def verify_pick(case, original, row, cache):
    p,arm = row["placement"],row["arm"]
    # This particular full DAG has at most one CX in every native layer, so
    # the literal mapper must stop at the initial map. Never assume this generally.
    require(original==p["annealed"], "native zero exit")
    if arm in ("stay","sa"):
        require(not p["pool"] and p["index"] is None and row["picked"]==original
                and p.get("cost",0)==0,"native incumbent")
        return
    require(p["cost"]==0, "nonzero box")
    expected = [original]
    for a,b in combinations(range(len(original)),2):
        nxt = original.copy()
        nxt[a],nxt[b] = nxt[b],nxt[a]
        expected.append(nxt)
    for sites,candidate in zip(expected,p["pool"],strict=True):
        require(sites==candidate["sites"] and candidate["boxes"]==0,"different candidate pool")
        key = arm,tuple(sites)
        if key in cache:
            require(cache[key]==candidate,"non-repeatable probe")
            continue
        feasible = []
        pairs = [] if arm=="box" else case["full"]["incomparable_cx_pairs"]
        for pair,(i,j,paths) in zip(pairs,candidate["paths"],strict=True):
            require([i,j]==pair,"wrong pair")
            if check_pair(case["full"],case["architecture"],sites,arm=="xz",pair,paths):
                feasible.append(pair)
        require(candidate["matches"]==matching(feasible),"matching")
        cache[key] = candidate
    best = max(range(len(expected)), key=lambda k:p["pool"][k]["matches"])
    require(best==p["index"] and expected[best]==row["picked"], "unstable rank")


def timings(r,plan):
    t = r["route_and_clock"]
    limit = plan["limits"]
    require(0<t["compile_wall_s"]<=limit["inner"]["wall_seconds_per_arm"]
            and 0<t["compile_cpu_s"]<=limit["inner"]["cpu_seconds_per_arm"]
            and 0<r["compile_wall_s"]<=limit["wall_s"] and 0<r["compile_cpu_s"]<=limit["cpu_s"],
            "time limits")
    require(0<=r["placement_score_s"]<=r["placement_s"] and
            0<=r["placement_cpu_s"]<=r["compile_cpu_s"] and r["dispatch_s"]>=0, "placement timer")
    parts = ["native_routing_exclusive_s","scorer_s","lowering_s","helper_s","other_s"]
    require(abs(sum(t[k] for k in parts)-t["compile_wall_s"])<1e-8 and
            abs(t["compile_wall_s"]+r["placement_s"]+r["dispatch_s"]-r["compile_wall_s"])<1e-8,
            "nested timers")


def ledgers(target,cases,prior):
    ex = prior.ex
    ledgers, bounds = {},{}
    with lzma.open(target/"events.jsonl.xz","rt") as events:
        for line in events:
            board,sites,clock,data,unit = json.loads(line)
            key = board,tuple(sites),clock
            require(key not in ledgers, "duplicate clock")
            ledgers[key] = data,unit
    summaries = {}
    with lzma.open(prior.OLD/"raw.jsonl.xz","rt") as bound_file, \
         lzma.open(prior.HERE/"raw.jsonl.xz","rt") as previous:
        for (board,sites),line,cert in zip(ex.pairs(cases),previous,bound_file,strict=True):
            k,m,u,runs = json.loads(line)
            b,v,old = json.loads(cert)
            require(board==k==b and list(sites)==m==v, "archive order")
            bounds[board,sites] = old["proof"]["bound"]
            for clock in ("native","yield_once"):
                key = board,sites,clock
                data,unit = ledgers.pop(key)
                for field in ("clock","search","decisions"):
                    ref = runs[clock][field]
                    require(data[field]==(runs["native"][field] if ref=="native" else ref),"issued ledger")
                require(unit["steps"]==u["steps"] and unit["schedule_sha256"]==u["schedule_sha256"]
                        ==ex.sha(json.dumps(unit["steps"]).encode()) and
                        unit["rng_final_sha256"]==u["rng_final_sha256"], "unit schedule")
                rec = data["clock"]
                summaries[key] = dict(issued_sha256=ex.digest(data),event_sha256=ex.digest(rec),
                                      ta_steps=rec["time_step"],scmr_slots=len(unit["steps"]),
                                      unit_sha256=unit["schedule_sha256"])
                rec["factory_states"] = {int(f):s for f,s in rec["factory_states"].items()}
                prog = cases[k]["full"]
                arch = cases[k]["architecture"]
                summaries[key]["logical"] = ex.verify_record(prog,arch,sites,rec)
                if clock=="yield_once":
                    prior.audit(prog["operations"],arch,sites,rec,data["decisions"],True)
                    require(rec["time_step"]==bounds[k,sites],"old floor")
    require(not ledgers,"extra ledgers")
    return summaries,bounds


def compare(rows,a,b):
    pairs = [(r[a]["ta_steps"],r[b]["ta_steps"]) for r in rows]
    return dict(wtl=[sum((x>y)-(x<y)==s for x,y in pairs) for s in (1,0,-1)],
                transitions=dict(sorted(Counter(f"{x}->{y}" for x,y in pairs).items())))


def summarize(rows,arms):
    out = {}
    for a in arms:
        seq = [r[a] for r in rows]
        out[a] = dict(mean_ta=sum(v["ta_steps"] for v in seq)/len(seq),
            median_ms={k:1000*median(v[k] for v in seq) for k in
                       ("compile_wall_s","compile_cpu_s","placement_s","placement_score_s")},
            distinct=len({tuple(v["picked"]) for v in seq}),
            changes=sum(v["picked"]!=r["stay"]["picked"] for v,r in zip(seq,rows)),
            scmr=dict(Counter(str(v["scmr_slots"]) for v in seq)))
    for a,b in (("stay","sa"),("sa","box"),("sa","fixed"),("sa","xz"),("box","fixed"),
                ("box","xz"),("fixed","xz")):
        out[a+"_to_"+b] = compare(rows,a,b)
    out["strata"] = {str(n):{a:compare([r for r in rows if r["floor"]==n],"sa",a)
                              for a in ("fixed","xz")} for n in sorted({r["floor"] for r in rows})}
    return out


def review(target,cases,manifest,prior,plan,order):
    ex = prior.ex
    require(json.loads((target/"manifest.json").read_text())==manifest, "manifest")
    ctl = json.loads((target/"controls.json").read_text())
    require(ctl["layers"]=={"0":29,"1":49} and ctl["depth"]==48,"native layers")
    summaries,bounds = ledgers(target,cases,prior)
    rows = {k:{c:[] for c in plan["clocks"]} for k in cases}
    native = {}
    count = 0
    with lzma.open(target/"trials.jsonl.xz","rt") as f:
        cache = {}
        for i,(board,sites) in enumerate(ex.pairs(cases)):
            by_clock = {c:dict(floor=bounds[board,sites]) for c in plan["clocks"]}
            case = cases[board]
            if not i%120:
                cache = {}
                require(all(m==case["mapping"] and cost==0 for m,cost in ctl["original"][board]),
                        "original map")
            for arm,clock in order(i):
                b,initial,r = json.loads(next(f))
                require((b,r["arm"],r["clock"])==(board,arm,clock) and initial==list(sites),"ordering")
                verify_pick(case,initial,r,cache)
                timings(r,plan)
                event = summaries[board,tuple(r["picked"]),clock]
                require(all(event[k]==r[k] for k in ("issued_sha256","event_sha256","ta_steps")), "reference")
                by_clock[clock][arm] = {k:r[k] for k in ("compile_wall_s","compile_cpu_s","placement_s",
                                                        "placement_score_s","picked")} | event
                count += 1
            for clock,record in by_clock.items():
                rows[board][clock].append(record)
            if list(sites)==[s for _,s in case["mapping"]]:
                native[board] = by_clock
        require(not f.readline() and count==2400,"denominator")
    files = ["events.jsonl.xz","trials.jsonl.xz","manifest.json","controls.json"]
    return dict(accepted=count,rejected=0, data={k:ex.sha((target/k).read_bytes()) for k in files},
                uncalibrated=dict(ls_tau=None,h_layers=None,template_blocks_z=None,qec_rounds=None,
                                  stim_ticks=None,nanoseconds=None,physical_makespan=None),
                mu=0,new_shots=0,original=native,rows_sha256=ex.digest(rows),
                boards={b:{c:summarize(seq,plan["mapper"]["arms"]) for c,seq in group.items()}
                        for b,group in rows.items()})
