from copy import deepcopy
from itertools import product

import pytest

import capture as c
from deadlines import latest, verify_maximum


def test_collective_bounds_match_all_feasible_points():
    keys = ('order','take','neighbor','late')
    bounds = dict(zip(keys,[7,5,4,1]))
    edges = [('order','take',0,'inventory'), ('take','neighbor',0,'tile'),
             ('neighbor','take',0,'batch'), ('neighbor','late',2,'lane')]
    dx = latest(bounds,edges)
    admissible = []
    for x in product(*(range(h+1) for h in bounds.values())):
        r = dict(zip(keys,x))
        if all(r[a] <= r[b]+w for a,b,w,_ in edges):
            admissible.append(r)
    assert dx in admissible and all(dx[k]==max(r[k] for r in admissible) for k in keys)
    verify_maximum(bounds,edges,dx)
    with pytest.raises(ValueError,match='not maximal'):
        verify_maximum(bounds,edges,dict(dx,order=1,take=1,neighbor=1))
    with pytest.raises(ValueError,match='collision'):
        verify_maximum(bounds,edges,dict(dx,take=4))
    with pytest.raises(ValueError,match='reference'):
        latest(bounds,edges+[('neighbor','late',-1,'tile')])


@pytest.fixture(scope='module')
def control():
    return next(x for x in c.read_inputs() if x[0]['job']==[1,'simon_n6','square','uniform','demand'])


def test_atomic_actors(control):
    old,row,case,spans = control
    bounds,edges,actor,orders = c.constraints(old['job'],row,case,spans)
    dx = latest(bounds,edges)
    verify_maximum(bounds,edges,dx)
    assert actor['correction:10']==actor['frame:10']=='source:10'
    assert actor['valid:53:16']==orders[10]['owner']
    assert {'macro','tile','source','feedback_lane','inventory'} <= {e[-1] for e in edges}
    new = c.shift(row,actor,dx)
    assert new['timeline']['time_step']==140
    c.check_shift(old['job'],new,case,spans)
    new['timeline']['data_lifetimes'][0]['protected_idle_steps'].append(140)
    with pytest.raises(ValueError,match='idle'):
        c.check_shift(old['job'],new,case,spans)


@pytest.fixture(scope='module')
def samples(control):
    old,row,case,spans = control
    t = row['timeline']
    sites = sorted(case['architecture']['magic_states'])
    lanes = c.channel_map(t)
    vector = c.fixed_vectors(row,sites,1,lanes)[0]
    _,_,_,orders = c.constraints(old['job'],row,case,spans)
    bind = [dict(lane=lanes[s.sid],tag=s.tag,channel=sites.index(orders[s.sid]['factory']),
                 order=orders[s.sid]['start'], transfer=s.ready-2, grant=s.grant,
                 dagger=s.dagger, order_slack=0, transfer_slack=0) for s in c.rtl.extract(t)]
    return c.capture([vector]).splitlines(),vector,bind


def test_clock_binding(samples):
    lines,vector,bind = samples
    assert c.timestamps(iter(lines),vector,bind,0)[0]==[6,16,17,17,18,18,19,19,20]


@pytest.mark.parametrize('u,column,bit',[(16,0,1),(17,0,28),(17,0,56),(18,1,0),
                                         (18,2,133),(19,0,112),(19,0,202),(20,0,229)])
def test_reject_record_corruption(samples,u,column,bit):
    lines,vector,bind = deepcopy(samples)
    fields = lines[u].split()
    fields[column] = format(int(fields[column],16)^(1<<bit),'x').encode()
    lines[u] = b' '.join(fields)
    with pytest.raises((ValueError,KeyError)):
        c.timestamps(iter(lines),vector,bind,0)


def test_missing_boundary_and_bad_order(samples):
    lines,vector,bind = deepcopy(samples)
    with pytest.raises((ValueError,StopIteration)):
        c.timestamps(iter(lines[:-1]),vector,bind,0)
    bind[0]['order'] += 1
    with pytest.raises(ValueError,match='contract'):
        c.timestamps(iter(lines),vector,bind,0)
