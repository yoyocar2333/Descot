from copy import deepcopy
from pathlib import Path
import sys

import pytest
from qiskit import QuantumCircuit

sys.path.insert(0,str(Path(__file__).resolve().parent))
import run_transfer as rt
import audit_transfer as audit


def test_domain_and_all_starts():
    sources = rt.inspect_sources()
    assert len(sources)==17
    assert sum("ccx" in s["excluded_gates"] for s in sources.values())==6
    assert sum("t" in s["excluded_gates"] for s in sources.values())==2
    tasks = list(rt.tasks(sources))
    assert len(set(tasks))==98 and sum(k==0 for _,_,k in tasks)==18
    assert all(set(rt.order(i))==set(rt.ARMS) for i in range(98))


def test_extended_local_set():
    sel,_ = rt.isolated_selector()
    q = QuantumCircuit(4)
    q.x(0)
    q.s(1)
    q.h(2)
    q.cx(0,1)
    q.cx(2,3)
    pairs, cx = sel.dependencies(q)
    assert pairs==[(3,4)] and cx[4]=={2:1,3:0}
    q.t(3)
    with pytest.raises(ValueError):
        sel.dependencies(q)


def test_signed_unmeasured():
    ops = [dict(name=g,qubits=[0]) for g in ("h","s")]
    p = dict(operations=ops,logical_qubits=2,terminal_readout=[],classical_bits=0)
    events = [dict(source_id=i,start=i) for i in (0,1)]
    assert audit.logical(p,dict(events=events),rt.ex)
    events[0]["start"] = 2
    with pytest.raises(ValueError):
        audit.logical(p,dict(events=events),rt.ex)


def test_box_priority_and_changed_sa():
    p = dict(operations=[dict(id=i,name="cx",qubits=qs,predecessors=[])
                         for i,qs in enumerate(([0,1],[2,3]))])
    start = [0,8,2,6]
    assert audit.boxes(p,start,3)==1
    sel,_ = rt.isolated_selector()
    pool = [dict(sites=list(s),boxes=audit.boxes(p,s,3),matches=0,paths=[])
            for s in sel.neighbors(tuple(start))]
    b = dict(start=[8,0,2,6],sa=dict(sites=start),arch=dict(width=3))
    i = next(i for i,c in enumerate(pool) if c["boxes"]==0)
    r = dict(placement=dict(annealed=start,pool=pool,index=i,cost=0),picked=pool[i]["sites"])
    assert audit.pick(p,b,"box",r,{})==0
    for field in ("boxes","matches"):
        bad = deepcopy(r)
        bad["placement"]["pool"][0][field] += 1
        with pytest.raises(ValueError):
            audit.pick(p,b,"box",bad,{})
    r["placement"]["index"] = 0
    with pytest.raises(ValueError):
        audit.pick(p,b,"box",r,{})


def test_matching_disjoint_and_odd_cycle():
    assert audit.max_pairs([])==0
    assert audit.max_pairs([(0,1),(1,2),(2,0),(1,3),(0,4),(2,5)])==3


def test_skip_partial_pairs_and_record_loss():
    def v(s):
        return dict(steps=s,sites=[4],B=0,wall=.1,cpu=.1,placement=.03,scorer=.01)
    cases = [dict(arms=dict(sa=v(6),xz=v(7))),dict(arms=dict(sa=v(5)))]
    stats = audit.summarize(cases,rt.ARMS)["comparisons"]["sa_to_xz"]
    assert stats["excluded"]==1 and stats["wtl"]==[0,0,1] and stats["steps_saved"]==-1


def test_unit_route_blocks_idle_wires():
    p = dict(operations=[dict(name="cx",qubits=[0,1])])
    arch = dict(width=4,height=2,alg_qubits=[0,5,4],magic_states=[])
    u = dict(steps=[[[0,[0,1],[4]]]])
    with pytest.raises(ValueError,match="idle patch"):
        audit.unit(rt.ex,p,arch,[0,5,4],u)


def test_equal_limits_do_not_imply_equal_time():
    t = dict(total_cpu_s=.13,total_wall_s=.14,compile_cpu_s=.1,compile_wall_s=.11,
             placement_score_s=.01,placement_cpu_s=.02,placement_s=.02,dispatch_s=.01,
             native_routing_exclusive_s=.02,scorer_s=.03,lowering_s=.04,other_s=.02)
    assert audit.timing(t,rt.PLAN["budgets"])
    assert not audit.timing(t|dict(total_cpu_s=11),rt.PLAN["budgets"])
    with pytest.raises(ValueError):
        audit.timing(t|dict(scorer_s=.1),rt.PLAN["budgets"])
