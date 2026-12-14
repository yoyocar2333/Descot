"""Tests on pinned complete inputs plus failure injections. No native search."""
from copy import deepcopy
import sys
from pathlib import Path

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import mixed as m
import validate as v


def make(folder=m.AUTHOR, mode='overlap', cls=m.MixedClock):
    _,c = m.case(folder)
    return cls(c['program'],c['architecture'],c['mapping'],m.base.graph.native_router(),mode=mode)


@pytest.mark.parametrize('folder,counts', [(m.AUTHOR,(11,3)), (m.ENC,(0,1))])
def test_mixed_source_admission(folder, counts):
    with pytest.raises(ValueError,match='direct CX'):
        make(folder,cls=m.SupplyClock)
    clock = make(folder)
    assert len(clock.parents)==sum(counts)
    assert [len(ids) for ids in m.signature(folder)['T_by_parent'].values()]==list(counts)


@pytest.mark.parametrize('error', ['guard','clbit','missing','second','other','unrelated'])
def test_guard_and_unknown_parent_reject(error):
    _, c = m.case(m.AUTHOR)
    p = c['program']
    ops = p['operations']
    if error=='guard':
        ops[4]['condition']=False
    elif error=='clbit':
        ops[2]['clbits']=[1]
    elif error=='missing':
        ops[6]['predecessors']=[]
    elif error=='second':
        ops[4]['predecessors'].append(1)
    elif error=='other':
        ops[3]['name']='s'
    else:
        ops[6]['predecessors']=[2]
    with pytest.raises(ValueError):
        m.parents(p,p['routed_source_ids'])


def test_mixed_stock_counts_ready_h_but_never_starts_t_early():
    clock = make()
    t = m.read(m.baseline(m.AUTHOR))
    ids = {sid:i for i,sid in enumerate(clock.source_ids)}
    def step(sid):
        e = next(x for x in t['events'] if x.get('source_id')==sid and x['action']=='cx')
        return [(ids[sid],clock.program['operations'][sid]['qubits'],e['native_path'])]
    clock.local()
    clock.launch(step(1))
    assert not clock.orders  # indirect CX -> H -> T cannot trigger
    for _ in range(2):
        clock.commit()
    clock.settle()
    clock.local()
    assert 3 in clock.done
    clock.demand_supply({ids[6]:[0]})
    assert len(clock.orders)==1 and clock.orders[0]['trigger']=='ready'
    clock.launch(step(2))
    assert [o['trigger'] for o in clock.orders]==['ready','cx_launch','cx_launch']
    assert len({o['factory'] for o in clock.orders})==3
    assert clock.orders[-1]['parents']==[2,3]
    assert not clock.started.intersection({4,5,6})
    clock.demand_supply({ids[6]:[0]})
    assert len(clock.orders)==3


def test_no_trigger_on_h():
    c = make(m.ENC)
    c.local()
    assert not c.orders
    c.demand_supply({0:[2]})
    assert len(c.orders)==1 and c.orders[0]['trigger']=='ready'


def test_preserve_archives_and_detect_bad_wait():
    data = v.archive_checks()
    assert [a['steps'] for a in data.values()]==[138,122,96,96]
    _, c = m.case(m.ENC)
    t = m.read(m.baseline(m.ENC))
    t['data_lifetimes'][0]['protected_idle_steps'].pop()
    with pytest.raises(ValueError, match='timeline differs'):
        v.historical(c,t,'demand')


def test_shortage_requires_distinct_first_choices():
    a,b = [0,[1],[9,7]],[1,[2],[5,7]]
    state = {'factories':{'7':{'state':'ready'}}}
    trial = dict(order=[0,1],step=[a])
    pool = dict(state=state,raw_trials=[trial,deepcopy(trial)])
    row = dict(timeline={'fronts':[dict(time=12,feasible=[0,1])]},pools=[pool],steps=[[a]])
    p = dict(routing_gates=[[1],[2]],routed_source_ids=[4,5])
    assert not v.contention(row,p)[0]['witnessed_shortage']
    pool['raw_trials'][1]=dict(order=[1,0],step=[b])
    assert v.contention(row,p)[0]['witnessed_shortage']
    row['steps'][0].append(b)
    with pytest.raises(ValueError,match='stock reuse'):
        v.contention(row,p)
