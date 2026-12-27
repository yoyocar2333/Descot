from itertools import product
from pathlib import Path
import sys

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from slack import c, check_phase, force_take, ledger, mid_parents, synchronise, witness


def test_independent_enumeration_including_zero_cycles():
    bound = dict(cx=4, port=4, take=4, helper=3, last=0)
    for g, w in product(range(3), repeat=2):
        edges = synchronise([('cx','port',0,'cx_launch'), ('port','take',g,'inventory'),
                             ('take','helper',1,'tile'), ('helper','last',w,'feedback_lane'),
                             ('cx','last',2,'source')])
        feasible = [dict(zip(bound,z)) for z in product(*(range(x+1) for x in bound.values()))]
        feasible = [r for r in feasible if all(r[a]<=r[b]+h for a,b,h,_ in edges)]
        last = c.latest(bound,edges)
        assert last == {k:max(r[k] for r in feasible) for k in bound}
        for k in bound:
            witness(bound,edges,last,k)
            for d in range(last[k]+1):
                dx = force_take(bound,edges,k,d)
                assert dx == {i:min(r[i] for r in feasible if r[k]>=d) for i in bound}
            late = force_take(bound,edges,k,last[k]+1)
            assert max(v-bound[i] for i,v in late.items())==1


def test_synchronous_launch_cannot_slide_into_cx():
    b = dict(cx=0, order=10)
    e = [('cx','order',0,'cx_launch')]
    assert c.latest(b,e)['order']==10
    assert c.latest(b,synchronise(e))['order']==0
    with pytest.raises(ValueError):
        synchronise([('cx','order',1,'cx_launch')])


def test_false_cycle_certificate_rejected():
    with pytest.raises(ValueError):
        witness({'a':2,'b':2},[('a','b',0,'tile'),('b','a',0,'batch')],{'a':1,'b':1},'a')


def source():
    return [dict(source_id=0,name='cx',start=0,end=2),
            dict(source_id=1,name='cx',start=1,end=3),
            dict(source_id=2,name='tdg',start=12,predecessors=[0]),
            dict(source_id=3,name='t',start=15,predecessors=[1])]


def test_outstanding_and_boundaries():
    assert [mid_parents(source(),i) for i in range(4)] == [[],[0],[1],[]]
    r = dict(time=1, requested=[2,3], parent_trigger='cx_launch')
    new = dict(timeline=dict(complete_source_events=source()), supply=[r])
    with pytest.raises(ValueError):
        check_phase(new,[0,1,2,3])
    r.update(requested=[3])
    check_phase(new,[0,1,2,3])
    r.update(parent_trigger='ready')
    with pytest.raises(ValueError):
        check_phase(new,[0,1,2,3])


def test_cross_consumer_deadline_not_aim_deadline():
    events = [dict(source_id=i,action='t',magic_factory=i+1) for i in [2,3]]
    t = dict(complete_source_events=source(),events=events)
    r = dict(time=1,requested=[2,3],trigger='cx_launch')
    row = dict(timeline=t, supply=[dict(r,owner='a',factory=4),dict(r,owner='b',factory=3)])
    latest = {'source:2':0,'source:3':9,'a':0,'b':0}
    orders = {2:dict(owner='b',factory=3,start=1),3:dict(owner='a',factory=4,start=1)}
    a,b = ledger(row,row,orders,latest,[0,1,2,3],1)
    assert (a['aim'],a['consumer'],a['take_slack'],a['wait']) == (2,3,9,3)
    assert b['aim_slack']==9 and b['take_slack']==b['wait']==0
    orders[2]['factory'] = 4
    with pytest.raises(ValueError):
        ledger(row,row,orders,latest,[0,1,2,3],1)


def test_no_negative_delays():
    with pytest.raises(ValueError):
        force_take({'take':2},[],'take',-1)
