from collections import Counter
from copy import deepcopy
from itertools import permutations
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import run_stop as exp
import audit_stop as testee


def test_balanced_orders():
    jobs = list(exp.jobs(98))
    assert len(jobs) == len(set(jobs)) == 1568
    arms = set(exp.PLAN["arms"])
    for i in range(98):
        rows = [[a for j,r,a in jobs if (j,r)==(i,rep)] for rep in range(4)]
        assert all(set(col)==arms for col in zip(*rows))
        assert Counter(pair for row in rows for pair in zip(row,row[1:])) == Counter(permutations(arms,2))


@pytest.mark.parametrize("policy,boxes,matches,limit,skip,winner",[
    ("bound",[1,2,0,0],[2,0,2,2],3,[],2),
    ("prune",[1,2,0,0],[2,0,2,2],3,[1],2),
    ("prune",[0,0,1,0],[0,1,2,1],4,[2],1),
    ("prune",[1,1,2,1],[0,2,2,2],4,[2],1),
    ("bound",[0,0,1,1],[2,1,0,1],1,[],0),
])
def test_exact_selection_boundary(monkeypatch,policy,boxes,matches,limit,skip,winner):
    selector,_ = exp.patched()
    source = exp.rt.ROOT / exp.rt.PLAN["sources"][1]["path"]
    sites = list(selector.neighbors((1,2,3,4)))[:len(boxes)]
    scored = []
    def probe(program,board,mapping,*args):
        idx = sites.index(mapping)
        scored.append(idx)
        return matches[idx], []
    def anneal(mapping, layers, arch, history, **kwargs):
        return kwargs["resolve"](mapping,layers,arch)
    def value(mapping,layers,board):
        return boxes[sites.index(selector.flatten(mapping,5))]
    mapper = SimpleNamespace(build_phased_connectivity_graph_fast=lambda *a,**k:None,
                             count_overlapping_fast=value,sim_anneal=anneal)
    monkeypatch.setitem(selector.place.__globals__,"neighbors",lambda seed:iter(sites))
    monkeypatch.setitem(selector.place.__globals__,"probe",probe)
    chosen,trace,_ = selector.place(source,sites[0],dict(width=5),"xz",mapper,None,
                                    exp.rt.SPEC|dict(stop=policy))
    assert trace["upper"] == 2 and trace["index"] == winner and chosen == sites[winner]
    assert len(trace["pool"]) == limit and scored == [i for i in range(limit) if i not in skip]
    assert winner == min(range(len(sites)),key=lambda j:(boxes[j],-matches[j],j))


def test_empty_and_nonbipartite_upper():
    assert testee.max_pairs([])==0
    assert testee.max_pairs([(0,1),(0,2),(1,2)])==1


def test_assignment_hash_and_rng_tampering():
    ref = dict(hashes=dict(placement="a",search="b",clock="c"),orders=2,visited=1,index=0,skipped=[])
    timing = dict(total_wall_s=.3,total_cpu_s=.3,compile_wall_s=.1,compile_cpu_s=.1,
                  placement_s=.2,placement_cpu_s=.2,placement_score_s=.1,bound_s=.001,dispatch_s=0.,
                  native_routing_exclusive_s=.06,scorer_s=.01,lowering_s=.02,other_s=.01)
    row = dict(ref, timing=timing,rng_map="2"*64,rng_route="3"*64,rejected=None)
    rng = {}
    def verify(d):
        testee.verify(0,"bound",d,ref,rng,exp.PLAN["budgets"])
    verify(row)
    for name in ref["hashes"]:
        bad = deepcopy(row)
        bad["hashes"][name] = "changed"
        with pytest.raises(ValueError):
            verify(bad)
    for k,v in (("orders",1),("skipped",[0]),("visited",2),("index",1),
                ("rng_map","4"*64),("rng_route","5"*64),("timing",timing|dict(bound_s=.5))):
        with pytest.raises(ValueError):
            verify(row|{k:v})


def test_partial_task_omitted_and_regressions_kept():
    s = [dict(name="a",board="compact",shift=0,sa=dict(initial_B=0))]*2
    old = dict(cases=[dict(arms=dict(xz=dict(scmr=1)))]*2,sources=17,eligible=9,
               uncalibrated={},unit_controls=148)
    data = []
    for i in range(2):
        for r in range(4):
            for a in ("full","bound"):
                v = 0.03 if a=="bound" else 0.01
                t = {col:v for col in testee.METRICS.values()}
                data.append((i,r,a,dict(rejected="budget" if (i,r,a)==(0,0,"bound") else None,
                                         timing=t,steps=3,index=0,orders=2,visited=1,skipped=[])))
    out = testee.summarize(s,data,old,["full","bound"])
    pair = out["original"]["all"]["comparisons"]["full_to_bound"]
    assert out["accepted"]==15 and pair["excluded"]==1 and pair["cpu"]["wtl"]==[0,0,1]
    assert pair["steps"]["wtl"]==[0,1,0]
