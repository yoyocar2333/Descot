"""Freeze/run/replay complete native public LPN with intrinsically random outputs.

One existing default-mode hash check and one complete LPN native route.
Seven exact physical boundary cases cover all ten X/Z source generators.
No scheduler comparison, risk model, DEM, noisy circuit, sampler or shots.
"""
import argparse
from datetime import datetime,timezone
import gzip,json,os,subprocess,time,traceback
from pathlib import Path
import stim
from tqec import compile_block_graph
from tqec.utils.scale import LinearFunction
from native_trace import ROOT,ROUTER,sha,prepare_worktree,load_router
from native_port_state import unchanged_search,lower_native,graph_native
from native_random_readout import load_complete,qualification_cases,qualify_generators,qualify_distribution
from native_ft_timeline import native_geometry,compiler_timeline,observe_compiler_slices
from native_fault_distance import PROFILE,certify
from run_native_trace import route as default_route
from run_native_port_state import oriented_route
from run_native_reorientation import environment
from run_native_ft_timeline import backend_hashes
from run_native_identity_move import binary,save,load_inputs
from public_clifford import component_correlation_surfaces

OUT=ROOT/'results/native_lpn_2026-12-06'
SOURCE='benchmarks/public_2026-12-06/qasmbench/lpn_n5.qasm'
WORK=ROOT.parent/'external/wisq-lpn-2026-12-06'
PATCH=ROOT/'patches/wisq-native-port-state-v1.patch'


def prepare(out):
    if out.exists():raise FileExistsError('Fresh result required')
    environment();program=load_complete(ROOT/SOURCE);architecture,mapping=native_geometry(program)
    if not WORK.exists():
        prepare_worktree(ROOT.parent/'external/wisq',WORK)
        subprocess.run(['git','-C',str(WORK),'apply',str(PATCH)],check=True)
    pin=subprocess.check_output(['git','-C',str(WORK),'rev-parse','HEAD'],text=True).strip()
    if pin!='97c12a5e22cf16e37288c60a0a5735c58c6fe8ca':raise ValueError('Wrong native revision')
    if subprocess.check_output(['git','-C',str(WORK),'diff','--name-only'],text=True).splitlines()!=[ROUTER]:raise ValueError('Unexpected native edits')
    original=(ROOT.parent/'external/wisq'/ROUTER).read_bytes();patched=(WORK/ROUTER).read_bytes()
    old=ROOT/'results/native_port_state_2026-12-02/artifacts/default_hs4.json'
    code=sorted({p.name for p in ROOT.glob('*.py')}|{'requirements-lock.txt','tests/test_native_random_readout.py',
        'patches/wisq-native-trace-v1.patch','patches/wisq-native-port-state-v1.patch'})
    out.mkdir()
    save(out/'protocol.json',dict(id='complete_public_lpn_random_readout_native_v1',prepared_utc=datetime.now(timezone.utc).isoformat(),
        base_commit=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),source=SOURCE,
        source_repository='https://github.com/pnnl/QASMBench',source_revision='357b942396d5c2b7cbc1c229c585a6ef5ccaebac',
        source_sha256=sha((ROOT/SOURCE).read_bytes()),environment=environment(),backend_sha256=backend_hashes(),
        code_sha256={f:sha((ROOT/f).read_bytes()) for f in code},wisq_revision=pin,upstream_sha256=sha(original),patched_sha256=sha(patched),
        unchanged_search_asts=unchanged_search(original,patched),architecture=architecture,mapping=mapping,
        qualification_cases=qualification_cases(program),seed=1,native_parameters=dict(temperature=10,cooling_rate=.1,termination_temp=.1,
            order_fraction=1,timeout_seconds=300,initial_order='random',reward='criticality',take_first_ms=False),
        default_hs4_hash=json.loads(old.read_text())['schedule_sha256'],
        time_profile=dict(id='native_actual_xy_hxcx_all_live_v1',spacing=3,k=1,block_temporal_height=[2,-1],h_blocks_z=3,cx_blocks_z=3,
            ls_makespan_tau=None,qec_rounds=None,nanoseconds=None,identity_rotation=None,movement=None),
        original_readout_basis=dict(original_classical_bits=5,walsh_character_masks=list(range(32)),signed_Z_inputs=list(range(32)),
            method='All5 compiler-corrected record rows, independent complete signed physical stabilizer-flow affine distribution versus full source tableau. No random bit omitted.',
            decoded_any_error_basis_qualified=False),fault_support=PROFILE,
        planned_research_routes=2,planned_ideal_compiles=7,planned_generator_qualifications=7,planned_structural_scans=7,
        planned_distribution_checks=1,cohort='development_lpn_family',held_out_access=False,
        competing_schedule_family_gate=False,scope='Complete source/backend/readout qualification,not method gain; LPN2 CXs share target. Deterministic correlation ranks do not replace5 original outputs or define decoded-any-error.',
        stopping='Fixed source/layout/seed1; seven unique boundary pairs covering10 generators. Abort on any incomplete source/path/graph/phase/readout/declared-distance mismatch. No alternatives,seeds,caps,serial fallback or removal of gates/readouts.',
        noise=None,decoder=None,new_shots=0,sampler_calls=0,new_noisy_compilations=0,dem_calls=0,noisy_sha256=None,dem_sha256=None,counts=None,ci=None,mu=0))
    save(out/'freeze.json',dict(protocol_sha256=sha((out/'protocol.json').read_bytes())))


def frozen(out):
    p=json.loads((out/'protocol.json').read_text());assert sha((out/'protocol.json').read_bytes())==json.loads((out/'freeze.json').read_text())['protocol_sha256']
    assert environment()==p['environment'] and backend_hashes()==p['backend_sha256'] and PROFILE==p['fault_support']
    for f,h in p['code_sha256'].items():assert sha((ROOT/f).read_bytes())==h,f
    assert sha((ROOT/SOURCE).read_bytes())==p['source_sha256']
    return p


def run(out):
    p=frozen(out);raw=out/'artifacts';raw.mkdir(exist_ok=False)
    if sha((WORK/ROUTER).read_bytes())!=p['patched_sha256']:raise ValueError('Native working copy differs')
    router=load_router(WORK,'native_public_lpn');program=load_complete(ROOT/SOURCE)
    case=dict(program=program,architecture=p['architecture'],mapping=p['mapping']);save(raw/'input.json',case)
    log=(out/'journal.jsonl').open('x')
    def event(stage,status,**kw):
        log.write(json.dumps(dict(utc=datetime.now(timezone.utc).isoformat(),stage=stage,status=status,**kw))+'\n');log.flush();os.fsync(log.fileno())
    def timed(stage,fn,**kw):
        event(stage,'start',**kw);began=time.perf_counter()
        try:value=fn()
        except BaseException:event(stage,'failed',elapsed_seconds=time.perf_counter()-began,**kw);raise
        seconds=time.perf_counter()-began;event(stage,'complete',elapsed_seconds=seconds,**kw);return value,seconds
    rows=[];timings=[]
    try:
        reference=load_inputs()[0]
        original,_=timed('existing_default_hash_route',lambda:default_route(router,reference,1,True));save(raw/'default_hs4.json',original)
        if original['schedule_sha256']!=p['default_hs4_hash']:raise ValueError('Original unit-time schedule hash mismatch')
        native,_=timed('complete_lpn_native_route',lambda:oriented_route(router,case,1));save(raw/'native.json',native)
        (plan,routes),lower_seconds=timed('native_lowering',lambda:lower_native(program,p['architecture'],p['mapping'],native['steps'],native['front_states']))
        save(raw/'plan.json',plan);save(raw/'routes.json',routes)
        specs=[]
        for spec in p['qualification_cases']:
            g,ports,meta=graph_native(program,plan,routes,spec['input_bases'],spec['output_bases'])
            flows=[s.external_stabilizer(ports) for s in component_correlation_surfaces(g)]
            if not flows:raise ValueError('No complete required generator constraint basis')
            specs.append(dict(**spec,graph_sha256=sha(binary(g.to_dict())),external_flows=flows,deterministic_rank=len(flows)))
        save(raw/'compile_freeze.json',dict(protocol_sha256=sha((out/'protocol.json').read_bytes()),plan_sha256=sha((raw/'plan.json').read_bytes()),
            routes_sha256=sha((raw/'routes.json').read_bytes()),cases=specs,full_original_output_characters=p['original_readout_basis']))
        for spec in specs:
            folder=raw/spec['id'];folder.mkdir()
            (g,ports,meta),gs=timed('graph_lowering',lambda:graph_native(program,plan,routes,spec['input_bases'],spec['output_bases']),case=spec['id'])
            assert sha(binary(g.to_dict()))==spec['graph_sha256']
            def compile_case():
                surfaces=component_correlation_surfaces(g)
                compiled=compile_block_graph(g,observables=surfaces,block_temporal_height=LinearFunction(2,-1));tree=compiled.to_layer_tree()
                with observe_compiler_slices(tree) as chunks:
                    c=tree.generate_circuit(k=1,database_path=None,reschedule_measurements=True)
                meta.update(external_flows=[s.external_stabilizer(ports) for s in surfaces],num_ticks=c.num_ticks,num_qubits=c.num_qubits,
                    num_observables=c.num_observables,num_detectors=c.num_detectors)
                return c,chunks
            (c,chunks),cs=timed('physical_compile',compile_case,case=spec['id'])
            if c.num_observables!=spec['deterministic_rank'] or meta['external_flows']!=spec['external_flows']:raise ValueError('Correlation basis changed')
            (folder/'ideal.stim').write_text(str(c)+'\n');save(folder/'meta.json',meta);(folder/'slices').mkdir()
            for z,parts in chunks.items():
                piece=stim.Circuit()
                for part in parts:piece+=part
                (folder/'slices'/f'{z:03}.stim').write_text(str(piece)+'\n')
            timeline,ts=timed('complete_timeline',lambda:compiler_timeline(program,plan,g,meta,c,chunks),case=spec['id']);save(folder/'timeline.json',timeline)
            q,qs=timed('full_source_generator_phase',lambda:qualify_generators(c,meta,program,spec['targets']),case=spec['id']);save(folder/'qualification.json',q)
            ds=None
            if spec['id']=='original_z':
                distribution,ds=timed('complete_original_output_distribution',lambda:qualify_distribution(c,meta,program),case=spec['id']);save(folder/'original_readout.json',distribution)
            ticks=sorted({0,1,2,c.num_ticks//2,c.num_ticks-3,c.num_ticks-2,c.num_ticks-1})
            (distance,catalog),fs=timed('declared_basis_structural_distance',lambda:certify(c,crosscheck_ticks=ticks),case=spec['id'])
            save(folder/'distance.json',distance);(folder/'signature_classes.json.gz').write_bytes(gzip.compress(binary(catalog),mtime=0))
            if distance['exact_distance_in_declared_fault_set']!=3:raise ValueError('Declared-basis distance3 gate failed')
            rows.append(dict(id=spec['id'],metrics=timeline['metrics'],source_operations=len(timeline['events']),original_outputs=len(program['terminal_readout']),
                deterministic_constraint_rank=c.num_observables,targets=[t['id'] for t in spec['targets']],basis_scoped_distance=3,fault_channels=distance['fault_channels'],ideal_sha256=sha(str(c).encode())))
            timings.append(dict(case=spec['id'],graph_seconds=gs,compile_seconds=cs,timeline_seconds=ts,generator_phase_seconds=qs,full_distribution_seconds=ds,structural_scan_seconds=fs))
            save(out/'completed_cases.json',rows);save(out/'case_timing.json',timings)
            print(spec['id'],'rank',c.num_observables,'ticks',c.num_ticks,'source',len(timeline['events']),'outputs',len(program['terminal_readout']),flush=True)
        if sorted(t for row in rows for t in row['targets'])!=[f'{a}{q}' for a in 'XZ' for q in range(5)]:raise ValueError('Full10 source-generator coverage missing')
        save(out/'timing.json',dict(native=native['timing'],default_hash_control=original['timing'],native_lowering_seconds=lower_seconds,cases=timings,
            calibration_seconds=0,monte_carlo_seconds=0,decode_seconds=0,scope='Serial per-stage wall counters immediately persisted before I/O; no equal-CPU method comparison.'))
        save(out/'summary.json',dict(status='complete',cases=rows,source_sha256=p['source_sha256'],plan_sha256=sha((raw/'plan.json').read_bytes()),
            native_schedule_sha256=native['schedule_sha256'],new_native_routes=2,default_hash_checks=1,new_ideal_compiles=7,generator_qualifications=7,structural_scans=7,
            original_outputs=5,all_10_unitary_generators=True,full_original_joint_distribution=True,decoded_any_error_qualified=False,
            new_shots=0,new_noisy_compiles=0,dem_calls=0,sampler_calls=0,noise=None,decoder=None,noisy_sha256=None,dem_sha256=None,counts=None,ci=None,mu=0,
            interpretation=p['scope']))
        save(out/'artifact_hashes.json',{str(f.relative_to(raw)):sha(f.read_bytes()) for f in sorted(raw.rglob('*')) if f.is_file()});event('run','complete')
    except BaseException:save(out/'failure.json',dict(traceback=traceback.format_exc()));event('run','failed');raise
    finally:log.close()


def verify(out):
    p=frozen(out);raw=out/'artifacts'
    for f,h in json.loads((out/'artifact_hashes.json').read_text()).items():assert sha((raw/f).read_bytes())==h,f
    case=json.loads((raw/'input.json').read_text());program=load_complete(ROOT/SOURCE);assert program==case['program']
    native=json.loads((raw/'native.json').read_text());plan,routes=lower_native(program,p['architecture'],p['mapping'],native['steps'],native['front_states'])
    assert binary(plan)==(raw/'plan.json').read_bytes() and binary(routes)==(raw/'routes.json').read_bytes()
    for spec in p['qualification_cases']:
        folder=raw/spec['id'];c=stim.Circuit((folder/'ideal.stim').read_text());meta=json.loads((folder/'meta.json').read_text())
        g,_,_=graph_native(program,plan,routes,spec['input_bases'],spec['output_bases'])
        chunks={int(f.stem):[stim.Circuit(f.read_text())] for f in (folder/'slices').glob('*.stim')}
        assert binary(compiler_timeline(program,plan,g,meta,c,chunks))==(folder/'timeline.json').read_bytes()
        assert binary(qualify_generators(c,meta,program,spec['targets']))==(folder/'qualification.json').read_bytes()
        if spec['id']=='original_z':assert binary(qualify_distribution(c,meta,program))==(folder/'original_readout.json').read_bytes()
        ticks=sorted({0,1,2,c.num_ticks//2,c.num_ticks-3,c.num_ticks-2,c.num_ticks-1});d,cat=certify(c,crosscheck_ticks=ticks)
        assert binary(d)==(folder/'distance.json').read_bytes() and binary(cat)==gzip.decompress((folder/'signature_classes.json.gz').read_bytes())
        print('PASS',spec['id'],'full source/declared generator basis/timeline;0newroute/compile/shots',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(__doc__);parser.add_argument('action',choices=['prepare','run','verify']);parser.add_argument('--output',type=Path,default=OUT)
    a=parser.parse_args();{'prepare':prepare,'run':run,'verify':verify}[a.action](a.output)
