from itertools import product
import pytest
from retime import certificate, check_requests, earliest, release


def test_earliest_vs_exhaustive():
    nodes = 'chabx'
    edges = [('c','a',2,'release'),('h','b',0,'release'),('a','b',0,'batch'),
             ('b','a',0,'batch'),('b','x',2,'stock'),('x','h',-3,'tile')]
    start = earliest(nodes,edges)
    feasible = []
    for x in product(range(5),repeat=5):
        time = dict(zip(nodes,x))
        if all(time[u]+lag<=time[v] for u,v,lag,_ in edges):
            feasible.append(time)
    assert start in feasible
    assert all(all(start[k]<=t[k] for k in nodes) for t in feasible)
    assert certificate(start,edges,dict.fromkeys(nodes,1))['time_step']==5
    with pytest.raises(ValueError,match='positive cycle'):
        earliest(nodes,edges+[('x','a',-1,'conflict')])


def test_unanchored_equal_starts_cannot_prove_minimum():
    edges = [('a','b',0,'batch'),('b','a',0,'batch')]
    with pytest.raises(ValueError,match='unanchored'):
        certificate(dict(a=1,b=1),edges,dict(a=1,b=1))
    with pytest.raises(ValueError,match='precedence'):
        certificate(dict(a=1,b=0),edges,dict(a=1,b=1))


OPS = [dict(name='cx',start=2,end=4),dict(name='h',start=3,end=3),
       dict(name='t',start=18,predecessors=[0]),dict(name='tdg',start=19,predecessors=[1])]


def test_only_supply_release_changes():
    edges = [('source:0','p',0,'cx_launch'),('source:1','p',0,'cx_launch'),
             ('source:0','source:2',2,'source'),('p','source:2',11,'inventory')]
    late = release(edges,OPS,'finish')
    assert [e[2] for e in late]==[2,0,2,11]
    assert late[2:]==release(edges,OPS,'launch')[2:]==edges[2:]
    assert release([('source:0','p',2,'ready')],OPS,'launch')[0][2]==0
    with pytest.raises(ValueError,match='native release'):
        release([('source:0','p',1,'ready')],OPS,'launch')


@pytest.mark.parametrize('rule,now,error',[
    ('launch',1,'membership'),('finish',3,'membership'),('launch',19,'membership'),
    ('launch',2,'exceed')])
def test_illegal_order(rule,now,error):
    with pytest.raises(ValueError,match=error):
        check_requests(dict(complete_source_events=OPS),
                       [dict(time=now,requested=[0])]*2,[2,3],rule)


def test_h_cannot_be_anticipated_even_in_mixed_batch():
    t = dict(complete_source_events=OPS)
    with pytest.raises(ValueError,match='membership'):
        check_requests(t,[dict(time=2,requested=[0,1])]*2,[2,3],'launch')
    assert check_requests(t,[dict(time=3,requested=[0,1])]*2,[2,3],'launch')==[0,2,0]
