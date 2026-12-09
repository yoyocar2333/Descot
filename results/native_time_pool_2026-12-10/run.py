"""Full16-wire original source, native tried pools and a bounded time selector.

Native enumeration/SA/reward/path code is unchanged. The optional post-search
selector sees exactly the routes already tried; no extra route or rollout.
All costs remain the frozen TA abstract model, NOT physical T qualification.
"""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import random
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np
from qiskit import QuantumCircuit, qasm2
from qiskit.quantum_info import Operator
from core import load_core, COMMIT
from native_trace import sha, ROUTER, prepare_worktree, load_router
from run_native_trace import cases, route as old_route
from run_original_objective import complete_source
from saturation import routing_hooks
from ta_cost.model import TileClock, PROFILE
from ta_cost.run import environment
from ta_cost.verify import verify as verify_clock

OUT = Path(__file__).resolve().parent
SOURCE = ROOT / 'benchmarks/original_route_2026-11-30/3_17_13.qasm'
UPSTREAM = ROOT.parent / 'external/wisq'
WORKTREE = ROOT.parent / 'external/wisq-time-pool-2026-12-10'
METHODS = ['native', 'time_bound']


def save(path, obj):
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + '\n')


def normalized(x):
    return json.loads(json.dumps(x))


def projected_bound(clock, step, ready_ids):
    """Resource-relaxed complete-source bound conditional on this launch.

Started events keep exact completion; selected CX2/T transport+injection keep
exact completion; unselected ready routes cannot launch before next Commit.
Future native T needs at least one Move plus injection. Future factory waits,
rotation and contention are ignored, so this is optimistic, not a prediction.
"""
    selected = {}
    for rid, qs, path in step:
        op = clock.program['operations'][clock.source_ids[rid]]
        if list(qs) != op['qubits'] or not path:
            raise ValueError('Invalid complete-source candidate')
        selected[op['id']] = clock.now + (2 if op['name'] == 'cx' else len(path))
    ready_sources = {clock.source_ids[i] for i in ready_ids}
    ends = {}
    for op in clock.program['operations']:
        sid, name = op['id'], op['name']
        if sid in clock.started:
            ends[sid] = clock.source_events[sid]['end']
        elif sid in selected:
            ends[sid] = selected[sid]
        else:
            start = max([clock.now + int(sid in ready_sources), *[ends[p] for p in op['predecessors']]])
            cost = 2 if name in {'t', 'tdg'} else PROFILE['costs'][name]
            ends[sid] = start + cost
    return max(ends.values(), default=clock.now)


def rank_candidates(rows, native_index):
    if not rows or any(not row['step'] for row in rows):
        raise ValueError('Native progress candidates must be nonempty')
    return min(range(len(rows)), key=lambda i: (rows[i]['bound'], -rows[i]['r1'],
        -len(rows[i]['step']), i != native_index, i))


@contextmanager
def native_pool(router, clock, mode):
    """Observe original trials; original criticality still drives native SA."""
    old_best, old_try, old_score = router.best_realizable_set_found, router.try_order, router.criticality_fast
    active = None
    records = []
    timing = dict(bound_score_seconds=0.0, native_r1_score_seconds=0.0, pool_other_seconds=0.0)
    def score(*a):
        began = time.perf_counter()
        try:
            return old_score(*a)
        finally:
            timing['native_r1_score_seconds'] += time.perf_counter() - began
    def trial(*a, **kw):
        result = old_try(*a, **kw)
        if active is not None:
            active.append(dict(order=list(a[0]), step=normalized(result)))
        return result
    def choose(*a, **kw):
        nonlocal active
        active = []
        try:
            original, tried = old_best(*a, **kw)
            raw = active
        finally:
            active = None
        began = time.perf_counter()
        ready = list(a[1])
        crit = kw['crit_dict']
        unique, seen = [], set()
        original = normalized(original)
        for item in raw:
            step = item['step']
            key = json.dumps(step)
            if step and key not in seen:
                seen.add(key)
                unique.append(dict(step=step, r1=sum(crit[r[0]] for r in step)))
        native_index = next((i for i, row in enumerate(unique) if row['step'] == original), None)
        if native_index is None:
            raise ValueError('Original winner absent from actual tried pool')
        timing['pool_other_seconds'] += time.perf_counter() - began
        began = time.perf_counter()
        for row in unique:
            row['bound'] = projected_bound(clock, row['step'], ready)
        scored = rank_candidates(unique, native_index)
        timing['bound_score_seconds'] += time.perf_counter() - began
        selected = native_index if mode == 'native' else scored
        records.append(dict(time_step=clock.now, ready_native_ids=ready, raw_trials=raw,
            candidates=unique, native_selected_index=native_index, time_selected_index=scored,
            actual_selected_index=selected, mode=mode,
            candidate_pool_sha256=sha(json.dumps([row['step'] for row in unique]).encode())))
        return unique[selected]['step'], tried
    router.best_realizable_set_found, router.try_order, router.criticality_fast = choose, trial, score
    try:
        yield records, timing
    finally:
        router.best_realizable_set_found, router.try_order, router.criticality_fast = old_best, old_try, old_score


def hashes():
    names = ['core.py', 'native_trace.py', 'run_native_trace.py', 'run_original_objective.py',
        'run_public_audit.py', 'saturation.py', 'validation.py', 'requirements-lock.txt',
        'ta_cost/model.py', 'ta_cost/verify.py', 'ta_cost/run.py', 'ta_cost/profile.json',
        'patches/wisq-native-trace-v1.patch', 'patches/wisq-native-ta-cost-v1.patch',
        str(Path(__file__).relative_to(ROOT)), 'tests/test_native_time_pool.py']
    return {f: sha((ROOT / f).read_bytes()) for f in names}


def prepare():
    if (OUT / 'protocol.json').exists():
        raise FileExistsError('Preserve existing freeze')
    env = environment()
    w = prepare_worktree(UPSTREAM, WORKTREE)
    subprocess.run(['git', '-C', str(w), 'apply', str(ROOT / 'patches/wisq-native-ta-cost-v1.patch')], check=True)
    core = load_core(UPSTREAM)
    program = complete_source(SOURCE)
    architecture = core['architecture'].square_sparse_layout(program['logical_qubits'], 'all_sides')
    protocol = dict(id='native_tried_pool_TA_bound_v1', base_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        prepared_utc=datetime.now(timezone.utc).isoformat(), environment=env, source=str(SOURCE.relative_to(ROOT)),
        source_sha256=sha(SOURCE.read_bytes()), code_sha256=hashes(), program=program,
        architecture=architecture, native_revision=COMMIT, patched_router_sha256=sha((w / ROUTER).read_bytes()),
        original_router_sha256=sha((UPSTREAM / ROUTER).read_bytes()), profile=PROFILE,
        mapping_policy=dict(function='Original phased_graph.build_phased_map', qubits=list(range(program['logical_qubits'])),
            seed=1001, initial_temp=100, cooling_rate='.1/routed_depth', term_temp='1/routed_depth', timeout=300, include_t=True),
        routing_seed=1, methods=METHODS, repetitions=1, native_timeout_seconds=300, model_step_limit=10000,
        native_parameters=dict(temperature=10,cooling_rate=.1,termination_temp=.1,order_fraction=1,initial_order='random',reward='criticality',take_first_ms=False),
        planned_native_routes=5, legacy_control='3_17_13_square_sparse seed1 old3-active mapping hash, regression only',
        full16_controls=['untouched','patched_off'],
        candidate_policy='All actual tried native nonempty paths retained, original winner must be in pool. Native criticality/enumeration-SA are unchanged. Both modes compute the same bound shadow in each visited state; only returned winner changes.',
        comparison_scope='Same-pool local score ablation at each decision; future states/pools may diverge. Common300s ceiling, NOT identical global pool or equal consumed CPU. No rollout/new candidate calls.',
        timing_scope='Warm-import QASM frontend, clock setup, driver/event lowering, ledger construction; excludes mapping/setup/control routes, I/O and independent verification. Native/scorer/model separately timed.',
        stop='One mapping, one seed per mode, no rescue. On failure retain partial record and stop that mode. If all tried scores/timelines collapse, stop this source before new parameters.',
        development='Previously exposed original3_17_13 family; no held-out exposure',
        inactive_policy='All16 declared wires mapped to original16-data square_sparse layout;13 spectators live throughout. No larger-board/old3-active performance comparison.',
        physical_support_promoted=False, physical_compiles=0, shots=0, mu=0)
    save(OUT / 'protocol.json', protocol)
    save(OUT / 'freeze.json', dict(protocol_sha256=sha((OUT / 'protocol.json').read_bytes())))


def frozen():
    p = json.loads((OUT / 'protocol.json').read_text())
    if sha((OUT / 'protocol.json').read_bytes()) != json.loads((OUT / 'freeze.json').read_text())['protocol_sha256']:
        raise ValueError('Protocol changed')
    if hashes() != p['code_sha256'] or sha(SOURCE.read_bytes()) != p['source_sha256']:
        raise ValueError('Frozen code/source changed')
    return p


def logical_check(program, timeline):
    active = sorted({q for op in program['operations'] for q in op['qubits']})
    if len(active) > 3 or set(active) != {0,1,2}:
        raise ValueError('This declared support factorization is only the original3-active/16-wire source')
    def operator(order):
        circuit = QuantumCircuit(len(active))
        for op in order:
            getattr(circuit, op['name'])(*op['qubits'])
        return Operator(circuit).data
    original = operator(program['operations'])
    done = []
    seen = set()
    for _, e in sorted(enumerate(timeline['events']), key=lambda item: (item[1]['start'], item[0])):
        if e['action'] not in {'x','y','z','h','s','sdg','cx','t','tdg','id'}:
            continue
        sid = e['source_id']
        if sid in seen or e['action'] != program['operations'][sid]['name']:
            raise ValueError('Source erased/duplicated/substituted')
        seen.add(sid)
        done.append(program['operations'][sid])
    if seen != set(range(len(program['operations']))):
        raise ValueError('Not the complete unitary source')
    emitted = operator(done)
    phase = np.vdot(original, emitted) / len(original)
    error = float(np.max(np.abs(emitted - phase * original)))
    if not np.isclose(abs(phase), 1, atol=1e-12) or error > 1e-12:
        raise ValueError('Full active-support unitary differs')
    spectators = sorted(set(range(program['logical_qubits'])) - set(active))
    if {l['qubit'] for l in timeline['data_lifetimes']} != set(range(program['logical_qubits'])):
        raise ValueError('A declared wire was removed')
    return dict(active_qubits=active,spectator_qubits=spectators,active_matrix_shape=[8,8],max_error=error,
        complete_source_operations=len(done),full_unitary='U(active0,1,2) tensor I(on13 untouched spectator wires)',
        source_logical_matrix_sha256=sha(original.tobytes()),emitted_logical_matrix_sha256=sha(emitted.tobytes()),
        scope='Full ideal source gate semantics by support factorization, not physical T injection/encoding qualification')


def execute():
    p = frozen(); environment()
    if (OUT / 'journal.jsonl').exists():
        raise FileExistsError('Preserve started run')
    core = load_core(UPSTREAM)
    original = core['sarouting']
    patched = load_router(WORKTREE, 'time_pool_patched')
    if sha((WORKTREE / ROUTER).read_bytes()) != p['patched_router_sha256']:
        raise ValueError('Native worktree changed')
    with (OUT / 'journal.jsonl').open('x') as journal:
        def event(**kw):
            journal.write(json.dumps(dict(utc=datetime.now(timezone.utc).isoformat(),**kw))+'\n');journal.flush()
        event(stage='mapping',status='start')
        circuit = qasm2.load(SOURCE)
        depth = circuit.depth(filter_function=lambda x:x.operation.name in ('cx','t','tdg'))
        random.seed(1001);np.random.seed(1001);began=time.perf_counter()
        mapping, proxy = core['phased_graph'].build_phased_map(list(range(16)),circuit,p['architecture'],100,.1/depth,1/depth,timeout=300,include_t=True)
        mapping_seconds=time.perf_counter()-began
        inputs=dict(program=p['program'],architecture=p['architecture'],mapping=mapping,mapping_proxy=proxy,mapping_seconds=mapping_seconds,routed_depth=depth)
        save(OUT/'input.json',inputs);save(OUT/'mapping_freeze.json',dict(input_sha256=sha((OUT/'input.json').read_bytes())))
        event(stage='mapping',status='complete',seconds=mapping_seconds)
        legacy=next(c for c in cases() if c['id']=='3_17_13_square_sparse')
        event(stage='legacy_control',status='start')
        r=old_route(original,legacy,1,False);save(OUT/'legacy_control.json',r)
        if r['schedule_sha256']!=legacy['reference']['1']:raise ValueError('Legacy hash differs')
        event(stage='legacy_control',status='complete')
        c=dict(program=p['program'],architecture=p['architecture'],mapping=mapping)
        controls=[]
        for name,router in [('untouched',original),('patched_off',patched)]:
            event(stage=name,status='start');r=old_route(router,c,1,False);save(OUT/(name+'.json'),r);controls.append(r);event(stage=name,status='complete')
        for key in ['steps','orders_tried','rng_final_sha256','order_evaluations','gate_route_calls']:
            if controls[0][key]!=controls[1][key]:raise ValueError('Default-off changed '+key)
        results=[]
        for mode in METHODS:
            directory=OUT/mode;directory.mkdir(exist_ok=False);event(stage=mode,status='start')
            began=time.perf_counter();program=complete_source(SOURCE);frontend_seconds=time.perf_counter()-began
            clock=TileClock(program,p['architecture'],mapping,patched,10000);observed=[]
            try:
                with routing_hooks(patched,'original',1) as counts:
                    with native_pool(patched,clock,mode) as (pool,timing):
                        route_start=time.perf_counter()
                        steps,orders,interrupted=patched.sim_anneal_route(program['routing_gates'],p['architecture'],mapping,10,.1,.1,1,300,'random','criticality',False,trace=observed,tile_clock=clock)
                        driver_seconds=time.perf_counter()-route_start
                if interrupted:raise RuntimeError('Native timeout, incomplete')
                timeline=clock.record();compile_seconds=time.perf_counter()-began
            except Exception as exc:
                save(directory/'stopped.json',dict(error=repr(exc),events=clock.events,source_events=clock.source_events,time_step=clock.now))
                event(stage=mode,status='stopped',error=repr(exc));raise
            save(directory/'native.json',dict(steps=steps,observed=observed,orders_tried=orders,counters=counts,probe_calls=clock.probe_calls))
            save(directory/'pool.json',pool);save(directory/'timeline.json',timeline)
            times=dict(compile_wall_seconds=compile_seconds,frontend_seconds=frontend_seconds,native_driver_inclusive_seconds=driver_seconds,
                time_model_lowering_seconds=clock.seconds,**timing,calibration_seconds=0,physical_compile_seconds=0,monte_carlo_seconds=0,decode_seconds=0)
            save(directory/'timing.json',times)
            event(stage=mode,status='complete',time_step=clock.now,compile_wall_seconds=compile_seconds)
            checked=verify_clock(program,p['architecture'],mapping,timeline);logical=logical_check(program,timeline)
            save(directory/'verification.json',dict(clock=checked,logical=logical))
            result=dict(method=mode,time_step=clock.now,timing=times,source_operations=len(program['operations']),declared_qubits=16,
                spectator_qubits=logical['spectator_qubits'],data_patch_steps=16*clock.now,protected_idle_patch_steps=sum(len(l['protected_idle_steps']) for l in timeline['data_lifetimes']),
                selector_disagreements=sum(f['time_selected_index']!=f['native_selected_index'] for f in pool),
                fronts_with_multiple_candidates=sum(len(f['candidates'])>1 for f in pool),
                fronts_with_different_bound_scores=sum(len({c['bound'] for c in f['candidates']})>1 for f in pool),
                plan_sha256=sha((directory/'timeline.json').read_bytes()),source_sha256=p['source_sha256'],profile_sha256=sha(json.dumps(PROFILE,sort_keys=True).encode()),
                physical_ideal_sha256=None,noisy_sha256=None,dem_sha256=None,new_shots=0,mu=0)
            results.append(result);save(directory/'summary.json',result)
        save(OUT/'summary.json',dict(cases=results,delta_time_step=results[1]['time_step']-results[0]['time_step'],
            native_routes=5,mapping_runs=1,physical_compiles=0,new_shots=0,mu=0,
            decision='Keep scoped pilot signal; require new-family/fair-budget/physical gates before adoption' if results[1]['time_step']<results[0]['time_step'] else 'Stop this bound selector on this source;no seed/weight rescue'))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['prepare','run']);args=parser.parse_args()
    prepare() if args.action=='prepare' else execute()
