"""Frozen native precompile-clock gate. No physical compile or sampling here.

Replay reads frozen emitted timelines independently of the estimator. Run
preserves all tested native orders and complete source; no new search policy.
"""
import argparse,ast,hashlib,importlib.metadata,json,os,platform,subprocess,sys,time,zipfile
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];OUT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from native_clock import estimate
from native_graphstate import expand_source,native_order_control
from native_trace import prepare_worktree,load_router,ROUTER
from native_port_state import unchanged_search,lower_native
from native_ft_timeline import native_geometry
from run_native_port_state import oriented_route,backend_hashes
from run_native_trace import cases,route as default_route
from qiskit import qasm2


def sha(data):return hashlib.sha256(data).hexdigest()
def binary(data):return (json.dumps(data,indent=2,sort_keys=True)+'\n').encode()
def save(name,data):(OUT/name).write_bytes(binary(data))
def read(name):return json.loads((OUT/name).read_text())


def environment():
    assert platform.python_version_tuple()[:2]==('3','12')
    packages={}
    for line in (ROOT/'requirements-lock.txt').read_text().splitlines():
        if '==' in line:
            name,version=line.split('==');assert importlib.metadata.version(name)==version;packages[name]=version
    tqec=json.loads(importlib.metadata.distribution('tqec').read_text('direct_url.json'))
    assert tqec['vcs_info']['commit_id']=='50fa2210597632a79bd266b56a5fb8d9b00747bb'
    return dict(python=platform.python_version(),packages=packages,tqec_revision=tqec['vcs_info']['commit_id'])


def calibration(profile,write=False):
    rows=[]
    for archive,group in [('native_graphstate_2026-12-07.zip','graphstate'),('native_lpn_2026-12-06.zip','lpn'),('native_port_state_2026-12-02.zip','hs4')]:
        path=ROOT/'archives'/archive
        info=read('../native_graphstate_2026-12-07/archive_info.json') if group=='graphstate' else json.loads((ROOT/'archives/manifest.json').read_text())[archive]
        assert sha(path.read_bytes())==info['sha256']
        with zipfile.ZipFile(path) as z:
            timelines=sorted(n for n in z.namelist() if n.endswith('/timeline.json'))
            for name in timelines:
                prefix=name.split('/artifacts/')[0]+'/artifacts/'
                if group=='graphstate':
                    p=json.loads(z.read(prefix+'program.json'));base=name.rsplit('/',2)[0]+'/'
                else:
                    p=json.loads(z.read(prefix+'input.json'))['program'];base=prefix
                plan=json.loads(z.read(base+'plan.json'));routes=json.loads(z.read(base+'routes.json'))
                predicted=estimate(p,plan,routes,profile);actual=json.loads(z.read(name));m=predicted['metrics']
                for a,b in [('predicted_emitted_moments','emitted_moments'),('predicted_stim_ticks','stim_ticks'),('scmr_routing_time_steps','scmr_routing_time_steps'),('h_layers','h_layers'),('template_blocks_z','template_blocks_z'),('data_patch_moments','data_patch_moments'),('protected_idle_patch_moments','protected_idle_patch_moments')]:assert m[a]==actual['metrics'][b],(archive,name,a,m[a],actual['metrics'][b])
                for pred,event in zip(predicted['events'],actual['events'],strict=True):
                    for key in ['id','name','qubits','source_ready_moment','start_moment','end_moment']:assert pred[key]==event[key],(archive,name,key)
                assert json.loads(binary([{k:r[k] for k in predicted['data_lifetimes'][0]} for r in predicted['data_lifetimes']]))==[{k:r[k] for k in predicted['data_lifetimes'][0]} for r in actual['data_lifetimes']]
                rows.append(dict(archive=archive,timeline=name,archive_sha256=info['sha256'],source_sha256=p['source_sha256'],timeline_sha256=sha(z.read(name)),predicted=m,source_DAG_bound=predicted['source_DAG_bound']))
    result=dict(status='pass',records=len(rows),rows=rows,new_compiles=0,new_routes=0,new_shots=0,scope='Independent prediction versus frozen emitted-circuit clocks/events/lifetimes,not re-running compiler or source/fault qualification')
    if write:save('calibration.json',result)
    return result


def run():
    if (OUT/'protocol.json').exists():raise FileExistsError('Keep frozen run;use replay or a new declared increment')
    profile=dict(id='native_hfirst_emitted_clock_v1',primitive_emitted_moments=dict(h=70,cx=63,x=0,barrier=0,measure=21),
        backend_revision='50fa2210597632a79bd266b56a5fb8d9b00747bb',backend_sha256=backend_hashes(),
        k=1,block_temporal_height=[2,-1],reschedule_measurements=True,spacing=3,
        scope='Empirical exact H-first/all-live clock calibrated against3 complete source domains;new6q prediction is NOT physical qualification.')
    save('profile.json',profile);calibration(profile,True)
    upstream=ROOT.parent/'external/wisq';work=ROOT.parent/'external/wisq-clock-2026-12-08'
    prepare_worktree(upstream,work)
    subprocess.run(['git','-C',str(work),'apply',str(ROOT/'patches/wisq-native-port-state-v1.patch')],check=True)
    original=(upstream/ROUTER).read_bytes();patched=(work/ROUTER).read_bytes()
    save('native_worktree.diff',{}) if False else None
    (OUT/'native_worktree.diff').write_bytes(subprocess.check_output(['git','-C',str(work),'diff']))
    files=sorted({str(p.relative_to(ROOT)) for p in ROOT.glob('*.py')}|{'results/native_time_2026-12-08/run.py','tests/test_native_clock.py','requirements-lock.txt','patches/wisq-native-port-state-v1.patch','patches/wisq-native-trace-v1.patch'})
    admission=read('admission.json')
    save('protocol.json',dict(admission_sha256=sha((OUT/'admission.json').read_bytes()),profile_sha256=sha((OUT/'profile.json').read_bytes()),
        code_sha256={f:sha((ROOT/f).read_bytes()) for f in files},environment=environment(),backend_sha256=backend_hashes(),
        upstream_revision='97c12a5e22cf16e37288c60a0a5735c58c6fe8ca',original_router_sha256=sha(original),patched_router_sha256=sha(patched),unchanged_native_function_asts=unchanged_search(original,patched),
        generator_sha256=sha((ROOT/admission['source_generator']).read_bytes()),held_out_policy_sha256=sha((ROOT/'benchmarks/POST_REPORT_FAMILY_SPLIT_2026-11-18.json').read_bytes()),
        native_route_budget='One existing default-hash route plus2declared native controls,exact native enumeration perfront;not equalCPU',planned_routes=3,physical_compiles=0,shots=0,mu=0))
    log=(OUT/'journal.jsonl').open('x')
    def timed(stage,fn):
        log.write(json.dumps(dict(stage=stage,status='start',utc=datetime.now(timezone.utc).isoformat()))+'\n');log.flush();os.fsync(log.fileno());began=time.perf_counter()
        value=fn();seconds=time.perf_counter()-began
        log.write(json.dumps(dict(stage=stage,status='complete',seconds=seconds,utc=datetime.now(timezone.utc).isoformat()))+'\n');log.flush();os.fsync(log.fileno());return value,seconds
    source=OUT/'source';source.mkdir()
    for f in ['graphstate.py','LICENSE']:(source/f).write_bytes((ROOT/'benchmarks/public_2026-12-07/mqt'/f).read_bytes())
    tree=ast.parse((source/'graphstate.py').read_text());fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='create_circuit');body=sha(ast.dump(ast.Module(body=fn.body,type_ignores=[])).encode())
    tree.body=[n for n in tree.body if not(isinstance(n,ast.ImportFrom) and n.module=='_registry')];fn.decorator_list=[];scope={};exec(compile(tree,'pinned_mqt_graphstate','exec'),scope)
    circuit=scope['create_circuit'](**admission['parameters']);path=source/'graphstate_n6_d3_s1.qasm';path.write_text(qasm2.dumps(circuit)+'\n')
    (program,seconds)=timed('full_CZ_source_expansion',lambda:expand_source(path,source/'graphstate_n6_d3_s1_expanded.qasm'));save('program.json',program)
    architecture,mapping=native_geometry(program);save('input.json',dict(architecture=architecture,mapping=mapping,source_revision=admission['source_generator_revision'],generator_body_ast_sha256=body,source_sha256=sha(path.read_bytes()),program_sha256=sha((OUT/'program.json').read_bytes())))
    router=load_router(work,'native_clock_dec08');reference=next(c for c in cases() if c['id']=='3_17_13_compact')
    (record,seconds)=timed('default_hash_route',lambda:default_route(router,reference,1,True));save('default.json',record)
    assert record['schedule_sha256']==reference['reference']['1']
    rows=[]
    for mode in admission['controls']:
        with native_order_control(router,mode) as trials:
            (record,rs)=timed('native_'+mode,lambda:oriented_route(router,dict(program=program,architecture=architecture,mapping=mapping),1))
        save(mode+'_native.json',record);save(mode+'_trials.json',trials)
        (lowered,ls)=timed('lower_'+mode,lambda:lower_native(program,architecture,mapping,record['steps'],record['front_states']));plan,routes=lowered
        save(mode+'_plan.json',plan);save(mode+'_routes.json',routes)
        (clock,cs)=timed('clock_'+mode,lambda:estimate(program,plan,routes,profile));save(mode+'_clock.json',clock)
        rows.append(dict(mode=mode,source_sha256=program['original_source_sha256'],schedule_sha256=record['schedule_sha256'],plan_sha256=sha((OUT/(mode+'_plan.json')).read_bytes()),routes_sha256=sha((OUT/(mode+'_routes.json')).read_bytes()),
            predicted_metrics=clock['metrics'],DAG_bound=clock['source_DAG_bound'],native_counts=record['counts'],
            native_timing=record['timing'],routing_seconds=rs,lowering_seconds=ls,clock_seconds=cs,
            clock_status='precompile_prediction_only',full_6q_physical_qualified=False))
    distinct=len({r['predicted_metrics']['predicted_emitted_moments'] for r in rows})>1;gap=any(r['DAG_bound']['gap']>0 for r in rows)
    save('summary.json',dict(status='complete',rows=rows,source_operations=len(program['original_operations']),implementation_operations=len(program['operations']),outputs=program['classical_bits'],
        distinct_predicted_makespans=distinct,positive_profile_DAG_gap=gap,physical_gate='eligible_for_future_frozen_physical_qualification' if distinct or gap else 'stop_no_clock_signal_at_profile_bound',
        decision='No reward tuning/source/seed/layout rescue. Qualify new geometry before FT time or policy claim;all native candidates retained.',new_routes=3,new_physical_compiles=0,new_shots=0,noise=None,decoder=None,noisy_sha256=None,dem_sha256=None,counts=None,CI=None,held_out_access=False,mu=0))
    log.close();print(json.dumps(read('summary.json')))


def replay():
    protocol=read('protocol.json');assert environment()==protocol['environment'] and backend_hashes()==protocol['backend_sha256']
    for f,h in protocol['code_sha256'].items():assert sha((ROOT/f).read_bytes())==h,f
    assert calibration(read('profile.json'))==read('calibration.json')
    p=read('program.json');architecture=read('input.json')['architecture'];mapping=read('input.json')['mapping']
    for mode in read('admission.json')['controls']:
        record=read(mode+'_native.json');plan,routes=lower_native(p,architecture,mapping,record['steps'],record['front_states'])
        assert plan==read(mode+'_plan.json') and routes==read(mode+'_routes.json')
        assert json.loads(binary(estimate(p,plan,routes,read('profile.json'))))==read(mode+'_clock.json')
    print('PASS full-source native lowering and clock replay;0new routes/compiles/shots')


if __name__=='__main__':
    parser=argparse.ArgumentParser(__doc__);parser.add_argument('--run',action='store_true');parser.add_argument('--replay',action='store_true');args=parser.parse_args()
    if args.run:run()
    elif args.replay:replay()
    else:parser.error('Choose --run or --replay')
