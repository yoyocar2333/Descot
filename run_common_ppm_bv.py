"""Frozen complete-public BV experiment on one common PPM/lifetime contract.

All two commuting orders are retained. Sixteen native builds qualify the two
orders on all eight signed inputs. No sampling, cost-model tuning or new
performance claim. This is a common-domain original-compiler increment.
"""
import argparse
from collections import Counter
import dataclasses
import json
from pathlib import Path
import platform
import time
import stim
import pymatching

from common_ppm_contract import permute_joint_program,lifetime_ledger,native_route_meter
from circls_native_control import load_author,basis_view,evaluate,rank
from circls_partial_control import prepare,literal_joint_specs,record_fault,source_unitary
from public_partial_readout import load_partial_program
from public_clifford import logical_circuit
from run_circls_native_control import environment,normalize,sha,save
from run_circls_partial_control import artifact,journal

ROOT=Path(__file__).resolve().parent
DEFAULT=ROOT/'results/common_ppm_bv_2026-11-29'
SOURCE='benchmarks/public_2026-11-27/mqt/bv_n3_11.qasm'
POOL='results/public_bv_2026-11-27/candidate_pool.json'
CODE=['common_ppm_contract.py','run_common_ppm_bv.py','tests/test_common_ppm_contract.py',
      'circls_partial_control.py','circls_native_control.py','public_partial_readout.py',
      'public_clifford.py','run_circls_native_control.py','run_circls_partial_control.py',
      'requirements-lock.txt','requirements-circls-extra-2026-11-21.txt']
PROTOCOL=dict(id='complete_bv_common_ppm_full_lifetime_v1',family='bernstein_vazirani development',
    source=SOURCE,source_revision='8f919416457d76b256930443078334021634236f',
    source_policy='All9 original /13 lowered operations retained in full trace and tableau. Original2 outputs only; flag remains a live data patch.',
    domain='Pinned CircLS native reduced commuting joint-Z PPM IR; both complete permutations, not repeated nine gate-plan collapse.',
    candidates=[dict(id='ppm01',permutation=[0,1]),dict(id='ppm10',permutation=[1,0])],
    masks=list(range(8)),compile_ceiling=16,
    common_placement={'q0':[1,1],'q1':[3,1],'q2':[1,3]},
    birth_orientation={f'q{q}':'X_horizontal' for q in range(3)},
    lifetime={f'q{q}':[0,1] for q in range(3)},
    liveness='All three data patches initialized at start and retained through common final PPM. No early-free routing advantage.',
    parallel='Enabled in native builder. These two PPMs share q0, so disjoint-patch window rule requires separate windows; no artificial cap=1.',
    resource_limit='No new hardware cap. Fixed declared placement and all full physical footprints/holding intervals recorded. Common coordinate union is a catalogue, not a measured chip capacity.',
    baseline='Native schedule_ops choice on exactly this reduced Pauli stream; compile under the same placement/orientation/lifetime contract. Prior native optimized first-use reference remains archived separately.',
    budget='Both complete orders generated and qualified; resource selectors each inspect both rows. This is a complete two-order pool, not equal online CPU or full O3LS/SPARO reconstruction.',
    distance=3,noise='CircLS inject_uniform_noise p=0.001; do not mix with TQEC noise',
    decoder='ordinary uncorrelated PyMatching MWPM, both original outputs any-error target',
    units='PPM layer, native measurement-containing moment, and Stim TICK separate. CX step/H layer/block-z/QEC-round conversion=null.',
    shots=0,seeds=[],counts=None,confidence_interval=None,sampler_calls=0,
    raw_v1='stopped unchanged',calibration=False,held_out_sampling_allowed=False,mu=0,
    stop='Any incomplete source/output, reconstruction, resource, determinism, distance or fault mismatch stops without filtering a candidate.')


def inputs():
    program=load_partial_program(ROOT/SOURCE)
    rows=json.loads((ROOT/POOL).read_text())
    row=next(r for r in rows if r['candidate_id']=='b08')
    return program,row


def frozen(repo):
    e=environment(repo)
    e['common_code_sha256']={f:sha((ROOT/f).read_bytes()) for f in CODE+[SOURCE,POOL,
        'benchmarks/POST_REPORT_FAMILY_SPLIT_2026-11-27_BV.json']}
    e['author_api_hooks_sha256']=sha((repo/'docs/API_HOOKS.md').read_bytes())
    return e


def prepare_run(output,repo):
    if output.exists():raise FileExistsError('Preserve previous run; use fresh --output')
    if platform.python_version_tuple()[:2]!=('3','12'):raise ValueError('Python3.12 required')
    load_author(repo);env=frozen(repo)
    output.mkdir(parents=True);(output/'artifacts').mkdir()
    save(output/'protocol.json',PROTOCOL);save(output/'freeze.json',env)
    print('Frozen: two complete orders, all8 signed inputs,16 native builds,0 shots')


def compile_one(program,row,condition,mask,output):
    from circls import compile_ppm_sequence
    from circls.core.sequential_ppm_ls import SequentialPPMExperiment
    from circls.pipeline import graphlike_detectors_pass
    from circls.tools.evaluate import inject_uniform_noise
    from circls.metrics import experiment_stats
    start=time.perf_counter()
    base,reconstruction,trace,meta=prepare(program,row['plan'],mask,False)
    ordered,ordered_trace=permute_joint_program(base,trace,condition['permutation'])
    ledger=lifetime_ledger(ordered)
    prefix=stim.Circuit()
    for q in range(3):
        if mask>>q&1:prefix.append('X',[q])
    expected_tableau=(prefix+logical_circuit(program)).to_tableau()
    _,source_logical,_,_=source_unitary(program,row['plan'],mask)
    actual_tableau=source_logical.to_tableau()
    if actual_tableau!=expected_tableau or meta['source_tableau']!=str(expected_tableau):
        raise AssertionError('Complete-source tableau mismatch')
    generators=[dict(axis=axis,qubit=q,actual=str(getattr(actual_tableau,f'{axis}_output')(q)),
        expected=str(getattr(expected_tableau,f'{axis}_output')(q)))
        for q in range(3) for axis in ('x','z')]
    front_seconds=time.perf_counter()-start
    key=f'{condition["id"]}_m{mask}'
    kw=dict(distance=3,rounds=3,rounds_init=1,assignment='row_major',
        placement=PROTOCOL['common_placement'],orientation=PROTOCOL['birth_orientation'],
        lifetime=PROTOCOL['lifetime'],liveness=True,first_use_init=False,keep_patches=set(),
        parallel_steps=True,auto_rotate=False)
    journal(output,'compile_started',key=key)
    start=time.perf_counter()
    try:
        with native_route_meter(SequentialPPMExperiment) as routing:
            cp=compile_ppm_sequence(ordered,**kw)
        compile_seconds=time.perf_counter()-start
        journal(output,'compile_finished',key=key,seconds=compile_seconds,
                raw_native_ideal_sha256=sha(str(cp.circuit).encode()))
    except BaseException as e:
        journal(output,'compile_failed',key=key,error=repr(e),seconds=time.perf_counter()-start)
        raise
    start=time.perf_counter();cp.circuit=graphlike_detectors_pass(cp.circuit)
    detector_pass_seconds=time.perf_counter()-start
    cp.reconstruction=reconstruction;cp.m_load_trace=ordered_trace
    if normalize(cp.placement)!=PROTOCOL['common_placement'] or normalize(cp.lifetimes)!=PROTOCOL['lifetime']:
        raise AssertionError('Common placement/lifetime not enforced')
    start=time.perf_counter();specs=literal_joint_specs(cp)
    expected=[((mask>>r['qubit'])^(mask>>0)^1)&1 for r in meta['original_output_mapping']]
    got=evaluate(cp.circuit.reference_sample(),specs)
    if got!=expected or len(specs)!=2 or cp.program.num_data!=3:
        raise AssertionError('Incomplete original-output/flag contract')
    columns={};faults=[]
    for rec in sorted({i for ids,_ in specs for i in ids}):
        col=sum((rec in ids)<<k for k,(ids,_) in enumerate(specs))
        if rank(list(columns)+[col])>len(columns):columns[col]=rec
        if len(columns)==2:break
    for col,rec in columns.items():
        altered=evaluate(record_fault(cp.circuit,rec).reference_sample(),specs)
        delta=sum((a^b)<<k for k,(a,b) in enumerate(zip(got,altered)))
        if delta!=col:raise AssertionError('Literal physical fault not visible')
        faults.append(dict(record=rec,expected_flip_mask=col,actual_flip_mask=delta))
    if len(faults)!=2:raise AssertionError('Incomplete physical output rank')
    ideal=basis_view(cp.circuit,specs);ideal.detector_error_model()
    exact_seconds=time.perf_counter()-start
    start=time.perf_counter();noisy=inject_uniform_noise(ideal,.001)
    dem=noisy.detector_error_model(decompose_errors=True)
    pymatching.Matching.from_detector_error_model(dem)
    dem_seconds=time.perf_counter()-start
    start=time.perf_counter();distance=len(noisy.shortest_graphlike_error())
    if distance!=3:raise AssertionError('Incomplete output distance3')
    distance_seconds=time.perf_counter()-start
    resources=normalize(experiment_stats(cp.experiment,cp.circuit))
    hashes={name+'_sha256':artifact(output,obj,suffix) for name,obj,suffix in [
        ('native_ideal',cp.circuit,'.stim'),('ideal',ideal,'.stim'),('noisy',noisy,'.stim'),('dem',dem,'.dem')]}
    result=dict(key=key,candidate_id=condition['id'],permutation=condition['permutation'],input_mask=mask,
        source_sha256=program['source_sha256'],gate_plan_sha256=row['plan_sha256'],
        ppm_plan_sha256=sha(json.dumps(normalize(ordered),sort_keys=True).encode()),
        unitary_qasm_sha256=sha(meta['unitary_qasm'].encode()),**meta,
        full_source_generators=generators,native_program=normalize(ordered),
        native_reconstruction=normalize(reconstruction),native_m_load_trace=ordered_trace,
        native_placement=normalize(cp.placement),native_lifetimes=normalize(cp.lifetimes),
        protected_idle_ledger=ledger,native_routes=normalize(cp.routes),
        native_rotation_log=normalize(cp.experiment.rotation_log),
        literal_output_specs=specs,physical_outputs=got,expected_outputs=expected,
        physical_faults=faults,graphlike_distance=distance,physical_resources=resources,
        units=dict(cx_routing_steps=None,h_layers=None,template_block_z=None,qec_rounds=None,
            ppm_layers=len(ordered.ops),native_measurement_moments=cp.stats()['T1_rounds'],stim_tick=ideal.num_ticks),
        routing_meter=routing,
        timing=dict(frontend_seconds=front_seconds,physical_compile_inclusive_seconds=compile_seconds,
            native_route_result_seconds=routing['outer_route_seconds'],
            compile_other_seconds=compile_seconds-routing['outer_route_seconds'],
            graphlike_detector_pass_seconds=detector_pass_seconds,exact_validation_seconds=exact_seconds,
            noise_dem_decoder_construction_seconds=dem_seconds,distance_seconds=distance_seconds,
            online_scheduler_seconds=None,scorer_seconds=None,calibration_seconds=None,
            monte_carlo_seconds=None,decode_sampling_seconds=None),
        timing_policy='compile_inclusive = native_route_result + compile_other. Route hook is a disclosed partial routing boundary; scorer/online search not separately measured.',
        shots=0,counts=None,confidence_interval=None,**hashes)
    save(output/(key+'.json'),result)
    print(key,'distance3,rank2,full lifetime,physical faults PASS',flush=True)
    return result


def execute(output,repo):
    load_author(repo);old=json.loads((output/'freeze.json').read_text());current=frozen(repo)
    if current!=old or json.loads((output/'protocol.json').read_text())!=PROTOCOL:
        raise ValueError('Frozen source/environment/protocol changed')
    if (output/'journal.jsonl').exists():raise FileExistsError('Execution already started; preserve journal')
    program,row=inputs();records=[]
    for condition in PROTOCOL['candidates']:
        for mask in PROTOCOL['masks']:records.append(compile_one(program,row,condition,mask,output))
    main=[r for r in records if r['input_mask']==0]
    from common_physical_pool import catalogue,remap
    ideals=[stim.Circuit((output/'artifacts'/(r['ideal_sha256']+'.stim')).read_text()) for r in main]
    sites=catalogue(ideals);save(output/'device.json',dict(coordinates=sites,site_count=len(sites),
        role='Exact common coordinate catalogue; not a hardware cap',hardware_capacity=None))
    for r in main:
        for name in ('ideal','noisy'):
            c=stim.Circuit((output/'artifacts'/(r[name+'_sha256']+'.stim')).read_text())
            mapped,_=remap(c,sites)
            if str(c.detector_error_model(decompose_errors=True))!=str(mapped.detector_error_model(decompose_errors=True)):
                raise AssertionError('Common device remap changed complete DEM')
            r['common_'+name+'_sha256']=artifact(output,mapped,'.stim')
    native_prog,_,native_trace,_=prepare(program,row['plan'],0,True)
    matching=[r for r in main if r['native_program']==normalize(native_prog) and r['native_m_load_trace']==native_trace]
    if len(matching)!=1:raise AssertionError('Native scheduler reference absent from complete pool')
    baseline=matching[0]['candidate_id']
    pool=[dict(candidate_id=r['candidate_id'],is_native_reference=r['candidate_id']==baseline,
        source_sha256=r['source_sha256'],ppm_plan_sha256=r['ppm_plan_sha256'],
        ideal_sha256=r['ideal_sha256'],noisy_sha256=r['noisy_sha256'],dem_sha256=r['dem_sha256'],
        common_ideal_sha256=r['common_ideal_sha256'],common_noisy_sha256=r['common_noisy_sha256'],
        placement=r['native_placement'],lifetimes=r['native_lifetimes'],
        protected_idle=r['protected_idle_ledger'],units=r['units'],
        physical_site_count=r['physical_resources']['circuit']['qubits_allocated'],
        total_physical_holding_moments=r['physical_resources']['circuit']['qubit_rounds']) for r in main]
    save(output/'candidate_pool.json',pool)
    selections=[]
    for policy,fields in [('duration_then_holding',['stim_tick','holding']),('holding_then_duration',['holding','stim_tick'])]:
        start=time.perf_counter()
        def cost(r):return tuple(r['units']['stim_tick'] if f=='stim_tick' else r['total_physical_holding_moments'] for f in fields)
        best=min(map(cost,pool));ties=[r['candidate_id'] for r in pool if cost(r)==best]
        chosen=baseline if baseline in ties else ties[0]
        selections.append(dict(policy=policy,candidate_id=chosen,tied_optima=ties,budget=2,row_evaluations=2,
            seconds=time.perf_counter()-start,scope='Offline common-pool resource control, not online native-search/equal-CPU result'))
    save(output/'selections.json',selections)
    events=[json.loads(s) for s in (output/'journal.jsonl').read_text().splitlines()]
    if Counter(e['event'] for e in events)!={'compile_started':16,'compile_finished':16}:raise AssertionError('Compile accounting mismatch')
    summary=dict(status='complete',native_physical_compile_calls=len(records),candidate_count=2,
        signed_inputs_per_candidate=8,complete_source_operations=9,lowered_source_operations=13,
        original_output_rank=2,retained_data_including_flag=3,physical_fault_probes=sum(len(r['physical_faults']) for r in records),
        native_reference=baseline,all_source_sign_fault_distance_checks=True,
        unique_main_ideal_hashes=len({r['ideal_sha256'] for r in main}),
        unique_main_noisy_hashes=len({r['noisy_sha256'] for r in main}),
        common_catalogue_sites=len(sites),hardware_capacity=None,
        compilation_budget='16 qualification builds. Both2 orders retained; each offline resource control reads2 rows. No equal-CPU online claim.',
        new_shots=0,counts=None,confidence_interval=None,mu=0,held_out_sampling_allowed=False,
        decision='Common complete-public Pauli-IR/lifetime/placement now supports both full permutations. Keep rawv1 stopped; remaining original methods/hardware/online budget/calibration gates stay open.')
    save(output/'summary.json',summary);print(json.dumps(summary,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser(__doc__);p.add_argument('--output',type=Path,default=DEFAULT)
    p.add_argument('--author-repo',type=Path,default=ROOT.parent/'external/CircLS')
    g=p.add_mutually_exclusive_group(required=True);g.add_argument('--prepare',action='store_true');g.add_argument('--execute',action='store_true')
    a=p.parse_args();(prepare_run if a.prepare else execute)(a.output,a.author_repo)
