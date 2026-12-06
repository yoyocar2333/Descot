"""Freeze/run/replay full public graph-state source on original native DASCOT.

Three native-order structural controls, all original candidates retained.
Unique physical graphs are qualified once, with exact aliases for duplicates.
No time-aware scorer, noisy circuit, DEM, sampler or performance generalization.
"""
import argparse
from datetime import datetime,timezone
import gzip,json,os,subprocess,tempfile,time,traceback
from pathlib import Path
import stim
from tqec import compile_block_graph
from tqec.utils.scale import LinearFunction
from native_trace import ROOT,ROUTER,sha,prepare_worktree,load_router
from native_port_state import unchanged_search,lower_native,graph_native
from native_random_readout import qualification_cases,qualify_distribution
from native_graphstate import expand_source,native_order_control,qualify_boundary,original_event_ledger,surfaces_for
from native_ft_timeline import native_geometry,compiler_timeline,observe_compiler_slices
from native_fault_distance import PROFILE,certify
from run_native_trace import route as default_route
from run_native_port_state import oriented_route
from run_native_reorientation import environment
from run_native_ft_timeline import backend_hashes
from run_native_identity_move import binary,save,load_inputs
from public_clifford import component_correlation_surfaces

OUT=ROOT/'results/native_graphstate_2026-12-07'
SOURCES=ROOT/'benchmarks/public_2026-12-07/mqt'
WORK=ROOT.parent/'external/wisq-graphstate-2026-12-07'
ORIGINAL='graphstate_n4_d2_s1.qasm'
EXPANDED='graphstate_n4_d2_s1_expanded.qasm'
STOPPED=ROOT/'results/native_graphstate_stopped_v1_2026-12-07'


def program():
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/EXPANDED;p=expand_source(SOURCES/ORIGINAL,path)
        if path.read_bytes()!=(SOURCES/EXPANDED).read_bytes():raise ValueError('Changed exact source decomposition')
    return p


def prepare(out):
    if (out/'protocol.json').exists() or (out/'artifacts').exists():raise FileExistsError('Fresh frozen result required')
    env=environment();p=program();arch,mapping=native_geometry(p)
    if not WORK.exists():
        prepare_worktree(ROOT.parent/'external/wisq',WORK)
        subprocess.run(['git','-C',str(WORK),'apply',str(ROOT/'patches/wisq-native-port-state-v1.patch')],check=True)
    if subprocess.check_output(['git','-C',str(WORK),'rev-parse','HEAD'],text=True).strip()!='97c12a5e22cf16e37288c60a0a5735c58c6fe8ca':raise ValueError('Wrong native revision')
    if subprocess.check_output(['git','-C',str(WORK),'diff','--name-only'],text=True).splitlines()!=[ROUTER]:raise ValueError('Unexpected native source change')
    before=(ROOT.parent/'external/wisq'/ROUTER).read_bytes();after=(WORK/ROUTER).read_bytes()
    old=json.loads((STOPPED/'protocol.json').read_text())
    assert old['architecture']==arch and old['mapping']==mapping and old['patched_sha256']==sha(after)
    assert binary(p)==(STOPPED/'artifacts/program.json').read_bytes()
    import ast
    def functions(path):return {n.name:ast.dump(n) for n in ast.parse(path.read_text()).body if isinstance(n,ast.FunctionDef)}
    prior=functions(STOPPED/'artifacts/runtime/native_graphstate.py');now=functions(ROOT/'native_graphstate.py')
    for name in prior:assert prior[name]==now[name],name
    reused=['default_hs4.json','author/native.json','author/order_trials.json','author/plan.json','author/routes.json']
    codes=sorted({p.name for p in ROOT.glob('*.py')}|{'requirements-lock.txt','tests/test_native_graphstate.py',
        'patches/wisq-native-trace-v1.patch','patches/wisq-native-port-state-v1.patch'})
    admission=json.loads((out/'admission_freeze.json').read_text());cases=qualification_cases(p)
    assert len(cases)==9 and admission['maximum_unique_ideal_compiles']==3*len(cases)
    save(out/'protocol.json',dict(id='complete_native_public_graphstate_v1',prepared_utc=datetime.now(timezone.utc).isoformat(),
        base_commit=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),environment=env,
        source_repository='https://github.com/munich-quantum-toolkit/bench',source_revision=admission['source_revision'],
        source_file_sha256={str(f.relative_to(ROOT)):sha(f.read_bytes()) for f in sorted(SOURCES.iterdir()) if f.is_file()},
        admission_sha256=sha((out/'admission_freeze.json').read_bytes()),source_generation_sha256=sha((out/'source_generation.json').read_bytes()),
        code_sha256={f:sha((ROOT/f).read_bytes()) for f in codes},backend_sha256=backend_hashes(),
        wisq_revision='97c12a5e22cf16e37288c60a0a5735c58c6fe8ca',upstream_sha256=sha(before),patched_sha256=sha(after),
        unchanged_native_asts=unchanged_search(before,after),architecture=arch,mapping=mapping,seed=1,
        stopped_native_reuse_sha256={f:sha((STOPPED/'artifacts'/f).read_bytes()) for f in reused},
        stopped_reuse_reason='v1 stopped before any physical compile on rank0 convenience-finder rejection;source/program/layout/native bytes and all prior graphstate functions AST-identical. Exact reuse default+author records,0reroute;only two remaining controls newly routed.',
        modes=admission['native_modes'],qualification_cases=cases,
        native_parameters=dict(temperature=10,cooling_rate=.1,termination_temp=.1,order_fraction=1,timeout_seconds=300,
            initial_order='random',reward='criticality',take_first_ms=False),
        default_hs4_hash='77710032365db26c2c073a0de60c5cd652f1c91f2e9ff5937722a70b91413a92',
        time_profile=dict(id='native_actual_xy_hxcx_all_live_v1',spacing=3,k=1,block_temporal_height=[2,-1],h_blocks_z=3,cx_blocks_z=3,
            ls_makespan_tau=None,qec_rounds=None,nanoseconds=None,movement=None,identity_rotation=None,terminal_classical_latency_seconds=None),
        source_macro_dependencies='All original H/CZ/barrier/readout predecessor edges retained before first implementation part,not only expanded qubit wires.',
        qualification_policy='All8 unitary X/Z generators and all4 original random outputs. Original rank0 has no distance/error observable; its full joint distribution is checked exactly. Other8 bases retain scoped local-fault distance3.',
        original_output_basis=dict(original_classical_bits=4,character_masks=list(range(16)),signed_Z_inputs=list(range(16)),decoded_any_error_qualified=False),
        fault_support=PROFILE,planned_research_routes=2,reused_prior_routes=2,maximum_ideal_compiles=27,
        deduplication='Only exactly identical graph/boundaries/flows/frames/source/targets share compile and phase/distance/distribution proof; every candidate gets its own full timeline+original-event dependency ledger. Aliases and original elapsed retained, reused seconds=null.',
        cohort='mqt_graphstate_development_only',held_out_access=False,scope='Native full-source physical competition/admission gate; ordered native controls are NOT new search/scorers or equal-CPU comparisons. Keep author/ascending/descending incl ties,duplicates,and better parallel schedules.',
        stopping='One fixed full source4q/degree2/seed1. Three predeclared native controls; all native orders evaluated at each reached frontier. Stop on source/path/dependency/phase/distribution/distance mismatch, never change seed/layout/source or add caps/serial fallback.',
        noise=None,decoder=None,new_shots=0,sampler_calls=0,new_noisy_compilations=0,dem_calls=0,noisy_sha256=None,dem_sha256=None,counts=None,ci=None,mu=0))
    save(out/'freeze.json',dict(protocol_sha256=sha((out/'protocol.json').read_bytes())))


def frozen(out):
    p=json.loads((out/'protocol.json').read_text())
    assert sha((out/'protocol.json').read_bytes())==json.loads((out/'freeze.json').read_text())['protocol_sha256']
    assert environment()==p['environment'] and backend_hashes()==p['backend_sha256'] and PROFILE==p['fault_support']
    for f,h in (p['code_sha256']|p['source_file_sha256']).items():assert sha((ROOT/f).read_bytes())==h,f
    assert sha((out/'admission_freeze.json').read_bytes())==p['admission_sha256']
    assert sha((out/'source_generation.json').read_bytes())==p['source_generation_sha256']
    for f,h in p['stopped_native_reuse_sha256'].items():assert sha((STOPPED/'artifacts'/f).read_bytes())==h,f
    return p


def proof_key(gsha,meta,p,spec):
    fields=['logical_qubits','distance','logical_block_xy','input_bases','output_bases','external_flows','frame_x','frame_z','terminal_readout']
    return sha(binary(dict(graph_sha256=gsha,meta={f:meta[f] for f in fields},source_sha256=p['source_sha256'],targets=spec['targets'])))


def run(out):
    protocol=frozen(out);p=program();raw=out/'artifacts';raw.mkdir(exist_ok=False)
    if sha((WORK/ROUTER).read_bytes())!=protocol['patched_sha256']:raise ValueError('Native worktree differs')
    save(raw/'program.json',p);(raw/'runtime').mkdir()
    for f in protocol['code_sha256']:
        dst=raw/'runtime'/f;dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes((ROOT/f).read_bytes())
    journal=(out/'journal.jsonl').open('x');counter={};timings=[]
    def event(stage,status,**kw):
        journal.write(json.dumps(dict(utc=datetime.now(timezone.utc).isoformat(),stage=stage,status=status,**kw))+'\n');journal.flush();os.fsync(journal.fileno())
    def timed(stage,fn,**kw):
        event(stage,'start',**kw);begin=time.perf_counter();value=fn();seconds=time.perf_counter()-begin
        counter[stage]=counter.get(stage,0)+1;event(stage,'complete',seconds=seconds,**kw);timings.append(dict(stage=stage,seconds=seconds,**kw));return value,seconds
    try:
        router=load_router(WORK,'native_graphstate_research');oldcase,_,_=load_inputs()
        default=json.loads((STOPPED/'artifacts/default_hs4.json').read_text());save(raw/'default_hs4.json',default)
        save(raw/'default_exact_reuse.json',dict(origin=str((STOPPED/'artifacts/default_hs4.json').relative_to(ROOT)),routing_seconds=None,original_timing=default['timing']))
        if default['schedule_sha256']!=protocol['default_hs4_hash']:raise ValueError('Original unit-time hash differs')
        specs=[];candidate_rows=[]
        for mode in protocol['modes']:
            folder=raw/mode;folder.mkdir();case=dict(program=p,architecture=protocol['architecture'],mapping=protocol['mapping'])
            if mode=='author':
                native=json.loads((STOPPED/'artifacts/author/native.json').read_text());observed=json.loads((STOPPED/'artifacts/author/order_trials.json').read_text())
                save(folder/'native_exact_reuse.json',dict(origin=str((STOPPED/'artifacts/author').relative_to(ROOT)),routing_seconds=None,original_timing=native['timing']))
            else:
                with native_order_control(router,mode) as observed:
                    native,_=timed('native_route',lambda:oriented_route(router,case,1),mode=mode)
            save(folder/'native.json',native);save(folder/'order_trials.json',observed)
            (plan,routes),_=timed('native_lowering',lambda:lower_native(p,case['architecture'],case['mapping'],native['steps'],native['front_states']),mode=mode)
            save(folder/'plan.json',plan);save(folder/'routes.json',routes)
            candidate_rows.append(dict(mode=mode,schedule_sha256=native['schedule_sha256'],plan_sha256=sha(binary(plan)),routes_sha256=sha(binary(routes)),
                native_steps=len(native['steps']),native_counts=native['counts'],timing=native['timing']))
            for spec in protocol['qualification_cases']:
                (g,ports,meta),_=timed('graph_lowering_freeze',lambda:graph_native(p,plan,routes,spec['input_bases'],spec['output_bases']),mode=mode,case=spec['id'])
                flows=[s.external_stabilizer(ports) for s in surfaces_for(g,p,spec)];meta['external_flows']=flows
                if not flows and (spec['targets'] or spec['id']!='original_z'):raise ValueError('Missing full-unitary generator basis')
                gh=sha(binary(g.to_dict()));specs.append(dict(**spec,mode=mode,graph_sha256=gh,external_flows=flows,proof_key=proof_key(gh,meta,p,spec)))
        save(raw/'candidate_freeze.json',dict(protocol_sha256=sha((out/'protocol.json').read_bytes()),candidates=candidate_rows,cases=specs,
            source_sha256=p['source_sha256'],original_source_sha256=p['original_source_sha256'],new_shots=0))
        cache={};rows=[]
        for spec in specs:
            mode=spec['mode'];base=raw/mode;folder=base/spec['id'];folder.mkdir()
            plan=json.loads((base/'plan.json').read_text());routes=json.loads((base/'routes.json').read_text())
            (g,ports,meta),_=timed('graph_lowering',lambda:graph_native(p,plan,routes,spec['input_bases'],spec['output_bases']),mode=mode,case=spec['id'])
            assert sha(binary(g.to_dict()))==spec['graph_sha256'];meta['external_flows']=spec['external_flows'];key=proof_key(spec['graph_sha256'],meta,p,spec)
            if key in cache:
                origin=cache[key];c=stim.Circuit((raw/origin/'ideal.stim').read_text());chunks={int(f.stem):[stim.Circuit(f.read_text())] for f in (raw/origin/'slices').glob('*.stim')}
                save(folder/'exact_reuse.json',dict(origin=origin,proof_key=key,compile_seconds=None,phase_seconds=None,structural_seconds=None,distribution_seconds=None))
                for name in ['ideal.stim','qualification.json','distance.json','signature_classes.json.gz','original_readout.json']:
                    if (raw/origin/name).exists():(folder/name).write_bytes((raw/origin/name).read_bytes())
                q=json.loads((folder/'qualification.json').read_text());distance=json.loads((folder/'distance.json').read_text()) if (folder/'distance.json').exists() else None
            else:
                def compile_case():
                    surfaces=surfaces_for(g,p,spec)
                    assert [s.external_stabilizer(ports) for s in surfaces]==spec['external_flows']
                    tree=compile_block_graph(g,observables=surfaces,block_temporal_height=LinearFunction(2,-1)).to_layer_tree()
                    with observe_compiler_slices(tree) as pieces:circuit=tree.generate_circuit(k=1,database_path=None,reschedule_measurements=True)
                    return circuit,pieces
                (c,chunks),_=timed('physical_compile',compile_case,mode=mode,case=spec['id'])
                (folder/'ideal.stim').write_text(str(c)+'\n')
                meta.update(num_ticks=c.num_ticks,num_qubits=c.num_qubits,num_observables=c.num_observables,num_detectors=c.num_detectors)
                if c.num_observables!=len(spec['external_flows']):raise ValueError('Compiler basis changed')
                q,_=timed('source_phase',lambda:qualify_boundary(c,meta,p,spec['targets']),mode=mode,case=spec['id']);save(folder/'qualification.json',q)
                distance=None
                if c.num_observables:
                    ticks=sorted({0,1,2,c.num_ticks//2,c.num_ticks-3,c.num_ticks-2,c.num_ticks-1})
                    (distance,catalog),_=timed('basis_structural_scan',lambda:certify(c,crosscheck_ticks=ticks),mode=mode,case=spec['id'])
                    if distance['exact_distance_in_declared_fault_set']!=3:raise ValueError('Declared-basis fault distance gate failed')
                    save(folder/'distance.json',distance);(folder/'signature_classes.json.gz').write_bytes(gzip.compress(binary(catalog),mtime=0))
                else:save(folder/'distance_not_applicable.json',dict(value=None,reason='Original rank0 has no deterministic logical-error observable;do not invent distance/error claim for random outputs.'))
                if spec['id']=='original_z':
                    d,_=timed('full_original_distribution',lambda:qualify_distribution(c,meta,p),mode=mode);save(folder/'original_readout.json',d)
                cache[key]=str(folder.relative_to(raw))
            meta.update(num_ticks=c.num_ticks,num_qubits=c.num_qubits,num_observables=c.num_observables,num_detectors=c.num_detectors)
            save(folder/'meta.json',meta);(folder/'slices').mkdir()
            for z,parts in chunks.items():
                piece=stim.Circuit()
                for part in parts:piece+=part
                (folder/'slices'/f'{z:03}.stim').write_text(str(piece)+'\n')
            timeline,_=timed('full_timeline',lambda:compiler_timeline(p,plan,g,meta,c,chunks),mode=mode,case=spec['id']);save(folder/'timeline.json',timeline)
            ledger,_=timed('original_source_events',lambda:original_event_ledger(p,timeline),mode=mode,case=spec['id']);save(folder/'original_events.json',ledger)
            row=dict(mode=mode,case=spec['id'],graph_sha256=spec['graph_sha256'],proof_key=key,ideal_file_sha256=sha((folder/'ideal.stim').read_bytes()),
                deterministic_rank=c.num_observables,basis_scoped_distance=3 if distance else None,
                original_source_operations=len(ledger['source_events']),expanded_operations=len(timeline['events']),original_outputs=4,
                metrics=timeline['metrics'],proof_origin=cache[key],targets=[t['id'] for t in spec['targets']])
            rows.append(row);save(out/'completed_cases.json',rows);save(out/'timing.json',timings)
            print(mode,spec['id'],'rank',c.num_observables,'ticks',c.num_ticks,'proof',cache[key],flush=True)
        save(out/'summary.json',dict(status='complete',candidate_records=candidate_rows,cases=rows,execution_counts=counter,
            unique_physical_proofs=len(cache),unique_original_graphs=len({r['graph_sha256'] for r in rows if r['case']=='original_z'}),
            original_source_operations=13,expanded_source_operations=21,original_outputs=4,all8_unitary_generators=True,
            full_original_joint_distribution=True,decoded_any_error_qualified=False,noise=None,decoder=None,noisy_sha256=None,dem_sha256=None,
            counts=None,ci=None,new_shots=0,new_noisy_compiles=0,dem_calls=0,sampler_calls=0,mu=0,scope=protocol['scope']))
        save(out/'artifact_hashes.json',{str(f.relative_to(raw)):sha(f.read_bytes()) for f in sorted(raw.rglob('*')) if f.is_file()});event('run','complete')
    except BaseException:save(out/'failure.json',dict(traceback=traceback.format_exc(),completed_stage_counts=counter));event('run','failed');raise
    finally:journal.close()


def verify(out):
    protocol=frozen(out);raw=out/'artifacts';p=program()
    for f,h in json.loads((out/'artifact_hashes.json').read_text()).items():assert sha((raw/f).read_bytes())==h,f
    assert binary(p)==(raw/'program.json').read_bytes();specs=json.loads((raw/'candidate_freeze.json').read_text())['cases'];seen=set()
    for spec in specs:
        base=raw/spec['mode'];folder=base/spec['id'];plan=json.loads((base/'plan.json').read_text());routes=json.loads((base/'routes.json').read_text())
        native=json.loads((base/'native.json').read_text());a,b=lower_native(p,protocol['architecture'],protocol['mapping'],native['steps'],native['front_states'])
        assert binary(a)==(base/'plan.json').read_bytes() and binary(b)==(base/'routes.json').read_bytes()
        g,_,_=graph_native(p,plan,routes,spec['input_bases'],spec['output_bases']);assert sha(binary(g.to_dict()))==spec['graph_sha256']
        c=stim.Circuit((folder/'ideal.stim').read_text());meta=json.loads((folder/'meta.json').read_text());assert proof_key(spec['graph_sha256'],meta,p,spec)==spec['proof_key']
        chunks={int(f.stem):[stim.Circuit(f.read_text())] for f in (folder/'slices').glob('*.stim')}
        timeline=compiler_timeline(p,plan,g,meta,c,chunks)
        assert binary(timeline)==(folder/'timeline.json').read_bytes()
        assert binary(original_event_ledger(p,timeline))==(folder/'original_events.json').read_bytes()
        if spec['proof_key'] not in seen:
            assert binary(qualify_boundary(c,meta,p,spec['targets']))==(folder/'qualification.json').read_bytes()
            if c.num_observables:
                ticks=sorted({0,1,2,c.num_ticks//2,c.num_ticks-3,c.num_ticks-2,c.num_ticks-1});d,cat=certify(c,crosscheck_ticks=ticks)
                assert binary(d)==(folder/'distance.json').read_bytes() and binary(cat)==gzip.decompress((folder/'signature_classes.json.gz').read_bytes())
            if spec['id']=='original_z':assert binary(qualify_distribution(c,meta,p))==(folder/'original_readout.json').read_bytes()
            seen.add(spec['proof_key'])
        else:
            reuse=json.loads((folder/'exact_reuse.json').read_text());assert reuse['proof_key']==spec['proof_key']
            for f in ['ideal.stim','qualification.json','distance.json','signature_classes.json.gz','original_readout.json']:
                if (folder/f).exists():assert (folder/f).read_bytes()==(raw/reuse['origin']/f).read_bytes()
        print('PASS',spec['mode'],spec['id'],'full original/expanded source,all records,timeline and declared proof;0newroute/compile/shots',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(__doc__);parser.add_argument('action',choices=['prepare','run','verify']);parser.add_argument('--output',type=Path,default=OUT)
    args=parser.parse_args();{'prepare':prepare,'run':run,'verify':verify}[args.action](args.output)
