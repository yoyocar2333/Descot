"""Prospective bounded native continuation of the CURRENT source-ready group.

Only the current tried pool is eligible for selection. Forecasts clone the
complete clock and invoke original native enumeration/SA/path primitives on
future fronts. They read no saved future paths/end-times or labels.
"""
import argparse
from contextlib import contextmanager
import copy
from datetime import datetime, timezone
import gzip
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
from native_trace import ROUTER, load_router, prepare_worktree, sha
from saturation import routing_hooks
from ta_cost.model import TileClock
from ta_cost.run import environment
from ta_cost.verify import verify as verify_clock

OUT = Path(__file__).resolve().parent
UPSTREAM = ROOT.parent / 'external/wisq'
WORKTREE = ROOT.parent / 'external/wisq-ready-group-2026-12-12'
SOURCE = ROOT / 'benchmarks/original_route_2026-11-30/3_17_13.qasm'
MODES = ['native', 'bound_reference', 'ready_group']
LIMITS = dict(future_native_decisions=2, future_clock_steps=64, compile_cpu_seconds=30)


def module(path, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    value = importlib.util.module_from_spec(spec); spec.loader.exec_module(value)
    return value


legacy = module('results/native_time_pool_2026-12-10/run.py', 'ready_group_legacy')
save, normalized = legacy.save, legacy.normalized


def rng_state():
    return random.getstate(), np.random.get_state()


def rng_hash():
    a,b = rng_state()
    return sha(repr((a,(b[0],b[1].tolist(),*b[2:]))).encode())


def clock_state(c):
    return normalized(dict(now=c.now,mapping=c.mapping,orientation=c.orientation,factories=c.factories,
        pending=c.pending,done=sorted(c.done),started=sorted(c.started),source_events=c.source_events,
        events=c.events,reservations=c.reservations))


def state_hash(c):
    return sha(json.dumps(clock_state(c),sort_keys=True).encode())


def retained_table(router, table, feasible):
    executable, remaining = router.executable_subset(table)
    return {**{i:g for i,g in executable.items() if i not in feasible},**remaining}


def after_table(table, feasible, retained, step):
    selected = {r[0] for r in step}
    return {**{i:table[i] for i in feasible if i not in selected},**retained}


def group_rank(rows, native_index):
    """A truncated forecast never erases a candidate: fall back for whole pool."""
    if len(rows) == 1:
        return native_index
    if any(not r['forecast']['complete'] for r in rows):
        return native_index
    return min(range(len(rows)), key=lambda i:(rows[i]['forecast']['group_finish'],
        -rows[i]['r1'],-len(rows[i]['step']),i!=native_index,i))


def forecast(clock, step, table, feasible, kwargs, future_router, limits=LIMITS):
    """A forward computation from current state, NOT a future-timeline lookup."""
    before_rng = rng_hash(); saved_rng = rng_state(); before_clock = state_hash(clock)
    start = time.perf_counter(); cpu = time.process_time()
    c = copy.deepcopy(clock,{id(clock.router):future_router})
    c.max_steps = min(clock.max_steps,clock.now+limits['future_clock_steps'])
    c.seconds=0.0; c.probe_calls=0
    event_offset, lease_offset = len(c.events),len(c.reservations)
    target_rids = list(clock.fronts[-1]['source_ready'])
    targets = [clock.source_ids[rid] for rid in target_rids]
    retained = retained_table(future_router,table,feasible)
    remaining = after_table(table,feasible,retained,step)
    continuations=[]; reason=None; counts={}
    detailed=dict(route_gate_seconds=0.0,r1_score_seconds=0.0)
    original_gate,original_score=future_router.route_gate,future_router.criticality_fast
    def timed_gate(*a,**kw):
        t=time.perf_counter()
        try:return original_gate(*a,**kw)
        finally:detailed['route_gate_seconds']+=time.perf_counter()-t
    def timed_score(*a,**kw):
        t=time.perf_counter()
        try:return original_score(*a,**kw)
        finally:detailed['r1_score_seconds']+=time.perf_counter()-t
    future_router.route_gate,future_router.criticality_fast=timed_gate,timed_score
    try:
        lower_start=time.perf_counter()
        try:c.launch(step); c.commit()
        finally:c.seconds+=time.perf_counter()-lower_start
        with routing_hooks(future_router,'original',1) as counts:
            while not set(targets) <= c.started:
                if len(continuations) >= limits['future_native_decisions']:
                    reason='future native decision budget';break
                executable, tail = future_router.executable_subset(remaining)
                front, tail, mapping = c.front(remaining,executable,tail,c.mapping)
                orders=[]; original_try=future_router.try_order
                def observed_try(*a,**kw):
                    result=original_try(*a,**kw)
                    orders.append(dict(order=list(a[0]),step=normalized(result)))
                    return result
                future_router.try_order=observed_try
                try:
                    picked,tried=future_router.best_realizable_set_found(remaining,front,c.arch,mapping,**kwargs)
                finally:
                    future_router.try_order=original_try
                continuations.append(dict(time_step=c.now,table=list(remaining.items()),ready_native_ids=list(front),
                    source_ready=c.fronts[-1]['source_ready'],step=normalized(picked),orders_tried=tried,raw_trials=orders))
                c.after(picked)
                remaining=after_table(remaining,front,tail,picked)
    except RuntimeError as exc:
        # The current pool remains intact; no score from an incomplete branch.
        reason=str(exc)
    finally:
        future_router.route_gate,future_router.criticality_fast=original_gate,original_score
        random.setstate(saved_rng[0]);np.random.set_state(saved_rng[1])
    if state_hash(clock)!=before_clock or rng_hash()!=before_rng:
        raise ValueError('Forecast mutated actual state/RNG')
    complete=set(targets)<=c.started and reason is None
    ends={sid:c.source_events[sid]['end'] for sid in targets if sid in c.started}
    return dict(complete=complete,group_finish=max(ends.values()) if complete else None,
        targets=targets,reason=reason,start_state_sha256=before_clock,rng_before_sha256=before_rng,rng_restored_sha256=rng_hash(),
        target_ends=ends,continuations=continuations,new_events=normalized(c.events[event_offset:]),
        new_reservations=normalized(c.reservations[lease_offset:]),final_state_sha256=state_hash(c),final_now=c.now,
        counters=counts,route_probes=c.probe_calls,native_decisions=len(continuations),
        wall_seconds=time.perf_counter()-start,cpu_seconds=time.process_time()-cpu,model_inclusive_seconds=c.seconds,**detailed)


@contextmanager
def chooser(router, future_router, clock, mode, cpu_start):
    with legacy.native_pool(router,clock,'native') as (pool,timing):
        old_choose=router.best_realizable_set_found
        timing['group_scorer_seconds']=0.0
        def choose(*a,**kw):
            if time.process_time()-cpu_start>LIMITS['compile_cpu_seconds']:
                raise RuntimeError('Complete compile CPU budget reached;reject incomplete result')
            _,tried=old_choose(*a,**kw)
            entry=pool[-1];rows=entry['candidates'];native=entry['native_selected_index']
            began=time.perf_counter()
            if len(rows)>1:
                for row in rows:
                    row['forecast']=forecast(clock,row['step'],a[0],a[1],kw,future_router)
                    if time.process_time()-cpu_start>LIMITS['compile_cpu_seconds']:
                        raise RuntimeError('Complete compile CPU budget reached;reject incomplete result')
            group=group_rank(rows,native)
            selected={'native':native,'bound_reference':entry['time_selected_index'],'ready_group':group}[mode]
            entry.update(mode=mode,group_selected_index=group,actual_selected_index=selected,
                group_fallback=any(not r['forecast']['complete'] for r in rows) if len(rows)>1 else False,
                cpu_elapsed_seconds=time.process_time()-cpu_start)
            timing['group_scorer_seconds']+=time.perf_counter()-began
            return rows[selected]['step'],tried
        router.best_realizable_set_found=choose
        try:
            yield pool,timing
        finally:
            router.best_realizable_set_found=old_choose


def hashes():
    files=['results/native_ready_group_2026-12-12/run.py','tests/test_native_ready_group.py',
        'results/native_time_pool_2026-12-10/run.py','results/native_time_pool_2026-12-10/input.json',
        'results/native_time_pool_2026-12-10/mapping_freeze.json','tests/test_ta_cost.py','native_trace.py','saturation.py',
        'ta_cost/model.py','ta_cost/verify.py','ta_cost/run.py','ta_cost/profile.json','requirements-lock.txt',
        'patches/wisq-native-trace-v1.patch','patches/wisq-native-ta-cost-v1.patch','run_native_trace.py',
        'run_original_objective.py','run_public_audit.py','validation.py','core.py']
    return {p:sha((ROOT/p).read_bytes()) for p in files}


def prepare():
    if (OUT/'protocol.json').exists():raise FileExistsError('Preserve existing design')
    env=environment();w=prepare_worktree(UPSTREAM,WORKTREE)
    subprocess.run(['git','-C',str(w),'apply',str(ROOT/'patches/wisq-native-ta-cost-v1.patch')],check=True)
    inputs=json.loads((ROOT/'results/native_time_pool_2026-12-10/input.json').read_text())
    program=legacy.complete_source(SOURCE)
    if program!=inputs['program']:raise ValueError('Complete source changed')
    protocol=dict(base_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        prepared_utc=datetime.now(timezone.utc).isoformat(),environment=env,source=str(SOURCE.relative_to(ROOT)),
        source_sha256=sha(SOURCE.read_bytes()),inputs=inputs,code_sha256=hashes(),
        original_router_sha256=sha((UPSTREAM/ROUTER).read_bytes()),patched_router_sha256=sha((w/ROUTER).read_bytes()),
        native_revision=legacy.COMMIT,limits=LIMITS,modes=MODES,seed=1,repetitions=1,planned_complete_routes=5,
        policy='At multi-candidate native pools,clone current source-ready group and original native continuation until all group gates START;score max of their known completion times.No saved future input.',
        continuation='Original state-seeded criticality/enumeration-SA/path policy;each branch restores actual global RNG;no recursive scorer',
        comparison='Native/bound/ready_group ALL pay identical shadow forecasts per visited pool;local same-pool ablation,not equal global pool or equal consumed CPU',
        resources='Same original16-data11x11/20cold factory sites,all13spectators live;no cap/resource/prefetch policy change',
        budget_scope='2future decisions/64future clock steps are COMPUTATION limits,not hardware caps.Any truncated forecast makes entire pool choose native;never erase candidates.30CPU seconds cap per complete run,300wall alarm.',
        stop='One frozen mapping reused,one seed/run each.No rescue after tie/loss;old bound stays stopped except fixed reference reproduction.',
        claim='Mechanism-motivated development pilot;known lookahead,not novelty or physicalT/decoded-error evidence',
        new_shots=0,mu=0,physical_compiles=0)
    save(OUT/'protocol.json',protocol);save(OUT/'freeze.json',dict(protocol_sha256=sha((OUT/'protocol.json').read_bytes())))


def frozen():
    p=json.loads((OUT/'protocol.json').read_text())
    if sha((OUT/'protocol.json').read_bytes())!=json.loads((OUT/'freeze.json').read_text())['protocol_sha256'] or hashes()!=p['code_sha256']:
        raise ValueError('Frozen code/design changed')
    if sha(SOURCE.read_bytes())!=p['source_sha256']:raise ValueError('Source changed')
    return p


def execute():
    p=frozen();environment()
    if (OUT/'journal.jsonl').exists():raise FileExistsError('Preserve started batch')
    if sha((WORKTREE/ROUTER).read_bytes())!=p['patched_router_sha256']:raise ValueError('Native worktree changed')
    original=load_router(UPSTREAM,'ready_group_original')
    actual=load_router(WORKTREE,'ready_group_actual')
    future=load_router(WORKTREE,'ready_group_future')
    inputs=p['inputs'];controls=[];results=[]
    with (OUT/'journal.jsonl').open('x') as journal:
        def event(**kw):
            journal.write(json.dumps(dict(utc=datetime.now(timezone.utc).isoformat(),**kw))+'\n');journal.flush()
        for label,router in [('untouched',original),('patched_off',actual)]:
            event(mode=label,status='start');r=legacy.old_route(router,inputs,1,False);save(OUT/(label+'.json'),r);controls.append(r);event(mode=label,status='complete')
        for key in ['steps','orders_tried','rng_final_sha256','order_evaluations','gate_route_calls']:
            if controls[0][key]!=controls[1][key]:raise ValueError('Original/off control differs:'+key)
        if controls[0]['schedule_sha256']!='8d023e577722004ad086155730eb437a2e3e48863fd474f2527296a1b899a91e':raise ValueError('Frozen baseline differs')
        for mode in MODES:
            directory=OUT/mode;directory.mkdir(exist_ok=False);event(mode=mode,status='start')
            began=time.perf_counter();cpu=time.process_time();program=legacy.complete_source(SOURCE);frontend=time.perf_counter()-began
            clock=TileClock(program,inputs['architecture'],inputs['mapping'],actual,10000);observed=[]
            try:
                with routing_hooks(actual,'original',1) as counts:
                    with chooser(actual,future,clock,mode,cpu) as (pool,timing):
                        route_start=time.perf_counter()
                        steps,orders,interrupted=actual.sim_anneal_route(program['routing_gates'],inputs['architecture'],inputs['mapping'],10,.1,.1,1,300,'random','criticality',False,trace=observed,tile_clock=clock)
                        driver_seconds=time.perf_counter()-route_start
                if interrupted or time.process_time()-cpu>LIMITS['compile_cpu_seconds']:raise RuntimeError('Incomplete/capped compile rejected')
                timeline=clock.record();compile_wall=time.perf_counter()-began;compile_cpu=time.process_time()-cpu
            except Exception as exc:
                save(directory/'stopped.json',dict(error=repr(exc),state=clock_state(clock),pool=pool if 'pool' in locals() else []))
                event(mode=mode,status='stopped',error=repr(exc));raise
            save(directory/'native.json',dict(steps=steps,observed=observed,orders_tried=orders,counters=counts,probe_calls=clock.probe_calls,rng_final_sha256=rng_hash()))
            # The compressed pool includes EVERY actual candidate and EVERY future trial/path/event.
            (directory/'pool.json.gz').write_bytes(gzip.compress(json.dumps(pool,sort_keys=True).encode(),mtime=0))
            save(directory/'timeline.json',timeline)
            times=dict(compile_wall_seconds=compile_wall,compile_cpu_seconds=compile_cpu,frontend_seconds=frontend,
                native_driver_inclusive_seconds=driver_seconds,time_model_lowering_seconds=clock.seconds,**timing,
                calibration_seconds=0,physical_compile_seconds=0,monte_carlo_seconds=0,decode_seconds=0)
            save(directory/'timing.json',times)
            event(mode=mode,status='complete',time_step=clock.now,compile_wall_seconds=compile_wall,compile_cpu_seconds=compile_cpu)
            save(directory/'verification.json',dict(clock=verify_clock(program,inputs['architecture'],inputs['mapping'],timeline),logical=legacy.logical_check(program,timeline)))
            forecasts=[r['forecast'] for f in pool for r in f['candidates'] if 'forecast' in r]
            row=dict(mode=mode,time_step=clock.now,timing=times,source_operations=len(program['operations']),declared_qubits=16,
                current_native_orders=counts['order_evaluations'],current_route_gate_calls=counts['gate_route_calls'],
                forecasts=len(forecasts),future_native_decisions=sum(f['native_decisions'] for f in forecasts),
                future_orders=sum(f['counters'].get('order_evaluations',0) for f in forecasts),
                future_route_gate_calls=sum(f['counters'].get('gate_route_calls',0) for f in forecasts),
                group_fallback_fronts=sum(f['group_fallback'] for f in pool),group_vs_native_disagreements=sum(f['group_selected_index']!=f['native_selected_index'] for f in pool),
                plan_sha256=sha((directory/'timeline.json').read_bytes()),source_sha256=p['source_sha256'],profile_sha256=sha((ROOT/'ta_cost/profile.json').read_bytes()),
                physical_ideal_sha256=None,noisy_sha256=None,dem_sha256=None,new_shots=0,mu=0)
            results.append(row)
        delta=results[2]['time_step']-results[0]['time_step']
        save(OUT/'summary.json',dict(cases=results,ready_group_delta=delta,
            decision='Scoped signal only;fairCPU/newfamily/physical gates remain' if delta<0 else 'STOP this ready-group selector on this development source;no seed/weight/horizon rescue',
            full_native_routes=5,new_mapping=0,new_physical_compiles=0,new_shots=0,mu=0))


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('action',choices=['prepare','run']);args=ap.parse_args()
    prepare() if args.action=='prepare' else execute()
