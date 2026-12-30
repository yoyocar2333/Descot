from copy import deepcopy
from pathlib import Path
import sys

import pytest
from qiskit import QuantumCircuit, qasm2

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import run_ties as rt
from placement import coordinates, dependencies, flatten, neighbors
from check_ties import check_pair, matching, timings, verify_pick


def test_full_program_including_identity():
    qc = qasm2.load(rt.ex.SOURCE,custom_instructions=qasm2.LEGACY_CUSTOM_INSTRUCTIONS)
    program = rt.ex.ta.inspect_qasm(rt.ex.SOURCE)
    assert len(qc)==119 and qc.count_ops()["id"]==1 and qc.count_ops()["measure"]==5
    assert [list(p) for p in dependencies(qc)[0]]==program["incomparable_cx_pairs"]


def test_transitive_and_endpoint_parity():
    q = QuantumCircuit(5)
    q.h(0)
    q.cx(0,1)
    q.h(1)
    q.cx(1,2)
    q.h(1)
    q.cx(3,4)
    pairs, gates = dependencies(q)
    assert pairs==[(1,5),(3,5)]
    assert gates[1]=={0:1,1:0} and gates[3]=={1:1,2:0}


@pytest.mark.parametrize("gate", ["t","tdg","reset"])
def test_reject_instead_of_erasure(gate):
    q = QuantumCircuit(1)
    getattr(q,gate)(0)
    with pytest.raises(ValueError):
        dependencies(q)


def test_neighbors_match_physical_set():
    sites = (3,11,0,9,22)
    pool = list(neighbors(sites))
    assert pool[0]==sites and len(set(pool))==11
    for p in pool:
        assert sorted(p)==sorted(sites)
        assert flatten(coordinates(p,7),7)==p
    assert all(sum(a!=b for a,b in zip(sites,p))==2 for p in pool[1:])


def test_matching_is_not_edge_count():
    assert matching([(1,2),(1,3),(1,4)])==1
    assert matching([(1,2),(1,3),(2,4)])==2
    assert matching([])==0


def test_one_tile_and_corruption():
    # Separate diagonal endpoints (0,5) and (2,7) in a four-column grid.
    arch = dict(width=4,height=2,magic_states=[])
    prog = dict(operations=[dict(name="cx",qubits=[0,1]),dict(name="cx",qubits=[2,3])])
    paths = [[[0,[4]],[1,[6]]],[[1,[6]],[0,[4]]]]
    args = prog,arch,[0,5,2,7],False,[0,1]
    assert check_pair(*args,paths)
    for bad in ([],[[0,[6]],[1,[6]]],[[0,[4,4]],[1,[6]]]):
        with pytest.raises(ValueError):
            check_pair(*args,[bad,paths[1]])
    arch["magic_states"] = [4]
    with pytest.raises(ValueError):
        check_pair(*args,paths)


def test_no_unearned_swap_on_a_tie():
    sites = [1,2,3]
    pool = [dict(sites=list(v),matches=0,boxes=0,paths=[]) for v in neighbors(sites)]
    row = dict(arm="box", placement=dict(pool=pool,annealed=sites,cost=0,index=0), picked=sites)
    verify_pick({},sites,row,{})
    bad = deepcopy(row)
    bad["placement"]["index"] = 1
    bad["picked"] = pool[1]["sites"]
    with pytest.raises(ValueError,match="unstable rank"):
        verify_pick({},sites,bad,{})


def test_timing_scope_and_order():
    assert len(rt.ARMS)==10
    for i in range(10):
        assert set(rt.order(j)[i] for j in range(10))==set(rt.ARMS)
    t = dict(compile_wall_s=.5,compile_cpu_s=.49,native_routing_exclusive_s=.2,
             scorer_s=.1,lowering_s=.1,helper_s=.05,other_s=.05)
    row = dict(compile_wall_s=.61,compile_cpu_s=.59,placement_s=.1,placement_cpu_s=.1,
               placement_score_s=.05,dispatch_s=.01,route_and_clock=t)
    timings(row,rt.PLAN)
    for key in ("compile_cpu_s","placement_score_s","dispatch_s"):
        with pytest.raises(ValueError):
            timings(row|{key:3},rt.PLAN)
