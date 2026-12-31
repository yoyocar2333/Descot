"""Offline verification. Never calls the mapper, routing policy or score under test."""
from collections import Counter, defaultdict
from functools import cache
from itertools import combinations
import json
import lzma
from random import Random
from statistics import median

import stim

from check_ties import check_pair
from phase_audit import require


def boxes(program, sites, width):
    """Derive ASAP source levels from predecessors and count intersecting CX rectangles."""
    levels, rects = {}, defaultdict(list)
    for op in program["operations"]:
        level = 1 + max((levels[p] for p in op["predecessors"]), default=0)
        levels[op["id"]] = level
        if op["name"]=="cx":
            a,b = (sites[q] for q in op["qubits"])
            rects[level].append([sorted((a%width,b%width)),sorted((a//width,b//width))])
    return sum(all(max(x[0],y[0]) <= min(x[1],y[1]) for x,y in zip(r,s))
               for rows in rects.values() for r,s in combinations(rows,2))


def max_pairs(edges):
    """Independent subset recurrence, including the option to skip a vertex."""
    adj = defaultdict(set)
    for i,j in edges:
        adj[i].add(j)
        adj[j].add(i)

    @cache
    def visit(vertices):
        if not vertices:
            return 0
        v = min(vertices)
        rest = vertices - {v}
        return max([visit(rest)] + [1+visit(rest-{w}) for w in adj[v] & rest])
    return visit(frozenset(adj))


def pick(program, base, arm, row, seen):
    sel = row["placement"]
    start = base["start"] if arm=="stay" else base["sa"]["sites"]
    require(sel["annealed"]==start,"SA returned different sites")
    if arm in ("stay","sa"):
        require(not sel["pool"] and sel["index"] is None and start==row["picked"],"control changed")
        if arm=="sa":
            require(sel["cost"]==base["sa"]["returned"], "SA cost")
        return 0
    expected = [start]
    for a,b in combinations(range(len(start)),2):
        sites = start.copy()
        sites[a],sites[b] = sites[b],sites[a]
        expected.append(sites)
    pairs = [] if arm=="box" else program["incomparable_cx_pairs"]
    for sites,candidate in zip(expected,sel["pool"],strict=True):
        require(sites==candidate["sites"],"candidate set")
        key = arm,tuple(sites)
        if key in seen:
            require(seen[key]==candidate,"probe divergence")
            continue
        arch = base["arch"]
        require(candidate["boxes"]==boxes(program,sites,arch["width"]), "rectangle count")
        feasible = []
        for pair,(i,j,paths) in zip(pairs,candidate["paths"],strict=True):
            require(pair==[i,j],"pair changed")
            if check_pair(program,arch,sites,arm=="xz",pair,paths):
                feasible.append(pair)
        require(max_pairs(feasible)==candidate["matches"],"pair score")
        seen[key] = candidate
    best = min((c["boxes"],-c["matches"],i) for i,c in enumerate(sel["pool"]))
    require((sel["cost"],sel["index"],row["picked"])==(best[0],best[2],expected[best[2]]),"rank")
    return 2*len(pairs)*len(expected)


def logical(program, clock, ex):
    if program["terminal_readout"]:
        return ex.digest(ex.logical(program,clock))
    # Six MiniFlash unitaries have no readout. Compare all signed X and Z images.
    ops = program["operations"]
    names = {"h":"H","s":"S","sdg":"S_DAG","x":"X","cx":"CX","id":"I"}
    def tableau(sequence):
        c = stim.Circuit()
        c.append("I",list(range(program["logical_qubits"])))
        for i in sequence:
            c.append(names[ops[i]["name"]], ops[i]["qubits"])
        return stim.Tableau.from_circuit(c)
    events = sorted(clock["events"],key=lambda e:e["start"])
    ids = [e["source_id"] for e in events if "source_id" in e]
    require(sorted(ids)==list(range(len(ops))) and not program["classical_bits"],"unitary coverage")
    a = tableau(range(len(ops)))
    require(a==tableau(ids), "signed transformation")
    return ex.digest([[str(a.x_output(i)),str(a.z_output(i))] for i in range(len(a))])


def event_check(ex, program, arch, sites, clock):
    ex.ta.verify(program,arch,list(enumerate(sites)),clock)
    n,finish = len(sites),clock["time_step"]
    require(clock["time_profile"]==ex.ta.PROFILE and not clock["physical_coded_circuit"]
            and clock["mu"]==clock["shots"]==0, "profile scope")
    require(clock["factory_tiles_live"]==[dict(tile=f,start=0,end=finish)
            for f in arch["magic_states"]], "factory occupancy")
    require(not clock["action_counts"].get("move") and
            all(life["initial_tile"]==life["final_tile"]==sites[i]
                for i,life in enumerate(clock["data_lifetimes"])), "site change")
    src = clock["complete_source_events"]
    require(max(o["end"] for o in src)==finish,"trailing time")
    ids = []
    for e in clock["events"]:
        require(not set(e["tiles"]).intersection(arch["magic_states"]), "factory conflict")
        if "source_id" in e:
            i = e["source_id"]
            ids.append(i)
            require((e["action"],e["start"],e["end"])==(src[i]["name"],src[i]["start"],src[i]["end"])
                    and {sites[q] for q in src[i]["qubits"]}<=set(e["tiles"]), "event and source")
        else:
            require(e["action"] in {"initialize","release","rotate","commit"}, "extra action")
    require(sorted(ids)==list(range(len(src))) and len(clock["data_lifetimes"])==n,"action IDs")
    return logical(program,clock,ex)


def unit(ex, program, arch, sites, u):
    gates = [o["qubits"] for o in program["operations"] if o["name"]=="cx"]
    # validate() expects exactly routed wires. Check all idle data tiles independently.
    used = {q for args in gates for q in args}
    require(set(sites)<=set(arch["alg_qubits"]) and len(set(sites))==len(sites), "data")
    require(not any(set(path)&set(sites) for step in u["steps"] for _,_,path in step), "idle patch")
    require(ex.validate(gates,arch,{i:sites[i] for i in used},u["steps"])["valid"],"unit path")
    require(ex.sha(json.dumps(u["steps"]).encode())==u["schedule_sha256"], "unit hash")


def timing(t,limits):
    wall,cpu = t["total_wall_s"],t["total_cpu_s"]
    require(0<t["compile_wall_s"]<=limits["inner"]["wall_seconds_per_arm"] and
            0<t["compile_cpu_s"]<=limits["inner"]["cpu_seconds_per_arm"],"internal limit")
    require(0<=t["placement_score_s"]<=t["placement_s"] and 0<=t["placement_cpu_s"]<=cpu
            and t["dispatch_s"]>=0, "timers")
    parts = ("native_routing_exclusive_s","scorer_s","lowering_s","other_s")
    require(abs(sum(t[k] for k in parts)-t["compile_wall_s"])<1e-8 and
            abs(wall-t["compile_wall_s"]-t["dispatch_s"]-t["placement_s"])<1e-8, "wall accounting")
    return wall<=limits["wall_s"] and cpu<=limits["cpu_s"]


def summarize(rows, arms):
    stats = {}
    for a in arms:
        seq = [r["arms"][a] for r in rows if a in r["arms"]]
        if seq:
            stats[a] = dict(n=len(seq),total_steps=sum(x["steps"] for x in seq),
                            median_ms={k:round(1000*median(x[k] for x in seq),4)
                                       for k in ("wall","cpu","placement","scorer")})
    results = {}
    for a,b in [("stay","sa"),("sa","box"),("sa","fixed"),("sa","xz"),
                ("box","fixed"),("box","xz"),("fixed","xz")]:
        seq = [(r["arms"][a],r["arms"][b]) for r in rows if {a,b}<=r["arms"].keys()]
        results[a+"_to_"+b] = dict(
            wtl=[sum((x["steps"]>y["steps"])-(x["steps"]<y["steps"])==d
                     for x,y in seq) for d in (1,0,-1)],
            excluded=len(rows)-len(seq),steps_saved=sum(x["steps"]-y["steps"] for x,y in seq),
            changed=sum(x["sites"]!=y["sites"] for x,y in seq),
            same_B_changes=sum(x["sites"]!=y["sites"] and x["B"]==y["B"] for x,y in seq))
    return dict(n=len(rows),arms=stats,comparisons=results)


def review(out,rt,manifest,sources,cases):
    ex,plan = rt.ex,rt.PLAN
    require(json.loads((out/"manifest.json").read_text())==manifest,"manifest")
    require(json.loads((out/"sources.json").read_text())==sources,"sources")
    pre = json.loads((out/"starts.json").read_text())
    with lzma.open(out/"units.json.xz","rt") as f:
        units = json.load(f)
    rows,fail,used = [],[],set()
    lookups = {}
    with lzma.open(out/"trials.jsonl.xz","rt") as f:
        for i,(task,base) in enumerate(zip(rt.tasks(sources),pre["starts"],strict=True)):
            name,board,k = task
            require(task==(base["name"],base["board"],base["shift"]),"case")
            program = sources[name]["program"]
            n = program["logical_qubits"]
            arch,sa = base["arch"],base["sa"]
            sample = Random(rt.SPEC["seed"]).sample(arch["alg_qubits"],n)
            require(base["start"]==sample[k:]+sample[:k] and sorted(sample)==sorted(sa["sites"]),"sites")
            B = sa["initial_B"]
            require(B==boxes(program,base["start"],arch["width"]) and
                    sa["final_B"]==boxes(program,sa["sites"],arch["width"]),"control boxes")
            if not k:
                lookups = {}
            def unit_for(sites):
                tag = rt.key(name,board,sites)
                u = units[tag]
                if tag not in used:
                    unit(ex,program,arch,sites,u)
                    used.add(tag)
                return u
            unit_for(base["start"])
            if name=="error_correctiond3_n5" and not k:
                require(unit_for(sa["sites"])["schedule_sha256"]==cases[board]["reference"]["1"],"old unit")
            unit_for(sa["sites"])
            results = {}
            for a in rt.order(i):
                idx,arm,row = json.loads(next(f))
                require((idx,arm)==(i,a),"trial order")
                if row["rejected"]:
                    fail.append([i,a,row["rejected"]])
                if "picked" not in row:
                    require(bool(row["rejected"]),"missing output")
                    continue
                for field in ("clock","search","placement"):
                    require(row[field+"_sha256"]==ex.digest(row[field]),field)
                t = row["timing"]
                require(timing(t,plan["budgets"])==(not row["rejected"]), "admission")
                calls = pick(program,base,a,row,lookups)
                sites,rec = row["picked"],row["clock"]
                u = unit_for(sites)
                require(row["unit_sha256"]==u["schedule_sha256"] and row["scmr_slots"]==len(u["steps"]),
                        "unit link")
                proof = event_check(ex,program,arch,sites,rec)
                if not row["rejected"]:
                    results[a] = dict(sites=sites,B=boxes(program,sites,arch["width"]),
                        steps=rec["time_step"],scmr=len(u["steps"]),rotate=rec["action_counts"].get("rotate",0),
                        wall=t["total_wall_s"],cpu=t["total_cpu_s"],placement=t["placement_s"],
                        scorer=t["placement_score_s"],probe_orders=calls,logical_sha256=proof)
            rows.append(dict(name=name,board=board,k=k,initial_B=B,arms=results))
        require(not f.readline() and len(rows)==98 and used==units.keys(),"completeness")
    report = dict(accepted=sum(len(r["arms"]) for r in rows),rejections=fail,
        unit_controls=len(units),sources=len(sources),eligible=sum(not s["excluded_gates"] for s in sources.values()),
        raw={n:ex.sha((out/n).read_bytes()) for n in ("manifest.json","starts.json","sources.json",
            "trials.jsonl.xz","units.json.xz")},mu=0,new_shots=0,
        uncalibrated=dict(ls_tau=None,h_layers=None,template_blocks_z=None,qec_rounds=None,
            stim_tick=None,physical_makespan=None,ns=None))
    for group,primary in [("original",True),("shifted",False)]:
        seq = [r for r in rows if (r["k"]==0)==primary]
        subsets = dict(all=seq,active=[r for r in seq if r["initial_B"]>0],
                       zero=[r for r in seq if r["initial_B"]==0])
        for b in plan["boards"]:
            by_board = [r for r in seq if r["board"]==b]
            subsets[b] = by_board
            subsets[b+"_active"] = [r for r in by_board if r["initial_B"]>0]
            subsets[b+"_zero"] = [r for r in by_board if r["initial_B"]==0]
        report[group] = {k:summarize(v,rt.ARMS) for k,v in subsets.items()}
    report["cases"] = rows
    return report
