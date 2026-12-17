"""No search or noisy samples. Check the actual peer circuits and lease rules."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from geometry import shapes,preview
import tactical_audit as audit


def test_full_block_and_conflict():
    s, = [x for x in shapes(4,4,2,8,0,0,set()) if not x.turn_first]
    assert s.bell==(5,6,9,10)
    assert s.footprint=={2,5,6,8,9,10}
    assert s.reserve(1,2,[(0,2,{5})]) is None
    assert s.reserve(1,2,[(0,1,{5})])[-1][2]==s.footprint
    assert all(
        x.turn_first for x in shapes(4,4,2,8,0,0,{5}))


@pytest.mark.parametrize('dx,dy',[(2,2),(2,-2),(-2,2),(-2,-2)])
@pytest.mark.parametrize('ori',[0,1])
def test_transforms(dx,dy,ori):
    s, = [x for x in shapes(9,9,40,40+9*dy+dx,ori,ori,()) if not x.turn_first]
    assert len(s.footprint)==6
    assert len(set(s.bell))==4
    types = [e[2] for e in s.perimeter]
    assert sum(a!=b for a,b in zip(types,types[1:]+types[:1]))==6
    assert abs(s.bell[1]-40)==(1 if ori else 9)
    assert abs(s.bell[2]-s.data[1])==(9 if ori else 1)


def test_straight_arms_are_locked():
    s, = [x for x in shapes(7,7,4,28,0,0,()) if not x.turn_first]
    assert s.extensions==((11,18),(30,29))
    assert s.reserve(4,5,[(3,5,{29})]) is None
    assert not list(shapes(7,7,6,7,0,0,()))


def test_rotation_releases_only_at_switch():
    s = next(x for x in shapes(4,4,2,8,1,0,set()) if x.turn_first==(2,))
    assert s.reserve(0,1,[]) is None
    def play(helpers,mode='sequential',leases=(),blocks=()):
        return preview(s,4,4,blocks,leases,start=0,switch=2,end=3,helpers=helpers,mode=mode)
    assert play([6])[-2:]==((0,2,{2,6}),(2,3,s.footprint))
    assert play([1,3],'balanced')
    assert play([1,6],'balanced') is None
    assert play([1],'balanced') is None
    assert play([6],leases=[(1,2,{6})]) is None
    assert play([6],leases=[(2,3,{5})]) is None
    assert play([1],blocks=[1]) is None
    assert play([6],leases=[(0,2,{8})])


def test_rotation_emission():
    rows = audit.rotation_counts()
    assert [r['emitted'] for r in rows]==[12,10,16,12]
    assert [r['interior'] for r in rows]==[8,6,12,8]
    assert all(None not in r['xz_flow_lengths'] for r in rows)


def test_actual_2d_flows_and_split():
    a,b,c = audit.logical_flows(False),audit.logical_flows(True),audit.logical_flows(True,True)
    assert a['flows']['Xc'] is None and a['original_observables']==1
    assert all(b['flows'].values()) and c['flows']==b['flows']
    assert len(b['simultaneous_cx_conflicts'])==12 and not c['simultaneous_cx_conflicts']
    assert c['ticks']==128
