"""Freeze/run one complete terminal-Pauli source and two encoded basis cases."""
import argparse
from datetime import datetime,timezone
import gzip,json,os,subprocess,sys,time,traceback
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
import stim
from tqec import compile_block_graph
from tqec.utils.scale import LinearFunction
from native_trace import sha,prepare_worktree,load_router,ROUTER
from native_port_state import unchanged_search,lower_native,graph_native
from native_random_readout import load_complete,source_tableau,qualify_generators,qualify_distribution
from native_ft_timeline import native_geometry,compiler_timeline,observe_compiler_slices
from native_fault_distance import PROFILE,certify
from run_native_trace import route as default_route
from run_native_port_state import oriented_route
from run_native_reorientation import environment
from run_native_ft_timeline import backend_hashes
from run_native_identity_move import binary,save,load_inputs
from public_clifford import component_correlation_surfaces
from feedback import load,qualify_povm,hybrid_ledger

OUT=Path(__file__).resolve().parent
SOURCE='benchmarks/public_2026-11-02/qasmbench/qec_sm_n5.qasm'
WORK=ROOT.parent/'external/wisq-terminal-feedback-2026-12-13'
UPSTREAM=ROOT.parent/'external/wisq'
PIN='97c12a5e22cf16e37288c60a0a5735c58c6fe8ca'


def specs(program):
    n=program['logical_qubits'];tableau=source_tableau(program,False);out=[]
    for axis in 'ZX':
        targets=[]
        for q in range(n):
            output=tableau.z_output(q) if axis=='Z' else tableau.x_output(q)
            targets.append(dict(id=f'{axis}{q}',flow='I'*q+axis+'I'*(n-q-1)+str(output)[1:].replace('_','I')))
        out.append(dict(id='original_z' if axis=='Z' else 'component_x',input_bases=axis.lower()*n,output_bases=axis.lower()*n,targets=targets))
    return out


def prepare(out):
    if (out/'protocol.json').exists():raise FileExistsError('Preserve frozen protocol')
    environment()
    ir,component=load(ROOT/SOURCE)
    (out/'quantum_component.qasm').write_text(component)
    program=load_complete(out/'quantum_component.qasm');architecture,mapping=native_geometry(program)
    prepare_worktree(UPSTREAM,WORK)
    subprocess.run(['git','-C',str(WORK),'apply',str(ROOT/'patches/wisq-native-port-state-v1.patch')],check=True)
    if subprocess.check_output(['git','-C',str(WORK),'rev-parse','HEAD'],text=True).strip()!=PIN:raise ValueError('Native revision differs')
    if subprocess.check_output(['git','-C',str(WORK),'diff','--name-only'],text=True).splitlines()!=[ROUTER]:raise ValueError('Unexpected native edits')
    original=(UPSTREAM/ROUTER).read_bytes();patched=(WORK/ROUTER).read_bytes()
    save(out/'full_source_ir.json',ir)
    (out/'native.diff').write_bytes(subprocess.check_output(['git','-C',str(WORK),'diff','--',ROUTER]))
    code=sorted({p.name for p in ROOT.glob('*.py')}|{'requirements-lock.txt','tests/test_terminal_feedback.py',
        'patches/wisq-native-trace-v1.patch','patches/wisq-native-port-state-v1.patch'}|
        {str(p.relative_to(ROOT)) for p in out.glob('*.py')})
    old=json.loads((ROOT/'results/native_port_state_2026-12-02/artifacts/default_hs4.json').read_text())
    save(out/'protocol.json',dict(id='complete_terminal_pauli_feedback_v1',prepared_utc=datetime.now(timezone.utc).isoformat(),
        base_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),source=SOURCE,
        source_revision='357b942396d5c2b7cbc1c229c585a6ef5ccaebac',source_sha256=sha((ROOT/SOURCE).read_bytes()),
        source_repository='https://github.com/pnnl/QASMBench',environment=environment(),backend_sha256=backend_hashes(),
        code_sha256={f:sha((ROOT/f).read_bytes()) for f in code},
        component_sha256=sha((out/'quantum_component.qasm').read_bytes()),ir_sha256=sha((out/'full_source_ir.json').read_bytes()),
        upstream_revision=PIN,upstream_sha256=sha(original),patched_sha256=sha(patched),unchanged_search_asts=unchanged_search(original,patched),
        native_diff_sha256=sha((out/'native.diff').read_bytes()),architecture=architecture,mapping=mapping,
        seed=1,parameters=dict(temperature=10,cooling_rate=.1,termination_temp=.1,order_fraction=1,timeout_seconds=300,
            initial_order='random',reward='criticality',take_first_ms=False),default_hs4_hash=old['schedule_sha256'],
        qualification_cases=specs(program),complete_readout=dict(original_bits=5,full_joint_outputs=32,POVM_effect_shape=[32,32],
            input='arbitrary five-qubit density matrix',controller='reliable equality/XOR on decoded logical bits',classical_latency=None),
        time_profile=dict(id='native_actual_xy_hxcx_all_live_v1',spacing=3,k=1,block_temporal_height=[2,-1],
            ls_makespan_tau=None,qec_rounds=None,nanoseconds=None,full_hybrid_makespan=None),fault_support=PROFILE,
        planned_routes=4,planned_physical_compiles=2,planned_structural_scans=2,
        stopping='One complete source; original/patch-off/state-on seed1 once each plus prior hs4hash control. Two global Z/X bases. Abort on any mismatch; no alternative path/layout/seed or unsupported gate deletion.',
        cohort='development_qasmbench_qec_sm',held_out_access=False,competing_schedules=False,
        novelty='Known Pauli-frame/readout deferral, not new scheduling. Native driver/enumeration-SA/criticality/path reused.',
        support_policy='Prior profile3/10 unchanged. New hybrid extension separately qualified; complete hybrid latency unknown; no general conditional cube or T/Y support.',
        new_shots=0,noise=None,decoder=None,noisy_sha256=None,dem_sha256=None,counts=None,ci=None,mu=0))
    save(out/'freeze.json',dict(protocol_sha256=sha((out/'protocol.json').read_bytes())))


def frozen(out):
    p=json.loads((out/'protocol.json').read_text())
    assert sha((out/'protocol.json').read_bytes())==json.loads((out/'freeze.json').read_text())['protocol_sha256']
    assert environment()==p['environment'] and backend_hashes()==p['backend_sha256'] and PROFILE==p['fault_support']
    for f,h in p['code_sha256'].items():assert sha((ROOT/f).read_bytes())==h,f
    for f,k in [('quantum_component.qasm','component_sha256'),('full_source_ir.json','ir_sha256'),('native.diff','native_diff_sha256')]:assert sha((out/f).read_bytes())==p[k]
    assert sha((ROOT/SOURCE).read_bytes())==p['source_sha256']
    return p


def run(out):
    p=frozen(out);raw=out/'artifacts';raw.mkdir(exist_ok=False)
    if sha((WORK/ROUTER).read_bytes())!=p['patched_sha256']:raise ValueError('Working copy differs')
    log=(out/'journal.jsonl').open('x')
    timing={};rows=[]
    def timed(stage,fn):
        def event(status,**kw):
            log.write(json.dumps(dict(utc=datetime.now(timezone.utc).isoformat(),stage=stage,status=status,**kw))+'\n');log.flush();os.fsync(log.fileno())
        event('start');begin=time.perf_counter()
        try:value=fn()
        except BaseException:event('failed',elapsed_seconds=time.perf_counter()-begin);raise
        elapsed=time.perf_counter()-begin;timing[stage]=elapsed;event('complete',elapsed_seconds=elapsed);return value
    try:
        def frontend():
            ir,component=load(ROOT/SOURCE)
            assert binary(ir)==(out/'full_source_ir.json').read_bytes() and component==(out/'quantum_component.qasm').read_text()
            return ir,component,load_complete(out/'quantum_component.qasm')
        ir,component,program=timed('complete_frontend',frontend)
        save(raw/'povm.json',timed('full_source_32_effects',lambda:qualify_povm(ir,component)))
        case=dict(program=program,architecture=p['architecture'],mapping=p['mapping']);save(raw/'input.json',case)
        original=load_router(UPSTREAM,'terminal_original');router=load_router(WORK,'terminal_patched')
        prior=timed('existing_default_hash_route',lambda:default_route(router,load_inputs()[0],1,True));save(raw/'default_hs4.json',prior)
        if prior['schedule_sha256']!=p['default_hs4_hash']:raise ValueError('Legacy unit-time hash differs')
        base=timed('original_source_route',lambda:default_route(original,case,1,False));save(raw/'original.json',base)
        off=timed('patch_off_source_route',lambda:default_route(router,case,1,True));save(raw/'patch_off.json',off)
        for key in ['steps','schedule_sha256','orders_tried','order_evaluations','gate_route_calls','score_calls','rng_final_sha256']:
            if base[key]!=off[key]:raise ValueError('Original/patch-off mismatch: '+key)
        native=timed('state_on_source_route',lambda:oriented_route(router,case,1));save(raw/'native.json',native)
        if native['steps']!=off['steps']:raise ValueError('Unexpected native change in no-H source')
        plan,routes=timed('native_lowering',lambda:lower_native(program,p['architecture'],p['mapping'],native['steps'],native['front_states']))
        save(raw/'plan.json',plan);save(raw/'routes.json',routes)
        save(raw/'compile_freeze.json',dict(protocol_sha256=sha((out/'protocol.json').read_bytes()),plan_sha256=sha((raw/'plan.json').read_bytes()),
            routes_sha256=sha((raw/'routes.json').read_bytes()),qualification_cases=p['qualification_cases']))
        for spec in p['qualification_cases']:
            label=spec['id'];folder=raw/label;folder.mkdir()
            g,ports,meta=timed(label+'_graph_lowering',lambda:graph_native(program,plan,routes,spec['input_bases'],spec['output_bases']))
            save(folder/'graph.json',g.to_dict())
            def compile_case():
                surfaces=component_correlation_surfaces(g)
                compiled=compile_block_graph(g,observables=surfaces,block_temporal_height=LinearFunction(2,-1));tree=compiled.to_layer_tree()
                with observe_compiler_slices(tree) as chunks:c=tree.generate_circuit(k=1,database_path=None,reschedule_measurements=True)
                meta.update(external_flows=[s.external_stabilizer(ports) for s in surfaces],num_ticks=c.num_ticks,num_qubits=c.num_qubits,
                    num_observables=c.num_observables,num_detectors=c.num_detectors)
                return c,chunks
            c,chunks=timed(label+'_physical_compile',compile_case)
            (folder/'ideal.stim').write_text(str(c)+'\n');save(folder/'meta.json',meta);(folder/'slices').mkdir()
            for z,parts in chunks.items():
                piece=stim.Circuit()
                for part in parts:piece+=part
                (folder/'slices'/f'{z:03}.stim').write_text(str(piece)+'\n')
            timeline=timed(label+'_timeline',lambda:compiler_timeline(program,plan,g,meta,c,chunks));save(folder/'timeline.json',timeline)
            save(folder/'generators.json',timed(label+'_generators',lambda:qualify_generators(c,meta,program,spec['targets'])))
            if label=='original_z':
                save(folder/'joint_distribution.json',timed(label+'_joint_distribution',lambda:qualify_distribution(c,meta,program)))
                save(folder/'hybrid_ledger.json',timed('hybrid_event_binding',lambda:hybrid_ledger(ir,timeline)))
            ticks=sorted({0,1,2,c.num_ticks//2,c.num_ticks-3,c.num_ticks-2,c.num_ticks-1})
            d,catalog=timed(label+'_structural_scan',lambda:certify(c,crosscheck_ticks=ticks))
            save(folder/'distance.json',d);(folder/'signature_classes.json.gz').write_bytes(gzip.compress(binary(catalog),mtime=0))
            if c.num_observables!=5 or d['exact_distance_in_declared_fault_set']!=3:raise ValueError('Full basis/distance gate failed')
            rows.append(dict(id=label,metrics=timeline['metrics'],observables=c.num_observables,detectors=c.num_detectors,
                exact_distance_in_declared_fault_set=3,fault_channels=d['fault_channels'],ideal_sha256=sha((folder/'ideal.stim').read_bytes()),
                source_generator_targets=[t['id'] for t in spec['targets']]))
            save(out/'completed_cases.json',rows);save(out/'timing.json',timing)
            print(label,'ticks',c.num_ticks,'distance',3,'channels',d['fault_channels'],flush=True)
        compile_keys=['complete_frontend','state_on_source_route','native_lowering','original_z_graph_lowering','original_z_physical_compile','hybrid_event_binding']
        timing['warm_original_source_compile_stage_sum_seconds']=sum(timing[k] for k in compile_keys)
        save(out/'timing.json',dict(stages=timing,native=native['timing'],original=base['timing'],patch_off=off['timing'],
            compile_stage_sum_members=compile_keys,scope='Serial warm-import measured wall seconds excluding qualification, I/O, controls and the X validation compile; shared host, not equal-CPU scheduler comparison.',
            calibration_seconds=0,monte_carlo_seconds=0,decode_seconds=0,classical_hardware_latency=None))
        save(out/'summary.json',dict(status='complete_hybrid_semantics_component_distance_qualified',cases=rows,source_sha256=p['source_sha256'],
            plan_sha256=sha((raw/'plan.json').read_bytes()),protocol_sha256=sha((out/'protocol.json').read_bytes()),
            original_instructions=11,expanded_instructions=14,quantum_component_instructions=11,retained_conditions=3,original_outputs=5,
            full_povm_effects=32,source_generator_checks=10,original_default_hash_match=True,original_patch_off_full_match=True,
            original_quantum_component_slots=len(native['steps']),complete_hybrid_time_steps=None,classical_latency=None,
            warm_original_source_compile_seconds=timing['warm_original_source_compile_stage_sum_seconds'],
            old_physical_profile='3/10 unchanged',terminal_pauli_extension='1/10 under reliable classical controller; latency unknown',
            old_ta_profile='QASMBench2/7 unchanged',new_routes=4,new_physical_compiles=2,new_structural_scans=2,new_shots=0,
            monte_carlo_calls=0,decode_calls=0,dem_calls=0,noise=None,decoder=None,noisy_sha256=None,dem_sha256=None,counts=None,ci=None,mu=0,
            interpretation='Complete hybrid semantics and encoded unconditional component qualified. Not conditional quantum cubes, general feedback, FT controller qualification, error-rate gain or makespan improvement.'))
        save(out/'artifact_hashes.json',{str(f.relative_to(out)):sha(f.read_bytes()) for f in sorted(raw.rglob('*')) if f.is_file()})
    except BaseException:
        save(out/'failure.json',dict(traceback=traceback.format_exc()));raise
    finally:log.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser(__doc__);parser.add_argument('action',choices=['prepare','run']);a=parser.parse_args()
    {'prepare':prepare,'run':run}[a.action](OUT)
