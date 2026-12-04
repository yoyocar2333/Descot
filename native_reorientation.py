"""Backend identity boundary reorientation with one diagonal transfer.

Not stationary rotation, a new protocol, or a reward/selector. Keep source H
orientation and physical boundary orientation separate at each native front.
"""
from copy import deepcopy
import time

from tqec.computation.block_graph import BlockGraph
from tqec.computation.cube import ZXCube
from tqec.utils.position import Position3D
from public_clifford import positions_for,component_correlation_surfaces
from native_port_state import PortMapping,prefix_state,native_split
from native_moving_front import moving_timeline


def reorientation_piece(positions,orientations,board,*,move_qubit=0):
    positions=[tuple(p) for p in positions];n=len(positions)
    if len(orientations)!=n or len(set(positions))!=n or any(o not in (0,1) for o in orientations):
        raise ValueError('Invalid full position/orientation state')
    if not 0<=move_qubit<n:raise ValueError('Invalid reoriented qubit')
    output=positions.copy();output[move_qubit]=tuple(v+1 for v in positions[move_qubit])
    after=list(orientations);after[move_qubit]^=1
    graph=BlockGraph('Identity boundary reorientation with diagonal transfer');trajectories=[]
    occupied=set()
    for q,((x,y),(ox,oy),ori) in enumerate(zip(positions,output,orientations)):
        if q==move_qubit:
            corner=(x,y+1,1) if ori else (x+1,y,1)
            path=[(x,y,0),(x,y,1),corner,(ox,oy,1),(ox,oy,2),(ox,oy,3)]
            kinds=['P','XZZ' if ori else 'ZXZ','XXZ',
                   'ZXZ' if ori else 'XZZ','ZXZ' if ori else 'XZZ','P']
        else:
            path=[(x,y,z) for z in range(4)];kinds=['P','XZZ' if ori else 'ZXZ','XZZ' if ori else 'ZXZ','P']
        for i,(point,kind) in enumerate(zip(path,kinds)):
            if not(0<=point[0]<board[0] and 0<=point[1]<board[1]):raise ValueError('Intermediate footprint exceeds fixed board')
            if point in occupied:raise ValueError('Reorientation footprint crosses live data')
            occupied.add(point)
            graph.add_cube(Position3D(*point),kind,f'in_q{q}' if i==0 else f'out_q{q}' if i==len(path)-1 else '')
        for a,b in zip(path,path[1:]):graph.add_pipe(Position3D(*a),Position3D(*b))
        trajectories.append([list(p) for p in path])
    graph.validate()
    if any(p.kind.has_hadamard for p in graph.pipes):raise ValueError('Identity reorientation inserted logical H')
    ports=[graph.ports[f'{side}_q{q}'] for side in ('in','out') for q in range(n)]
    flows=sorted(s.external_stabilizer(ports) for s in component_correlation_surfaces(graph))
    expected=[]
    for q in range(n):
        for basis in 'XZ':
            row=['I']*(2*n);row[q]=row[n+q]=basis;expected.append(''.join(row))
    if flows!=sorted(expected):raise ValueError('Reorientation is not full logical identity')
    return graph,dict(input_xy=[list(p) for p in positions],output_xy=[list(p) for p in output],
        orientation_before=list(orientations),orientation_after=after,move_qubit=move_qubit,
        trajectories=trajectories,identity_generators=flows,protocol_blocks_z=3,
        operation='identity_boundary_reorientation_with_diagonal_transfer',stationary_rotation=False,
        intermediate_bulk_kind='XXZ',
        protocol_tau=None,qec_rounds=None,nanoseconds=None,
        scope='Pinned TQEC degree2 cube/pipe identity composition; intermediate bulk is not assigned a rectangular-patch orientation bit.')


class ReorientationFront:
    def __init__(self,program,architecture,mapping):
        self.program=program;self.architecture=architecture;self.mapping=dict(mapping)
        self.positions=positions_for(program['logical_qubits'],3);self.delta=[0]*program['logical_qubits']
        self.states=[];self.seconds=0.;self.moved=False

    def __call__(self,remaining,executable,mapping):
        began=time.perf_counter()
        try:
            if dict(mapping)!=self.mapping:raise ValueError('Unaccounted native mapping')
            ids=self.program['routed_source_ids'];committed={src for i,src in enumerate(ids) if i not in remaining}
            state=prefix_state(self.program,committed);logical=state['orientations'].copy()
            if set(state['ready_cx_source_ids'])!={ids[i] for i in executable}:raise ValueError('Complete source frontier mismatch')
            before=[a^b for a,b in zip(logical,self.delta)];state.update(logical_orientations=logical,
                orientations_before_action=before,input_xy=[list(p) for p in self.positions],transfer=None)
            if not self.moved and committed=={8,9}:
                if before!=[0,1,0,1]:raise ValueError('Fixed reorientation prefix differs')
                _,transfer=reorientation_piece(self.positions,before,(self.architecture['width'],self.architecture['height']),move_qubit=0)
                if any(x+self.architecture['width']*y in self.architecture['magic_states'] for path in transfer['trajectories'] for x,y,z in path):
                    raise ValueError('Reorientation crosses declared factory')
                self.positions=[tuple(p) for p in transfer['output_xy']];self.delta[0]^=1;self.moved=True
                self.mapping={q:x+self.architecture['width']*y for q,(x,y) in enumerate(self.positions)}
                state['transfer']=transfer
            state.update(orientations=[a^b for a,b in zip(logical,self.delta)],compiler_orientation_delta=self.delta.copy(),
                logical_block_xy=[list(p) for p in self.positions],mapped_faces=sorted(self.mapping.items()),
                native_remaining_ids=list(remaining),native_ready_ids=list(executable))
            self.states.append(state);return PortMapping(self.mapping,state['orientations'])
        finally:self.seconds+=time.perf_counter()-began


def lower_reorientation(program, architecture, mapping, steps, states, spacing=3):
    """Full source plus EXACT selected raw paths, not canonical substitutions."""
    positions=positions_for(program['logical_qubits'],spacing);width=architecture['width'];height=architecture['height']
    if dict(mapping)!={q:x+width*y for q,(x,y) in enumerate(positions)}:raise ValueError('Fixed placement differs')
    if len(states)!=len(steps):raise ValueError('Missing native front-state observation')
    done=set();orientation=[0]*len(positions);layers=[];routes={};ops=program['operations']
    def ready():return [o for o in ops if o['id'] not in done and set(o['predecessors'])<=done]
    def append(ids,kind,slot=None):
        before=orientation.copy()
        for i in ids:
            if ops[i]['name']=='h':orientation[ops[i]['qubits'][0]]^=1
        layers.append(dict(kind=kind,operation_ids=ids,orientation_before=before,
            orientation_after=orientation.copy(),native_slot=slot));done.update(ids)
    def close():
        while True:
            rs=ready();virtual=[o['id'] for o in rs if o['name'] in ('x','measure','barrier')]
            hs=[o['id'] for o in rs if o['name']=='h']
            if virtual:append(virtual,'virtual_or_readout')
            elif hs:append(hs,'h')
            else:return
    routed=set()
    for slot,(step,state) in enumerate(zip(steps,states)):
        close();expected=prefix_state(program,{program['routed_source_ids'][i] for i in routed})
        for k in ['frame_x','frame_z','done_source_ids','ready_cx_source_ids']:
            if state[k]!=expected[k]:raise ValueError('Corrupt native source/port state: '+k)
        if state['logical_orientations']!=expected['orientations']:raise ValueError('Corrupt logical orientation state')
        if orientation!=state['orientations_before_action'] or done!=set(state['done_source_ids']):raise ValueError('Physical source prefix differs')
        if set(state['native_remaining_ids'])!=set(range(len(program['routing_gates'])))-routed:raise ValueError('Remaining native identity differs')
        if state['input_xy'] != [list(p) for p in positions]:raise ValueError('Movement input state differs')
        if state['transfer'] is not None:
            _, transfer = reorientation_piece(positions, orientation, (width,height), move_qubit=0)
            if transfer != state['transfer']:raise ValueError('Unqualified movement transition')
            if {program['routed_source_ids'][i] for i in routed}!={8,9}:raise ValueError('Wrong movement frontier')
            layers.append(dict(kind='identity_transfer',operation_ids=[],native_slot=slot,
                orientation_before=orientation.copy(),orientation_after=transfer['orientation_after'],transfer=transfer))
            orientation=transfer['orientation_after'].copy()
            positions=[tuple(p) for p in transfer['output_xy']]
            mapping={q:x+width*y for q,(x,y) in enumerate(positions)}.items()
        if state['logical_block_xy'] != [list(p) for p in positions] or dict(state['mapped_faces']) != dict(mapping):
            raise ValueError('Native position state differs')
        if orientation!=state['orientations']:raise ValueError('Native physical boundary state differs')
        expected_delta=[a^b for a,b in zip(orientation,expected['orientations'])]
        if expected_delta!=state['compiler_orientation_delta']:raise ValueError('Compiler orientation delta differs')
        reserved=set();chosen=[];busy=set()
        for gid,qs,path in step:
            if gid in routed or list(qs)!=program['routing_gates'][gid]:raise ValueError('Native gate identity differs')
            source=program['routed_source_ids'][gid]
            if source not in state['ready_cx_source_ids'] or busy&set(qs):raise ValueError('Native dependency/qubit conflict')
            if set(path)&set(dict(mapping).values()) or set(path)&set(architecture['magic_states']):raise ValueError('Path crosses reserved data/factory')
            row=native_split(program,source,path,width,height,orientation,positions,reserved)
            reserved|=set(map(tuple,row['reserved_xy']));busy|=set(qs);chosen.append(source)
            routes[str(source)]=dict(**row,native_slot=slot,routed_id=gid);routed.add(gid)
        if not chosen:raise ValueError('No native progress')
        append(sorted(chosen),'cx',slot)
    close()
    if done!=set(range(len(ops))) or routed!=set(range(len(program['routing_gates']))):raise ValueError('Incomplete full source')
    plan=dict(mode='native_identity_boundary_reorientation_v1',spacing=spacing,layers=layers,
        scope='Actual original Dijkstra XY paths; first-turn temporal lift. No canonical reroute or serial fallback.')
    return plan,routes


def graph_reorientation(program, plan, routes, architecture, input_bases, output_bases):
    """Existing two-arm TQEC construction driven only by certified native arms."""
    positions=positions_for(program['logical_qubits'],plan['spacing']);n=len(positions)
    input_bases=input_bases or 'z'*n;output_bases=output_bases or 'z'*n
    if len(input_bases)!=n or len(output_bases)!=n or set(input_bases+output_bases)-{'x','z'}:raise ValueError('Unsupported boundary')
    graph=None;z=0;trace=[];footprints=[];fx=[0]*n;fz=[0]*n;orientation=[0]*n;done=set()
    initial=deepcopy(positions);trajectories=[[[x,y,0]] for x,y in positions];transfers=[]
    for layer in plan['layers']:
        if layer['orientation_before']!=orientation:raise ValueError('Invalid orientation trace')
        operations=[program['operations'][i] for i in layer['operation_ids']]
        if any(o['id'] in done or not set(o['predecessors'])<=done for o in operations):raise ValueError('Full DAG violation')
        start=z
        if layer['kind']=='identity_transfer':
            piece, transfer = reorientation_piece(positions, orientation,
                (architecture['width'],architecture['height']),move_qubit=0)
            if transfer != layer['transfer']:raise ValueError('Transfer graph differs')
            graph = piece if graph is None else graph.compose(piece,'out_q0','in_q0')
            for q,path in enumerate(transfer['trajectories']):
                trajectories[q].extend([[x,y,z+iz] for x,y,iz in path[1:]])
            transfers.append(dict(**transfer,start_block_z=z,end_block_z=z+3))
            positions=[tuple(p) for p in transfer['output_xy']];orientation=transfer['orientation_after'].copy();z+=3
        elif layer['kind']!='virtual_or_readout':
            piece=BlockGraph('Native-XY layer with all live memory')
            hs={o['qubits'][0] for o in operations if o['name']=='h'}
            controls={o['qubits'][0] for o in operations if o['name']=='cx'}
            for q,(x,y) in enumerate(positions):
                for iz in range(4):
                    kind='XZZ' if orientation[q] else 'ZXZ'
                    if iz==1 and q in controls:kind='XZX' if orientation[q] else 'ZXX'
                    if iz==2 and q in hs:kind='ZXX' if orientation[q] else 'XZX'
                    label=f'in_q{q}' if iz==0 else f'out_q{q}' if iz==3 else ''
                    piece.add_cube(Position3D(x,y,iz),'P' if label else kind,label)
                for iz in range(3):piece.add_pipe(Position3D(x,y,iz),Position3D(x,y,iz+1))
            reserved=set()
            for op in operations:
                if op['name']!='cx':continue
                row=routes[str(op['id'])]
                if row['orientation_before']!=orientation or row['qubits']!=op['qubits']:raise ValueError('Path port state differs')
                if reserved&set(map(tuple,row['reserved_xy'])):raise ValueError('Whole intermediate footprint conflict')
                reserved|=set(map(tuple,row['reserved_xy']))
                first=row['control_arm'];second=row['target_arm']
                for arm,iz,vertical,horizontal,corner in [(first,1,'ZXX','XZX','ZZX'),(second,2,'XZZ','ZXZ','XXZ')]:
                    for j,(x,y) in enumerate(arm):
                        p=Position3D(x,y,iz)
                        if p in piece:continue
                        axes=set()
                        if j:axes.add(int(arm[j-1][1]!=y))
                        if j+1<len(arm):axes.add(int(arm[j+1][1]!=y))
                        kind=corner if len(axes)==2 else vertical if 1 in axes else horizontal
                        piece.add_cube(p,kind)
                    for a,b in zip(arm,arm[1:]):piece.add_pipe(Position3D(*a,iz),Position3D(*b,iz))
                pivot=row['pivot_xy'];piece.add_pipe(Position3D(*pivot,1),Position3D(*pivot,2))
                footprints.append(dict(operation_id=op['id'],reserved_xy=row['reserved_xy'],
                    control_arm=first,target_arm=second,start_block_z=z,end_block_z=z+3))
            piece.validate()
            graph=piece if graph is None else graph.compose(piece,'out_q0','in_q0')
            for q,(x,y) in enumerate(positions):trajectories[q].extend([[x,y,z+iz] for iz in (1,2,3)])
            z+=3
        for op in operations:
            qs=op['qubits']
            if op['name']=='x':fx[qs[0]]^=1
            elif op['name']=='h':
                q=qs[0];fx[q],fz[q]=fz[q],fx[q];orientation[q]^=1
            elif op['name']=='cx':
                c,t=qs;fx[t]^=fx[c];fz[c]^=fz[t]
            trace.append(dict(**op,start_block_z=start,end_block_z=z,logical_block_xy=[list(p) for p in positions],
                frame_x_after=fx.copy(),frame_z_after=fz.copy(),implementation='Native-XY TQEC' if op['name']=='cx' else 'TQEC logical H' if op['name']=='h' else 'deferred common readout' if op['name']=='measure' else 'virtual frame/fence'))
        if layer['orientation_after']!=orientation:raise ValueError('Orientation transition differs')
        done.update(layer['operation_ids'])
    if done!=set(range(len(program['operations']))):raise ValueError('Dropped source instruction')
    for e in trace:
        if e['name']=='measure':e.update(source_ready_block_z=e['start_block_z'],start_block_z=z,end_block_z=z)
    ports=[graph.ports[f'{side}_q{q}'] for side in ('in','out') for q in range(n)]
    graph.fill_ports({f'{side}_q{q}':ZXCube.from_str(('XZ' if ori[q] else 'ZX')+b.upper())
        for side,bases,ori in [('in',input_bases,[0]*n),('out',output_bases,orientation)] for q,b in enumerate(bases)})
    graph.validate()
    if sum(p.kind.has_hadamard for p in graph.pipes)!=program['operation_counts'].get('h',0):
        raise ValueError('Unexpected Hadamard on an actual native route')
    if len(transfers)!=1:raise ValueError('Expected exactly one fixed transfer')
    if any(not(0<=c.position.x<architecture['width'] and 0<=c.position.y<architecture['height']) for c in graph.cubes):
        raise ValueError('Intermediate footprint exceeds fixed board')
    return graph,ports,dict(profile_id='native_identity_boundary_reorientation_v1',logical_qubits=n,distance=3,
        input_block_xy=[list(p) for p in initial],output_block_xy=[list(p) for p in positions],
        data_trajectories=trajectories,compiler_transfers=transfers,logical_block_xy=[list(p) for p in initial],input_bases=input_bases,output_bases=output_bases,
        final_orientations=orientation,input_z=0,output_z=z,physical_layers=z//3,
        source_sha256=program['source_sha256'],operation_counts=program['operation_counts'],instruction_trace=trace,
        gate_footprints=footprints,frame_x=fx,frame_z=fz,terminal_readout=program['terminal_readout'],plan=plan,
        nominal_distance=3,verified_fault_distance=None,qec_rounds=None,ls_makespan_tau=None,mu=0)




def reorientation_timeline(program,plan,graph,meta,circuit,chunks):
    result=moving_timeline(program,plan,graph,meta,circuit,chunks)
    result['schema']='native_identity_boundary_reorientation_v1'
    for e in result['compiler_events']:
        e['kind']='identity_boundary_reorientation_with_diagonal_transfer'
    result['metrics'].update(identity_boundary_reorientations=1,identity_rotations=None)
    return result
