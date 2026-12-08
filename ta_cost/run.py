"""Frozen, complete-source native DASCOT execution of the TA tile model.

python -m ta_cost.run --prepare OUT --worktree NEW_ISOLATED_PATH
python -m ta_cost.run --run OUT
python -m ta_cost.run --verify OUT
"""
import argparse
from datetime import datetime, timezone
from importlib.metadata import version
import json
from pathlib import Path
import platform
import subprocess
import time

from native_trace import ROOT, ROUTER, sha, prepare_worktree, load_router
from run_native_trace import cases, route as reference_route
from run_public_audit import inspect_qasm
from saturation import routing_hooks
from .model import TileClock, PROFILE, admit
from .verify import verify

PATCH = ROOT / 'patches/wisq-native-ta-cost-v1.patch'
SOURCE = ROOT / 'benchmarks/public_2026-11-02/qasmbench/qec_en_n5.qasm'
CASE = 'qec_en_n5_square_sparse'


def save(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n')


def environment():
    if platform.python_version_tuple()[:2] != ('3', '12'):
        raise ValueError('Python3.12 required')
    packages = {}
    for line in (ROOT / 'requirements-lock.txt').read_text().splitlines():
        if '==' in line:
            name, expected = line.split('==')
            packages[name] = version(name)
            if packages[name] != expected:
                raise ValueError('Locked dependency differs: ' + name)
    return dict(python=platform.python_version(), packages=packages)


def code_hashes():
    files = [*sorted((ROOT / 'ta_cost').glob('*.py')), ROOT / 'ta_cost/profile.json', PATCH,
             *[ROOT / f for f in ['native_trace.py', 'run_native_trace.py', 'run_public_audit.py', 'saturation.py', 'requirements-lock.txt']]]
    return {str(p.relative_to(ROOT)): sha(p.read_bytes()) for p in files}


def prepare(out, worktree):
    if out.exists() and any(out.iterdir()):
        raise FileExistsError('Fresh result directory required; never overwrite frozen results')
    env = environment()
    w = prepare_worktree(ROOT.parent / 'external/wisq', worktree)
    subprocess.run(['git', '-C', str(w), 'apply', str(PATCH)], check=True)
    out.mkdir(parents=True, exist_ok=True)
    c = next(c for c in cases() if c['id'] == CASE)
    p = dict(base_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        prepared_utc=datetime.now(timezone.utc).isoformat(), environment=env, worktree=str(w),
        case=CASE, source=str(SOURCE.relative_to(ROOT)), source_sha256=sha(SOURCE.read_bytes()),
        native_input=c, code_sha256=code_hashes(), native_original_sha256=sha((ROOT.parent / 'external/wisq' / ROUTER).read_bytes()),
        patched_router_sha256=sha((w / ROUTER).read_bytes()), time_profile=PROFILE,
        seeds=[1], repetitions=1, stop=dict(native_timeout_seconds=300, model_steps=10000, no_parameter_or_seed_retry=True),
        native_parameters=dict(temperature=10, cooling_rate=.1, termination_temp=.1, order_fraction=1,
            initial_order='random', reward='criticality', take_first_ms=False),
        controls=['original_unit_time', 'patched_off_unit_time', 'ta_tile_clock'],
        evidence_scope='New model implementation/complete-source example, not scheduler improvement or equal-CPU comparison',
        resource_scope='Original frozen square_sparse board9x9,5data patches,16factory sites; cold demand supply; no extra cap',
        development='Previously exposed QASMBench qec_en family, not held-out; reserved sources untouched',
        compile_timing='Warm-import in-memory QASM parse + full DAG admission + event-model initialization + native search/clock/lowering + result construction; excludes imports, git/setup, baseline controls, serialization/disk I/O and independent verification. Wall seconds, not CPU equality.',
        new_shots=0, physical_compiles=0, mu=0)
    save(out / 'protocol.json', p)
    save(out / 'freeze.json', dict(protocol_sha256=sha((out / 'protocol.json').read_bytes())))


def frozen(out):
    p = json.loads((out / 'protocol.json').read_text())
    if sha((out / 'protocol.json').read_bytes()) != json.loads((out / 'freeze.json').read_text())['protocol_sha256']:
        raise ValueError('Frozen protocol changed')
    if p['code_sha256'] != code_hashes() or sha(SOURCE.read_bytes()) != p['source_sha256']:
        raise ValueError('Frozen code/profile/source changed')
    return p


def execute(out):
    p = frozen(out)
    if (out / 'summary.json').exists() or (out / 'journal.jsonl').exists():
        raise FileExistsError('Run already started; preserve raw/stop records')
    environment()
    w = Path(p['worktree'])
    if sha((w / ROUTER).read_bytes()) != p['patched_router_sha256']:
        raise ValueError('Patched native code changed')
    original = load_router(ROOT.parent / 'external/wisq', 'ta_original')
    patched = load_router(w, 'ta_patched')
    c = p['native_input']
    with (out / 'journal.jsonl').open('x') as journal:
        def log(**kw):
            journal.write(json.dumps(dict(utc=datetime.now(timezone.utc).isoformat(), **kw)) + '\n')
            journal.flush()
            import os
            os.fsync(journal.fileno())
        controls = {}
        for label, router in [('original_unit_time', original), ('patched_off_unit_time', patched)]:
            log(action=label, status='start')
            r = reference_route(router, c, 1, False)
            save(out / (label + '.json'), r)
            if r['schedule_sha256'] != c['reference']['1']:
                raise ValueError('Original unit-time schedule hash differs')
            controls[label] = r
            log(action=label, status='complete', schedule_sha256=r['schedule_sha256'])
        for key in ['steps', 'orders_tried', 'rng_final_sha256', 'order_evaluations', 'gate_route_calls']:
            if controls['original_unit_time'][key] != controls['patched_off_unit_time'][key]:
                raise ValueError('Default-off native behavior changed: ' + key)
        log(action='ta_tile_clock', status='start')
        start = time.perf_counter()
        program = inspect_qasm(SOURCE)
        routed = admit(program)
        gates = [program['operations'][sid]['qubits'] for sid in routed]
        if gates != c['program']['routing_gates']:
            raise ValueError('Complete source projection differs from original native input')
        frontend_seconds = time.perf_counter() - start
        clock = TileClock(program, c['architecture'], c['mapping'], patched, p['stop']['model_steps'])
        observed = []
        original_score = patched.criticality_fast
        score_seconds = 0.0
        def score(*args):
            nonlocal score_seconds
            began = time.perf_counter()
            try:
                return original_score(*args)
            finally:
                score_seconds += time.perf_counter() - began
        patched.criticality_fast = score
        try:
            with routing_hooks(patched, 'original', 1) as stats:
                began = time.perf_counter()
                try:
                    steps, orders, interrupted = patched.sim_anneal_route(gates, c['architecture'], c['mapping'],
                        10, .1, .1, 1, 300, 'random', 'criticality', False, trace=observed, tile_clock=clock)
                except Exception as error:
                    save(out / 'stopped.json', dict(error=repr(error), time_step=clock.now, events=clock.events,
                        reservations=clock.reservations, source_events=clock.source_events, observed=observed,
                        compile_until_failure_seconds=time.perf_counter() - start))
                    log(action='ta_tile_clock', status='stopped', error=repr(error))
                    raise
                driver_seconds = time.perf_counter() - began
        finally:
            patched.criticality_fast = original_score
        if interrupted:
            log(action='ta_tile_clock', status='interrupted', model_time=clock.now)
            save(out / 'interrupted.json', dict(events=clock.events, source_events=clock.source_events, steps=steps))
            raise RuntimeError('Incomplete native route: reject makespan')
        record = clock.record()
        compile_seconds = time.perf_counter() - start
        timing = dict(compile_wall_seconds=compile_seconds, frontend_seconds=frontend_seconds,
            native_driver_inclusive_seconds=driver_seconds, time_model_lowering_seconds=clock.seconds,
            native_search_inclusive_seconds=driver_seconds - clock.seconds, scorer_inclusive_seconds=score_seconds,
            calibration_seconds=0, physical_compile_seconds=0, monte_carlo_seconds=0, decode_seconds=0)
        save(out / 'program.json', program)
        save(out / 'native.json', dict(steps=steps, observed=observed, orders_tried=orders,
            counters=stats, schedule_sha256=sha(json.dumps(steps).encode()), time_model_route_probes=clock.probe_calls))
        save(out / 'timeline.json', record)
        save(out / 'timing.json', timing)
        log(action='ta_tile_clock', status='complete', time_step=clock.now, compile_wall_seconds=compile_seconds)
        v_start = time.perf_counter()
        checked = verify(program, c['architecture'], c['mapping'], record)
        checked['verification_wall_seconds'] = time.perf_counter() - v_start
        save(out / 'verification.json', checked)
        save(out / 'summary.json', dict(source=p['source'], complete_source_operations=len(program['operations']),
            action_counts=record['action_counts'], time_step=clock.now, compile_wall_seconds=compile_seconds,
            original_scmr_slots=len(controls['original_unit_time']['steps']), native_launch_fronts=len(steps),
            new_native_routes=3, new_physical_compiles=0, new_shots=0, mu=0,
            source_sha256=p['source_sha256'], profile_sha256=p['code_sha256']['ta_cost/profile.json'],
            plan_sha256=sha((out / 'timeline.json').read_bytes()), ideal_sha256=None, noisy_sha256=None, dem_sha256=None,
            output_measurements=checked['outputs'], model_valid=True, physical_qualified=False,
            timing=timing, resource_model=p['resource_scope']))


def replay(out):
    p = frozen(out)
    program = json.loads((out / 'program.json').read_text())
    timeline = json.loads((out / 'timeline.json').read_text())
    checked = verify(program, p['native_input']['architecture'], p['native_input']['mapping'], timeline)
    clock = TileClock(program, p['native_input']['architecture'], p['native_input']['mapping'],
                      load_router(ROOT.parent / 'external/wisq', 'ta_replay'))
    native = json.loads((out / 'native.json').read_text())
    for front, step in zip(timeline['fronts'], native['steps']):
        while clock.now < front['time']:
            clock.local()
            ready = {i: program['operations'][sid]['qubits'] for i, sid in enumerate(clock.source_ids)
                     if sid not in clock.started and set(program['operations'][sid]['predecessors']) <= clock.done}
            clock.demand_supply(ready)
            clock.commit()
        clock.local()
        clock.launch(step)
        clock.commit()
    clock.finish()
    if json.loads(json.dumps(clock.record())) != {**timeline, 'fronts': [], 'scmr_native_launch_fronts': 0}:
        raise ValueError('Clock replay differs')
    return checked


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    for name in ['prepare', 'run', 'verify']:
        group.add_argument('--' + name, type=Path)
    parser.add_argument('--worktree', type=Path)
    args = parser.parse_args()
    if args.prepare:
        if args.worktree is None:
            parser.error('--prepare requires a new --worktree')
        prepare(args.prepare, args.worktree)
    elif args.run:
        execute(args.run)
    else:
        print(json.dumps(replay(args.verify), indent=2))
