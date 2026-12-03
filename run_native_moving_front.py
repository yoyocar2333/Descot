"""Freeze/run/replay one native movement-to-subsequent-CX qualification.

Two routes (original default hash, moved front); five complete ideal bases.
No equal-CPU comparison, Monte Carlo, noise, DEM, or selector tuning.
"""
import argparse
from datetime import datetime, timezone
import gzip
from importlib.metadata import distribution, version
import json
import os
from pathlib import Path
import platform
import random
import subprocess
import time
import traceback

import numpy as np
import stim
from tqec import compile_block_graph
from tqec.utils.scale import LinearFunction

from native_trace import ROOT, ROUTER, sha, load_router, prepare_worktree
from native_port_state import unchanged_search
from native_moving_front import MovingFront, lower_moving, graph_moving, moving_timeline
from native_identity_move import qualify_transfer
from native_fault_distance import PROFILE, certify
from native_ft_timeline import observe_compiler_slices
from run_native_identity_move import load_inputs, binary, save
from run_native_port_state import qualification_cases
from run_native_trace import route as default_route
from run_native_ft_timeline import backend_hashes
from public_clifford import component_correlation_surfaces
from saturation import routing_hooks

OUT=ROOT/'results/native_moving_front_2026-12-04'
WORK=ROOT.parent/'external/wisq-moving-front-2026-12-04'
PATCH=ROOT/'patches/wisq-native-port-state-v1.patch'
ATTEMPT=ROOT/'results/native_moving_front_2026-12-04_attempt1'


def environment():
    if platform.python_version()!='3.12.16':raise ValueError('This increment freezes Python3.12.16')
    versions={}
    for line in (ROOT/'requirements-lock.txt').read_text().splitlines():
        if '==' in line:
            name,expected=line.split('==');actual=version(name)
            if actual!=expected:raise ValueError('Locked dependency mismatch: '+name)
            versions[name]=actual
    commit=json.loads(distribution('tqec').read_text('direct_url.json'))['vcs_info']['commit_id']
    if commit!='50fa2210597632a79bd266b56a5fb8d9b00747bb':raise ValueError('Backend revision differs')
    return dict(python=platform.python_version(),dependencies=versions,tqec_commit=commit)


def prepare(out):
    if out.exists():raise FileExistsError('Fresh result required')
    case,_,_=load_inputs()
    if not WORK.exists():
        prepare_worktree(ROOT.parent/'external/wisq',WORK)
        subprocess.run(['git','-C',str(WORK),'apply',str(PATCH)],check=True)
    original=(ROOT.parent/'external/wisq'/ROUTER).read_bytes();patched=(WORK/ROUTER).read_bytes()
    preserved=unchanged_search(original,patched)
    if subprocess.check_output(['git','-C',str(WORK),'diff','--name-only'],text=True).splitlines()!=[ROUTER]:raise ValueError('Unexpected source edit')
    out.mkdir()
    code=sorted({p.name for p in ROOT.glob('*.py')}|{'requirements-lock.txt','tests/test_native_moving_front.py',
        'patches/wisq-native-trace-v1.patch','patches/wisq-native-port-state-v1.patch'})
    prior=ROOT/'results/native_port_state_2026-12-02'
    save(out/'protocol.json',dict(id='fixed_native_midprogram_identity_transfer_v2_ledger_fix',prepared_utc=datetime.now(timezone.utc).isoformat(),
        base_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        wisq_commit='97c12a5e22cf16e37288c60a0a5735c58c6fe8ca',upstream_sha256=sha(original),patched_sha256=sha(patched),
        environment=environment(),backend_sha256=backend_hashes(),code_sha256={f:sha((ROOT/f).read_bytes()) for f in code},
        input_artifact_sha256={f:sha((prior/'artifacts'/f).read_bytes()) for f in ['input.json','plan.json','routes.json']},
        source_revision='357b942396d5c2b7cbc1c229c585a6ef5ccaebac',source_sha256=case['program']['source_sha256'],
        architecture=case['architecture'],initial_mapping=case['mapping'],preserved_native_function_asts=preserved,
        seed=1,native_parameters=dict(temperature=10,cooling_rate=.1,termination_temp=.1,order_fraction=1,
            timeout_seconds=300,initial_order='random',reward='criticality',take_first_ms=False),
        default_hash=json.loads((prior/'artifacts/default_hs4.json').read_text())['schedule_sha256'],
        intervention=dict(after_source_cx=[8,9],before_source_cx=[20,21],move_qubit=0,input_xy=[0,0],output_xy=[1,0],
            orientation=0,duration_blocks_z=3,candidate_choice='scripted protocol qualification, not a movement optimizer'),
        qualification_cases=qualification_cases(case['program']),fault_support=PROFILE,
        timing_profile=dict(k=1,block_temporal_height=[2,-1],h_blocks_z=3,cx_blocks_z=3,transfer_blocks_z=3,
            scmr_to_tau=None,tau_to_qec=None,stim_tick_to_qec=None,nanoseconds=None,identity_rotation=None),
        attempt_sha256={str(f.relative_to(ATTEMPT)):sha(f.read_bytes()) for f in sorted(ATTEMPT.rglob('*')) if f.is_file()},
        revision_reason='v1 omitted leading QUBIT_COORDS in slice reconstruction; stopped after1 compiled/0 qualified cases. Preserve runtime/raw/journal; same routes/graphs/protocol. Reuse2 routes and1 exact compiled circuit; finish5 qualifications and4 compiles.',
        budget=dict(planned_routes=0,reused_routes=2,planned_physical_compiles=4,reused_physical_compiles=1,planned_phase_qualifications=5,planned_structural_scans=5,
            scope='Fixed small implementation gate; no equal-CPU performance comparison. Same native search params are not same CPU.'),
        stopping='One fixed complete public source, one move, seed1. Abort on any mismatch/incomplete route/unsupported footprint/basis/phase/distance. No alternative seeds, geometry, serial fallback, cap or tuning.',
        cohort='seen_development_only',noise=None,decoder=None,noisy_sha256=None,dem_sha256=None,counts=None,ci=None,
        new_shots=0,sampler_calls=0,new_noisy_compilations=0,dem_calls=0,mu=0))
    save(out/'freeze.json',dict(protocol_sha256=sha((out/'protocol.json').read_bytes())))


def frozen(out):
    p=json.loads((out/'protocol.json').read_text())
    assert sha((out/'protocol.json').read_bytes())==json.loads((out/'freeze.json').read_text())['protocol_sha256']
    assert environment()==p['environment'] and backend_hashes()==p['backend_sha256'] and PROFILE==p['fault_support']
    for f,h in p['code_sha256'].items():assert sha((ROOT/f).read_bytes())==h,f
    for f,h in p['input_artifact_sha256'].items():assert sha((ROOT/'results/native_port_state_2026-12-02/artifacts'/f).read_bytes())==h,f
    for f,h in p['attempt_sha256'].items():assert sha((ATTEMPT/f).read_bytes())==h,f
    return p


def moving_route(router,case):
    adapter=MovingFront(case['program'],case['architecture'],case['mapping']);trace=[]
    old_score=router.criticality_fast;score_seconds=0.0
    def score(*args):
        nonlocal score_seconds
        began=time.perf_counter()
        try:return old_score(*args)
        finally:score_seconds+=time.perf_counter()-began
    router.criticality_fast=score
    try:
        with routing_hooks(router,'original',1) as counts:
            began=time.perf_counter()
            steps,tried,interrupted=router.sim_anneal_route(case['program']['routing_gates'],case['architecture'],case['mapping'],
                10,.1,.1,1,300,'random','criticality',False,trace=trace,front_state=adapter)
            elapsed=time.perf_counter()-began
        if interrupted or not adapter.moved:raise ValueError('Incomplete fixed movement route')
    finally:router.criticality_fast=old_score
    npstate=np.random.get_state()
    return dict(steps=steps,front_states=adapter.states,observed=trace,counts=counts,orders_tried=tried,
        schedule_sha256=sha(json.dumps(steps).encode()),
        rng_final_sha256=sha(repr((random.getstate(),(npstate[0],npstate[1].tolist(),*npstate[2:]))).encode()),
        timing=dict(routing_wall_seconds=elapsed,scorer_inclusive_seconds=score_seconds,
            front_state_seconds=adapter.seconds,search_other_seconds=elapsed-score_seconds-adapter.seconds))


def run(out):
    p=frozen(out);case,_,_=load_inputs();raw=out/'artifacts';raw.mkdir(exist_ok=False)
    if sha((WORK/ROUTER).read_bytes())!=p['patched_sha256']:raise ValueError('Native patch differs')
    router=load_router(WORK,'moving_front_native');log=(out/'journal.jsonl').open('x')
    def event(stage,status,**kw):
        log.write(json.dumps(dict(utc=datetime.now(timezone.utc).isoformat(),stage=stage,status=status,**kw))+'\n')
        log.flush();os.fsync(log.fileno())
    def timed(stage,call,**kw):
        event(stage,'start',**kw);began=time.perf_counter()
        try:result=call()
        except BaseException:
            event(stage,'failed',elapsed_seconds=time.perf_counter()-began,**kw);raise
        elapsed=time.perf_counter()-began
        event(stage,'complete',elapsed_seconds=elapsed,**kw)
        return result,elapsed
    rows=[];timings=[]
    try:
        oldraw=ATTEMPT/'artifacts'
        default=json.loads((oldraw/'default.json').read_text());native=json.loads((oldraw/'native.json').read_text())
        assert default['schedule_sha256']==p['default_hash']
        for name in ['default.json','native.json']:save(raw/name,json.loads((oldraw/name).read_text()))
        event('native_route_reuse','complete',new_routes=0,previous_routes=2)
        (plan,routes),lower_seconds=timed('native_lowering',lambda:lower_moving(case['program'],case['architecture'],case['mapping'],native['steps'],native['front_states']))
        assert binary(plan)==(oldraw/'plan.json').read_bytes() and binary(routes)==(oldraw/'routes.json').read_bytes()
        save(raw/'input.json',case);save(raw/'plan.json',plan);save(raw/'routes.json',routes)
        specs=[]
        for basis in p['qualification_cases']:
            g,_,_=graph_moving(case['program'],plan,routes,case['architecture'],basis['input_bases'],basis['output_bases'])
            specs.append(dict(**basis,graph_sha256=sha(binary(g.to_dict()))))
        save(raw/'compile_freeze.json',dict(protocol_sha256=sha((out/'protocol.json').read_bytes()),
            plan_sha256=sha((raw/'plan.json').read_bytes()),routes_sha256=sha((raw/'routes.json').read_bytes()),cases=specs))
        for spec in specs:
            folder=raw/spec['id'];folder.mkdir()
            (g,ports,meta),graph_seconds=timed('graph_lowering',lambda:graph_moving(case['program'],plan,routes,case['architecture'],spec['input_bases'],spec['output_bases']),case=spec['id'])
            assert sha(binary(g.to_dict()))==spec['graph_sha256']
            def compile_case():
                surfaces=component_correlation_surfaces(g)
                compiled=compile_block_graph(g,observables=surfaces,block_temporal_height=LinearFunction(2,-1))
                tree=compiled.to_layer_tree()
                with observe_compiler_slices(tree) as chunks:
                    circuit=tree.generate_circuit(k=1,database_path=None,reschedule_measurements=True)
                meta.update(external_flows=[s.external_stabilizer(ports) for s in surfaces],num_qubits=circuit.num_qubits,
                    num_ticks=circuit.num_ticks,num_observables=circuit.num_observables,num_detectors=circuit.num_detectors)
                return circuit,chunks
            old_compile=json.loads((oldraw/'compile_freeze.json').read_text())
            assert spec==next(x for x in old_compile['cases'] if x['id']==spec['id'])
            if spec['id']=='original_z':
                prior=oldraw/spec['id'];circuit=stim.Circuit((prior/'ideal.stim').read_text());meta=json.loads((prior/'meta.json').read_text())
                chunks={int(f.stem):[stim.Circuit(f.read_text())] for f in (prior/'slices').glob('*.stim')}
                compile_seconds=None
                event('physical_compile_reuse','complete',case=spec['id'],new_compile=False,
                    prior_compile_seconds=next(e['elapsed_seconds'] for e in map(json.loads,(ATTEMPT/'journal.jsonl').read_text().splitlines()) if e['stage']=='physical_compile' and e['status']=='complete'))
            else:
                (circuit,chunks),compile_seconds=timed('physical_compile',compile_case,case=spec['id'])
            (folder/'ideal.stim').write_text(str(circuit)+'\n');save(folder/'meta.json',meta)
            (folder/'slices').mkdir()
            for z,parts in chunks.items():
                piece=stim.Circuit()
                for part in parts:piece+=part
                (folder/'slices'/f'{z:03}.stim').write_text(str(piece)+'\n')
            timeline,ledger_seconds=timed('timeline',lambda:moving_timeline(case['program'],plan,g,meta,circuit,chunks),case=spec['id'])
            save(folder/'timeline.json',timeline)
            qualification,phase_seconds=timed('full_phase_qualification',lambda:qualify_transfer(circuit,meta,case['program'],spec['target_generator']),case=spec['id'])
            save(folder/'qualification.json',qualification)
            ticks=sorted({0,1,2,circuit.num_ticks//2,circuit.num_ticks-3,circuit.num_ticks-2,circuit.num_ticks-1})
            (distance,catalogue),distance_seconds=timed('structural_distance',lambda:certify(circuit,crosscheck_ticks=ticks),case=spec['id'])
            save(folder/'distance.json',distance)
            (folder/'signature_classes.json.gz').write_bytes(gzip.compress(binary(catalogue),mtime=0))
            if distance['exact_distance_in_declared_fault_set']!=3:raise ValueError('Declared scoped distance3 failed')
            rows.append(dict(id=spec['id'],metrics=timeline['metrics'],graph_sha256=spec['graph_sha256'],
                ideal_sha256=sha(str(circuit).encode()),source_operations=len(timeline['source_events']),original_outputs=len(meta['terminal_readout']),
                scoped_fault_distance=3,fault_channels=distance['fault_channels'],observables=circuit.num_observables,detectors=circuit.num_detectors))
            timings.append(dict(case=spec['id'],graph_lowering_seconds=graph_seconds,physical_compile_seconds=compile_seconds,
                timeline_seconds=ledger_seconds,phase_qualification_seconds=phase_seconds,structural_distance_seconds=distance_seconds))
            save(out/'completed_cases.json',rows);save(out/'case_timing.json',timings)
            print(spec['id'],timeline['metrics'],flush=True)
        save(out/'timing.json',dict(default_native=default['timing'],moving_native=native['timing'],native_lowering_seconds=lower_seconds,
            physical_cases=timings,calibration_seconds=0,monte_carlo_seconds=0,decode_seconds=0,
            scope='Independent serial measured stages; journal persists each perf counter before artifact I/O. No equal-CPU comparison.'))
        save(out/'summary.json',dict(status='complete',cases=rows,source_sha256=p['source_sha256'],
            plan_sha256=sha((raw/'plan.json').read_bytes()),schedule_sha256=native['schedule_sha256'],
            new_routes=0,reused_routes=2,total_routes_this_increment=2,default_hash_checks=1,physical_compilations=4,reused_physical_compiles=1,total_physical_compiles_this_increment=5,phase_qualifications=5,structural_scans=5,
            new_shots=0,new_noisy_compilations=0,sampler_calls=0,dem_calls=0,mu=0,counts=None,ci=None,noisy_sha256=None,dem_sha256=None,
            interpretation='A fixed midprogram identity transfer updates native occupied faces and endpoints; complete source CX/H/readout follow on changed placement. Not a movement scheduler or makespan/decoded-error improvement.'))
        save(out/'artifact_hashes.json',{str(f.relative_to(raw)):sha(f.read_bytes()) for f in sorted(raw.rglob('*')) if f.is_file()})
        event('run','complete')
    except BaseException:
        save(out/'failure.json',dict(traceback=traceback.format_exc()));event('run','failed');raise
    finally:log.close()


def verify(out):
    p=frozen(out);raw=out/'artifacts';case,_,_=load_inputs()
    for f,h in json.loads((out/'artifact_hashes.json').read_text()).items():assert sha((raw/f).read_bytes())==h,f
    native=json.loads((raw/'native.json').read_text())
    plan,routes=lower_moving(case['program'],case['architecture'],case['mapping'],native['steps'],native['front_states'])
    assert binary(plan)==(raw/'plan.json').read_bytes() and binary(routes)==(raw/'routes.json').read_bytes()
    for spec in p['qualification_cases']:
        folder=raw/spec['id'];c=stim.Circuit((folder/'ideal.stim').read_text());meta=json.loads((folder/'meta.json').read_text())
        g,_,_=graph_moving(case['program'],plan,routes,case['architecture'],spec['input_bases'],spec['output_bases'])
        chunks={int(f.stem):[stim.Circuit(f.read_text())] for f in (folder/'slices').glob('*.stim')}
        assert binary(moving_timeline(case['program'],plan,g,meta,c,chunks))==(folder/'timeline.json').read_bytes()
        assert binary(qualify_transfer(c,meta,case['program'],spec['target_generator']))==(folder/'qualification.json').read_bytes()
        ticks=sorted({0,1,2,c.num_ticks//2,c.num_ticks-3,c.num_ticks-2,c.num_ticks-1});d,cat=certify(c,crosscheck_ticks=ticks)
        assert binary(d)==(folder/'distance.json').read_bytes()
        assert binary(cat)==gzip.decompress((folder/'signature_classes.json.gz').read_bytes())
        print('PASS',spec['id'],'complete source/state/timeline/phase/scoped distance;0route/compile/shots',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(__doc__);parser.add_argument('action',choices=['prepare','run','verify'])
    parser.add_argument('--output',type=Path,default=OUT);args=parser.parse_args()
    {'prepare':prepare,'run':run,'verify':verify}[args.action](args.output)
