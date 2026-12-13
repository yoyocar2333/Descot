"""Policy tests, separate from the complete-source experiment."""
from copy import deepcopy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import experiment as ex
from check import certify
from ta_cost.verify import verify
from overlap import SupplyClock, EARLY

R = ex.graph.native_router()
CX = [(0, [0,1], [15,16,17,18,19,26,33,32,39])]
T = [(1, [0], [15,14,7,0,1])]
ARCH = dict(width=7,height=7,magic_states=[1])
MAPPING = [[0,8],[1,40]]


def source():
    ops = [dict(id=0,name='cx',qubits=[0,1],predecessors=[],clbits=[],params=[]),
           dict(id=1,name='tdg',qubits=[0],predecessors=[0],clbits=[],params=[])]
    return dict(operations=ops,logical_qubits=2,routing_gates=[[0,1],[0]])


def clock(mode='overlap', program=None):
    return SupplyClock(program or source(), ARCH, MAPPING, R, mode=mode)


def complete():
    c = clock()
    c.launch(CX)
    for _ in range(10):
        c.commit()
    c.demand_supply({1:[0]})
    c.launch(T)
    c.finish()
    return c


def test_overlap_does_not_change_native_front_or_gate_dependencies():
    c = clock()
    c.launch(CX)
    assert c.factories[1] == dict(state='preparing', ready_at=10)
    assert c.started == {0} and c.done == set()
    assert set(CX[0][2]) <= c.active_tiles()
    c.commit()
    assert c.done == set() and 1 in c.active_tiles()
    c.commit()
    assert c.done == {0}
    with pytest.raises(ValueError, match='prepared'):
        c.launch(T)


def test_demand_reference_is_unchanged():
    c = clock('demand')
    c.launch(CX)
    assert c.factories[1]['state']=='empty'
    c.commit()
    c.commit()
    c.demand_supply({1:[0]})
    assert c.factories[1]['ready_at']==12


def test_no_spurious_preparation_or_free_magic():
    c = complete()
    t = c.record()
    assert t['action_counts']['prepare_magic']==1 and t['time_step']==15
    assert t['time_profile']==EARLY and t['action_counts']['move']==4
    assert verify(c.program,ARCH,MAPPING,t)['valid']
    assert certify(t,c.orders)['makespan']==15
    assert c.factories[1]['state']=='empty'


def test_stock_cannot_be_overwritten():
    c = clock()
    c.launch(CX)
    with pytest.raises(ValueError,match='occupied'):
        c.prepare(1)


@pytest.mark.parametrize('key,value',[('predecessors',[]),('condition',True),('clbits',[0])])
def test_reject_unknown_or_conditional_demand(key,value):
    p = source()
    p['operations'][1][key] = value
    with pytest.raises(ValueError, match='unconditional'):
        clock(program=p)


@pytest.mark.parametrize('fault',['idle','move','overlap','output','early'])
def test_faults_rejected(fault):
    c = complete()
    t = deepcopy(c.record())
    if fault=='idle':
        t['data_lifetimes'][0]['protected_idle_steps'].pop()
    if fault=='move':
        next(e for e in t['events'] if e['action']=='move')['to_tile']=48
    if fault=='overlap':
        t['reservations'][1]['tiles'].append(8)
    if fault=='output':
        t['complete_source_events'].pop()
    if fault=='early':
        t['complete_source_events'][1]['start']=1
    with pytest.raises(ValueError):
        verify(c.program,ARCH,MAPPING,t)


def test_dag_detects_falsely_labelled_demand_time():
    c = complete()
    c.orders[0]['trigger']='ready'
    with pytest.raises(ValueError,match='unexplained'):
        certify(c.record(), c.orders)
