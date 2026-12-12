"""Frozen original-native reward comparison under equal CPU acceptance ceilings."""
import argparse,gzip,hashlib,importlib.util,json,os,statistics,subprocess,sys,time,traceback
from contextlib import contextmanager
from datetime import datetime,timezone
from pathlib import Path
OUT=Path(__file__).resolve().parent;ROOT=OUT.parents[1];PRIOR=ROOT/'results/ta_ccx_2026-12-13'
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(OUT));sys.path.append(str(PRIOR))
from cpu_budget import CPUBudget,CPUExceeded
from native_trace import sha,prepare_worktree,load_router,ROUTER
from run_native_identity_move import binary,save
from run_native_trace import cases,route as default_route
from run_original_objective import complete_source
from ta_cost.model import TileClock,PROFILE,admit
from ta_cost.run import environment,code_hashes
from saturation import routing_hooks
from lowering import lower,logical_certificate
from ta_cost.verify import verify as verify_clock

WORK=ROOT.parent/'external/wisq-native-reward-cpu-2026-12-13-v2'
UPSTREAM=ROOT.parent/'external/wisq';SOURCE=ROOT/'benchmarks/public_2026-11-02/qasmbench/simon_n6.qasm'
METHODS=('criticality','gates_routed');ORDER=[list(METHODS),list(reversed(METHODS)),list(METHODS)]
CPU_LIMIT=1.;REPEATS=3


def load_helper(path,name):
    spec=importlib.util.spec_from_file_location(name,ROOT/path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m


def hashes():
    files={*code_hashes(),*[p.name for p in ROOT.glob('*.py')],*[str(p.relative_to(ROOT)) for p in OUT.glob('*.py')],
        'tests/test_native_cpu_reward.py','patches/wisq-native-trace-v1.patch','patches/wisq-native-ta-cost-v1.patch'}
    return {p:sha((ROOT/p).read_bytes()) for p in sorted(files)}


def state(clock,remaining):
    value=dict(now=clock.now,remaining_ids=list(remaining),positions=sorted(clock.mapping.items()),orientations=sorted(clock.orientation.items()),
        factories=clock.factories,pending=clock.pending,done=sorted(clock.done),started=sorted(clock.started),
        source_end_times={str(k):v['end'] for k,v in sorted(clock.source_events.items())},
        future_leases=[r for r in clock.reservations if r['end']>clock.now])
    return json.loads(json.dumps(value))


@contextmanager
def observe(router,clock,reward_name):
    original_best,original_try=router.best_realizable_set_found,router.try_order
    active=None;rows=[]
    timing=dict(scorer_inclusive_seconds=0.,scorer_calls=0,pool_observer_seconds=0.)
    def timed(fn):
        def score(*args):
            start=time.perf_counter()
            try:return fn(*args)
            finally:timing['scorer_calls']+=1;timing['scorer_inclusive_seconds']+=time.perf_counter()-start
        return score
    # The native API's method name is criticality_fast, not its reward string.
    def trial(*args,**kwargs):
        result=original_try(*args,**kwargs);start=time.perf_counter()
        if active is not None:active.append(dict(order=list(args[0]),step=json.loads(json.dumps(result))))
        timing['pool_observer_seconds']+=time.perf_counter()-start
        return result
    def select(*args,**kwargs):
        nonlocal active
        start=time.perf_counter();starting=state(clock,args[0]);active=[]
        timing['pool_observer_seconds']+=time.perf_counter()-start
        try:selected,tried=original_best(*args,**kwargs);raw=active
        finally:active=None
        start=time.perf_counter();crit=kwargs['crit_dict'];unique=[];seen=set()
        for r in raw:
            key=json.dumps(r['step'])
            if r['step'] and key not in seen:
                seen.add(key);unique.append(dict(step=r['step'],criticality=sum(crit[x[0]] for x in r['step']),gates_routed=len(r['step'])))
        chosen=json.loads(json.dumps(selected))
        if not unique or max(unique,key=lambda r:r[reward_name])['step']!=chosen:raise ValueError('Literal native reward winner differs')
        rows.append(dict(state=starting,state_sha256=sha(binary(starting)),time_step=clock.now,remaining_ids=list(args[0]),
            ready_native_ids=list(args[1]),raw_trials=raw,candidates=unique,selected=chosen,reward=reward_name,
            pool_sha256=sha(binary([r['step'] for r in unique])),orders_tried=tried))
        timing['pool_observer_seconds']+=time.perf_counter()-start
        return selected,tried
    # Keep literal native functions and select the original reward_name argument.
    critical=router.criticality_fast;gate_count=router.gates_routed
    router.criticality_fast,router.gates_routed=timed(critical),timed(gate_count)
    router.try_order,router.best_realizable_set_found=trial,select
    try:yield rows,timing
    finally:
        router.criticality_fast,router.gates_routed=critical,gate_count
        router.try_order,router.best_realizable_set_found=original_try,original_best


def prepare():
    if (OUT/'protocol.json').exists():raise FileExistsError('Preserve frozen protocol')
    old=load_helper('results/ta_ccx_2026-12-13/run.py','cpu_prior_ccx');previous=old.frozen()
    env=environment();case=json.loads((PRIOR/'input.json').read_text())
    prepare_worktree(UPSTREAM,WORK);subprocess.run(['git','-C',str(WORK),'apply',str(ROOT/'patches/wisq-native-ta-cost-v1.patch')],check=True)
    (OUT/'native.diff').write_bytes(subprocess.check_output(['git','-C',str(WORK),'diff','--',ROUTER]))
    save(OUT/'protocol.json',dict(id='literal_native_reward_cpu_ceiling_v1',prepared_utc=datetime.now(timezone.utc).isoformat(),
        base_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),environment=env,code_sha256=hashes(),
        source_sha256=sha(SOURCE.read_bytes()),source_revision=previous['source_revision'],case=case,
        previous_file_sha256={name:sha((PRIOR/name).read_bytes()) for name in ['protocol.json','input.json','lowered.qasm','macro_map.json','timeline.json','native.json','patched_off.json','SNAPSHOT.json']},
        methods=list(METHODS),method_order=ORDER,repeats=REPEATS,routing_seed=1,cpu_limit_seconds=CPU_LIMIT,
        native_parameters=dict(temperature=10,cooling_rate=.1,termination_temp=.1,order_fraction=1,initial_order='random',take_first_ms=False,wall_timeout_seconds=300),
        stop=dict(model_steps=10000,no_retry=True,accept_only_complete_and_cpu_within_limit=True,never_publish_partial_makespan=True),
        native_revision=previous['native_revision'],patched_router_sha256=sha((WORK/ROUTER).read_bytes()),
        resources=previous['resources'],time_profile=PROFILE,
        unbounded_reference=dict(path='results/ta_ccx_2026-12-13/timeline.json',time_step=138,reused_not_retimed=True,extra_resource_cap=None),
        fairness='Identical one-CPU-second acceptance ceilings and native parameters,not equal consumed CPU. Original literal reward controls; global pools can diverge. Common-state local pools must match;all actual trials retained.',
        budget_implementation='ITIMER_PROF + per-path/order/front/commit process_time checkpoints + final process_time acceptance check. Signal delivery may overrun,therefore incomplete/overbudget output cannot count as complete. Warm imports before budget; full frontend/clock/driver/record inside.',
        timing='Three serial warm runs per reward,alternating order;one source pair,not three independent workloads. Mapping/setup/control/qualification/I/O excluded and separately logged. Scorer/model nested timing not summed twice.',
        scope='Required native gate-count vs native criticality control on complete CCX TA source,not new algorithm,One48/Two48/Author+Two or full original-method gate completion.',
        development='Seen Simon/QASMBench development only;no heldout access',new_mapping_calls=0,planned_new_routes=8,
        physical_T_qualified=False,physical_compiles=0,new_shots=0,noise=None,decoder=None,mu=0))
    save(OUT/'freeze.json',dict(protocol_sha256=sha((OUT/'protocol.json').read_bytes())))


def frozen():
    p=json.loads((OUT/'protocol.json').read_text());assert sha((OUT/'protocol.json').read_bytes())==json.loads((OUT/'freeze.json').read_text())['protocol_sha256']
    assert p['environment']==environment() and p['code_sha256']==hashes() and p['time_profile']==PROFILE
    assert p['source_sha256']==sha(SOURCE.read_bytes())
    for name,h in p['previous_file_sha256'].items():assert sha((PRIOR/name).read_bytes())==h,name
    return p


def run_one(p,router,method,repeat):
    folder=OUT/method/f'repeat_{repeat}';folder.mkdir(parents=True,exist_ok=False)
    guard=CPUBudget(p['cpu_limit_seconds']);clock=None
    try:
        with guard:
            start=time.perf_counter();text,meta=lower(SOURCE)
            assert text==(PRIOR/'lowered.qasm').read_text()
            program=complete_source(PRIOR/'lowered.qasm');admit(program);frontend=time.perf_counter()-start
            c=p['case'];clock=TileClock(program,c['architecture'],c['mapping'],router,p['stop']['model_steps']);trace=[]
            with routing_hooks(router,'original',1) as counters:
                with observe(router,clock,method) as (pool,times):
                    with guard.checkpoints(router,clock):
                        began=time.perf_counter()
                        steps,orders,interrupted=router.sim_anneal_route(program['routing_gates'],c['architecture'],c['mapping'],10,.1,.1,1,300,'random',method,False,
                            trace=trace,tile_clock=clock)
                        driver=time.perf_counter()-began
            if interrupted:raise RuntimeError('Native wall timeout:reject incomplete result')
            timeline=clock.record()
        timing=dict(compile_wall_seconds=guard.elapsed_wall,compile_cpu_seconds=guard.elapsed_cpu,frontend_seconds=frontend,
            native_driver_inclusive_seconds=driver,time_model_lowering_seconds=clock.seconds,
            native_search_inclusive_seconds=driver-clock.seconds,**times,calibration_seconds=0,physical_compile_seconds=0,monte_carlo_seconds=0,decode_seconds=0)
        save(folder/'budget.json',guard.record());save(folder/'timing.json',timing);save(folder/'timeline.json',timeline)
        save(folder/'native.json',dict(steps=steps,orders_tried=orders,observed=trace,counters=counters,probe_calls=clock.probe_calls))
        (folder/'pool.json.gz').write_bytes(gzip.compress(binary(pool),mtime=0))
        qualification_start=time.perf_counter()
        checked=verify_clock(program,c['architecture'],c['mapping'],timeline)
        cert,_=logical_certificate(SOURCE,PRIOR/'lowered.qasm',program,timeline,meta)
        save(folder/'qualification.json',dict(clock=checked,logical=cert,qualification_wall_seconds=time.perf_counter()-qualification_start))
        if method=='criticality' and binary(timeline)!=(PRIOR/'timeline.json').read_bytes():raise ValueError('Budget/observer changed uncapped native baseline')
        save(folder/'complete.json',dict(status='complete',time_step=clock.now,timeline_sha256=sha((folder/'timeline.json').read_bytes()),
            compile_wall_seconds=guard.elapsed_wall,compile_cpu_seconds=guard.elapsed_cpu,within_cpu_limit=guard.accepted,
            method=method,repeat=repeat,new_shots=0,mu=0))
        print(method,repeat,clock.now,'TA steps',guard.elapsed_cpu,'CPU seconds',flush=True)
    except BaseException:
        value=dict(status='stopped',traceback=traceback.format_exc(),budget=guard.record(),complete_makespan=None)
        if clock is not None:value.update(clock_time=clock.now,events=clock.events,reservations=clock.reservations,source_events=clock.source_events)
        save(folder/'stopped.json',value);raise


def execute():
    p=frozen()
    if (OUT/'journal.jsonl').exists():raise FileExistsError('Preserve started run')
    original=load_router(UPSTREAM,'reward_cpu_original');router=load_router(WORK,'reward_cpu_patched')
    assert sha((WORK/ROUTER).read_bytes())==p['patched_router_sha256']
    log=(OUT/'journal.jsonl').open('x')
    def event(**kw):log.write(json.dumps(dict(utc=datetime.now(timezone.utc).isoformat(),**kw))+'\n');log.flush();os.fsync(log.fileno())
    try:
        legacy=next(c for c in cases() if c['id']=='3_17_13_square_sparse')
        r=default_route(original,legacy,1,False);save(OUT/'legacy_control.json',r);assert r['schedule_sha256']==legacy['reference']['1'];event(stage='legacy_control',status='complete')
        r=default_route(router,p['case'],1,False);save(OUT/'default_off.json',r)
        previous=json.loads((PRIOR/'patched_off.json').read_text())
        for key in ['steps','orders_tried','order_evaluations','gate_route_calls','rng_final_sha256']:
            assert json.loads(json.dumps(previous[key]))==json.loads(json.dumps(r[key])),key
        event(stage='default_off',status='complete')
        # Shared untimed admission warms the pinned gate-definition cache once.
        lower(SOURCE)
        for repeat,order in enumerate(p['method_order']):
            for method in order:
                event(stage=method,repeat=repeat,status='start');run_one(p,router,method,repeat);event(stage=method,repeat=repeat,status='complete')
    finally:log.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser(__doc__);parser.add_argument('action',choices=['prepare','run']);args=parser.parse_args()
    {'prepare':prepare,'run':execute}[args.action]()
