"""Read-only complete-source, budget and local-pool comparison certificate."""
import copy,gzip,importlib.util,json,statistics,sys,time
from pathlib import Path
OUT=Path(__file__).resolve().parents[1];ROOT=OUT.parents[1]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(OUT))
from run import frozen,PRIOR,SOURCE,METHODS,state,load_helper
from native_trace import sha,load_router
from run_native_identity_move import binary,save
from ta_cost.model import TileClock
from ta_cost.verify import verify as verify_clock
from lowering import lower,logical_certificate


def one(p,method,repeat):
    folder=OUT/method/f'repeat_{repeat}';c=p['case'];program=c['program']
    budget=json.loads((folder/'budget.json').read_text());complete=json.loads((folder/'complete.json').read_text())
    assert budget['accepted'] and complete['within_cpu_limit'] and budget['limit_cpu_seconds']==p['cpu_limit_seconds']
    assert 0<=budget['consumed_cpu_seconds']<=p['cpu_limit_seconds']
    assert complete['compile_cpu_seconds']==budget['consumed_cpu_seconds']
    timeline=json.loads((folder/'timeline.json').read_text());native=json.loads((folder/'native.json').read_text())
    if method=='criticality':assert (folder/'timeline.json').read_bytes()==(PRIOR/'timeline.json').read_bytes()
    q=json.loads((folder/'qualification.json').read_text());text,meta=lower(SOURCE)
    assert text==(PRIOR/'lowered.qasm').read_text()
    assert verify_clock(program,c['architecture'],c['mapping'],timeline)==q['clock']
    logical,_=logical_certificate(SOURCE,PRIOR/'lowered.qasm',program,timeline,meta)
    assert binary(logical)==binary(q['logical'])
    router=load_router(ROOT.parent/'external/wisq',f'reward_reader_{method}_{repeat}')
    def forbidden(*a,**kw):raise AssertionError('No new path/search/driver in record reader')
    for name in ['route_gate','try_order','best_realizable_set_found','sim_anneal_route']:setattr(router,name,forbidden)
    crit=router.build_crit_dict_fast(program['routing_gates']);clock=TileClock(program,c['architecture'],c['mapping'],router)
    preps={};rotations={}
    for e in timeline['events']:
        if e['action']=='prepare_magic':preps.setdefault(e['start'],[]).append(e)
        if e['action']=='rotate':rotations.setdefault(e['start'],[]).append(e)
        if e['action']=='move' and e.get('source_id') is None:raise ValueError('Unqualified standalone Move reader')
    done=set()
    def settle():
        clock.settle();clock.local()
        if clock.now in done:return
        done.add(clock.now)
        for e in preps.get(clock.now,[]):clock.prepare(e['factory'])
        for e in rotations.get(clock.now,[]):
            q=e['qubits'][0];clock.rotate(q,next(t for t in e['tiles'] if t!=clock.mapping[q]))
    pool=json.loads(gzip.decompress((folder/'pool.json.gz').read_bytes()));trials=0;candidates=0
    assert len(pool)==len(native['steps'])==len(timeline['fronts'])
    for row,step,front in zip(pool,native['steps'],timeline['fronts']):
        while clock.now<row['time_step']:settle();clock.commit()
        settle()
        assert state(clock,{i:program['routing_gates'][i] for i in row['remaining_ids']})==row['state']
        assert sha(binary(row['state']))==row['state_sha256']
        assert list(front['feasible'])==row['ready_native_ids'] and row['reward']==method
        unique=[];seen=set()
        for r in row['raw_trials']:
            trials+=1;key=json.dumps(r['step'])
            if r['step'] and key not in seen:
                seen.add(key);unique.append(dict(step=r['step'],criticality=sum(crit[x[0]] for x in r['step']),gates_routed=len(r['step'])))
        assert unique==row['candidates'] and sha(binary([r['step'] for r in unique]))==row['pool_sha256']
        assert max(unique,key=lambda r:r[method])['step']==row['selected']==step
        for r in unique:
            branch=copy.deepcopy(clock,{id(router):router});branch.launch(r['step']);candidates+=1
        clock.launch(step);clock.commit()
    clock.finish();assert json.loads(json.dumps(clock.record()))=={**timeline,'fronts':[],'scmr_native_launch_fronts':0}
    return dict(method=method,repeat=repeat,time_step=timeline['time_step'],timeline_sha256=sha((folder/'timeline.json').read_bytes()),
        compile_cpu_seconds=budget['consumed_cpu_seconds'],compile_wall_seconds=budget['wall_seconds'],
        native_orders=trials,saved_candidates=candidates,native_path_calls=native['counters']['gate_route_calls'],model_probe_calls=native['probe_calls']),pool


def evaluate():
    p=frozen();rows=[];first={};schedules={}
    for method in METHODS:
        for repeat in range(p['repeats']):
            row,pool=one(p,method,repeat);rows.append(row)
            if repeat==0:first[method]=pool
            if method in schedules:assert schedules[method]==row['timeline_sha256']
            else:schedules[method]=row['timeline_sha256']
    a,b=(first[m] for m in METHODS);common=[];divergence=None
    for i,(x,y) in enumerate(zip(a,b)):
        if x['state_sha256']!=y['state_sha256']:break
        assert x['pool_sha256']==y['pool_sha256'] and x['raw_trials']==y['raw_trials']
        common.append(dict(front=i,time_step=x['time_step'],state_sha256=x['state_sha256'],pool_sha256=x['pool_sha256']))
        if x['selected']!=y['selected']:
            divergence=dict(front=i,time_step=x['time_step'],state_sha256=x['state_sha256'],pool_sha256=x['pool_sha256'],
                criticality_selected=x['selected'],gate_count_selected=y['selected'],candidates=x['candidates']);break
    aggregate={}
    for method in METHODS:
        r=[row for row in rows if row['method']==method]
        aggregate[method]=dict(time_step=r[0]['time_step'],compile_cpu_median_seconds=statistics.median(x['compile_cpu_seconds'] for x in r),
            compile_wall_median_seconds=statistics.median(x['compile_wall_seconds'] for x in r),
            compile_cpu_range_seconds=[min(x['compile_cpu_seconds'] for x in r),max(x['compile_cpu_seconds'] for x in r)],
            compile_wall_range_seconds=[min(x['compile_wall_seconds'] for x in r),max(x['compile_wall_seconds'] for x in r)],
            actual_orders=r[0]['native_orders'],actual_path_calls=r[0]['native_path_calls'],model_probe_calls=r[0]['model_probe_calls'])
    delta=aggregate[METHODS[1]]['time_step']-aggregate[METHODS[0]]['time_step']
    graph_reader=load_helper('results/ta_event_graph_2026-12-11/run.py','reward_graph_reader')
    graphs={}
    for method in METHODS:
        folder=OUT/method/'repeat_0';c=p['case']
        case=dict(name='reward_'+method,program=c['program'],architecture=c['architecture'],mapping=c['mapping'],
            timeline=json.loads((folder/'timeline.json').read_text()),steps=json.loads((folder/'native.json').read_text())['steps'])
        supply,_=graph_reader.replay(case);graphs[method]=dict(supply_trace=supply,event_graph=graph_reader.event_graph(case,supply))
    return dict(status='complete',methods=aggregate,repeat_records=rows,same_cpu_acceptance_limit_seconds=p['cpu_limit_seconds'],
        accepted_compiles=len(rows),cpu_limits_bound=False,matched_consumed_cpu=False,full_source_pair_count=1,timing_repeats=p['repeats'],
        one_source_win_tie_loss=dict(gate_count_wins=int(delta<0),ties=int(delta==0),gate_count_losses=int(delta>0)),
        gate_count_minus_criticality_TA_steps=delta,common_state_pool_checks=common,first_divergence=divergence,
        criticality_matches_uncapped_reference=True,source_coverage='Same full24original->56events/6wires/6outputs; no new family coverage',
        physical_T_qualified=False,decoded_error_qualified=False,new_routes=8,new_mapping_calls=0,new_physical_compiles=0,new_shots=0,
        noise=None,decoder=None,counts=None,ci=None,noisy_sha256=None,dem_sha256=None,mu=0,
        scope='Native built-in reward controls under identical CPU ceilings,not equal consumed CPU/global pools or completed full original-method comparison'),graphs


def main(write=False):
    if (OUT/'SNAPSHOT.json').exists():
        for path,h in json.loads((OUT/'SNAPSHOT.json').read_text())['sha256'].items():assert sha((ROOT/path).read_bytes())==h,path
    start=time.perf_counter();summary,graphs=evaluate();seconds=time.perf_counter()-start
    if write:
        if (OUT/'summary.json').exists():raise FileExistsError('Preserve frozen comparison')
        save(OUT/'summary.json',summary);save(OUT/'event_graphs.json',graphs);save(OUT/'reader_timing.json',dict(read_only_validation_wall_seconds=seconds))
    else:
        assert binary(summary)==(OUT/'summary.json').read_bytes();assert binary(graphs)==(OUT/'event_graphs.json').read_bytes()
    print('PASS',len(summary['repeat_records']),'complete56event schedules,64x64source/64outputeffects;',sum(r['saved_candidates'] for r in summary['repeat_records']),'saved candidate checks;CPU checks and event-DAG',flush=True)
    print('TA steps', {k:v['time_step'] for k,v in summary['methods'].items()},'delta',summary['gate_count_minus_criticality_TA_steps'],
        'first divergence',summary['first_divergence']['time_step'] if summary['first_divergence'] else None,'0newroute/compile/shots',flush=True)


if __name__=='__main__':main('--write' in sys.argv)
