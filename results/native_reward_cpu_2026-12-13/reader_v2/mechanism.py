"""Post-hoc fixed-pair geometry/wait diagnostics; no routing or scoring calls."""
from pathlib import Path
import json,sys
OUT=Path(__file__).resolve().parents[1];ROOT=OUT.parents[1];sys.path.insert(0,str(ROOT))
from native_trace import sha
from run_native_identity_move import binary,save


def evaluate():
    p=json.loads((OUT/'protocol.json').read_text());summary=json.loads((OUT/'summary.json').read_text())
    mapping=dict(p['case']['mapping']);arch=p['case']['architecture'];data=set(mapping.values());factories=set(arch['magic_states']);result={}
    for method in p['methods']:
        file=OUT/method/'repeat_0/timeline.json';t=json.loads(file.read_text());occupied=0;cx_bends=0;t_bends=0
        source_events={e['source_id']:e for e in t['complete_source_events']}
        for tick in range(t['time_step']):
            tiles=data|factories
            for lease in t['reservations']:
                if lease['start']<=tick<lease['end']:tiles|=set(lease['tiles'])
            occupied+=len(tiles)
        for event in t['events']:
            if event['action'] not in {'cx','t','tdg'}:continue
            op=source_events[event['source_id']];full=[mapping[op['qubits'][0]],*event['native_path']]
            if event['action']=='cx':full.append(mapping[op['qubits'][1]])
            axes=[int(a//arch['width']!=b//arch['width']) for a,b in zip(full,full[1:])]
            bends=sum(a!=b for a,b in zip(axes,axes[1:]))
            if event['action']=='cx':cx_bends+=bends
            else:t_bends+=bends
        focus={}
        for sid in [36,39,40,41]:
            source=source_events[sid];event=next(e for e in t['events'] if e.get('source_id')==sid and e['action']==source['name'])
            focus[str(sid)]=dict(action=source['name'],qubits=source['qubits'],source_launch_including_transport=source['start'],source_end=source['end'],
                primitive_start=event['start'],primitive_end=event['end'],native_path=event['native_path'],native_path_length=len(event['native_path']))
        result[method]=dict(timeline_sha256=sha(file.read_bytes()),time_step=t['time_step'],data_patch_steps=t['time_step']*len(data),
            protected_idle_patch_steps=sum(len(d['protected_idle_steps']) for d in t['data_lifetimes']),allocated_union_tile_steps=occupied,
            reserved_lease_tile_steps=sum((r['end']-r['start'])*len(r['tiles']) for r in t['reservations']),action_counts=t['action_counts'],
            complete_cnot_contact_bends=cx_bends,complete_magic_contact_bends=t_bends,focus_source_events=focus,
            bend_policy='Include data contacts and recorded path;geometric diagnostic only,not data patch rotation or added duration')
    return dict(code_sha256=sha(Path(__file__).read_bytes()),input_summary_sha256=sha((OUT/'summary.json').read_bytes()),
        scope='Post-hoc observed full-policy contrast,not isolated single-decision counterfactual or optimization oracle',methods=result,
        common_state_first_divergence=summary['first_divergence'],
        research_execution_accounting=dict(successful_design_routes=8,stopped_v1_unit_controls=2,total_new_routes=10,
            completed_TA_compiles=6,new_mapping_calls=0,new_physical_compiles=0,new_shots=0),
        new_candidate_paths_generated=0,new_routes_during_this_reader=0,mu=0)


if __name__=='__main__':
    result=evaluate();file=OUT/'reader_v2/mechanism.json'
    if file.exists():assert binary(result)==file.read_bytes();print('PASS fixed-pair geometry/wait/source-event diagnostics')
    else:save(file,result);print('Saved fixed-pair posthoc diagnostics')
