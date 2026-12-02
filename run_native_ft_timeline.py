"""Prepare/execute/replay one complete public native-order FT timing record.

This is a fresh reconstruction after lost uncommitted 12/01 artifacts. Never
use this run's paths, bytes, elapsed times or hashes as recovered 12/01 data.
"""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import json
import subprocess
import time
import traceback
import zipfile

import stim
from tqec import compile_block_graph
from tqec.utils.scale import LinearFunction

from native_trace import (ROOT, ROUTER, ORIGINAL_SHA, sha, prepare_worktree,
                          load_router, ledger)
from run_native_trace import environment, route, save
from run_original_objective import complete_source, trace_source
from public_clifford import load_program, graph_program
from schedule_circuit import component_correlation_surfaces
from native_ft_timeline import (native_geometry, lower_native_order, observe_compiler_slices,
                                compiler_timeline, signed_flow_check)

OUT = ROOT/'results/native_ft_timeline_2026-12-02'
PROFILE = ROOT/'profiles/native_hxcx_timeline_v2.json'
REFERENCE = ROOT/'archives/public_hs4_2026-11-02.zip'
CERT = 'results/public_hs4_2026-11-02/certificates/hs4_parallel_spacing3.json'
IDEAL = 'results/public_hs4_2026-11-02/samples/sample_70a458e34bcd6030dba418d421cf9ac2cae8078b26913581dfacdf85cc32f222_ideal.stim'
BACKEND_FILES = ['compile/graph.py', 'compile/tree/node.py', 'compile/tree/tree.py', 'computation/cube.py', 'computation/pipe.py']


def backend_hashes():
    import tqec
    root = Path(tqec.__file__).parent
    return {p: sha((root/p).read_bytes()) for p in BACKEND_FILES}


def frozen(out):
    p = json.loads((out/'protocol.json').read_text())
    assert sha((out/'protocol.json').read_bytes()) == json.loads((out/'freeze.json').read_text())['protocol_sha256']
    assert environment() == p['environment']
    assert backend_hashes() == p['backend_sha256']
    for f, h in p['code_sha256'].items():
        assert sha((ROOT/f).read_bytes()) == h, f
    assert sha(PROFILE.read_bytes()) == p['profile_sha256']
    assert sha((ROOT/p['source']).read_bytes()) == p['source_sha256']
    assert sha(REFERENCE.read_bytes()) == p['reference_sha256']
    assert subprocess.check_output(['git','-C',str(ROOT.parent/'external/wisq'),'rev-parse','HEAD'],text=True).strip() == p['wisq_commit']
    assert sha((ROOT.parent/'external/wisq'/ROUTER).read_bytes()) == ORIGINAL_SHA
    return p


def prepare(out, worktree):
    if out.exists(): raise FileExistsError('Fresh output required')
    profile = json.loads(PROFILE.read_text()); env = environment()
    source = ROOT/profile['source']; program = complete_source(source)
    assert load_program(source)['operations'] == program['operations']
    assert sha(source.read_bytes()) == profile['source_sha256']
    manifest = json.loads((ROOT/'archives/manifest.json').read_text())
    assert sha(REFERENCE.read_bytes()) == manifest[REFERENCE.name]['sha256']
    with zipfile.ZipFile(REFERENCE) as z:
        certificate=json.loads(z.read(CERT)); old=stim.Circuit(z.read(IDEAL).decode())
    old_meta=certificate['backend_meta']; qualification=certificate['physical_validation']
    assert old_meta['source_sha256']==program['source_sha256']
    assert old_meta['input_bases']==old_meta['output_bases']=='z'*program['logical_qubits']
    assert qualification['all_signed_inputs_passed'] and qualification['full_source_tableau_including_frame_passed']
    assert len(qualification['conjugate_x_generators'])==4 and qualification['shortest_graphlike_error']==3
    assert sha(str(old).encode())==certificate['ideal_circuit_sha256']
    target = prepare_worktree(ROOT.parent/'external/wisq', worktree)
    out.mkdir(parents=True)
    code = sorted({p.name for p in ROOT.glob('*.py')} | {'requirements-lock.txt',
        'profiles/native_hxcx_timeline_v2.json', 'patches/wisq-native-trace-v1.patch',
        'tests/test_native_ft_timeline.py'})
    save(out/'protocol.json', dict(id=profile['id'], prepared_utc=datetime.now(timezone.utc).isoformat(),
        base_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        source=profile['source'], source_revision=profile['source_revision'], source_sha256=sha(source.read_bytes()),
        profile_sha256=sha(PROFILE.read_bytes()), environment=env,
        wisq_commit='97c12a5e22cf16e37288c60a0a5735c58c6fe8ca',
        worktree=str(target), patched_router_sha256=sha((target/ROUTER).read_bytes()),
        architecture_sha256=sha((target/'src/wisq/architecture.py').read_bytes()),
        backend_sha256=backend_hashes(), code_sha256={f:sha((ROOT/f).read_bytes()) for f in code},
        reference_sha256=sha(REFERENCE.read_bytes()), reference_certificate=CERT, reference_ideal=IDEAL,
        reference_ideal_sha256=certificate['ideal_circuit_sha256'],
        complete_observable_basis=old_meta['external_flows'],input_bases='zzzz',output_bases='zzzz',
        cohort='seen_development', seed=profile['native_seed'], planned_routes=1, planned_physical_compilations=1,
        native_parameters=dict(temperature=10,cooling_rate=.1,termination_temp=.1,order_fraction=1,timeout_seconds=300,initial_order='random',reward='criticality',take_first_ms=False),
        stopping='One declared complete source; fail on legality/DAG/qualified-ideal/flow mismatch. No seed rescue, tuning, Monte Carlo or decoder.',
        budget='Qualification, not online method comparison. No cap or serial fallback. Native original enumeration/SA and existing state-seeded hooks.',
        historical_accounting=dict(date='2026-12-01',routes=2,physical_compilations=2,new_shots=0,
            raw_status='Lost after executor disconnect and workspace maintenance. Observations only in prior checkpoint; not recovered/recreated.'),
        new_shots=0,noise=None,decoder=None,noisy_sha256=None,dem_sha256=None,counts=None,ci=None,mu=0))
    save(out/'freeze.json', dict(protocol_sha256=sha((out/'protocol.json').read_bytes())))


def execute(out):
    p = frozen(out); profile = json.loads(PROFILE.read_text())
    raw = out/'artifacts'; raw.mkdir(exist_ok=False)
    journal = (out/'journal.jsonl').open('x')
    def event(stage, status, **kwargs):
        journal.write(json.dumps(dict(utc=datetime.now(timezone.utc).isoformat(),stage=stage,status=status,**kwargs))+'\n'); journal.flush()
    try:
        target = Path(p['worktree'])
        assert sha((target/ROUTER).read_bytes()) == p['patched_router_sha256']
        assert sha((target/'src/wisq/architecture.py').read_bytes()) == p['architecture_sha256']
        router = load_router(target, 'native_ft_20261202')
        program = complete_source(ROOT/p['source']); architecture, mapping = native_geometry(program, profile['spacing'])
        case = dict(program=program,architecture=architecture,mapping=mapping)
        save(raw/'input.json',case)
        event('native_route','start')
        native = route(router,case,p['seed'],True)
        save(raw/'native.json',native); event('native_route','complete',schedule_sha256=native['schedule_sha256'])
        began = time.perf_counter()
        native_ledger = ledger(router,program,architecture,mapping,native['steps'],native['observed'])
        source_trace = trace_source(program,native['steps'])
        plan, envelopes = lower_native_order(program,architecture,mapping,native['steps'],profile['spacing'])
        graph, ports, meta = graph_program(program,plan)
        lowering_seconds = time.perf_counter()-began
        save(raw/'native_ledger.json',native_ledger); save(raw/'source_trace.json',source_trace)
        save(raw/'plan.json',plan); save(raw/'envelopes.json',envelopes)
        save(raw/'compile_freeze.json',dict(plan_sha256=sha((raw/'plan.json').read_bytes()),
            protocol_sha256=sha((out/'protocol.json').read_bytes()),graph_sha256=sha(json.dumps(graph.to_dict(),sort_keys=True).encode())))
        event('physical_compile','start',plan_sha256=sha((raw/'plan.json').read_bytes()))
        began = time.perf_counter()
        surfaces = component_correlation_surfaces(graph)
        compiled = compile_block_graph(graph,observables=surfaces,block_temporal_height=LinearFunction(2,-1))
        tree = compiled.to_layer_tree()
        with observe_compiler_slices(tree) as chunks:
            circuit = tree.generate_circuit(k=profile['k'],database_path=None,reschedule_measurements=True)
        compile_seconds = time.perf_counter()-began
        meta.update(external_flows=[s.external_stabilizer(ports) for s in surfaces],
            num_qubits=circuit.num_qubits,num_ticks=circuit.num_ticks,
            num_observables=circuit.num_observables,num_detectors=circuit.num_detectors)
        (raw/'ideal.stim').write_text(str(circuit)+'\n'); save(raw/'meta.json',meta)
        (raw/'slices').mkdir()
        for z, cs in chunks.items():
            piece=stim.Circuit()
            for c in cs: piece+=c
            (raw/'slices'/f'{z:03}.stim').write_text(str(piece)+'\n')
        event('physical_compile','complete',ideal_sha256=sha(str(circuit).encode()))
        with zipfile.ZipFile(REFERENCE) as z:
            certificate=json.loads(z.read(CERT)); old=stim.Circuit(z.read(IDEAL).decode())
        if circuit != old or sha(str(circuit).encode()) != certificate['ideal_circuit_sha256']:
            raise ValueError('New physical circuit differs from qualified complete reference; stop')
        assert meta['external_flows']==p['complete_observable_basis']
        save(raw/'qualification_reuse.json',dict(reference_archive_sha256=p['reference_sha256'],
            certificate_path=CERT,certificate_sha256=sha(json.dumps(certificate,sort_keys=True).encode()),
            ideal_exact_match=True,full_z_basis=4,conjugate_x_generators=4,distance=3,
            scope='Exact previously qualified ideal circuit; no new noisy compilation or reuse of old noisy counts as new evidence.'))
        began=time.perf_counter(); timeline=compiler_timeline(program,plan,graph,meta,circuit,chunks)
        timeline_seconds=time.perf_counter()-began; save(raw/'timeline.json',timeline)
        began=time.perf_counter(); flows=signed_flow_check(circuit,meta,program)
        flow_seconds=time.perf_counter()-began; save(raw/'flows.json',flows)
        save(out/'timing.json',dict(**{k:v for k,v in native['timing'].items() if k!='physical_compile_seconds'},
            lowering_seconds=lowering_seconds,physical_compilation_seconds=compile_seconds,
            timeline_validation_seconds=timeline_seconds,stabilizer_flow_validation_seconds=flow_seconds,
            scope='Single serial qualification; scorer included in routing. Native-only compile zero is not full-pipeline compile time.'))
        save(out/'summary.json',dict(status='complete',metrics=timeline['metrics'],source_operations=len(program['operations']),
            operation_counts=program['operation_counts'],logical_h_wall_changes=len(timeline['logical_h_wall_changes']),
            native_schedule_sha256=native['schedule_sha256'],ideal_sha256=sha(str(circuit).encode()),
            plan_sha256=sha((raw/'plan.json').read_bytes()),time_profile_sha256=p['profile_sha256'],
            new_routes=1,new_physical_compilations=1,new_noisy_compilations=0,new_shots=0,sampler_calls=0,
            noisy_sha256=None,dem_sha256=None,counts=None,ci=None,mu=0,
            historical_lost_run=p['historical_accounting'],interpretation='Restricted native-group FT bridge qualified. No new scheduler or makespan improvement.'))
        event('qualification','complete')
        save(out/'artifact_hashes.json',{str(f.relative_to(raw)):sha(f.read_bytes()) for f in sorted(raw.rglob('*')) if f.is_file()})
        print(json.dumps(json.loads((out/'summary.json').read_text())),flush=True)
    except Exception:
        save(out/'failure.json',dict(traceback=traceback.format_exc()))
        event('qualification','failed'); raise
    finally:
        journal.close()


def verify(out):
    p=frozen(out); raw=out/'artifacts'; archive=ROOT/'archives'/(out.name+'.zip')
    if not raw.exists():
        manifest=json.loads((ROOT/'archives/manifest.json').read_text())[archive.name]
        assert sha(archive.read_bytes())==manifest['sha256']
        with zipfile.ZipFile(archive) as z:
            for member in z.namelist():
                path=ROOT/member
                assert path.is_relative_to(raw) and '..' not in Path(member).parts
                path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(z.read(member))
    for f,h in json.loads((out/'artifact_hashes.json').read_text()).items():
        assert sha((raw/f).read_bytes())==h,f
    case=json.loads((raw/'input.json').read_text()); program=complete_source(ROOT/p['source'])
    assert case['program']==program
    native=json.loads((raw/'native.json').read_text()); steps=native['steps']
    assert sha(json.dumps(steps).encode())==native['schedule_sha256']
    router=load_router(ROOT.parent/'external/wisq','native_ft_replay_20261202')
    assert ledger(router,program,case['architecture'],case['mapping'],steps,native['observed'])==json.loads((raw/'native_ledger.json').read_text())
    assert trace_source(program,steps)==json.loads((raw/'source_trace.json').read_text())
    plan,envelopes=lower_native_order(program,case['architecture'],case['mapping'],steps)
    assert plan==json.loads((raw/'plan.json').read_text()) and envelopes==json.loads((raw/'envelopes.json').read_text())
    graph,_,_=graph_program(program,plan); meta=json.loads((raw/'meta.json').read_text())
    circuit=stim.Circuit((raw/'ideal.stim').read_text())
    chunks={int(f.stem):[stim.Circuit(f.read_text())] for f in (raw/'slices').glob('*.stim')}
    assert compiler_timeline(program,plan,graph,meta,circuit,chunks)==json.loads((raw/'timeline.json').read_text())
    assert signed_flow_check(circuit,meta,program)==json.loads((raw/'flows.json').read_text())
    with zipfile.ZipFile(REFERENCE) as z: assert circuit==stim.Circuit(z.read(IDEAL).decode())
    journal=[json.loads(s) for s in (out/'journal.jsonl').read_text().splitlines()]
    assert [(r['stage'],r['status']) for r in journal]==[('native_route','start'),('native_route','complete'),('physical_compile','start'),('physical_compile','complete'),('qualification','complete')]
    summary=json.loads((out/'summary.json').read_text())
    assert summary['metrics']==json.loads((raw/'timeline.json').read_text())['metrics']
    assert summary['new_shots']==summary['mu']==summary['new_noisy_compilations']==0
    print('PASS: full32-source native-group FT timeline, exact qualified ideal,16 signed inputs/4 original outputs/4 physical faults. Replay0 routes/0 physical compilations/0 new shots.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(__doc__);parser.add_argument('action',choices=['prepare','execute','verify'])
    parser.add_argument('--output',type=Path,default=OUT)
    parser.add_argument('--worktree',type=Path,default=ROOT.parent/'external/wisq-native-ft-2026-12-02')
    a=parser.parse_args()
    if a.action=='prepare':prepare(a.output,a.worktree)
    elif a.action=='execute':execute(a.output)
    else:verify(a.output)
