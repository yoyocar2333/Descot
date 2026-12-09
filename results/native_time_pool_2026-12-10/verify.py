"""Read-only replay: no path search, mapping, compilation or sampling."""
import importlib.util
import json
from pathlib import Path
import sys

OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[1]
sys.path.insert(0,str(ROOT))
from native_trace import sha, load_router
from ta_cost.model import TileClock
from ta_cost.verify import verify as verify_clock


def geometry_metrics(architecture,mapping,timeline):
    data=set(dict(mapping).values());factories=set(architecture['magic_states'])
    tile_steps=0
    for tick in range(timeline['time_step']):
        occupied=data|factories
        for lease in timeline['reservations']:
            if lease['start']<=tick<lease['end']:occupied=occupied|set(lease['tiles'])
        tile_steps+=len(occupied)
    w=architecture['width'];cx_bends=0;t_bends=0;cx_faces=0
    for event in timeline['events']:
        if event['action'] not in {'cx','t','tdg'}:continue
        path=event['native_path'];sid=event['source_id']
        op=timeline['complete_source_events'][sid]
        full=[dict(mapping)[op['qubits'][0]],*path]
        if event['action']=='cx':full.append(dict(mapping)[op['qubits'][1]])
        axes=[int(a//w!=b//w) for a,b in zip(full,full[1:])]
        bends=sum(a!=b for a,b in zip(axes,axes[1:]))
        if event['action']=='cx':cx_bends+=bends;cx_faces+=len(path)
        else:t_bends+=bends
    return dict(allocated_tile_steps=tile_steps,
        reserved_lease_tile_steps=sum((r['end']-r['start'])*len(r['tiles']) for r in timeline['reservations']),
        complete_cnot_contact_bends=cx_bends,complete_magic_contact_bends=t_bends,
        cnot_path_faces_sum=cx_faces,action_counts=timeline['action_counts'],
        footprint_policy='Per-step union of all16 live data,all20 reserved factory sites and all intermediate leases; no double-counting',
        bend_policy='Complete data-to-path contacts included; bends are not data rotation or an extra reward/time cost')


def main():
    snapshot=OUT/'SNAPSHOT.json'
    if snapshot.exists():
        for path,h in json.loads(snapshot.read_text())['sha256'].items():
            if sha((ROOT/path).read_bytes())!=h:raise ValueError('Changed delivery artifact:'+path)
    spec=importlib.util.spec_from_file_location('native_pool_frozen',OUT/'run.py')
    reader=importlib.util.module_from_spec(spec);spec.loader.exec_module(reader)
    p=reader.frozen()
    reader.environment()
    inputs=json.loads((OUT/'input.json').read_text())
    if sha((OUT/'input.json').read_bytes())!=json.loads((OUT/'mapping_freeze.json').read_text())['input_sha256']:
        raise ValueError('Frozen full16 mapping changed')
    program=inputs['program'];arch=inputs['architecture'];mapping=inputs['mapping']
    if reader.complete_source(reader.SOURCE)!=program or program!=p['program']:
        raise ValueError('Saved program differs from complete source')
    router=load_router(ROOT.parent/'external/wisq','native_pool_replay')
    crit=router.build_crit_dict_fast(program['routing_gates'])
    outputs=[];all_pools={}
    for mode in reader.METHODS:
        directory=OUT/mode
        timeline=json.loads((directory/'timeline.json').read_text())
        pools=json.loads((directory/'pool.json').read_text());all_pools[mode]=pools
        native=json.loads((directory/'native.json').read_text())
        if len(pools)!=len(native['steps']) or len(pools)!=len(timeline['fronts']):
            raise ValueError('Missing source/native front')
        validation=verify_clock(program,arch,mapping,timeline)
        logical=reader.logical_check(program,timeline)
        if logical!=json.loads((directory/'verification.json').read_text())['logical']:
            raise ValueError('Full unitary factorization check changed')
        clock=TileClock(program,arch,mapping,router)
        preps={};rotations={}
        for e in timeline['events']:
            if e['action']=='prepare_magic':preps.setdefault(e['start'],[]).append(e)
            if e['action']=='rotate':rotations.setdefault(e['start'],[]).append(e)
        processed=set()
        def settle_local():
            clock.settle();clock.local()
            if clock.now in processed:return
            processed.add(clock.now)
            for e in preps.get(clock.now,[]):clock.prepare(e['factory'])
            for e in rotations.get(clock.now,[]):
                q=e['qubits'][0];helper=next(t for t in e['tiles'] if t!=clock.mapping[q]);clock.rotate(q,helper)
        trial_count=0
        for front, step, state in zip(pools,native['steps'],timeline['fronts']):
            while clock.now<front['time_step']:
                settle_local();clock.commit()
            settle_local()
            if clock.now!=front['time_step'] or list(state['feasible'])!=front['ready_native_ids']:
                raise ValueError('Native frontier/time changed')
            candidates=front['candidates'];expected=[];seen=set()
            for row in front['raw_trials']:
                key=json.dumps(row['step']);trial_count+=1
                if row['step'] and key not in seen:seen.add(key);expected.append(row['step'])
            if expected!=[row['step'] for row in candidates]:
                raise ValueError('Candidate removed or newly generated')
            if sha(json.dumps(expected).encode())!=front['candidate_pool_sha256']:
                raise ValueError('Pool hash changed')
            for row in candidates:
                if row['r1']!=sum(crit[route[0]] for route in row['step']):
                    raise ValueError('Original criticality changed')
                if row['bound']!=reader.projected_bound(clock,row['step'],front['ready_native_ids']):
                    raise ValueError('Conditional source-DAG bound changed')
            native_index=max(range(len(candidates)),key=lambda i:candidates[i]['r1'])
            if native_index!=front['native_selected_index']:
                raise ValueError('Original strict criticality winner changed')
            chosen=reader.rank_candidates(candidates,native_index)
            if chosen!=front['time_selected_index']:raise ValueError('Time ranking changed')
            selected=native_index if mode=='native' else chosen
            if selected!=front['actual_selected_index'] or candidates[selected]['step']!=step:
                raise ValueError('Actual winner absent from saved full pool')
            clock.launch(step);clock.commit()
        clock.finish()
        if reader.normalized(clock.record())!={**timeline,'fronts':[],'scmr_native_launch_fronts':0}:
            raise ValueError('Complete event/lease/lifetime replay differs')
        outputs.append(dict(method=mode,time_step=clock.now,complete_source_operations=len(program['operations']),
            data_qubits_live=len(timeline['data_lifetimes']),spectator_qubits=logical['spectator_qubits'],
            active_unitary_max_error=logical['max_error'],native_trials_replayed=trial_count,
            selector_disagreements=sum(f['native_selected_index']!=f['time_selected_index'] for f in pools),clock=validation,
            geometry=geometry_metrics(arch,mapping,timeline)))
    witness=None
    a,b=all_pools['native'],all_pools['time_bound']
    for index,(x,y) in enumerate(zip(a,b)):
        if x['candidate_pool_sha256']!=y['candidate_pool_sha256']:
            if witness is None:raise ValueError('Pools differ before first selection disagreement')
            break
        if x['actual_selected_index']!=y['actual_selected_index']:
            witness=dict(front_index=index,time_step=x['time_step'],candidate_pool_sha256=x['candidate_pool_sha256'],
                original=x['candidates'][x['actual_selected_index']],time_selected=y['candidates'][y['actual_selected_index']])
            break
    print(json.dumps(dict(snapshot_checked=snapshot.exists(),cases=outputs,first_same_pool_witness=witness,
        new_routes=0,route_gate_calls=0,mapping_runs=0,physical_compiles=0,new_shots=0,mu=0),indent=2))


if __name__=='__main__':main()
