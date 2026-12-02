"""Full-source orientation at native fronts and exact native-XY FT lowering.

Known oriented ports and the existing two-slice odd-kink backend contract.
No new reward, candidate generator, L-turn cost, movement or identity rotation.
"""
import ast
from copy import deepcopy
import json
import time

from tqec.computation.block_graph import BlockGraph
from tqec.computation.cube import ZXCube
from tqec.utils.position import Position3D

from public_clifford import positions_for
from hamada_path_control import validate_path


class PortMapping(dict):
    def __init__(self, mapping, orientations):
        super().__init__(mapping)
        self.orientations=tuple(orientations)


def prefix_state(program, completed_cx):
    """Recompute the unique H-first prefix downset; no future outcomes or RNG."""
    if set(program['operation_counts'])-{'h','x','cx','measure','barrier'}:
        raise ValueError('Unsupported complete source retained and rejected')
    n=program['logical_qubits'];done=set();orientation=[0]*n;fx=[0]*n;fz=[0]*n
    ops=program['operations'];completed_cx=set(completed_cx)
    if not completed_cx<={o['id'] for o in ops if o['name']=='cx'}:
        raise ValueError('Invalid committed CX identity')
    while True:
        ready=[o for o in ops if o['id'] not in done and set(o['predecessors'])<=done]
        virtual=[o for o in ready if o['name'] in ('x','measure','barrier')]
        hs=[o for o in ready if o['name']=='h']
        committed=[o for o in ready if o['id'] in completed_cx]
        chosen=virtual or hs or committed
        if not chosen:break
        for o in chosen:
            qs=o['qubits']
            if o['name']=='x':fx[qs[0]]^=1
            elif o['name']=='h':
                q=qs[0];orientation[q]^=1;fx[q],fz[q]=fz[q],fx[q]
            elif o['name']=='cx':
                c,t=qs;fx[t]^=fx[c];fz[c]^=fz[t]
            done.add(o['id'])
    if not completed_cx<=done:raise ValueError('Committed CX set violates full DAG')
    ready=[o['id'] for o in ops if o['id'] not in done and set(o['predecessors'])<=done]
    return dict(done_source_ids=sorted(done),ready_cx_source_ids=ready,orientations=orientation,
        frame_x=fx,frame_z=fz,terminal_readout_ready_ids=[o['id'] for o in ops if o['name']=='measure' and o['id'] in done])


class FrontState:
    def __init__(self, program, mapping, spacing=3):
        self.program=program;self.mapping=dict(mapping);self.states=[];self.seconds=0.0
        self.positions=positions_for(program['logical_qubits'],spacing)

    def __call__(self, remaining, executable, mapping):
        began=time.perf_counter()
        try:
            if dict(mapping)!=self.mapping:raise ValueError('Position state changed without movement protocol')
            ids=self.program['routed_source_ids']
            committed={source for gid,source in enumerate(ids) if gid not in remaining}
            state=prefix_state(self.program,committed)
            if set(state['ready_cx_source_ids'])!={ids[gid] for gid in executable}:
                raise ValueError('Native frontier does not preserve full quantum/classical DAG')
            state.update(native_remaining_ids=list(remaining),native_ready_ids=list(executable),
                logical_block_xy=[list(p) for p in self.positions],mapped_faces=sorted(self.mapping.items()))
            self.states.append(state)
            return PortMapping(mapping,state['orientations'])
        finally:self.seconds+=time.perf_counter()-began


def native_split(program, source_id, path, width, height, orientation, positions, blocked=()):
    op=program['operations'][source_id];c,t=op['qubits']
    xy=[positions[c],*((p%width,p//width) for p in path),positions[t]]
    if len(set(xy))!=len(xy):raise ValueError('Native path intersects data endpoint or itself')
    axes=[]
    for a,b in zip(xy,xy[1:]):
        if abs(a[0]-b[0])+abs(a[1]-b[1])!=1:raise ValueError('Nonlocal native path')
        axes.append(int(a[1]!=b[1]))
    turns=[i for i in range(1,len(xy)-1) if axes[i-1]!=axes[i]]
    if not turns:raise ValueError('No supported odd-kink temporal lift; no route replacement')
    pivot=turns[0]
    path3d=[[*p,0] for p in xy[:pivot+1]]+[[*p,1] for p in xy[pivot:]]
    first,second,footprint=validate_path(path3d,positions,orientation,c,t,(width,height),blocked)
    if footprint!=set(xy):raise AssertionError('Temporal lift changed native XY footprint')
    return dict(source_id=source_id,qubits=[c,t],native_ancilla_path=list(path),
        full_native_xy=[list(p) for p in xy],path3d=path3d,pivot_xy=list(xy[pivot]),
        control_arm=[p[:2] for p in first],target_arm=[p[:2] for p in second],
        reserved_xy=[list(p) for p in sorted(footprint)],orientation_before=list(orientation),
        native_contact_bends=len(turns),temporal_lift='First native turn; one forward temporal edge with odd kink; no added XY vertex')


def lower_native(program, architecture, mapping, steps, states, spacing=3):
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
    plan=dict(mode='native_orientation_exact_xy_v1',spacing=spacing,layers=layers,
        scope='Actual original Dijkstra XY paths; first-turn temporal lift. No canonical reroute or serial fallback.')
    return plan,routes


def graph_native(program, plan, routes, input_bases=None, output_bases=None):
    """Existing two-arm TQEC construction driven only by certified native arms."""
    positions=positions_for(program['logical_qubits'],plan['spacing']);n=len(positions)
    input_bases=input_bases or 'z'*n;output_bases=output_bases or 'z'*n
    if len(input_bases)!=n or len(output_bases)!=n or set(input_bases+output_bases)-{'x','z'}:raise ValueError('Unsupported boundary')
    graph=None;z=0;trace=[];footprints=[];fx=[0]*n;fz=[0]*n;orientation=[0]*n;done=set()
    for layer in plan['layers']:
        if layer['orientation_before']!=orientation:raise ValueError('Invalid orientation trace')
        operations=[program['operations'][i] for i in layer['operation_ids']]
        if any(o['id'] in done or not set(o['predecessors'])<=done for o in operations):raise ValueError('Full DAG violation')
        start=z
        if layer['kind']!='virtual_or_readout':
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
            graph=piece if graph is None else graph.compose(piece,'out_q0','in_q0');z+=3
        for op in operations:
            qs=op['qubits']
            if op['name']=='x':fx[qs[0]]^=1
            elif op['name']=='h':
                q=qs[0];fx[q],fz[q]=fz[q],fx[q];orientation[q]^=1
            elif op['name']=='cx':
                c,t=qs;fx[t]^=fx[c];fz[c]^=fz[t]
            trace.append(dict(**op,start_block_z=start,end_block_z=z,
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
    return graph,ports,dict(profile_id='native_ports_exact_xy_two_slice_v1',logical_qubits=n,distance=3,
        logical_block_xy=[list(p) for p in positions],input_bases=input_bases,output_bases=output_bases,
        final_orientations=orientation,input_z=0,output_z=z,physical_layers=z//3,
        source_sha256=program['source_sha256'],operation_counts=program['operation_counts'],instruction_trace=trace,
        gate_footprints=footprints,frame_x=fx,frame_z=fz,terminal_readout=program['terminal_readout'],plan=plan,
        nominal_distance=3,verified_fault_distance=None,qec_rounds=None,ls_makespan_tau=None,mu=0)


def unchanged_search(original, patched):
    """Original search/SA/scorer/path-length helper AST must remain identical."""
    def functions(source):return {n.name:ast.dump(n) for n in ast.parse(source).body if isinstance(n,ast.FunctionDef)}
    a,b=functions(original),functions(patched)
    changed={name for name in a if a[name]!=b[name]}
    if changed!={'route_gate','sim_anneal_route'}:raise ValueError('Unexpected native search change')
    return sorted(set(a)-changed)
