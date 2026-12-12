"""Freeze and execute one complete public CCX source on native TA-cost DASCOT."""
import argparse
from contextlib import contextmanager
from datetime import datetime,timezone
import gzip,io,json,os,random,subprocess,sys,time,traceback
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
import numpy as np
from qiskit import qasm2
from core import load_core,COMMIT
from native_trace import sha,ROUTER,prepare_worktree,load_router
from run_native_trace import cases,route as original_route
from run_public_audit import inspect_qasm
from run_original_objective import complete_source
from run_native_identity_move import binary,save
from ta_cost import run as old_compiler
from ta_cost.model import TileClock,PROFILE,admit
from ta_cost.verify import verify as verify_clock
from saturation import routing_hooks
from lowering import lower,logical_certificate

OUT=Path(__file__).resolve().parent
SOURCE=ROOT/'benchmarks/public_2026-11-02/qasmbench/simon_n6.qasm'
WORK=ROOT.parent/'external/wisq-ta-ccx-2026-12-13'
UPSTREAM=ROOT.parent/'external/wisq'
PATCH=ROOT/'patches/wisq-native-ta-cost-v1.patch'


def normalized(value):return json.loads(json.dumps(value))


def hashes():
    files={*old_compiler.code_hashes(),*[p.name for p in ROOT.glob('*.py')],
        *[str(p.relative_to(ROOT)) for p in OUT.glob('*.py')],'tests/test_ccx_source.py',
        'patches/wisq-native-trace-v1.patch','patches/wisq-native-ta-cost-v1.patch'}
    return {f:sha((ROOT/f).read_bytes()) for f in sorted(files)}


def prepare():
    if (OUT/'protocol.json').exists():raise FileExistsError('Preserve frozen protocol')
    environment=old_compiler.environment();text,meta=lower(SOURCE)
    (OUT/'lowered.qasm').write_text(text);save(OUT/'macro_map.json',meta)
    program=complete_source(OUT/'lowered.qasm');admit(program)
    native=load_core(UPSTREAM);arch=native['architecture'].square_sparse_layout(program['logical_qubits'],'all_sides')
    prepare_worktree(UPSTREAM,WORK);subprocess.run(['git','-C',str(WORK),'apply',str(PATCH)],check=True)
    assert subprocess.check_output(['git','-C',str(WORK),'diff','--name-only'],text=True).splitlines()==[ROUTER]
    (OUT/'native.diff').write_bytes(subprocess.check_output(['git','-C',str(WORK),'diff','--',ROUTER]))
    save(OUT/'protocol.json',dict(id='complete_simon_ccx_native_ta_v1',base_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        prepared_utc=datetime.now(timezone.utc).isoformat(),environment=environment,code_sha256=hashes(),
        source=str(SOURCE.relative_to(ROOT)),source_sha256=sha(SOURCE.read_bytes()),source_revision='357b942396d5c2b7cbc1c229c585a6ef5ccaebac',
        lowered_sha256=sha((OUT/'lowered.qasm').read_bytes()),macro_map_sha256=sha((OUT/'macro_map.json').read_bytes()),
        native_revision=COMMIT,original_router_sha256=sha((UPSTREAM/ROUTER).read_bytes()),patched_router_sha256=sha((WORK/ROUTER).read_bytes()),
        program=program,architecture=arch,time_profile=PROFILE,
        mapping=dict(method='Original build_phased_map over ALL declared wires and exact complete lowered circuit',seed=1001,
            temperature=100,cooling_depth_scale=.1,termination_depth_scale=1,timeout_seconds=300,repetitions=1),
        routing=dict(seed=1,temperature=10,cooling_rate=.1,termination_temp=.1,order_fraction=1,timeout_seconds=300,
            initial_order='random',reward='criticality',take_first_ms=False,repetitions=1),
        stop=dict(model_steps=10000,no_retry=True,no_selector=True,no_extra_caps=True,
            rule='Preserve any stopped raw; no alternative source/layout/seed/weight. If no competition or model bound reached, stop source tuning.'),
        qualification=dict(full_source_operator=[64,64],full_original_joint_POVM_effects=64,all_outputs=6,
            tolerance=1e-12,source_macro_dependencies=True,all_declared_wire_lifetimes=True),
        resources=dict(policy='Original six-wire square_sparse all_sides board; every original factory site cold/demand driven; no added cap',
            width=arch['width'],height=arch['height'],candidate_data_sites=len(arch['alg_qubits']),declared_data=6,factory_sites=len(arch['magic_states']),
            magic_assumption='TA abstract ideal magic preparation10,neighborMove1,T/TDG1 with ideal correction/frame; not physical injection qualification'),
        execution_plan=dict(mapping_calls=1,native_routes=4,physical_compiles=0,new_shots=0),
        evidence_scope='Necessary complete public CCX-to-native model integration,not new decomposition,selector,encoded T support or measured FT makespan improvement',
        development='Already exposed QASMBench Simon family; no held-out access or independent-family success claim',
        mu=0,noise=None,decoder=None,noisy_sha256=None,dem_sha256=None))
    save(OUT/'freeze.json',dict(protocol_sha256=sha((OUT/'protocol.json').read_bytes())))


def frozen():
    p=json.loads((OUT/'protocol.json').read_text())
    assert sha((OUT/'protocol.json').read_bytes())==json.loads((OUT/'freeze.json').read_text())['protocol_sha256']
    assert old_compiler.environment()==p['environment'] and hashes()==p['code_sha256'] and PROFILE==p['time_profile']
    assert sha(SOURCE.read_bytes())==p['source_sha256']
    for file,key in [('lowered.qasm','lowered_sha256'),('macro_map.json','macro_map_sha256')]:assert sha((OUT/file).read_bytes())==p[key]
    return p


@contextmanager
def observe_pool(router,clock):
    best,trial,scorer=router.best_realizable_set_found,router.try_order,router.criticality_fast
    active=None;rows=[];timings=dict(native_r1_seconds=0.,pool_observer_seconds=0.)
    def timed_score(*args):
        began=time.perf_counter()
        try:return scorer(*args)
        finally:timings['native_r1_seconds']+=time.perf_counter()-began
    def observed_trial(*args,**kwargs):
        result=trial(*args,**kwargs);began=time.perf_counter()
        if active is not None:active.append(dict(order=list(args[0]),step=normalized(result)))
        timings['pool_observer_seconds']+=time.perf_counter()-began
        return result
    def observed_best(*args,**kwargs):
        nonlocal active
        active=[]
        try:selected,tried=best(*args,**kwargs);raw=active
        finally:active=None
        began=time.perf_counter();crit=kwargs['crit_dict'];unique=[];seen=set()
        for row in raw:
            key=json.dumps(row['step'])
            if row['step'] and key not in seen:
                seen.add(key);unique.append(dict(step=row['step'],r1=sum(crit[item[0]] for item in row['step'])))
        chosen=normalized(selected)
        if not unique or max(unique,key=lambda row:row['r1'])['step']!=chosen:raise ValueError('Original strict R1 winner mismatch')
        rows.append(dict(time_step=clock.now,ready_native_ids=list(args[1]),raw_trials=raw,candidates=unique,
            selected=chosen,orders_tried=tried,pool_sha256=sha(binary(unique))))
        timings['pool_observer_seconds']+=time.perf_counter()-began
        return selected,tried
    router.best_realizable_set_found,router.try_order,router.criticality_fast=observed_best,observed_trial,timed_score
    try:yield rows,timings
    finally:router.best_realizable_set_found,router.try_order,router.criticality_fast=best,trial,scorer


def bound(program):
    ends={}
    for op in program['operations']:ends[op['id']]=max((ends[p] for p in op['predecessors']),default=0)+PROFILE['costs'][op['name']]
    return max(ends.values(),default=0)


def run():
    p=frozen()
    if (OUT/'journal.jsonl').exists():raise FileExistsError('Preserve started raw')
    core=load_core(UPSTREAM);original=core['sarouting'];patched=load_router(WORK,'simon_ccx_native')
    assert sha((WORK/ROUTER).read_bytes())==p['patched_router_sha256']
    log=(OUT/'journal.jsonl').open('x');timing={};clock=None
    def timed(name,fn):
        def event(status,**kw):
            log.write(json.dumps(dict(utc=datetime.now(timezone.utc).isoformat(),stage=name,status=status,**kw))+'\n');log.flush();os.fsync(log.fileno())
        event('start');began=time.perf_counter()
        try:result=fn()
        except BaseException:event('failed',seconds=time.perf_counter()-began);raise
        timing[name]=time.perf_counter()-began;event('complete',seconds=timing[name]);return result
    try:
        program=p['program'];circuit=qasm2.load(OUT/'lowered.qasm');depth=circuit.depth(filter_function=lambda item:item.operation.name in ('cx','t','tdg'))
        def mapping():
            random.seed(1001);np.random.seed(1001)
            return core['phased_graph'].build_phased_map(list(range(program['logical_qubits'])),circuit,p['architecture'],100,.1/depth,1/depth,timeout=300,include_t=True)
        mapped,proxy=timed('original_mapping',mapping)
        case=dict(program=program,architecture=p['architecture'],mapping=mapped);save(OUT/'input.json',case)
        save(OUT/'mapping_freeze.json',dict(input_sha256=sha((OUT/'input.json').read_bytes()),proxy=proxy))
        legacy=next(c for c in cases() if c['id']=='3_17_13_square_sparse')
        old=timed('legacy_unit_hash',lambda:original_route(original,legacy,1,False));save(OUT/'legacy_control.json',old)
        assert old['schedule_sha256']==legacy['reference']['1']
        controls=[]
        for name,router in [('original_unit',original),('patched_off',patched)]:
            r=timed(name,lambda:original_route(router,case,1,False));save(OUT/(name+'.json'),r);controls.append(r)
        for key in ['steps','orders_tried','rng_final_sha256','order_evaluations','gate_route_calls','score_calls']:
            assert controls[0][key]==controls[1][key],key
        begin=time.perf_counter();text,meta=lower(SOURCE)
        assert text==(OUT/'lowered.qasm').read_text() and binary(meta)==(OUT/'macro_map.json').read_bytes()
        program=complete_source(OUT/'lowered.qasm');admit(program);frontend=time.perf_counter()-begin
        clock=TileClock(program,p['architecture'],mapped,patched,p['stop']['model_steps']);observed=[]
        with routing_hooks(patched,'original',1) as counts:
            with observe_pool(patched,clock) as (pool,details):
                route_begin=time.perf_counter()
                steps,orders,interrupted=patched.sim_anneal_route(program['routing_gates'],p['architecture'],mapped,10,.1,.1,1,300,'random','criticality',False,
                    trace=observed,tile_clock=clock)
                driver=time.perf_counter()-route_begin
        if interrupted:raise RuntimeError('Incomplete native clock run')
        timeline=clock.record();compile_seconds=time.perf_counter()-begin
        save(OUT/'program.json',program);save(OUT/'native.json',dict(steps=steps,observed=observed,orders_tried=orders,counters=counts,route_probe_calls=clock.probe_calls))
        save(OUT/'timeline.json',timeline);(OUT/'pool.json.gz').write_bytes(gzip.compress(binary(pool),mtime=0))
        timing.update(compile_wall_seconds=compile_seconds,frontend_seconds=frontend,native_driver_inclusive_seconds=driver,
            time_model_lowering_seconds=clock.seconds,native_search_inclusive_seconds=driver-clock.seconds,**details,
            calibration_seconds=0,physical_compile_seconds=0,monte_carlo_seconds=0,decode_seconds=0)
        save(OUT/'timing.json',timing)
        checked=timed('independent_clock_validation',lambda:verify_clock(program,p['architecture'],mapped,timeline));save(OUT/'verification.json',checked)
        certificate,matrices=timed('full_source_logical_qualification',lambda:logical_certificate(SOURCE,OUT/'lowered.qasm',program,timeline,meta))
        save(OUT/'logical_certificate.json',certificate)
        buffer=io.BytesIO();np.savez_compressed(buffer,**matrices);(OUT/'logical_operators.npz').write_bytes(buffer.getvalue())
        b=bound(program);competition=sum(len(row['candidates'])>1 for row in pool)
        save(OUT/'summary.json',dict(status='complete',original_operations=meta['original_instructions'],lowered_operations=len(program['operations']),
            original_counts=meta['original_counts'],lowered_counts=program['operation_counts'],source_ccx=2,declared_qubits=6,spectators=certificate['spectator_qubits'],
            original_outputs=6,time_step=timeline['time_step'],source_DAG_bound=b,source_DAG_gap=timeline['time_step']-b,
            compile_wall_seconds=compile_seconds,original_unit_slots=len(controls[0]['steps']),fronts=len(steps),
            observed_nontrivial_candidate_pools=competition,actual_order_trials=sum(len(row['raw_trials']) for row in pool),
            distinct_candidate_geometries=sum(len(row['candidates']) for row in pool),
            action_counts=timeline['action_counts'],new_mapping_calls=1,new_routes=4,new_physical_compiles=0,new_shots=0,mu=0,
            source_sha256=p['source_sha256'],lowered_sha256=p['lowered_sha256'],program_sha256=sha((OUT/'program.json').read_bytes()),
            plan_sha256=sha((OUT/'timeline.json').read_bytes()),time_profile_sha256=sha(binary(PROFILE)),
            protocol_sha256=sha((OUT/'protocol.json').read_bytes()),physical_ideal_sha256=None,noisy_sha256=None,dem_sha256=None,
            noise=None,decoder=None,counts=None,ci=None,physical_T_qualified=False,decoded_performance_qualified=False,
            interpretation='Complete CCX source/native TA time-model support. Logical64x64 arbitrary-input operator and64 complete-output effects checked; no FT execution or scheduling improvement claim. STOP seed/weight/layout rescues; genuine pool/time gap only identifies future comparison eligibility.'))
        save(OUT/'timing.json',timing)
        print('complete Simon',timeline['time_step'],'TAsteps',compile_seconds,'compile seconds; candidates',competition,flush=True)
    except BaseException:
        stopped=dict(traceback=traceback.format_exc())
        if clock is not None:stopped.update(time_step=clock.now,events=clock.events,reservations=clock.reservations,source_events=clock.source_events)
        save(OUT/'stopped.json',stopped);raise
    finally:log.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser(__doc__);parser.add_argument('action',choices=['prepare','run']);args=parser.parse_args()
    {'prepare':prepare,'run':run}[args.action]()
