"""Frozen-raw geometry/time/resource accounting, with no new research calls."""
import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import stim
from native_trace import sha,bend_count
from run_native_identity_move import binary

OUT=Path(__file__).resolve().parent;RAW=OUT/'artifacts'


def analyze():
    protocol=json.loads((OUT/'protocol.json').read_text());summary=json.loads((OUT/'summary.json').read_text())
    p=json.loads((RAW/'program.json').read_text());positions={(3*q,3*q) for q in range(p['logical_qubits'])}
    w=protocol['architecture']['width'];mapping=dict(protocol['mapping']);all_coords=set();rows=[]
    all_cases=summary['cases']
    criticality={};last_by_qubit={}
    for i in reversed(range(len(p['routing_gates']))):
        qs=p['routing_gates'][i];criticality[i]=1+max((criticality[last_by_qubit[q]] for q in qs if q in last_by_qubit),default=0)
        for q in qs:last_by_qubit[q]=i
    for mode in protocol['modes']:
        folder=RAW/mode;routes=json.loads((folder/'routes.json').read_text());native=json.loads((folder/'native.json').read_text())
        timeline=json.loads((folder/'original_z/timeline.json').read_text());meta=json.loads((folder/'original_z/meta.json').read_text())
        readout=json.loads((folder/'original_z/original_readout.json').read_text());c=stim.Circuit((folder/'original_z/ideal.stim').read_text())
        geometry=[];reserve=0
        events={e['id']:e for e in timeline['events']}
        cost_by_kind={}
        for e in events.values():cost_by_kind.setdefault(e['name'],set()).add(e['end_moment']-e['start_moment'])
        if any(len(v)!=1 for v in cost_by_kind.values()):raise ValueError('No fixed primitive-duration lower-bound certificate')
        primitive_costs={k:next(iter(v)) for k,v in cost_by_kind.items()}
        finish={};critical_parent={}
        for o in p['operations']:
            parents=o['predecessors'];parent=max(parents,key=lambda i:finish[i]) if parents else None
            finish[o['id']]=(finish[parent] if parent is not None else 0)+primitive_costs[o['name']];critical_parent[o['id']]=parent
        last=max(finish,key=finish.get);lower=finish[last];chain=[];cursor=last
        while cursor is not None:chain.append(cursor);cursor=critical_parent[cursor]
        chain.reverse()
        lower_bound=dict(emitted_moments=lower,critical_expanded_source_ids=chain,primitive_emitted_durations=primitive_costs,
            achieved=lower==timeline['metrics']['emitted_moments'],scope='Resource-unconstrained DAG bound within the fixed backend-emitted-duration/noncancelledCZ/macro-dependency profile. Not a global protocol or device-wall optimum;classical terminal latency uncalibrated.')
        for r in routes.values():
            c0,t0=r['qubits'];full=[mapping[c0],*r['native_ancilla_path'],mapping[t0]]
            footprint=set(map(tuple,r['reserved_xy']));ancilla=footprint-positions
            if any(not(0<=x<w and 0<=y<protocol['architecture']['height']) for x,y in footprint):raise ValueError('Native footprint outside fixed board')
            event=events[r['source_id']];duration=event['end_moment']-event['start_moment'];reserve+=len(ancilla)*duration
            geometry.append(dict(expanded_source_id=r['source_id'],original_source_id=p['operations'][r['source_id']]['original_source_id'],
                native_ancilla_faces=len(r['native_ancilla_path']),full_contact_bends=bend_count(full,w),
                actual_cx_stage_emitted_moments=duration,full_ancilla_face_reservation_moments=len(ancilla)*duration))
        # Full original output dependencies and their actual availability.
        moments=[];clock=0
        for inst in c.flattened():
            if inst.name=='TICK':clock+=1
            elif inst.name in ('M','MX'):moments.extend([clock]*len(inst.targets_copy()))
        availability=[]
        for bit,record in enumerate(readout['readout']['classical_record_rows']):
            if not record:raise ValueError('Missing source output records')
            availability.append(dict(classical_bit=bit,physical_record_indices=record,frame_offset=readout['readout']['frame_offsets'][bit],
                available_after_emitted_moment=max(moments[i] for i in record)+1,terminal_classical_seconds=None))
        for row in all_cases:
            if row['mode']!=mode:continue
            cc=stim.Circuit((folder/row['case']/'ideal.stim').read_text());all_coords.update(tuple(v) for v in cc.get_final_qubit_coordinates().values())
        rows.append(dict(mode=mode,metrics=timeline['metrics'],native_fronts=[{k:f[k] for k in ('ready','routed','orders')} for f in native['counts']['front_records']],
            native_front_criticality_totals=[sum(criticality[gate[0]] for gate in step) for step in native['steps']],
            geometry=sorted(geometry,key=lambda r:r['expanded_source_id']),native_total_ancilla_faces=sum(r['native_ancilla_faces'] for r in geometry),
            native_total_full_contact_bends=sum(r['full_contact_bends'] for r in geometry),
            full_gate_ancilla_face_reservation_moments=reserve,
            reservation_scope='Conservative entire native gate footprint held for all63 emitted CX-stage moments;actual intermediate graph/slices retained separately. Not a calibrated chip cap or per-bend time.',
            original_output_availability=availability,intrinsic_random_bits=readout['intrinsic_random_bits'],
            declared_profile_critical_path_lower_bound=lower_bound,
            original_joint_distribution=readout['zero_input_joint_distribution'],exact_distribution_characters=readout['total_exact_character_checks'],
            total_device_return_seconds=None,graph_sha256=next(r['graph_sha256'] for r in all_cases if r['mode']==mode and r['case']=='original_z')))
    base=rows[0];comparisons=[]
    for r in rows[1:]:
        a=r['metrics']['emitted_moments'];b=base['metrics']['emitted_moments']
        comparisons.append(dict(method=r['mode'],baseline='author',wins=int(a<b),ties=int(a==b),losses=int(a>b),
            emitted_makespan_difference=a-b,scope='One development source,structural controls only;no population efficacy/equal-CPU claim.'))
    catalogue=[list(c) for c in sorted(all_coords)]
    return dict(candidates=rows,comparisons=comparisons,common_physical_site_catalogue=catalogue,
        original_native_cx_criticality=criticality,criticality_accounting='Posthoc integer dependency-depth lookup on unchanged native CX projection,not new native reward or search calls;full H/CZ source time remains separate.',
        common_catalogue_sha256=sha(binary(catalogue)),common_catalogue_size=len(catalogue),
        native_board=protocol['architecture'],additional_cap=None,all3_candidate_records_preserved=True,
        policy_gain_established=False,new_research_shots=0,noise=None,decoder=None,mu=0,
        conclusion='Adopt complete public graph-state/CZ/rank0-output support and distinct native geometry pool. Same3 SCMR groups retain parallel middle front. If emitted times tie,stop this source for time-score tuning;do not invent L-turn weights or remove better candidates.')


if __name__=='__main__':
    import sys
    result=analyze();path=OUT/'analysis.json'
    if '--verify' in sys.argv:assert binary(result)==path.read_bytes();print('PASS immutable geometry/time/resource/readout accounting;0newroute/compile/shots')
    else:path.write_bytes(binary(result));print(path)
