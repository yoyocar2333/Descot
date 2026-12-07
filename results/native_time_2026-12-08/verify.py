"""Read-only snapshot/source/native-clock verification; no experiment replay."""
import argparse,hashlib,importlib.util,json,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];OUT=Path(__file__).resolve().parent


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def read(name):return json.loads((OUT/name).read_text())


def verify(snapshot=True):
    began=time.perf_counter()
    if snapshot:
        for file,h in read('SNAPSHOT.json')['files'].items():assert sha(ROOT/file)==h,file
    spec=importlib.util.spec_from_file_location('frozen_native_clock_run',OUT/'run.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    p=read('protocol.json');assert m.environment()==p['environment'] and m.backend_hashes()==p['backend_sha256']
    for file,h in p['code_sha256'].items():assert sha(ROOT/file)==h,file
    prior=json.loads((ROOT/'results/native_graphstate_2026-12-07/protocol.json').read_text())['code_sha256']
    for file,h in prior.items():assert sha(ROOT/file)==h,file
    assert sha(OUT/'admission.json')==p['admission_sha256'] and sha(OUT/'profile.json')==p['profile_sha256']
    admission=read('admission.json');assert sha(ROOT/admission['source_generator'])==p['generator_sha256']==sha(OUT/'source/graphstate.py')
    assert sha(ROOT/'benchmarks/POST_REPORT_FAMILY_SPLIT_2026-11-18.json')==p['held_out_policy_sha256']
    source=OUT/'source/graphstate_n6_d3_s1.qasm';assert sha(source)==read('input.json')['source_sha256']
    assert sha(OUT/'program.json')==read('input.json')['program_sha256']
    with tempfile.TemporaryDirectory() as temp:
        rebuilt=m.expand_source(source,Path(temp)/'expanded.qasm')
    program=read('program.json')
    for key in ['source_sha256','original_source_sha256','operations','original_operations','source_expansion','operation_counts','original_operation_counts','terminal_readout','classical_bits','logical_qubits']:assert rebuilt[key]==program[key],key
    source_seconds=time.perf_counter()-began
    t=time.perf_counter();assert m.calibration(read('profile.json'))==read('calibration.json');calibration_seconds=time.perf_counter()-t
    native_lowering_seconds=clock_seconds=0
    for row in read('summary.json')['rows']:
        mode=row['mode'];record=read(mode+'_native.json');assert record['schedule_sha256']==row['schedule_sha256']
        assert sha(OUT/(mode+'_plan.json'))==row['plan_sha256'] and sha(OUT/(mode+'_routes.json'))==row['routes_sha256']
        t=time.perf_counter();plan,routes=m.lower_native(program,read('input.json')['architecture'],read('input.json')['mapping'],record['steps'],record['front_states']);native_lowering_seconds+=time.perf_counter()-t
        assert plan==read(mode+'_plan.json') and routes==read(mode+'_routes.json')
        t=time.perf_counter();prediction=m.estimate(program,plan,routes,read('profile.json'));clock_seconds+=time.perf_counter()-t
        assert json.loads(m.binary(prediction))==read(mode+'_clock.json')
    return dict(status='pass',old_emitted_records=39,new_source_original_ops=22,new_source_outputs=6,
        candidate_records=2,prior_runtime_hashes_verified=len(prior),
        independent_source_integrity_and_expansion_seconds=source_seconds,independent_calibration_seconds=calibration_seconds,
        independent_native_lowering_seconds=native_lowering_seconds,independent_clock_seconds=clock_seconds,
        total_seconds=time.perf_counter()-began,initial_research_calibration_seconds=None,
        timing_note='Initial calibration elapsed was not instrumented;independent replay timing is separate,not retroactively attributed to initial calibration.',
        new_routes=0,new_physical_compiles=0,new_physical_phase_or_fault_scans=0,new_shots=0,held_out_access=False,mu=0)


if __name__=='__main__':
    parser=argparse.ArgumentParser(__doc__);parser.add_argument('--record',action='store_true');args=parser.parse_args()
    if args.record and (OUT/'verification.json').exists():raise FileExistsError('Preserve recorded verification')
    result=verify(not args.record)
    if args.record:(OUT/'verification.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(json.dumps(result,sort_keys=True))
