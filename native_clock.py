"""Precompile clock for the existing H-first, all-live actual-native-XY profile.

Input paths must already pass lower_native; retain their full reservations.
Durations are an explicit certificate calibrated to emitted circuits, not
universal LS/QEC/ns constants. This is a gate before expensive compilation,
not a new scheduler, scorer, protocol or decoded-error predictor.
"""
import hashlib
import json


def estimate(program, plan, routes, profile):
    if profile['id']!='native_hfirst_emitted_clock_v1':raise ValueError('Unknown clock profile')
    costs=profile['primitive_emitted_moments']
    if set(costs)!={'h','cx','x','barrier','measure'} or any(type(v)!=int or v<0 for v in costs.values()):raise ValueError('Invalid costs')
    if costs['x'] or costs['barrier'] or not all(costs[k]>0 for k in ('h','cx','measure')):raise ValueError('Invalid profile clock')
    if plan['mode']!='native_orientation_exact_xy_v1' or plan['spacing']!=3:raise ValueError('Unsupported lowering profile')
    ops=program['operations'];n=program['logical_qubits']
    if not 2<=n<=6 or [o['id'] for o in ops]!=list(range(len(ops))):raise ValueError('Unsupported source IDs/size')
    if any(o['name'] not in costs for o in ops):raise ValueError('Unsupported full source retained and rejected')
    if any(any(p>=o['id'] or p<0 for p in o['predecessors']) for o in ops):raise ValueError('Non-topological source DAG')
    measured=[o for o in ops if o['name']=='measure']
    if sorted(o['qubits'][0] for o in measured)!=list(range(n)):raise ValueError('Complete terminal readout required')
    if any(o['name']!='barrier' and any(q in m['qubits'] for q in o['qubits']) for m in measured for o in ops[m['id']+1:] if o['name']!='measure'):raise ValueError('Nonterminal measurement')
    events={};layers=[];ancilla=[];clock=0;orientation=[0]*n;blocks=0;slots=0;hs=0
    data={(3*q,3*q) for q in range(n)}
    for layer in plan['layers']:
        kind=layer['kind'];ids=layer['operation_ids']
        if not ids or len(ids)!=len(set(ids)) or any(i not in range(len(ops)) or i in events for i in ids):raise ValueError('Duplicate/missing source event')
        if layer['orientation_before']!=orientation:raise ValueError('Invalid boundary state')
        expected={'h':{'h'},'cx':{'cx'},'virtual_or_readout':{'x','barrier','measure'}}
        if kind not in expected or any(ops[i]['name'] not in expected[kind] for i in ids):raise ValueError('Invalid stage kind')
        # Predecessors cannot be executed inside the same physical stage.
        if any(any(p not in events or events[p]['end_moment']>clock for p in ops[i]['predecessors']) for i in ids):raise ValueError('Source dependency violated')
        duration=costs[kind] if kind in ('h','cx') else 0
        if kind=='h':
            for i in ids:orientation[ops[i]['qubits'][0]]^=1
            hs+=1;blocks+=3
        elif kind=='cx':
            slots+=1;blocks+=3;occupied=set()
            for i in ids:
                route=routes.get(str(i))
                if route is None or route['source_id']!=i or list(route['qubits'])!=ops[i]['qubits']:raise ValueError('Missing full native route')
                full=set(map(tuple,route['reserved_xy']))
                if full&occupied:raise ValueError('Overlapping complete native footprints')
                occupied|=full
                ancilla.append(dict(source_id=i,start_moment=clock,end_moment=clock+duration,
                    full_reserved_xy=sorted(map(list,full)),ancilla_faces=len(full-data)))
        if layer['orientation_after']!=orientation:raise ValueError('Invalid boundary transition')
        for i in ids:events[i]=dict(id=i,name=ops[i]['name'],qubits=ops[i]['qubits'],source_ready_moment=clock,start_moment=clock,end_moment=clock+duration)
        layers.append(dict(kind=kind,operation_ids=ids,start_moment=clock,end_moment=clock+duration));clock+=duration
    if set(events)!=set(range(len(ops))) or set(routes)!={str(o['id']) for o in ops if o['name']=='cx'}:raise ValueError('Incomplete source/routes')
    end=clock+costs['measure']
    for o in measured:events[o['id']].update(start_moment=clock,end_moment=end)
    if any(events[p]['end_moment']>events[o['id']]['start_moment'] for o in ops for p in o['predecessors']):raise ValueError('Deferred readout dependency violated')
    lifetimes=[]
    for q in range(n):
        active=sorted({(e['start_moment'],e['end_moment']) for e in events.values() if q in e['qubits'] and e['end_moment']>e['start_moment']})
        cursor=0;waits=[]
        for a,b in active:
            if a<cursor:raise ValueError('Overlapping data lifetime events')
            if a>cursor:waits.append([cursor,a])
            cursor=b
        if cursor<end:waits.append([cursor,end])
        lifetimes.append(dict(qubit=q,start_moment=0,end_moment=end,active_intervals=active,
            protected_idle_intervals=waits,protected_idle_moments=sum(b-a for a,b in waits)))
    finish={};parent={}
    for o in ops:
        previous=max(o['predecessors'],key=finish.get) if o['predecessors'] else None
        finish[o['id']]=(finish[previous] if previous is not None else 0)+costs[o['name']];parent[o['id']]=previous
    tail=max(finish,key=finish.get);lower=finish[tail];chain=[]
    while tail is not None:chain.append(tail);tail=parent[tail]
    if lower>end:raise ValueError('Clock below source-DAG bound')
    return dict(profile_sha256=hashlib.sha256(json.dumps(profile,sort_keys=True).encode()).hexdigest(),
        metrics=dict(scmr_routing_time_steps=slots,h_layers=hs,template_blocks_z=blocks,
            predicted_emitted_moments=end,predicted_stim_ticks=end-1,data_patch_moments=n*end,
            protected_idle_patch_moments=sum(r['protected_idle_moments'] for r in lifetimes),
            ls_makespan_tau=None,qec_rounds=None,nanoseconds=None,physical_sites=None),
        source_DAG_bound=dict(emitted_moments=lower,critical_source_ids=chain[::-1],gap=end-lower,
            scope='Fixed noncancelled source DAG and calibrated primitive profile only;not global FT/device optimum'),
        events=[events[i] for i in sorted(events)],layers=layers,data_lifetimes=lifetimes,ancilla_reservations=ancilla,
        full_gate_ancilla_face_moments=sum(r['ancilla_faces']*(r['end_moment']-r['start_moment']) for r in ancilla),
        scope='Precompile prediction conditional on this calibrated compiler/profile. New geometry needs emitted-clock validation;full physical/channel/distance qualification remains separate.',
        new_shots=0,mu=0)
