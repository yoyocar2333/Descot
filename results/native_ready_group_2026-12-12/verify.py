"""Record-only full-source/prefix replay. Never regenerate native search paths."""
import copy
import gzip
import importlib.util
import json
from pathlib import Path
import sys

OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[1];sys.path.insert(0,str(ROOT))
from native_trace import load_router,sha
from ta_cost.model import TileClock
from ta_cost.verify import verify as verify_clock


def load(path,name):
    spec=importlib.util.spec_from_file_location(name,ROOT/path)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m


runner=load('results/native_ready_group_2026-12-12/run.py','ready_group_record_runner')
graph=load('results/ta_event_graph_2026-12-11/run.py','ready_group_event_graph')
geometry=load('results/native_time_pool_2026-12-10/verify.py','ready_group_geometry')


def ready(c,table,router,trace=None):
    executable,_=router.executable_subset(table)
    c.settle();c.local()
    source_ready={i:g for i,g in executable.items()
        if set(c.program['operations'][c.source_ids[i]]['predecessors'])<=c.done
        and not set(g)&c.busy_qubits()}
    offset=len(c.events)
    c.demand_supply(source_ready)
    if trace is not None:
        ts=[i for i in source_ready if len(source_ready[i])==1]
        parents=sorted({p for i in ts for p in c.program['operations'][c.source_ids[i]]['predecessors']})
        for e in c.events[offset:]:
            if e['action']=='prepare_magic':trace.append(dict(owner=e['owner'],readiness_source_parents=parents))
    return source_ready


def branch_replay(clock,row,table,feasible,router,crit):
    f=row['forecast']
    if runner.state_hash(clock)!=f['start_state_sha256'] or f['rng_before_sha256']!=f['rng_restored_sha256']:
        raise ValueError('Forecast starting-state/RNG identity differs')
    if not f['complete']:
        raise ValueError('This batch reader qualifies complete forecasts only;retain incomplete records separately')
    c=copy.deepcopy(clock,{id(clock.router):router})
    eo,lo=len(c.events),len(c.reservations)
    retained=runner.retained_table(router,table,feasible)
    remaining=runner.after_table(table,feasible,retained,row['step'])
    c.launch(row['step']);c.commit()
    for continuation in f['continuations']:
        if runner.normalized(list(remaining.items()))!=continuation['table']:
            raise ValueError('Forecast original remaining-gate order differs')
        while c.now<continuation['time_step']:
            ready(c,remaining,router);c.commit()
        current=ready(c,remaining,router)
        if list(current)!=continuation['source_ready']:raise ValueError('Forecast source-readiness differs')
        feasible_next={i:remaining[i] for i in continuation['ready_native_ids']}
        if not set(feasible_next)<=set(current):raise ValueError('Unready future gate')
        raw=continuation['raw_trials']
        if len(raw)!=continuation['orders_tried']:raise ValueError('Missing forecast native trials')
        for trial in raw:
            trial_clock=copy.deepcopy(c,{id(router):router})
            trial_clock.launch(trial['step'])
        best=max(raw,key=lambda x:sum(crit[s[0]] for s in x['step']))['step']
        if best!=continuation['step']:raise ValueError('Future criticality winner differs')
        retained=runner.retained_table(router,remaining,feasible_next)
        c.launch(continuation['step']);c.commit()
        remaining=runner.after_table(remaining,feasible_next,retained,continuation['step'])
    if len(f['continuations'])>runner.LIMITS['future_native_decisions'] or c.now-clock.now>runner.LIMITS['future_clock_steps']:
        raise ValueError('Frozen forecast computation budget exceeded')
    targets=[clock.source_ids[i] for i in clock.fronts[-1]['source_ready']]
    if targets!=f['targets'] or not set(targets)<=c.started:raise ValueError('Not the full current ready group')
    ends={sid:c.source_events[sid]['end'] for sid in targets}
    if runner.normalized(ends)!=f['target_ends'] or max(ends.values())!=f['group_finish']:
        raise ValueError('Forecast completion quality differs')
    if runner.normalized(c.events[eo:])!=f['new_events'] or runner.normalized(c.reservations[lo:])!=f['new_reservations']:
        raise ValueError('Forecast complete event/footprint delta differs')
    if c.now!=f['final_now'] or runner.state_hash(c)!=f['final_state_sha256']:
        raise ValueError('Forecast final state differs')
    return len(f['continuations']),sum(len(x['raw_trials']) for x in f['continuations'])


def main():
    if (OUT/'SNAPSHOT.json').exists():
        for path,h in json.loads((OUT/'SNAPSHOT.json').read_text())['sha256'].items():
            if sha((ROOT/path).read_bytes())!=h:raise ValueError('Snapshot changed:'+path)
    p=runner.frozen();runner.environment();inp=p['inputs'];program=inp['program']
    if runner.legacy.complete_source(runner.SOURCE)!=program:raise ValueError('Complete source differs')
    summary=json.loads((OUT/'summary.json').read_text());results=[];evidence={}
    for mode in runner.MODES:
        directory=OUT/mode
        timeline=json.loads((directory/'timeline.json').read_text())
        native=json.loads((directory/'native.json').read_text())
        pools=json.loads(gzip.decompress((directory/'pool.json.gz').read_bytes()))
        router=load_router(ROOT.parent/'external/wisq','ready_group_reader_'+mode)
        crit=router.build_crit_dict_fast(program['routing_gates'])
        def forbidden(*args,**kwargs):raise AssertionError('No new path/search/driver calls during record replay')
        for name in ['route_gate','try_order','best_realizable_set_found','sim_anneal_route']:setattr(router,name,forbidden)
        c=TileClock(program,inp['architecture'],inp['mapping'],router)
        table={i:g for i,g in enumerate(program['routing_gates'])}
        supply=[];branches=decisions=future_orders=0;selected_checks=[]
        if len(pools)!=len(native['steps']) or len(pools)!=len(timeline['fronts']):raise ValueError('Missing complete-source front')
        for entry,step,front in zip(pools,native['steps'],timeline['fronts']):
            while c.now<entry['time_step']:
                ready(c,table,router,supply);c.commit()
            source_ready=ready(c,table,router,supply)
            if list(source_ready)!=front['source_ready'] or front['time']!=c.now:raise ValueError('Actual source readiness differs')
            c.fronts.append(front)
            feasible={i:table[i] for i in entry['ready_native_ids']}
            if list(feasible)!=front['feasible']:raise ValueError('Current pool/front differs')
            rows=entry['candidates'];expected=[];seen=set()
            for raw in entry['raw_trials']:
                key=json.dumps(raw['step'])
                if raw['step'] and key not in seen:seen.add(key);expected.append(raw['step'])
            if expected!=[r['step'] for r in rows] or sha(json.dumps(expected).encode())!=entry['candidate_pool_sha256']:
                raise ValueError('A current candidate was erased or invented')
            ni=max(range(len(rows)),key=lambda i:sum(crit[s[0]] for s in rows[i]['step']))
            if ni!=entry['native_selected_index']:raise ValueError('Original current winner differs')
            for row in rows:
                candidate=copy.deepcopy(c,{id(router):router});candidate.launch(row['step'])
                if row['r1']!=sum(crit[s[0]] for s in row['step']):raise ValueError('Current R1 differs')
                if row['bound']!=runner.legacy.projected_bound(c,row['step'],list(feasible)):raise ValueError('Old bound differs')
                if len(rows)>1:
                    d,o=branch_replay(c,row,table,feasible,router,crit);branches+=1;decisions+=d;future_orders+=o
            gi=runner.group_rank(rows,ni);bi=runner.legacy.rank_candidates(rows,ni)
            if gi!=entry['group_selected_index'] or bi!=entry['time_selected_index']:raise ValueError('Score selection differs')
            selected={'native':ni,'bound_reference':bi,'ready_group':gi}[mode]
            if selected!=entry['actual_selected_index'] or rows[selected]['step']!=step:raise ValueError('Actual choice differs')
            if 'forecast' in rows[selected]:
                f=rows[selected]['forecast'];actual=max(timeline['complete_source_events'][sid]['end'] for sid in f['targets'])
                selected_checks.append(dict(time_step=c.now,predicted=f['group_finish'],actual=actual,targets=f['targets']))
            retained=runner.retained_table(router,table,feasible)
            c.launch(step);c.commit();table=runner.after_table(table,feasible,retained,step)
        if table:raise ValueError('Omitted routed gates')
        c.finish()
        if runner.normalized(c.record())!=timeline:raise ValueError('Full actual clock/lifetime/lease replay differs')
        logical=runner.legacy.logical_check(program,timeline)
        if logical!=json.loads((directory/'verification.json').read_text())['logical']:raise ValueError('Full16-wire ideal unitary differs')
        checked=verify_clock(program,inp['architecture'],inp['mapping'],timeline)
        case=dict(timeline=timeline,program=program,architecture=inp['architecture'])
        cert=graph.event_graph(case,supply)
        saved=next(r for r in summary['cases'] if r['mode']==mode)
        if saved['forecasts']!=branches or saved['future_native_decisions']!=decisions or saved['future_orders']!=future_orders:
            raise ValueError('Forecast accounting differs')
        if saved['plan_sha256']!=sha((directory/'timeline.json').read_bytes()) or saved['time_step']!=c.now:
            raise ValueError('Final result/hash differs')
        results.append(dict(mode=mode,time_step=c.now,clock=checked,complete_forecasts_replayed=branches,
            future_decisions_replayed=decisions,future_orders_replayed=future_orders,selected_prediction_checks=selected_checks,
            event_graph_makespan=cert['makespan'],all_actor_starts_exact=not any(cert['unexplained_start_gaps'].values()),
            geometry=geometry.geometry_metrics(inp['architecture'],inp['mapping'],timeline),
            data_patch_steps=sum(l['end']-l['start'] for l in timeline['data_lifetimes']),
            protected_idle_patch_steps=sum(len(l['protected_idle_steps']) for l in timeline['data_lifetimes'])))
        evidence[mode]=dict(critical_edges=cert['critical_edges'],terminal_duration=cert['terminal_duration'],edge_relaxations=cert['edge_relaxations'])
    print(json.dumps(dict(snapshot_checked=(OUT/'SNAPSHOT.json').exists(),cases=results,event_graph=evidence,
        new_mapping=0,new_routes=0,new_path_calls=0,new_native_search_calls=0,new_compiles=0,new_shots=0,mu=0),indent=2))


if __name__=='__main__':main()
