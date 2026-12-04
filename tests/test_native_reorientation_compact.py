from copy import deepcopy
import pytest
from tqec.gallery.move_rotation import move_rotation
from tqec.utils.position import Position3D
from native_reorientation_compact import (compact_piece,contract_memory_slice,CompactFront,lower_compact,graph_compact)
from run_native_identity_move import load_inputs


@pytest.mark.parametrize('ori',[0,1])
def test_compact_is_exact_gallery_under_declared_symmetry(ori):
    g,t=compact_piece([[0,0]],[ori],(3,3));base=move_rotation();expected={}
    for c in base.cubes:
        x,y,z=c.position.as_tuple();point=(y,x,z) if ori==0 else (x,y,z)
        kind='P' if c.is_port else str(c.kind).translate(str.maketrans('XZ','ZX'))
        if ori==0 and kind!='P':kind=kind[1]+kind[0]+kind[2]
        expected[point]=kind
    assert expected=={c.position.as_tuple():'P' if c.is_port else str(c.kind) for c in g.cubes}
    assert t['protocol_blocks_z']==2 and t['identity_generators']==['XX','ZZ']
    assert t['trajectories'][0][-1]==[1,1,2]


def test_padding_contraction_rejects_ancilla_in_slice():
    from native_reorientation import reorientation_piece
    g,t=reorientation_piece([[0,0]],[0],(4,4));g.add_cube(Position3D(3,3,2),'ZXZ')
    with pytest.raises(ValueError,match='non-memory'):
        contract_memory_slice(g,2,t['output_xy'])


def fixture():
    case,_,_=load_inputs();a=CompactFront(case['program'],case['architecture'],case['mapping'])
    m=a({0:[0,1],1:[2,3],2:[0,1],3:[2,3]},{0:[0,1],1:[2,3]},dict(case['mapping']))
    a({2:[0,1],3:[2,3]},{2:[0,1],3:[2,3]},m)
    steps=[[(0,[0,1],[1,12,23,34,35]),(1,[2,3],[73,84,95,106,107])],
           [(3,[2,3],[83,84,85,86,97]),(2,[0,1],[13,14,25])]]
    return case,a,steps


def test_complete_source_native_paths_and_all_lifetimes_survive_contraction():
    case,a,steps=fixture();p,r=lower_compact(case['program'],case['architecture'],case['mapping'],steps,a.states)
    g,ports,m=graph_compact(case['program'],p,r,case['architecture'],'zzzz','zzzz')
    assert m['output_z']==29 and m['physical_layers']==10
    assert len(m['instruction_trace'])==32 and len(m['terminal_readout'])==4
    assert m['padding_contraction']['removed_source_operations']==m['padding_contraction']['removed_ancillary_cubes']==0
    assert sum(pipe.kind.has_hadamard for pipe in g.pipes)==20
    for path in m['data_trajectories']:
        assert path[0][2]==0 and path[-1][2]==29
        assert all(g.has_pipe_between(Position3D(*x),Position3D(*y)) for x,y in zip(path,path[1:]))
    assert [len(l['operation_ids']) for l in p['layers'] if l['kind']=='cx']==[2,2]


def test_padding_contraction_never_removes_a_logical_h():
    from tqec.computation.block_graph import BlockGraph
    g=BlockGraph('H memory cannot contract')
    for z,kind in [(0,'XZX'),(1,'ZXZ'),(2,'ZXZ')]:g.add_cube(Position3D(0,0,z),kind)
    g.add_pipe(Position3D(0,0,0),Position3D(0,0,1));g.add_pipe(Position3D(0,0,1),Position3D(0,0,2))
    with pytest.raises(ValueError,match='non-H'):
        contract_memory_slice(g,1,[[0,0]])


def test_native_replay_accepts_exact_json_roundtrip_without_new_search():
    from run_native_reorientation_compact import replay_native
    case,_,_=load_inputs();r=replay_native(case)
    assert r['new_routing_executions']==0 and r['reused_native_schedule']
    assert r['front_states'][1]['transfer']['protocol_blocks_z']==2
    assert r['front_states'][1]['orientations']==[1,1,0,1]
