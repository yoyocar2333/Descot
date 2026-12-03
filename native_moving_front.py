"""Qualified fixed movement at a native front, followed by real source CX/H.

No new search policy: reuse native callback and exact selected Dijkstra paths.
The single movement is scripted before the second frontier for qualification.
"""
from copy import deepcopy
import time

from tqec.computation.block_graph import BlockGraph
from tqec.computation.cube import ZXCube
from tqec.utils.position import Position3D
from public_clifford import positions_for
from native_port_state import PortMapping, prefix_state, native_split
from native_identity_move import transfer_piece
from native_ft_timeline import parity_records
from native_trace import sha


class MovingFront:
    """One declared q0 compatible +X move after exactly source CX8/9."""
    def __init__(self, program, architecture, mapping):
        self.program = program
        self.architecture = architecture
        self.mapping = dict(mapping)
        self.positions = positions_for(program['logical_qubits'], 3)
        self.states = []
        self.seconds = 0.0
        self.moved = False

    def __call__(self, remaining, executable, mapping):
        began = time.perf_counter()
        try:
            if dict(mapping) != self.mapping:
                raise ValueError('Unaccounted native mapping transition')
            ids = self.program['routed_source_ids']
            committed = {source for gid, source in enumerate(ids) if gid not in remaining}
            state = prefix_state(self.program, committed)
            if set(state['ready_cx_source_ids']) != {ids[gid] for gid in executable}:
                raise ValueError('Native frontier differs from complete source DAG')
            state['input_xy'] = [list(p) for p in self.positions]
            state['transfer'] = None
            if not self.moved and committed == {8, 9}:
                if state['orientations'] != [0, 1, 0, 1]:
                    raise ValueError('Fixed qualification orientation differs')
                _, transfer = transfer_piece(self.positions, state['orientations'],
                    (self.architecture['width'], self.architecture['height']), move_qubit=0)
                if any(x + self.architecture['width']*y in self.architecture['magic_states'] for x,y in transfer['output_xy']):
                    raise ValueError('Movement overlaps declared factory')
                self.positions = [tuple(p) for p in transfer['output_xy']]
                self.mapping = {q:x+self.architecture['width']*y for q,(x,y) in enumerate(self.positions)}
                state['transfer'] = transfer
                self.moved = True
            state.update(native_remaining_ids=list(remaining), native_ready_ids=list(executable),
                         logical_block_xy=[list(p) for p in self.positions], mapped_faces=sorted(self.mapping.items()))
            self.states.append(state)
            return PortMapping(self.mapping, state['orientations'])
        finally:
            self.seconds += time.perf_counter() - began


def lower_moving(program, architecture, mapping, steps, states, spacing=3):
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
        for k in ['orientations','frame_x','frame_z','done_source_ids','ready_cx_source_ids']:
            if state[k]!=expected[k]:raise ValueError('Corrupt native source/port state: '+k)
        if orientation!=state['orientations'] or done!=set(state['done_source_ids']):raise ValueError('Source prefix differs')
        if set(state['native_remaining_ids'])!=set(range(len(program['routing_gates'])))-routed:raise ValueError('Remaining native identity differs')
        if state['input_xy'] != [list(p) for p in positions]:raise ValueError('Movement input state differs')
        if state['transfer'] is not None:
            _, transfer = transfer_piece(positions, orientation, (width,height), move_qubit=0)
            if transfer != state['transfer']:raise ValueError('Unqualified movement transition')
            if {program['routed_source_ids'][i] for i in routed}!={8,9}:raise ValueError('Wrong movement frontier')
            layers.append(dict(kind='identity_transfer',operation_ids=[],native_slot=slot,
                orientation_before=orientation.copy(),orientation_after=orientation.copy(),transfer=transfer))
            positions=[tuple(p) for p in transfer['output_xy']]
            mapping={q:x+width*y for q,(x,y) in enumerate(positions)}.items()
        if state['logical_block_xy'] != [list(p) for p in positions] or dict(state['mapped_faces']) != dict(mapping):
            raise ValueError('Native position state differs')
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
    plan=dict(mode='native_fixed_midprogram_transfer_v1',spacing=spacing,layers=layers,
        scope='Actual original Dijkstra XY paths; first-turn temporal lift. No canonical reroute or serial fallback.')
    return plan,routes


def graph_moving(program, plan, routes, architecture, input_bases, output_bases):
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
            piece, transfer = transfer_piece(positions, orientation,
                (architecture['width'],architecture['height']),move_qubit=0)
            if transfer != layer['transfer']:raise ValueError('Transfer graph differs')
            graph = piece if graph is None else graph.compose(piece,'out_q0','in_q0')
            for q,path in enumerate(transfer['trajectories']):
                trajectories[q].extend([[x,y,z+iz] for x,y,iz in path[1:]])
            transfers.append(dict(**transfer,start_block_z=z,end_block_z=z+3))
            positions=[tuple(p) for p in transfer['output_xy']];z+=3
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
    return graph,ports,dict(profile_id='native_fixed_midprogram_transfer_v1',logical_qubits=n,distance=3,
        input_block_xy=[list(p) for p in initial],output_block_xy=[list(p) for p in positions],
        data_trajectories=trajectories,compiler_transfers=transfers,logical_block_xy=[list(p) for p in initial],input_bases=input_bases,output_bases=output_bases,
        final_orientations=orientation,input_z=0,output_z=z,physical_layers=z//3,
        source_sha256=program['source_sha256'],operation_counts=program['operation_counts'],instruction_trace=trace,
        gate_footprints=footprints,frame_x=fx,frame_z=fz,terminal_readout=program['terminal_readout'],plan=plan,
        nominal_distance=3,verified_fault_distance=None,qec_rounds=None,ls_makespan_tau=None,mu=0)



def moving_timeline(program, plan, graph, meta, circuit, chunks):
    """Emitted compiler clock with full, position-dependent data worldlines."""
    import stim
    if sorted(chunks) != list(range(meta['output_z']+1)):
        raise ValueError('Missing emitted slice')
    rebuilt=stim.Circuit()
    for instruction in circuit:
        if instruction.name!='QUBIT_COORDS':break
        rebuilt.append(instruction)
    slices=[];moment=0
    for z, parts in sorted(chunks.items()):
        piece=stim.Circuit()
        for part in parts:piece+=part
        end=moment+piece.num_ticks+1
        slices.append(dict(z=z,start_moment=moment,end_moment=end,stim_ticks=piece.num_ticks,
            physical_sites=sorted({t.value for i in piece.flattened() for t in i.targets_copy() if t.is_qubit_target}),
            circuit_sha256=sha(str(piece).encode())))
        if z:rebuilt.append('TICK')
        rebuilt+=piece;moment=end
    if rebuilt!=circuit or moment!=circuit.num_ticks+1:raise ValueError('Slices differ from full circuit')
    events=deepcopy(meta['instruction_trace'])
    for e in events:
        e.update(start_moment=slices[e['start_block_z']]['start_moment'],
                 end_moment=moment if e['name']=='measure' else slices[e['end_block_z']]['start_moment'])
    by_id={e['id']:e for e in events}
    if len(by_id)!=len(events) or set(by_id)!=set(range(len(program['operations']))):raise ValueError('Incomplete source event graph')
    if any(by_id[p]['end_moment']>e['start_moment'] for e in events for p in e['predecessors']):raise ValueError('Full source dependency violation')
    transfers=deepcopy(meta['compiler_transfers'])
    for t in transfers:
        t.update(kind='identity_transfer',source_ids=[],start_moment=slices[t['start_block_z']]['start_moment'],
                 end_moment=slices[t['end_block_z']]['start_moment'])
    lifetimes=[];points=set()
    for q,path in enumerate(meta['data_trajectories']):
        if path[0]!=[*meta['input_block_xy'][q],0] or path[-1]!=[*meta['output_block_xy'][q],meta['output_z']]:
            raise ValueError('Data trajectory endpoints differ')
        for a,b in zip(path,path[1:]):
            if not graph.has_pipe_between(Position3D(*a),Position3D(*b)):raise ValueError('Missing full data lifetime')
        points.update(map(tuple,path))
        active=sorted({(e['start_moment'],e['end_moment']) for e in events if q in e['qubits'] and e['end_moment']>e['start_moment']} |
            {(t['start_moment'],t['end_moment']) for t in transfers if t['move_qubit']==q})
        if any(a[1]>b[0] for a,b in zip(active,active[1:])):raise ValueError('Source operation overlaps movement')
        idle=[];cursor=0
        for a,b in active:
            if cursor<a:idle.append([cursor,a])
            cursor=b
        if cursor<moment:idle.append([cursor,moment])
        lifetimes.append(dict(qubit=q,start_moment=0,end_moment=moment,trajectory=path,
            active_intervals=[list(p) for p in active],protected_idle_intervals=idle,
            protected_idle_moments=sum(b-a for a,b in idle)))
    walls=[]
    for e in events:
        if e['name']!='h':continue
        q=e['qubits'][0];x,y=e['logical_block_xy'][q];a=e['start_block_z'];b=e['end_block_z']
        pipes=[p for p in graph.pipes if p.kind.has_hadamard and p.u.position.x==p.v.position.x==x and
               p.u.position.y==p.v.position.y==y and a<=p.u.position.z<p.v.position.z<=b]
        if len(pipes)!=1:raise ValueError('Missing actual H at current patch position')
        before=graph[Position3D(x,y,a)].kind;after=graph[Position3D(x,y,b)].kind
        if before.x==after.x or before.y==after.y:raise ValueError('H did not exchange X/Z walls')
        walls.append(dict(source_id=e['id'],xy=[x,y],pipe=pipes[0].to_dict(),
                          walls_before=before.x.value+before.y.value,walls_after=after.x.value+after.y.value))
    obs,dets=parity_records(circuit)
    return dict(schema='native_midprogram_position_timeline_v1',source_events=events,compiler_events=transfers,
        logical_h_wall_changes=walls,slices=slices,data_lifetimes=lifetimes,
        all_cube_slice_reservations=[dict(cube=c.to_dict(),role='data' if c.position.as_tuple() in points else 'ancillary',
            start_moment=slices[c.position.z]['start_moment'],end_moment=slices[c.position.z]['end_moment']) for c in graph.cubes],
        all_pipes=[p.to_dict() for p in graph.pipes],graph=graph.to_dict(),observable_record_dependencies=obs,
        detector_record_dependencies=dets,original_output_mapping=program['terminal_readout'],
        all_physical_sites=sorted(circuit.get_final_qubit_coordinates()),
        metrics=dict(scmr_routing_time_steps=sum(l['kind']=='cx' for l in plan['layers']),
            h_layers=sum(l['kind']=='h' for l in plan['layers']),template_blocks_z=meta['output_z'],
            stim_ticks=circuit.num_ticks,emitted_moments=moment,physical_sites=circuit.num_qubits,
            data_patch_moments=moment*program['logical_qubits'],protected_idle_patch_moments=sum(l['protected_idle_moments'] for l in lifetimes),
            identity_transfers=len(transfers),identity_rotations=None,ls_makespan_tau=None,qec_rounds=None,nanoseconds=None))
