from copy import deepcopy
from itertools import product
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import experiment as ex
from windows import disjoint, structure
from flow import feasible


def example():
    load = lambda name: json.loads((ex.BASE/"compact"/(name+".json")).read_text())
    c = load("protocol")["native_input"]
    return load("program"), c["architecture"], tuple(dict(c["mapping"])[q] for q in range(5)), load("timeline")


def test_independent_flows_and_dfs_on_all_2_by_2_endpoints():
    grid = {0:[1,2], 1:[0,3], 2:[0,3], 3:[1,2]}
    for a,b,c,d in product(range(4),repeat=4):
        ts = [({a},{b}), ({c},{d})]
        assert bool(disjoint(grid,*ts)) == feasible(set(grid),ts,2)


def test_dfs_needs_non_shortest_first_path():
    grid = {0:[1,3],1:[0,2,4],2:[1,5],3:[0,4],4:[1,3,5],5:[2,4]}
    assert disjoint(grid,({0},{2}),({1},{1})) == ([0,3,4,5,2],[1])


def test_missing_ports_or_row_wrap():
    assert not feasible({2,3,4},[({2},{3}),({4},{4})],3)
    assert not feasible({1,2},[(set(),{1}),({2},{2})],3)
    assert feasible({1,2},[({1},{1}),({2},{2})],3)


def test_recover_incomparable_pairs_and_gate_parity():
    chain, windows, axes = structure(example()[0])
    assert len(chain)==48 and windows=={20:[13,16,19],94:[93,98,101],110:[103,106,109]}
    assert axes[94][0]==1 and axes[93][2]==1 and axes[98][2]==0


def test_reject_lost_gate_dependencies_and_unsupported_operations():
    p = example()[0]
    for k,v in [("name","t"),("predecessors",[])]:
        broken = deepcopy(p)
        broken["operations"][94][k]=v
        with pytest.raises(ValueError):
            structure(broken)


@pytest.mark.parametrize("damage", ["output","idle","duration","factory","path"])
def test_validate_old_schedule_and_detect_mutations(damage):
    program, arch, sites, rec = example()
    ex.verify_record(program, arch, sites, rec)
    if damage=="output":
        rec["complete_source_events"][-1]["clbits"]=[0]
    elif damage=="idle":
        rec["data_lifetimes"][0]["protected_idle_steps"]=[]
    elif damage=="duration":
        next(e for e in rec["events"] if e["action"]=="sdg")["end"]+=1
    elif damage=="factory":
        rec["factory_tiles_live"].pop()
    else:
        next(e for e in rec["events"] if e["action"]=="cx")["native_path"]=[]
    with pytest.raises(ValueError):
        ex.verify_record(program, arch, sites, rec)
