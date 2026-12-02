"""Freeze/execute/replay native-port binding on one COMPLETE public source.

Three research routes: two existing default-mode hash checks, one oriented.
Five ideal physical compilations: original full-Z output and four conjugate-X
qualification circuits. No noise/DEM/distance experiment or sampler.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import random
import subprocess
import time
import traceback
import zipfile

import numpy as np
import stim
from tqec import compile_block_graph
from tqec.utils.scale import LinearFunction

from native_trace import ROOT,ROUTER,sha,load_router,prepare_worktree
from run_native_trace import environment,cases,route as default_route,save
from run_native_ft_timeline import backend_hashes
from run_original_objective import complete_source
from native_ft_timeline import native_geometry,observe_compiler_slices,compiler_timeline
from native_port_state import FrontState,lower_native,graph_native,unchanged_search
from native_port_validation import qualify
from public_clifford import load_program,logical_circuit
from saturation import routing_hooks
from schedule_circuit import component_correlation_surfaces

OUT=ROOT/'results/native_port_state_2026-12-02'
SOURCE='benchmarks/public_2026-11-02/qasmbench/hs4_n4.qasm'
WORK=ROOT.parent/'external/wisq-native-ports-2026-12-02'
PATCH=ROOT/'patches/wisq-native-port-state-v1.patch'


def qualification_cases(program):
    n=program['logical_qubits'];tableau=stim.Tableau.from_circuit(logical_circuit(program,False))
    result=[dict(id='original_z',input_bases='z'*n,output_bases='z'*n,target_generator=None)]
    for q in range(n):
        p=tableau.x_output(q);target='I'*q+'X'+'I'*(n-q-1)+str(p)[1:].replace('_','I')
        result.append(dict(id=f'conjugate_x{q}',input_bases='z'*q+'x'+'z'*(n-q-1),
            output_bases=str(p)[1:].replace('_','Z').lower(),target_generator=target))
    return result


def prepare(out,work):
    if out.exists():raise FileExistsError('Fresh result directory required')
    env=environment();program=complete_source(ROOT/SOURCE)
    if load_program(ROOT/SOURCE)['operations']!=program['operations']:raise ValueError('Full source frontend differs')
    if not work.exists():
        prepare_worktree(ROOT.parent/'external/wisq',work)
        subprocess.run(['git','-C',str(work),'apply',str(PATCH)],check=True)
    if subprocess.check_output(['git','-C',str(work),'rev-parse','HEAD'],text=True).strip()!='97c12a5e22cf16e37288c60a0a5735c58c6fe8ca':raise ValueError('Wrong upstream')
    if subprocess.check_output(['git','-C',str(work),'diff','--name-only'],text=True).splitlines()!=[ROUTER]:raise ValueError('Unexpected worktree edits')
    original=(ROOT.parent/'external/wisq'/ROUTER).read_bytes();patched=(work/ROUTER).read_bytes()
    preserved=unchanged_search(original,patched)
    architecture,mapping=native_geometry(program)
    old=json.loads((ROOT/'results/native_ft_timeline_2026-12-02/summary.json').read_text())
    reference=next(c for c in cases() if c['id']=='3_17_13_compact')
    code=sorted({f.name for f in ROOT.glob('*.py')}|{'requirements-lock.txt','tests/test_native_port_state.py',
        'patches/wisq-native-port-state-v1.patch','patches/wisq-native-trace-v1.patch'})
    out.mkdir(parents=True)
    save(out/'protocol.json',dict(id='native_ports_exact_xy_v1',prepared_utc=datetime.now(timezone.utc).isoformat(),
        base_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),environment=env,
        source=SOURCE,source_revision='357b942396d5c2b7cbc1c229c585a6ef5ccaebac',source_sha256=program['source_sha256'],
        worktree=str(work),upstream_sha256=sha(original),patched_sha256=sha(patched),
        architecture_source_sha256=sha((work/'src/wisq/architecture.py').read_bytes()),
        code_sha256={f:sha((ROOT/f).read_bytes()) for f in code},backend_sha256=backend_hashes(),
        architecture=architecture,mapping=mapping,seed=1,cohort='seen_development',
        native_parameters=dict(temperature=10,cooling_rate=.1,termination_temp=.1,order_fraction=1,
            timeout_seconds=300,initial_order='random',reward='criticality',take_first_ms=False),
        default_checks=[dict(id='hs4',schedule_sha256=old['native_schedule_sha256']),
                        dict(id=reference['id'],schedule_sha256=reference['reference']['1'])],
        preserved_native_function_asts=preserved,qualification_cases=qualification_cases(program),
        timing_profile=dict(id='native_ports_exact_xy_two_slice_v1',distance_nominal=3,k=1,spacing=3,
            block_temporal_height=[2,-1],h_stage_block_z=3,cx_stage_block_z=3,
            ls_makespan_tau=None,qec_rounds=None,ns=None,identity_patch_rotation=None,movement=None,verified_fault_distance=None),
        paths='Exact selected Dijkstra XY vertices, lifted at first turn by one forward odd-kink temporal edge. No added spatial vertices, canonical reroute, cap or serial fallback.',
        scope='Port-state/geometry implementation gate, not new scheduler or equal-CPU benefit. Active oriented profile is full H/X/CX/terminal readout; T/feedback preserved but rejected for physical lowering.',
        stopping='One fixed complete public source. Fail on source/state/path/graph/baseline/flow mismatch; no seed rescue. Exactly3 research routes/5 ideal compilations planned.',
        planned_routes=3,planned_ideal_compilations=5,new_shots=0,noise=None,decoder=None,
        new_noisy_compilations=0,noisy_sha256=None,dem_sha256=None,counts=None,ci=None,mu=0))
    save(out/'freeze.json',dict(protocol_sha256=sha((out/'protocol.json').read_bytes())))


def frozen(out):
    p=json.loads((out/'protocol.json').read_text())
    assert sha((out/'protocol.json').read_bytes())==json.loads((out/'freeze.json').read_text())['protocol_sha256']
    assert environment()==p['environment'] and backend_hashes()==p['backend_sha256']
    for f,h in p['code_sha256'].items():assert sha((ROOT/f).read_bytes())==h,f
    assert sha((ROOT/SOURCE).read_bytes())==p['source_sha256']
    assert sha((ROOT.parent/'external/wisq'/ROUTER).read_bytes())==p['upstream_sha256']
    return p


def oriented_route(router,case,seed):
    adapter=FrontState(case['program'],case['mapping']);events=[];score=router.criticality_fast;score_seconds=0.0
    def timed(*args):
        nonlocal score_seconds
        began=time.perf_counter()
        try:return score(*args)
        finally:score_seconds+=time.perf_counter()-began
    router.criticality_fast=timed
    try:
        with routing_hooks(router,'original',seed) as counts:
            began=time.perf_counter()
            steps,tried,interrupted=router.sim_anneal_route(case['program']['routing_gates'],case['architecture'],case['mapping'],
                10,.1,.1,1,300,'random','criticality',False,trace=events,front_state=adapter)
            seconds=time.perf_counter()-began
        if interrupted:raise RuntimeError('Partial native route rejected')
    finally:router.criticality_fast=score
    return dict(steps=steps,observed=events,front_states=adapter.states,orders_tried=tried,
        schedule_sha256=sha(json.dumps(steps).encode()),counts=counts,
        rng_final_sha256=sha(repr((random.getstate(),np.random.get_state())).encode()),
        timing=dict(routing_wall_seconds=seconds,scorer_inclusive_seconds=score_seconds,
            front_state_seconds=adapter.seconds,search_other_seconds=seconds-score_seconds-adapter.seconds))


def execute(out):
    p=frozen(out);work=Path(p['worktree']);assert sha((work/ROUTER).read_bytes())==p['patched_sha256']
    assert sha((work/'src/wisq/architecture.py').read_bytes())==p['architecture_source_sha256']
    router=load_router(work,'native_port_research');program=complete_source(ROOT/SOURCE)
    case=dict(program=program,architecture=p['architecture'],mapping=p['mapping'])
    raw=out/'artifacts';raw.mkdir(exist_ok=False);save(raw/'input.json',case)
    journal=(out/'journal.jsonl').open('x')
    def event(stage,status,**kw):
        journal.write(json.dumps(dict(utc=datetime.now(timezone.utc).isoformat(),stage=stage,status=status,**kw))+'\n');journal.flush()
    try:
        reference=next(c for c in cases() if c['id']=='3_17_13_compact')
        for label,c,expected in [('hs4',case,p['default_checks'][0]['schedule_sha256']),
                                 ('3_17_13_compact',reference,p['default_checks'][1]['schedule_sha256'])]:
            event('default_route','start',case=label)
            r=default_route(router,c,1,True);save(raw/('default_'+label+'.json'),r)
            if r['schedule_sha256']!=expected:raise ValueError('Default original schedule hash changed')
            event('default_route','complete',case=label,schedule_sha256=r['schedule_sha256'])
        event('oriented_route','start')
        r=oriented_route(router,case,1);save(raw/'native.json',r);event('oriented_route','complete',schedule_sha256=r['schedule_sha256'])
        began=time.perf_counter();plan,routes=lower_native(program,p['architecture'],p['mapping'],r['steps'],r['front_states'])
        lower_seconds=time.perf_counter()-began
        save(raw/'plan.json',plan);save(raw/'routes.json',routes)
        save(raw/'compile_freeze.json',dict(plan_sha256=sha((raw/'plan.json').read_bytes()),
            routes_sha256=sha((raw/'routes.json').read_bytes()),qualification_cases=p['qualification_cases'],
            protocol_sha256=sha((out/'protocol.json').read_bytes())))
        timings={};compiled_records=[]
        for spec in p['qualification_cases']:
            folder=raw/spec['id'];folder.mkdir()
            began=time.perf_counter();graph,ports,meta=graph_native(program,plan,routes,spec['input_bases'],spec['output_bases'])
            graph_seconds=time.perf_counter()-began
            event('ideal_compile','start',case=spec['id']);began=time.perf_counter()
            surfaces=component_correlation_surfaces(graph)
            compiled=compile_block_graph(graph,observables=surfaces,block_temporal_height=LinearFunction(2,-1))
            tree=compiled.to_layer_tree()
            with observe_compiler_slices(tree) as chunks:
                circuit=tree.generate_circuit(k=1,database_path=None,reschedule_measurements=True)
            compile_seconds=time.perf_counter()-began
            meta.update(external_flows=[s.external_stabilizer(ports) for s in surfaces],
                num_qubits=circuit.num_qubits,num_ticks=circuit.num_ticks,
                num_observables=circuit.num_observables,num_detectors=circuit.num_detectors)
            (folder/'ideal.stim').write_text(str(circuit)+'\n');save(folder/'meta.json',meta)
            (folder/'slices').mkdir()
            for iz,parts in chunks.items():
                part=stim.Circuit()
                for c in parts:part+=c
                (folder/'slices'/f'{iz:03}.stim').write_text(str(part)+'\n')
            timeline=compiler_timeline(program,plan,graph,meta,circuit,chunks);save(folder/'timeline.json',timeline)
            timings[spec['id']]=dict(graph_lowering_seconds=graph_seconds,physical_compilation_seconds=compile_seconds)
            event('ideal_compile','complete',case=spec['id'],ideal_sha256=sha(str(circuit).encode()))
            compiled_records.append((spec,folder,circuit,meta,timeline))
        for spec,folder,circuit,meta,timeline in compiled_records:
            event('ideal_qualification','start',case=spec['id']);began=time.perf_counter()
            q=qualify(circuit,meta,program,spec['target_generator']);elapsed=time.perf_counter()-began
            save(folder/'qualification.json',q);timings[spec['id']]['ideal_qualification_seconds']=elapsed
            event('ideal_qualification','complete',case=spec['id'])
        main=compiled_records[0];old=json.loads((ROOT/'results/native_ft_timeline_2026-12-02/summary.json').read_text())
        save(out/'timing.json',dict(native=r['timing'],lowering_seconds=lower_seconds,physical_cases=timings,
            calibration_seconds=0,monte_carlo_seconds=0,decode_seconds=0,
            scope='Serial route/lowering/physical compilation, qualification separately timed. No equal-CPU method comparison.'))
        save(out/'summary.json',dict(status='complete',source_operations=len(program['operations']),
            original_outputs=len(program['terminal_readout']),default_hash_checks_passed=2,
            oriented_schedule_sha256=r['schedule_sha256'],plan_sha256=sha((raw/'plan.json').read_bytes()),
            metrics=main[4]['metrics'],previous_canonical_metrics=old['metrics'],
            previous_canonical_ideal_sha256=old['ideal_sha256'],
            physical_cases=[dict(id=spec['id'],ideal_sha256=sha(str(c).encode()),metrics=t['metrics']) for spec,folder,c,meta,t in compiled_records],
            all_native_xy_preserved=True,identity_rotations=None,movements=None,
            nominal_distance=3,verified_fault_distance=None,research_routes=3,ideal_physical_compilations=5,
            new_noisy_compilations=0,new_shots=0,sampler_calls=0,counts=None,ci=None,noisy_sha256=None,dem_sha256=None,mu=0,
            interpretation='Native orientation/actual-path implementation gate and complete ideal/phase/probe checks; no measured fault distance, time-aware gain or decoded-error claim.'))
        save(out/'artifact_hashes.json',{str(f.relative_to(raw)):sha(f.read_bytes()) for f in sorted(raw.rglob('*')) if f.is_file()})
        event('run','complete');print(json.dumps(json.loads((out/'summary.json').read_text())),flush=True)
    except Exception:
        save(out/'failure.json',dict(traceback=traceback.format_exc()));event('run','failed');raise
    finally:journal.close()


def verify(out):
    p=frozen(out);raw=out/'artifacts'
    for f,h in json.loads((out/'artifact_hashes.json').read_text()).items():assert sha((raw/f).read_bytes())==h,f
    case=json.loads((raw/'input.json').read_text());r=json.loads((raw/'native.json').read_text())
    assert case['program']==complete_source(ROOT/SOURCE)
    plan,routes=lower_native(case['program'],case['architecture'],case['mapping'],r['steps'],r['front_states'])
    assert plan==json.loads((raw/'plan.json').read_text()) and routes==json.loads((raw/'routes.json').read_text())
    for spec in p['qualification_cases']:
        folder=raw/spec['id'];meta=json.loads((folder/'meta.json').read_text())
        graph,_,_=graph_native(case['program'],plan,routes,spec['input_bases'],spec['output_bases'])
        circuit=stim.Circuit((folder/'ideal.stim').read_text())
        chunks={int(f.stem):[stim.Circuit(f.read_text())] for f in (folder/'slices').glob('*.stim')}
        assert compiler_timeline(case['program'],plan,graph,meta,circuit,chunks)==json.loads((folder/'timeline.json').read_text())
        assert qualify(circuit,meta,case['program'],spec['target_generator'])==json.loads((folder/'qualification.json').read_text())
    print('PASS: native actual-XY full-source graph/timeline, all5 ideal/basis/probe cases; replay0 routing/0 physical compilation/0 new shots.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(__doc__);parser.add_argument('action',choices=['prepare','execute','verify'])
    parser.add_argument('--output',type=Path,default=OUT);parser.add_argument('--worktree',type=Path,default=WORK)
    a=parser.parse_args()
    if a.action=='prepare':prepare(a.output,a.worktree)
    elif a.action=='execute':execute(a.output)
    else:verify(a.output)
