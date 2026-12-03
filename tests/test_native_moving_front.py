"""Software fixtures for the moving adapter; not new native research routes."""
from copy import deepcopy
import pytest
from run_native_identity_move import load_inputs
from native_moving_front import MovingFront,lower_moving,graph_moving
from native_identity_move import transfer_piece
from native_port_state import prefix_state
from public_clifford import component_correlation_surfaces


def fixture():
    case,_,_=load_inputs();program=case['program'];mapping=case['mapping']
    adapter=MovingFront(program,case['architecture'],mapping)
    first=adapter({0:[0,1],1:[2,3],2:[0,1],3:[2,3]},{0:[0,1],1:[2,3]},dict(mapping))
    second=adapter({2:[0,1],3:[2,3]},{2:[0,1],3:[2,3]},first)
    # Hand-authored software fixture. Native research paths are run only after freeze.
    steps=[[(0,[0,1],[1,12,23,34,35]),(1,[2,3],[73,84,95,106,107])],
           [(3,[2,3],[83,84,85,86,97]),(2,[0,1],[12,13,14,25])]]
    return case,adapter,steps


def test_live_mapping_and_full_dag_at_subsequent_front():
    case,adapter,steps=fixture();s=adapter.states[1]
    assert s['input_xy'][0]==[0,0] and s['logical_block_xy'][0]==[1,0]
    assert dict(s['mapped_faces'])[0]==1
    assert s['done_source_ids']==prefix_state(case['program'],{8,9})['done_source_ids']
    plan,routes=lower_moving(case['program'],case['architecture'],case['mapping'],steps,adapter.states)
    assert routes['20']['full_native_xy'][0]==[1,0]
    assert routes['8']['full_native_xy'][0]==[0,0]
    assert len([l for l in plan['layers'] if l['kind']=='identity_transfer'])==1
    assert sum(len(l['operation_ids']) for l in plan['layers'])==32
    assert [len(l['operation_ids']) for l in plan['layers'] if l['kind']=='cx']==[2,2]


def test_source_identity_and_all_worldlines_after_move():
    case,adapter,steps=fixture()
    plan,routes=lower_moving(case['program'],case['architecture'],case['mapping'],steps,adapter.states)
    graph,ports,m=graph_moving(case['program'],plan,routes,case['architecture'],'zzzz','zzzz')
    assert len(ports)==8 and len(m['instruction_trace'])==32 and len(m['terminal_readout'])==4
    assert m['input_block_xy'][0]==[0,0] and m['output_block_xy'][0]==[1,0]
    assert m['output_z']==30 and sum(p.kind.has_hadamard for p in graph.pipes)==20
    assert len(component_correlation_surfaces(graph))==4
    assert next(e for e in m['instruction_trace'] if e['id']==20)['logical_block_xy'][0]==[1,0]
    assert next(e for e in m['instruction_trace'] if e['id']==22)['logical_block_xy'][0]==[1,0]


@pytest.mark.parametrize('field',['input_xy','logical_block_xy','mapped_faces'])
def test_corrupt_position_transitions_are_rejected(field):
    case,adapter,steps=fixture();states=deepcopy(adapter.states);states[1][field]=[]
    with pytest.raises(ValueError,match='state differs'):
        lower_moving(case['program'],case['architecture'],case['mapping'],steps,states)


def test_unknown_mapping_and_complete_source_unsupported_gate_reject():
    case,adapter,steps=fixture()
    with pytest.raises(ValueError,match='Unaccounted'):
        adapter({2:[0,1],3:[2,3]},{2:[0,1],3:[2,3]},{0:99})
    bad=deepcopy(case);bad['program']['operation_counts']['t']=1
    with pytest.raises(ValueError,match='retained'):
        MovingFront(bad['program'],bad['architecture'],bad['mapping'])({0:[0,1]},{0:[0,1]},dict(bad['mapping']))


def test_transfer_is_identity_not_added_h_or_free_turn():
    _,record=transfer_piece([[0,0],[3,3],[6,6],[9,9]],[0,1,0,1],(11,11),move_qubit=0)
    assert len(record['identity_generators'])==8 and record['protocol_blocks_z']==3
    assert record['orientation_before']==record['orientation_after']


def test_emitted_ledger_keeps_coordinates_and_detects_changed_slice():
    import stim
    from tqec.computation.block_graph import BlockGraph
    from tqec.utils.position import Position3D
    from native_moving_front import moving_timeline
    g=BlockGraph('ledger test')
    for z in (0,1):g.add_cube(Position3D(0,0,z),'ZXZ')
    g.add_pipe(Position3D(0,0,0),Position3D(0,0,1))
    c=stim.Circuit('QUBIT_COORDS(1,1) 0\nR 0\nTICK\nM 0')
    program=dict(logical_qubits=1,operations=[dict(id=0,name='measure',qubits=[0],predecessors=[])],terminal_readout=[])
    meta=dict(output_z=1,instruction_trace=[dict(**program['operations'][0],start_block_z=1,end_block_z=1)],compiler_transfers=[],
              data_trajectories=[[[0,0,0],[0,0,1]]],input_block_xy=[[0,0]],output_block_xy=[[0,0]])
    chunks={0:[stim.Circuit('R 0')],1:[stim.Circuit('M 0')]}
    t=moving_timeline(program,dict(layers=[]),g,meta,c,chunks)
    assert t['metrics']['emitted_moments']==2
    assert t['data_lifetimes'][0]['protected_idle_intervals']==[[0,1]]
    chunks[1]=[stim.Circuit('MX 0')]
    with pytest.raises(ValueError,match='Slices differ'):
        moving_timeline(program,dict(layers=[]),g,meta,c,chunks)
