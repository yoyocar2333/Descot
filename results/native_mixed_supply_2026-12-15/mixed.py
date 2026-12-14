"""Native DASCOT. Admit a mixture of direct-CX and zero-duration H parents."""
from datetime import datetime, timezone
from pathlib import Path
import argparse
import gzip
import json
import os
import sys
import time
import traceback

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
YESTERDAY = HERE.parent / 'native_supply_overlap_2026-12-14'
sys.path.insert(0, str(YESTERDAY))
import experiment as base
from experiment import (CPUBudget, PROFILE, binary, complete_source, load_router,
                        prev, read, require, route, routing_hooks, sha, write)
from overlap import EARLY, SupplyClock
from ta_cost.model import TileClock

AUTHOR = HERE.parent / 'native_time_pool_2026-12-10'
ENC = HERE.parent / 'ta_cost_2026-12-09'
SDG = HERE.parent / 'ta_complete_2026-12-09'
CASES = {'3_17_13': AUTHOR, 'qec_en_n5': ENC}
MODES = ('demand', 'overlap')
UNIT = ('steps', 'schedule_sha256', 'orders_tried', 'order_evaluations',
        'gate_route_calls', 'score_calls', 'rng_final_sha256')
base.WORK = base.UP.parent / 'wisq-mixed-supply-20261215'
REV = '3dc683dffe9c055ff492c105d59ca8e719bcff8b'


def parents(program, source_ids):
    """Only CX and H, the latter already finished when started. No guards."""
    require(PROFILE['costs']['h'] == 0, 'H must be instantaneous')
    ops = program['operations']
    for op in ops:
        require(op.get('condition') is None and
                (op['name'] == 'measure' or not op['clbits']), 'classical guard')
    result = {}
    for rid, sid in enumerate(source_ids):
        op = ops[sid]
        if op['name'] not in ('t', 'tdg'):
            continue
        pred = op['predecessors']
        require(len(pred) == 1 and ops[pred[0]]['name'] in ('cx', 'h')
                and op['qubits'][0] in ops[pred[0]]['qubits'], 'unsupported T parent')
        result[rid] = pred[0]
    return result


class MixedClock(SupplyClock):
    """Keep the frozen request/launch/record logic. Widen only constructor admission."""
    def __init__(self, *args, mode, **kwargs):
        TileClock.__init__(self, *args, **kwargs)
        require(mode in MODES, 'supply mode')
        self.mode, self.orders = mode, []
        self.parents = parents(self.program, self.source_ids)
        # H is local, never in the routed step. A launched CX can trigger
        # demand. An H child counts toward inventory only after H has finished.


def case(folder):
    protocol = read(folder / 'protocol.json')
    data = read(folder / 'input.json') if folder == AUTHOR else protocol['native_input']
    src = ROOT / protocol['source']
    program = complete_source(src)
    require(sha(src.read_bytes()) == protocol['source_sha256'], 'source bytes')
    require(all(data['program'][k] == v for k, v in program.items()), 'frozen DAG')
    return src, dict(program=program, architecture=data['architecture'], mapping=data['mapping'])


def reference(folder):
    return read(folder / ('patched_off.json' if folder == AUTHOR else 'original_unit_time.json'))


def baseline(folder):
    return folder / ('native/timeline.json' if folder == AUTHOR else 'timeline.json')


def signature(folder):
    path, c = case(folder)
    ops = c['program']['operations']
    ids = c['program']['routed_source_ids']
    pred = parents(c['program'], ids)
    modes = {kind: [ids[r] for r, p in pred.items() if ops[p]['name'] == kind] for kind in ('cx','h')}
    return dict(source=str(path.relative_to(ROOT)), source_sha256=sha(path.read_bytes()),
                revision=base.read(YESTERDAY/'protocol.json')['native_revision' if folder == AUTHOR else 'source_revision'],
                full_case_sha256=sha(binary(c)), data=len(c['mapping']), sites=len(c['architecture']['magic_states']),
                operations=len(ops), T_by_parent=modes, old_admission='reject' if modes['h'] else 'accept',
                uncapped_timeline_sha256=sha(baseline(folder).read_bytes()),
                schedule_sha256=reference(folder)['schedule_sha256'])


def prepare(out):
    native = base.rig()
    prior, _ = base.frozen(YESTERDAY)
    extra = [HERE/f for f in ('mixed.py','validate.py','test_mixed.py')]
    extra += [YESTERDAY/f for f in ('protocol.json','freeze.sha256','raw.json.gz')]
    extra += [AUTHOR/f for f in ('run.py','input.json','patched_off.json')]
    extra += [base.CCX/'support.json']
    for folder in (*CASES.values(), SDG/'compact', SDG/'square_sparse'):
        extra.extend([case(folder)[0], folder/'protocol.json', baseline(folder)])
        if folder != AUTHOR:
            extra.append(folder/'original_unit_time.json')
    deps = {**prior['input_sha256'], **{str(f.relative_to(ROOT)):sha(f.read_bytes()) for f in extra}}
    plan = dict(base_commit=REV, environment=base.deps(), input_sha256=deps,
        native_revision=native['native_revision'], patched_router_sha256=native['patched_router_sha256'],
        native_parameters=prior['native_parameters'], seed=1, cpu_limit_seconds=1., max_steps=10000,
        profiles=prior['profiles'], cases={k:signature(f) for k,f in CASES.items()},
        order=base.ORDER, case_order=list(CASES), scope='Seen development only. No physical T. No held-out.',
        intervention='As 12/14, only routed sole CX parent can trigger early. H children enter stock accounting only when H finishes. Reject guards and all other T parents.',
        comparison='Primary: whole 3_17_13. Negative control: complete qec_en with H-only parent must match baseline. Report all W/T/L per source once. Fixed resources, mapping, no extra cap or preloaded stock. No score change. Keep all ordered trials, report divergences.',
        historical='Replay only: Simon demand+overlap and two no-T S-dagger layouts. Never include these in new W/T/L.',
        timing=prior['timing'], controls='Before TA, original and patched-off match saved path, RNG and search counts for both cases. Baselines must exactly reproduce prior unconstrained timelines.',
        validation='All repeats must pass resource, full-source semantics, independent replay, DAG, CPU and determinism. Verify contention using saved feasible T gates and actual ready stock at launch. No retries, weights, additional seeds or partial scores.',
        counts=dict(mapping_calls=0, unit_controls=4, paired_compiles=12, physical_compiles=0,
                    new_shots=0, mu=0, held_out=0), utc=datetime.now(timezone.utc).isoformat())
    out.mkdir(exist_ok=True)
    write(out/'protocol.json', binary(plan))
    write(out/'freeze.sha256', (sha(binary(plan))+'\n').encode())


def frozen(out):
    p = read(out/'protocol.json')
    require(sha((out/'protocol.json').read_bytes()) == (out/'freeze.sha256').read_text().strip(), 'freeze')
    for name, digest in p['input_sha256'].items():
        require(sha((ROOT/name).read_bytes()) == digest, name)
    base.frozen(YESTERDAY)
    require(p['environment'] == base.deps() and p['case_order'] == list(CASES), 'environment/cases')
    require(p['cases'] == {k:signature(f) for k,f in CASES.items()}, 'specification')
    return p


def compile_one(p, path, c, mode, router, guard):
    with guard:
        start = time.perf_counter()
        program = complete_source(path)
        require(program == c['program'], 'frontend')
        frontend = time.perf_counter()-start
        clock = MixedClock(program,c['architecture'],c['mapping'],router,p['max_steps'],mode=mode)
        trace = []
        with routing_hooks(router,'original',p['seed']) as counts:
            with prev.observe(router,clock,'criticality') as (pools,times):
                with guard.checkpoints(router,clock):
                    start = time.perf_counter()
                    steps,tried,stopped = router.sim_anneal_route(
                        program['routing_gates'],c['architecture'],c['mapping'],
                        10,.1,.1,1,300,'random','criticality',False,trace=trace,tile_clock=clock)
                    driver = time.perf_counter()-start
        require(not stopped, 'incomplete native routing')
        timeline = clock.record()
    require(guard.accepted, 'CPU limit')
    timing = dict(compile_wall_s=guard.elapsed_wall, compile_cpu_s=guard.elapsed_cpu,
        frontend_s=frontend, driver_inclusive_s=driver, clock_lowering_including_probes_s=clock.seconds,
        routing_excluding_clock_scorer_observer_s=driver-clock.seconds-times['scorer_inclusive_seconds']-times['pool_observer_seconds'],
        setup_and_ledger_residual_s=guard.elapsed_wall-driver-frontend, **times, calibration_s=None,
        physical_compile_s=None, monte_carlo_s=None, decode_s=None)
    return dict(mode=mode, timing=timing, budget=guard.record(), steps=steps, tried=tried,
                counters=counts, probe_calls=clock.probe_calls, trace=trace, pools=pools,
                timeline=timeline, supply=clock.orders, raw_timeline_sha256=sha(binary(timeline)),
                plan_sha256=sha(binary(steps)))


def run(out):
    p = frozen(out)
    base.rig()
    raw = {}
    def log(kind, **data):
        with (out/'journal.jsonl').open('a') as stream:
            stream.write(json.dumps(dict(utc=datetime.now(timezone.utc).isoformat(),kind=kind,**data))+'\n')
            stream.flush()
            os.fsync(stream.fileno())
    write(out/'journal.jsonl', b'')
    guard = None
    try:
        native = load_router(base.UP,'mixed_native')
        patched = load_router(base.WORK,'mixed_patched')
        for name,folder in CASES.items():
            _, c = case(folder)
            raw[name] = {}
            ref = reference(folder)
            for label, router in [('original',native), ('off',patched)]:
                log('control',case=name,label=label)
                result = route(router,c,p['seed'],False)
                raw[name][label] = result
                require(all(base.graph.normalized(result[k]) == ref[k] for k in UNIT), 'unit control')
                log('matched',case=name,label=label,sha256=result['schedule_sha256'])
        for name,folder in CASES.items():
            path,c = case(folder)
            for i,order in enumerate(p['order']):
                for mode in order:
                    key = mode+str(i)
                    log('start',case=name,key=key)
                    guard = CPUBudget(p['cpu_limit_seconds'])
                    r = compile_one(p,path,c,mode,patched,guard)
                    raw[name][key] = r
                    if mode == 'demand':
                        require(r['raw_timeline_sha256'] == p['cases'][name]['uncapped_timeline_sha256'], 'baseline')
                    log('compiled',case=name,key=key,sha256=r['raw_timeline_sha256'])
    except BaseException:
        log('stopped',error=traceback.format_exc(),budget=guard.record() if guard else None)
        raise
    finally:
        write(out/'raw.json.gz',gzip.compress(binary(raw),mtime=0))
    log('finished',raw_sha256=sha((out/'raw.json.gz').read_bytes()))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('prepare','run'))
    parser.add_argument('--out',type=Path,default=HERE)
    args = parser.parse_args()
    {'prepare':prepare,'run':run}[args.action](args.out)
