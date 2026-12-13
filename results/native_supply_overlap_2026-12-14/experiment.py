"""Frozen paired development pilot. Python 3.12, one POSIX CPU second per warm compile."""
from datetime import datetime, timezone
import gzip
import importlib.metadata as md
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OLD = ROOT / 'results/native_reward_cpu_2026-12-13'
CCX = ROOT / 'results/ta_ccx_2026-12-13'
UP = ROOT.parent / 'external/wisq'
WORK = UP.parent / 'wisq-supply-20261214'
SRC = ROOT / 'benchmarks/public_2026-11-02/qasmbench/simon_n6.qasm'
sys.path[:0] = [str(ROOT), str(HERE), str(OLD), str(CCX)]


def module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


prev = module(OLD/'run.py', 'cpu_observer')
graph = module(ROOT/'results/ta_event_graph_2026-12-11/run.py', 'supply_dag')
from native_trace import ORIGINAL_SHA, ROUTER, prepare_worktree, load_router, sha
from run_native_trace import route
from run_native_identity_move import binary
from run_original_objective import complete_source
from saturation import routing_hooks
from ta_cost.run import environment
from ta_cost.model import PROFILE
from lowering import lower
from cpu_budget import CPUBudget
from overlap import SupplyClock, EARLY

ORDER = [['demand','overlap'], ['overlap','demand'], ['demand','overlap']]
BASE = 'cb178d6b05835c5409e2a55b5807b1e517c10b2b'


def require(ok, label):
    if not ok:
        raise ValueError(label)


def write(path, data):
    with path.open('xb') as dst:
        dst.write(data)


def read(path):
    return json.loads(path.read_bytes())


def git(repo, *args):
    return subprocess.check_output(['git', '-C', str(repo), *args])


def deps():
    env = environment()
    url = json.loads(md.distribution('tqec').read_text('direct_url.json'))
    env['tqec'] = url['vcs_info']['commit_id']
    require(env['tqec'] == '50fa2210597632a79bd266b56a5fb8d9b00747bb', 'TQEC revision')
    return env


def rig():
    old = read(OLD/'protocol.json')
    require(git(UP,'rev-parse','HEAD').decode().strip() == old['native_revision'], 'wisq revision')
    require(not git(UP,'status','--porcelain') and sha((UP/ROUTER).read_bytes()) == ORIGINAL_SHA, 'upstream')
    if not WORK.exists():
        prepare_worktree(UP, WORK)
        git(WORK, 'apply', str(ROOT/'patches/wisq-native-ta-cost-v1.patch'))
    require(git(WORK,'rev-parse','HEAD') == git(UP,'rev-parse','HEAD'), 'worktree revision')
    require(git(WORK,'diff','HEAD','--') == (OLD/'native.diff').read_bytes(), 'working patch')
    require(sha((WORK/ROUTER).read_bytes()) == old['patched_router_sha256'], 'patched router')
    require((WORK/'src/wisq/architecture.py').read_bytes() == (UP/'src/wisq/architecture.py').read_bytes(), 'architecture')
    return old


def prepare(out):
    old = rig()
    # Include local imports and the whole verifier, with a fixed list for full or sparse checkouts.
    files = {Path(m.__file__).resolve() for m in tuple(sys.modules.values())
             if getattr(m, '__file__', None) and Path(m.__file__).resolve().parent in
             {ROOT, HERE, OLD, CCX, ROOT/'ta_cost'}}
    files.update([HERE/'check.py', HERE/'test_overlap.py', Path(graph.__file__),
                  ROOT/'requirements-lock.txt', ROOT/'ta_cost/profile.json',
                  ROOT/'patches/wisq-native-ta-cost-v1.patch', ROOT/'patches/wisq-native-trace-v1.patch',
                  OLD/'native.diff', OLD/'protocol.json', OLD/'default_off.json',
                  CCX/'lowered.qasm', CCX/'timeline.json', SRC])
    protocol = dict(base=BASE, environment=deps(), seed=1, cpu_limit_seconds=1.0,
        compile_order=ORDER, native_parameters=old['native_parameters'], max_steps=10000,
        native_revision=old['native_revision'], source_revision=old['source_revision'],
        source_sha256=old['source_sha256'], architecture_sha256=sha((UP/'src/wisq/architecture.py').read_bytes()),
        original_sha256=ORIGINAL_SHA, patched_sha256=old['patched_router_sha256'],
        input_sha256={str(p.relative_to(ROOT)):sha(p.read_bytes()) for p in sorted(files)},
        case_sha256=sha(binary(old['case'])), profiles={m:sha(binary(v)) for m,v in [('demand',PROFILE),('overlap',EARLY)]},
        baseline='Unmodified native criticality + cold demand. Must match old uncapped timeline bytes.',
        intervention='Additional cold supply check after successful CX launch for unstarted T/TDG with a sole launched CX parent. No other release changes.',
        invariant='Original 9x9, mapping, 6 data, 16 cold factory sites, no added cap. Same ideal tracked correction. No preloaded states. No reward changes.',
        comparison='One seen complete Simon development pair. Three serial warm repeats. Lower full TA makespan wins. Report any change to ordered trials and routes. No tuning/retries.',
        validation='Prior unit hashes first. Require all 56 source operations, six outputs, operator/POVM, resources, DAG, deterministic repeats and final CPU check; no partial result.',
        timing='Input reads, CCX, native driver, clock, observer and ledger inside. Imports, setup, controls, mapping reuse, result writes and validation outside. Same CPU ceiling, not equal consumption.',
        gates='TA model only. Unknown physical timing, no sampling, no held-out.', mu=0, new_shots=0,
        prepared_utc=datetime.now(timezone.utc).isoformat())
    out.mkdir(exist_ok=True)
    write(out/'protocol.json', binary(protocol))
    write(out/'freeze.sha256', (sha(binary(protocol))+'\n').encode())


def frozen(out):
    require(sha((out/'protocol.json').read_bytes()) == (out/'freeze.sha256').read_text().strip(), 'freeze')
    p = read(out/'protocol.json')
    for path, digest in p['input_sha256'].items():
        require(sha((ROOT/path).read_bytes()) == digest, path)
    require(deps() == p['environment'], 'dependencies')
    require(sha((UP/'src/wisq/architecture.py').read_bytes()) == p['architecture_sha256'], 'ports')
    require(sha((UP/ROUTER).read_bytes()) == p['original_sha256'], 'router')
    case = read(OLD/'protocol.json')['case']
    require(sha(binary(case)) == p['case_sha256'] and sha(SRC.read_bytes()) == p['source_sha256'], 'source')
    return p, case


def compile_one(p, case, router, mode, guard):
    with guard:
        start = time.perf_counter()
        text, meta = lower(SRC)
        require(text == (CCX/'lowered.qasm').read_text(), 'CCX expansion')
        program = complete_source(CCX/'lowered.qasm')
        require(program == case['program'], 'program')
        front_end = time.perf_counter()-start
        clock = SupplyClock(program, case['architecture'], case['mapping'], router, p['max_steps'], mode=mode)
        trace = []
        with routing_hooks(router, 'original', p['seed']) as counts:
            with prev.observe(router, clock, 'criticality') as (pools, times):
                with guard.checkpoints(router, clock):
                    start = time.perf_counter()
                    steps, tried, interrupted = router.sim_anneal_route(
                        program['routing_gates'], case['architecture'], case['mapping'],
                        10, .1, .1, 1, 300, 'random', 'criticality', False, trace=trace, tile_clock=clock)
                    driver = time.perf_counter()-start
        require(not interrupted, 'No partial output')
        timeline = clock.record()
    require(guard.accepted, 'CPU acceptance')
    # Disjoint subtractions within the native driver. Never sum inclusive clocks.
    timing = dict(compile_wall_s=guard.elapsed_wall, compile_cpu_s=guard.elapsed_cpu, frontend_s=front_end,
                  driver_inclusive_s=driver, clock_lowering_including_probes_s=clock.seconds,
                  routing_excluding_clock_scorer_observer_s=driver-clock.seconds-times['scorer_inclusive_seconds']-times['pool_observer_seconds'],
                  setup_and_ledger_residual_s=guard.elapsed_wall-driver-front_end, **times,
                  calibration_s=None, physical_compile_s=None, monte_carlo_s=None, decode_s=None)
    return dict(mode=mode, budget=guard.record(), timing=timing, steps=steps, tried=tried,
                counters=counts, probe_calls=clock.probe_calls, trace=trace, pools=pools,
                timeline=timeline, supply=clock.orders, raw_timeline_sha256=sha(binary(timeline)),
                plan_sha256=sha(binary(steps)), meta_sha256=sha(binary(meta)))


def run(out):
    p, case = frozen(out)
    rig()
    ref = read(OLD/'default_off.json')
    router = load_router(WORK, 'cx_release_patched')
    raw = {}
    def log(kind, **values):
        with (out/'journal.jsonl').open('a') as f:
            f.write(json.dumps(dict(utc=datetime.now(timezone.utc).isoformat(), kind=kind, **values))+'\n')
            f.flush()
            os.fsync(f.fileno())
    write(out/'journal.jsonl', b'')
    try:
        for name, module_ in [('original',load_router(UP,'cx_release_original')),('off',router)]:
            log('control_start', name=name)
            result = route(module_, case, p['seed'], False)
            raw[name] = result
            for k in ['steps','schedule_sha256','orders_tried','order_evaluations','gate_route_calls','rng_final_sha256']:
                require(graph.normalized(result[k]) == ref[k], 'unit control '+k)
            log('control_pass', name=name, hash=result['schedule_sha256'])
        lower(SRC)
        for i, modes in enumerate(p['compile_order']):
            for mode in modes:
                key = mode+str(i)
                log('compile_start', key=key)
                guard = CPUBudget(p['cpu_limit_seconds'])
                raw[key] = compile_one(p, case, router, mode, guard)
                if mode == 'demand':
                    require(binary(raw[key]['timeline']) == (CCX/'timeline.json').read_bytes(), 'uncapped baseline')
                log('compile_complete', key=key, hash=raw[key]['raw_timeline_sha256'])
    except BaseException:
        log('stopped', error=traceback.format_exc(), acceptance=guard.record() if 'guard' in locals() else None)
        raise
    finally:
        write(out/'raw.json.gz', gzip.compress(binary(raw), mtime=0))
    log('finished', raw_sha256=sha((out/'raw.json.gz').read_bytes()))


if __name__ == '__main__':
    from argparse import ArgumentParser
    parser = ArgumentParser()
    parser.add_argument('action', choices=('prepare','run'))
    parser.add_argument('--out', type=Path, default=HERE)
    args = parser.parse_args()
    {'prepare': prepare, 'run': run}[args.action](args.out)
