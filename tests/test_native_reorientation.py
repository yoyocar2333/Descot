from copy import deepcopy
import pytest
from run_native_identity_move import load_inputs
from native_reorientation import (reorientation_piece,ReorientationFront,lower_reorientation,graph_reorientation)
from tqec.utils.position import Position3D


@pytest.mark.parametrize('ori,corner,bulk',[(0,[1,0,1],'XXZ'),(1,[0,1,1],'XXZ')])
def test_identity_generators_and_independent_boundary_orientation(ori,corner,bulk):
    g,t=reorientation_piece([[0,0]],[ori],(3,3))
    assert t['identity_generators']==['XX','ZZ'] and t['orientation_after']==[ori^1]
    assert t['trajectories'][0][2]==corner and t['output_xy']==[[1,1]]
    assert str(g[Position3D(*corner)].kind)==bulk
    assert not any(p.kind.has_hadamard for p in g.pipes)


@pytest.mark.parametrize('positions,orientations,board',[
    ([[0,0],[1,0]],[0,0],(4,4)),
    ([[0,0],[1,1]],[0,0],(4,4)),
    ([[0,0],[0,1]],[1,0],(4,4)),
    ([[0,0]],[0],(1,2))])
def test_whole_intermediate_footprint_rejected(positions,orientations,board):
    with pytest.raises(ValueError,match='footprint'):
        reorientation_piece(positions,orientations,board)


def fixture():
    case,_,_=load_inputs();a=ReorientationFront(case['program'],case['architecture'],case['mapping'])
    m=a({0:[0,1],1:[2,3],2:[0,1],3:[2,3]},{0:[0,1],1:[2,3]},dict(case['mapping']))
    a({2:[0,1],3:[2,3]},{2:[0,1],3:[2,3]},m)
    # Hand-authored software paths, not research executions.
    steps=[[(0,[0,1],[1,12,23,34,35]),(1,[2,3],[73,84,95,106,107])],
           [(3,[2,3],[83,84,85,86,97]),(2,[0,1],[13,14,25])]]
    return case,a,steps


def test_source_and_physical_orientation_are_separate_at_native_front():
    case,a,steps=fixture();s=a.states[1]
    assert s['logical_orientations']==[0,1,0,1]
    assert s['orientations']==[1,1,0,1] and s['compiler_orientation_delta']==[1,0,0,0]
    p,r=lower_reorientation(case['program'],case['architecture'],case['mapping'],steps,a.states)
    g,ports,m=graph_reorientation(case['program'],p,r,case['architecture'],'zzzz','zzzz')
    assert m['final_orientations']==[0,1,1,1]
    assert len(m['instruction_trace'])==32 and len(m['terminal_readout'])==4 and len(ports)==8
    assert sum(x.kind.has_hadamard for x in g.pipes)==20
    assert r['20']['full_native_xy'][0]==[1,1]
    assert m['compiler_transfers'][0]['identity_generators']


@pytest.mark.parametrize('field',['logical_orientations','orientations','compiler_orientation_delta'])
def test_corrupt_orientation_state_cannot_silently_lower(field):
    case,a,steps=fixture();states=deepcopy(a.states);states[1][field][0]^=1
    with pytest.raises(ValueError,match='orientation|boundary'):
        lower_reorientation(case['program'],case['architecture'],case['mapping'],steps,states)
