"""Freeze and execute all84 existing native-author cases with an observer-only patch."""
import argparse
from datetime import datetime, timezone
from importlib.metadata import distribution, version
import json
from pathlib import Path
import platform
import random
import subprocess
import time
import zipfile

import numpy as np

from native_trace import ROOT, PATCH, ROUTER, ORIGINAL_SHA, sha, prepare_worktree, load_router, ledger
from saturation import routing_hooks
from run_original_objective import trace_source

OLD = ROOT / 'archives/author_native_two_2026-11-28.zip'
OUT = ROOT / 'results/native_trace_2026-11-30'
CODE = ['native_trace.py', 'run_native_trace.py', 'patches/wisq-native-trace-v1.patch',
        'tests/test_native_trace.py', 'saturation.py', 'validation.py', 'run_original_objective.py', 'core.py', 'requirements-lock.txt']


def save(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n')


def cases():
    manifest = json.loads((ROOT/'archives/manifest.json').read_text())
    if sha(OLD.read_bytes()) != manifest[OLD.name]['sha256']:
        raise ValueError('Frozen native reference archive changed')
    with zipfile.ZipFile(OLD) as z:
        return json.loads(z.read('results/author_native_two_2026-11-28/inputs.json'))


def environment():
    if platform.python_version() != '3.12.14':
        raise ValueError('Match frozen Python3.12.14')
    versions = {}
    for line in (ROOT/'requirements-lock.txt').read_text().splitlines():
        if '==' in line:
            name, expected = line.split('=='); actual = version(name)
            if actual != expected:
                raise ValueError(f'Locked dependency mismatch: {name}')
            versions[name] = actual
    tqec_url = json.loads(distribution('tqec').read_text('direct_url.json'))
    if tqec_url.get('vcs_info', {}).get('commit_id') != '50fa2210597632a79bd266b56a5fb8d9b00747bb':
        raise ValueError('Locked TQEC revision mismatch')
    versions['tqec_commit'] = tqec_url['vcs_info']['commit_id']
    return dict(python=platform.python_version(), dependencies=versions)


def prepare(out, worktree):
    if out.exists():
        raise FileExistsError('Fresh output required')
    env = environment(); cs = cases()
    for c in cs:
        if sha((ROOT/c['input_path']).read_bytes()) != c['input_sha256']:
            raise ValueError('Frozen source input changed')
    target = prepare_worktree(ROOT.parent/'external/wisq', worktree)
    out.mkdir(parents=True)
    save(out/'protocol.json', dict(id='native_observer_equivalence_v1',
        prepared_utc=datetime.now(timezone.utc).isoformat(), environment=env,
        base_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        worktree=str(target), upstream_sha256=ORIGINAL_SHA,
        architecture_sha256=sha((target/'src/wisq/architecture.py').read_bytes()),
        patched_router_sha256=sha((target/ROUTER).read_bytes()),
        code_sha256={f:sha((ROOT/f).read_bytes()) for f in CODE},
        reference_archive_sha256=sha(OLD.read_bytes()),
        cases=[dict(id=c['id'], seeds=c['seeds'], input_sha256=c['input_sha256']) for c in cs],
        variants=['untouched', 'patched_off', 'patched_on'], planned_executions=252,
        parameters=dict(temperature=10, cooling_rate=.1, termination_temp=.1, order_fraction=1,
                        timeout_seconds=300, initial_order='random', reward='criticality', take_first_ms=False),
        rng='Existing frozen original-control state-seeded protocol from saturation.routing_hooks(original). Same hook in all3 variants. Observer consumes no RNG.',
        comparison='All84 previously seen author case/seeds. Reproduce frozen full schedule hashes, search counts and final Python/NumPy RNG states. Not a new method or performance result.',
        timing='Serial runs; import/patch preparation excluded. Native route includes existing counter hooks and observer construction. Score calls timed inclusively; search_other=route-score. Ledger/source validation timed separately. No comparative CPU conclusion from single repeats.',
        units='Only original SCMR unit slots. FT makespan, orientation transitions, QEC, H-layer, block-z and Stim conversions remain null.',
        mu=0, new_shots=0, physical_compilations=0))
    save(out/'freeze.json', dict(protocol_sha256=sha((out/'protocol.json').read_bytes())))


def route(router, c, seed, observe):
    events = [] if observe else None
    old_score = router.criticality_fast; score_seconds = 0.0; score_calls = 0
    def timed_score(*args):
        nonlocal score_seconds, score_calls
        began = time.perf_counter()
        try:
            score_calls += 1
            return old_score(*args)
        finally:
            score_seconds += time.perf_counter()-began
    router.criticality_fast = timed_score
    try:
        with routing_hooks(router, 'original', seed) as counts:
            began = time.perf_counter()
            args = (c['program']['routing_gates'], c['architecture'], c['mapping'], 10, .1, .1, 1, 300, 'random', 'criticality', False)
            result = router.sim_anneal_route(*args, **({'trace':events} if observe else {}))
            wall = time.perf_counter()-began
    finally:
        router.criticality_fast = old_score
    steps, tried, interrupted = result
    if interrupted:
        raise RuntimeError('Native route interrupted; reject partial result')
    np_state = np.random.get_state()
    rng = sha(repr((random.getstate(), (np_state[0], np_state[1].tolist(), *np_state[2:]))).encode())
    return dict(steps=steps, orders_tried=tried, schedule_sha256=sha(json.dumps(steps).encode()),
        rng_final_sha256=rng, order_evaluations=counts['order_evaluations'],
        gate_route_calls=counts['gate_route_calls'], score_calls=score_calls,
        observed=events,
        timing=dict(routing_wall_seconds=wall, scorer_inclusive_seconds=score_seconds,
                    search_other_seconds=wall-score_seconds, calibration_seconds=0,
                    physical_compile_seconds=0, monte_carlo_seconds=0, decode_seconds=0))


def execute(out):
    if sha((out/'protocol.json').read_bytes()) != json.loads((out/'freeze.json').read_text())['protocol_sha256']:
        raise ValueError('Changed frozen protocol')
    p = json.loads((out/'protocol.json').read_text()); environment()
    for f, h in p['code_sha256'].items():
        if sha((ROOT/f).read_bytes()) != h:
            raise ValueError('Changed frozen code: '+f)
    target = Path(p['worktree'])
    if sha((target/ROUTER).read_bytes()) != p['patched_router_sha256']:
        raise ValueError('Patched source changed')
    for base in [target, ROOT.parent/'external/wisq']:
        if sha((base/'src/wisq/architecture.py').read_bytes()) != p['architecture_sha256']:
            raise ValueError('Architecture source changed')
    if sha((ROOT.parent/'external/wisq'/ROUTER).read_bytes()) != p['upstream_sha256'] or sha(OLD.read_bytes()) != p['reference_archive_sha256']:
        raise ValueError('Original/reference changed')
    cs = cases()
    if [dict(id=c['id'], seeds=c['seeds'], input_sha256=c['input_sha256']) for c in cs] != p['cases']:
        raise ValueError('Frozen cases changed')
    untouched = load_router(ROOT.parent/'external/wisq', 'native_trace_original')
    patched = load_router(target, 'native_trace_patched')
    records_dir = out/'records'; records_dir.mkdir(exist_ok=False); index = []
    with (out/'journal.jsonl').open('x') as journal:
        def event(**kw):
            journal.write(json.dumps(kw)+'\n'); journal.flush()
        for c in cs:
            for seed in c['seeds']:
                variants = {}
                for mode in p['variants']:
                    event(instance=c['id'],seed=seed,mode=mode,status='start')
                    r = route(untouched if mode=='untouched' else patched, c, seed, mode=='patched_on')
                    if r['schedule_sha256'] != c['reference'][str(seed)]:
                        raise ValueError('Frozen schedule mismatch')
                    variants[mode] = r
                    event(instance=c['id'],seed=seed,mode=mode,status='complete',schedule_sha256=r['schedule_sha256'])
                same = ['orders_tried','rng_final_sha256','order_evaluations','gate_route_calls','score_calls','schedule_sha256']
                if any(len({r[k] for r in variants.values()}) != 1 for k in same):
                    raise ValueError('Observer changed search or RNG')
                r = variants['patched_on']; began = time.perf_counter()
                checked = ledger(patched,c['program'],c['architecture'],c['mapping'],r['steps'],r['observed'])
                source = trace_source(c['program'],r['steps']); trace_seconds = time.perf_counter()-began
                record = dict(instance=c['id'],seed=seed,cohort='seen_development',
                    program=c['program'],architecture=c['architecture'],mapping=c['mapping'],
                    input_sha256=c['input_sha256'],source_trace=source,ledger=checked,
                    variants=variants,trace_validation_seconds=trace_seconds,
                    ideal_sha256=None,noisy_sha256=None,dem_sha256=None,new_shots=0)
                name=c['id']+f'_s{seed:02}.json'; save(records_dir/name, record)
                index.append(dict(instance=c['id'],seed=seed,depth=len(r['steps']),
                    schedule_sha256=r['schedule_sha256'],record_sha256=sha((records_dir/name).read_bytes()),
                    slots=len(checked['slots']),source_operations=len(source),
                    routed_operations=len(c['program']['routing_gates'])))
            print(c['id'],'all3 variants match',flush=True)
    save(out/'index.json',index)
    save(out/'summary.json',dict(status='complete',cases=len(cs),case_seeds=len(index),
        routing_executions=3*len(index),all_frozen_hashes_match=True,search_counts_and_rng_match=True,
        all_slot_transitions_valid=True,observed_slots=sum(r['slots'] for r in index),
        source_operation_occurrences=sum(r['source_operations'] for r in index),
        new_shots=0,physical_compilations=0,mu=0,
        interpretation='Observer-only native code integration passed. No new FT timing or scheduling improvement claim.'))
    print(json.dumps(json.loads((out/'summary.json').read_text())))


if __name__ == '__main__':
    parser=argparse.ArgumentParser(__doc__); parser.add_argument('--output',type=Path,default=OUT)
    parser.add_argument('--worktree',type=Path,default=ROOT.parent/'external/wisq-native-trace-2026-11-30')
    action=parser.add_mutually_exclusive_group(required=True); action.add_argument('--prepare',action='store_true'); action.add_argument('--execute',action='store_true')
    a=parser.parse_args()
    prepare(a.output,a.worktree) if a.prepare else execute(a.output)
