from itertools import product
import pytest
from boundary import contacts, solve, tighten, validate_members, rt

D = dict(c=2,o=2,x=1)
E = [('c','o',0,'release_cx'),('x','o',1,'other')]


def test_sync_beats_greedy():
    root,s,arcs,tree = solve(D,E,'boundary')
    assert root == dict(c=0,o=1,x=0) and s == dict(c=1,o=1,x=0)
    assert arcs == [('o','c',0,'sync')] and tree[-1] == ['bound',4]
    assert solve(D,E,'defer')[1]['o'] == 2


def test_cycle_and_feasible_alternative():
    # x and c cannot move relative to each other
    extra = [('c','x',0,'tie')]
    _,s,arcs,log = solve(D,E+extra,'boundary')
    assert s['o']==2 and ['cycle'] in log and arcs[0][-1]=='wait'


def test_later_conflict_propagates_through_batch():
    dur = dict(D,c2=2,b=1)
    e = E+[('b','o',0,'batch'),('o','b',0,'batch'),
           ('c2','b',0,'release_cx'),('c','c2',0,'tile'),('c2','x',0,'tie')]
    _,s,arcs,log = solve(dur,e,'boundary')
    assert s == rt.earliest(dur,e+arcs) and s['b']==s['o']==2
    assert ['cycle'] in log


def test_both_children_must_be_considered():
    dur = dict(D,z=5)
    _,s,arcs,log = solve(dur,E+[('c','z',2,'data')],'boundary')
    assert [r[1] for r in log if r[0]=='leaf']==[8,7]
    assert arcs[0][-1]=='wait' and s['c']==0


def test_guard_inside_batch_even_if_last_cx_is_starting():
    ops = [dict(name='cx',start=i,end=i+2) for i in range(2)]
    ops += [dict(predecessors=[i]) for i in range(2)]
    o = dict(owner='p',requested=[0,1],time=1)
    new = dict(timeline=dict(complete_source_events=ops),supply=[o])
    pairs = [('source:0','p'),('source:1','p')]
    with pytest.raises(ValueError, match='CX boundary'):
        validate_members(new,[2,3],pairs)
    o['time']=3
    validate_members(new,[2,3],pairs)
    with pytest.raises(ValueError, match='missing'):
        validate_members(new,[2,3],pairs[:1])


def test_reject_profile_change_or_budget():
    with pytest.raises(ValueError,match='two-step'):
        contacts(E,dict(D,c=3))
    with pytest.raises(TimeoutError):
        solve(D,E,'boundary',limit=1)
    with pytest.raises(TimeoutError):
        solve(D,E,'defer',deadline=0)
    with pytest.raises(ValueError,match='non-unit'):
        tighten(dict(c=0,o=0),{},('c','o',2,'wait'))


def test_exhaustive_small_signed_graphs():
    dur = dict(c=2,d=2,o=1,p=2)
    points = list(product(range(6),repeat=4))
    for a,b,k in product(range(3),range(3),range(-2,3)):
        e = [('c','o',0,'release_cx'),('d','p',0,'release_cx'),
             ('d','o',a,'data'),('c','p',b,'tile'),('o','p',k,'offset')]
        times = [max(i+2,j+2,u+1,v+2) for i,j,u,v in points
                 if u-i in (0,2,3,4,5) and v-j in (0,2,3,4,5)
                 and u>=j+a and v>=i+b and v>=u+k]
        _,s,added,_ = solve(dur,e,'boundary')
        assert s==rt.earliest(dur,e+added)
        assert rt.certificate(s,e+added,dur)['time_step']==min(times)
