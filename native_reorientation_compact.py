"""Use the backend's two-block move-rotation without extra memory padding.

Only contract explicitly proved degree2 identity memory. No source operation,
ancilla, H pipe, candidate, native path or physical boundary state is removed.
"""
from copy import deepcopy
from tqec.computation.block_graph import BlockGraph
from tqec.utils.position import Position3D
from native_reorientation import (reorientation_piece,ReorientationFront,lower_reorientation,
                                 graph_reorientation,reorientation_timeline)


def contract_memory_slice(graph,cut,positions):
    removed={c.position for c in graph.cubes if c.position.z==cut}
    expected={Position3D(x,y,cut) for x,y in positions}
    if removed!=expected:raise ValueError('Padding slice has non-memory footprint')
    bridges=[]
    for pos in sorted(removed):
        pipes=graph.pipes_at(pos)
        if len(pipes)!=2 or any(p.kind.has_hadamard for p in pipes):raise ValueError('Padding is not degree2 non-H memory')
        neighbors=sorted(p.v.position if p.u.position==pos else p.u.position for p in pipes)
        if neighbors!=[pos.shift_by(dz=-1),pos.shift_by(dz=1)]:raise ValueError('Padding is not straight temporal memory')
        bridges.append(neighbors)
    def mapped(pos):return pos.shift_by(dz=-int(pos.z>cut))
    out=BlockGraph('Backend move-rotation without optional output memory')
    for c in graph.cubes:
        if c.position not in removed:out.add_cube(mapped(c.position),c.kind,c.label,condition=c.condition)
    for p in graph.pipes:
        if p.u.position not in removed and p.v.position not in removed:
            out.add_pipe(mapped(p.u.position),mapped(p.v.position),p.kind)
    for a,b in bridges:out.add_pipe(mapped(a),mapped(b))
    out.validate()
    if sum(p.kind.has_hadamard for p in out.pipes)!=sum(p.kind.has_hadamard for p in graph.pipes):
        raise ValueError('Padding contraction changed logical H')
    return out,mapped


def compact_piece(positions,orientations,board,*,move_qubit=0):
    graph,meta=reorientation_piece(positions,orientations,board,move_qubit=move_qubit)
    out,mapped=contract_memory_slice(graph,2,meta['output_xy'])
    meta=deepcopy(meta);meta['protocol_blocks_z']=2
    meta['trajectories']=[[[p.x,p.y,p.z] for point in path if point[2]!=2
                         for p in [mapped(Position3D(*point))]] for path in meta['trajectories']]
    meta.update(extra_output_memory_blocks_z=0,scope='Exact pinned gallery move_rotation geometry under color dual/spatial axis symmetry; zero optional output-memory padding.')
    return out,meta


class CompactFront(ReorientationFront):
    def __call__(self,remaining,executable,mapping):
        result=super().__call__(remaining,executable,mapping)
        state=self.states[-1]
        if state['transfer'] is not None:
            _,state['transfer']=compact_piece(state['input_xy'],state['orientations_before_action'],
                (self.architecture['width'],self.architecture['height']),move_qubit=0)
        return result


def padded_states(program,architecture,mapping,steps,states):
    """Only the transfer duration differs; all native endpoint state stays exact."""
    out=deepcopy(states)
    for state in out:
        if state['transfer'] is not None:
            _,record=reorientation_piece(state['input_xy'],state['orientations_before_action'],
                (architecture['width'],architecture['height']),move_qubit=0)
            state['transfer']=record
    return out


def lower_compact(program,architecture,mapping,steps,states):
    expanded=padded_states(program,architecture,mapping,steps,states)
    plan,routes=lower_reorientation(program,architecture,mapping,steps,expanded)
    for layer in plan['layers']:
        if layer['kind']=='identity_transfer':
            t=layer['transfer'];_,compact=compact_piece(t['input_xy'],t['orientation_before'],
                (architecture['width'],architecture['height']),move_qubit=t['move_qubit'])
            if compact!=next(s['transfer'] for s in states if s['transfer'] is not None):raise ValueError('Compact native transfer differs')
            layer['transfer']=compact
    plan['mode']='native_identity_reorientation_gallery_two_blocks_v1'
    return plan,routes


def graph_compact(program,plan,routes,architecture,input_bases,output_bases):
    padded=deepcopy(plan)
    for layer in padded['layers']:
        if layer['kind']=='identity_transfer':
            t=layer['transfer'];_,record=reorientation_piece(t['input_xy'],t['orientation_before'],
                (architecture['width'],architecture['height']),move_qubit=t['move_qubit'])
            layer['transfer']=record
    graph,ports,meta=graph_reorientation(program,padded,routes,architecture,input_bases,output_bases)
    transfer=meta['compiler_transfers'][0];cut=transfer['start_block_z']+2
    out,mapped=contract_memory_slice(graph,cut,transfer['output_xy'])
    def z(value):return value-int(value>cut)
    meta=deepcopy(meta)
    for entry in meta['instruction_trace']+meta['gate_footprints']:
        for key in ('start_block_z','end_block_z','source_ready_block_z'):
            if key in entry:entry[key]=z(entry[key])
    meta['data_trajectories']=[[[p.x,p.y,p.z] for point in path if point[2]!=cut
                             for p in [mapped(Position3D(*point))]] for path in meta['data_trajectories']]
    compact=next(l['transfer'] for l in plan['layers'] if l['kind']=='identity_transfer')
    meta.update(compiler_transfers=[dict(**compact,start_block_z=transfer['start_block_z'],end_block_z=transfer['end_block_z']-1)],
        output_z=meta['output_z']-1,physical_layers=sum(l['kind']!='virtual_or_readout' for l in plan['layers']),
        plan=plan,profile_id='native_gallery_identity_reorientation_two_blocks_v1',
        padding_contraction=dict(removed_block_z=cut,removed_data_cubes=program['logical_qubits'],removed_source_operations=0,removed_ancillary_cubes=0))
    return out,[mapped(p) for p in ports],meta


def compact_timeline(program,plan,graph,meta,circuit,chunks):
    result=reorientation_timeline(program,plan,graph,meta,circuit,chunks)
    result['schema']='native_gallery_identity_reorientation_two_blocks_v1'
    return result
