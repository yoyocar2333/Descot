"""Record-only replay of complete CCX composition/native paths/TA lifetime."""
import copy,gzip,json,sys
from pathlib import Path
OUT=Path(__file__).resolve().parent;ROOT=OUT.parents[1]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(OUT))
import numpy as np
from run import frozen,SOURCE,normalized,bound
from lowering import lower,logical_certificate
from native_trace import load_router,sha
from ta_cost.model import TileClock
from ta_cost.verify import verify as verify_clock
from run_native_identity_move import binary


def verify():
    if (OUT/'SNAPSHOT.json').exists():
        for path,h in json.loads((OUT/'SNAPSHOT.json').read_text())['sha256'].items():assert sha((ROOT/path).read_bytes())==h,path
    p=frozen();case=json.loads((OUT/'input.json').read_text());program=case['program']
    assert program==p['program']
    assert sha((OUT/'input.json').read_bytes())==json.loads((OUT/'mapping_freeze.json').read_text())['input_sha256']
    text,meta=lower(SOURCE)
    assert text==(OUT/'lowered.qasm').read_text() and binary(meta)==(OUT/'macro_map.json').read_bytes()
    timeline=json.loads((OUT/'timeline.json').read_text());native=json.loads((OUT/'native.json').read_text())
    checked=verify_clock(program,p['architecture'],case['mapping'],timeline)
    assert checked==json.loads((OUT/'verification.json').read_text())
    cert,matrices=logical_certificate(SOURCE,OUT/'lowered.qasm',program,timeline,meta)
    assert binary(cert)==(OUT/'logical_certificate.json').read_bytes()
    stored=np.load(OUT/'logical_operators.npz')
    for name,matrix in matrices.items():assert np.array_equal(stored[name],matrix)
    before=json.loads((OUT/'original_unit.json').read_text());off=json.loads((OUT/'patched_off.json').read_text())
    for key in ['steps','orders_tried','rng_final_sha256','order_evaluations','gate_route_calls','score_calls']:assert before[key]==off[key]
    router=load_router(ROOT.parent/'external/wisq','ccx_record_reader')
    def forbidden(*args,**kw):raise AssertionError('No new path/search/driver calls during replay')
    for name in ['route_gate','try_order','best_realizable_set_found','sim_anneal_route']:setattr(router,name,forbidden)
    crit=router.build_crit_dict_fast(program['routing_gates'])
    clock=TileClock(program,p['architecture'],case['mapping'],router)
    preps={};rotations={}
    for event in timeline['events']:
        if event['action']=='prepare_magic':preps.setdefault(event['start'],[]).append(event)
        if event['action']=='rotate':rotations.setdefault(event['start'],[]).append(event)
        if event['action']=='move' and event.get('source_id') is None:raise ValueError('Standalone data Move requires a separate replay adapter')
    processed=set()
    def settle():
        clock.settle();clock.local()
        if clock.now in processed:return
        processed.add(clock.now)
        for e in preps.get(clock.now,[]):clock.prepare(e['factory'])
        for e in rotations.get(clock.now,[]):
            q=e['qubits'][0];helper=next(t for t in e['tiles'] if t!=clock.mapping[q]);clock.rotate(q,helper)
    pools=json.loads(gzip.decompress((OUT/'pool.json.gz').read_bytes()))
    assert len(pools)==len(native['steps'])==len(timeline['fronts'])
    trial_count=0;candidate_count=0
    for row,step,front in zip(pools,native['steps'],timeline['fronts']):
        while clock.now<row['time_step']:settle();clock.commit()
        settle();assert clock.now==row['time_step'] and list(front['feasible'])==row['ready_native_ids']
        unique=[];seen=set()
        for trial in row['raw_trials']:
            trial_count+=1;key=json.dumps(trial['step'])
            if trial['step'] and key not in seen:
                seen.add(key);unique.append(dict(step=trial['step'],r1=sum(crit[item[0]] for item in trial['step'])))
        assert unique==row['candidates'] and sha(binary(unique))==row['pool_sha256']
        assert max(unique,key=lambda c:c['r1'])['step']==step==row['selected']
        for candidate in unique:
            branch=copy.deepcopy(clock,{id(router):router});branch.launch(candidate['step']);candidate_count+=1
        clock.launch(step);clock.commit()
    clock.finish()
    assert normalized(clock.record())=={**timeline,'fronts':[],'scmr_native_launch_fronts':0}
    summary=json.loads((OUT/'summary.json').read_text())
    assert summary['time_step']==timeline['time_step'] and summary['source_DAG_bound']==bound(program)
    print('PASS complete',cert['original_operations'],'->',cert['lowered_operations'],'ops;64x64 arbitrary-input operator/64joint effects/6outputs;macro DAG and q5spectator',flush=True)
    print('PASS full TA events/leases/XZ/lifetimes;',trial_count,'actual tried orders,',candidate_count,'saved candidates replayed;0new mapping/routes/compiles/shots',flush=True)


if __name__=='__main__':verify()
