"""Post-hoc full TA event-DAG certificates, using saved native paths only.

No routing/selector/physical-compiler entry point is called. Original native
executable_subset and frozen TileClock demand/launch semantics are reused.
Readiness edges describe the observed demand policy, not a hardware law.
"""
import argparse
from collections import defaultdict
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from native_trace import load_router, sha, ROUTER, ORIGINAL_SHA
from ta_cost.model import TileClock
from ta_cost.run import environment
from ta_cost.verify import verify as verify_clock

OUT = Path(__file__).resolve().parent
ROUTER_GENERATION = 0
CASES = {
    'author_native': 'results/native_time_pool_2026-12-10/native',
    'author_bound': 'results/native_time_pool_2026-12-10/time_bound',
    'qec_en': 'results/ta_cost_2026-12-09',
    'error_compact': 'results/ta_complete_2026-12-09/compact',
    'error_sparse': 'results/ta_complete_2026-12-09/square_sparse',
}


def save(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n')


def normalized(value):
    return json.loads(json.dumps(value))


def read_case(name):
    directory = ROOT / CASES[name]
    if name.startswith('author_'):
        p = json.loads((directory.parent / 'protocol.json').read_text())
        inp = json.loads((directory.parent / 'input.json').read_text())
        program, arch, mapping = inp['program'], inp['architecture'], inp['mapping']
    else:
        p = json.loads((directory / 'protocol.json').read_text())
        program = json.loads((directory / 'program.json').read_text())
        arch, mapping = p['native_input']['architecture'], p['native_input']['mapping']
    return dict(name=name, program=program, architecture=arch, mapping=mapping,
        timeline=json.loads((directory / 'timeline.json').read_text()),
        steps=json.loads((directory / 'native.json').read_text())['steps'],
        source_sha256=p['source_sha256'], protocol=p, directory=directory)


def native_router():
    global ROUTER_GENERATION
    upstream = ROOT.parent / 'external/wisq'
    if sha((upstream / ROUTER).read_bytes()) != ORIGINAL_SHA:
        raise ValueError('Original native router changed')
    ROUTER_GENERATION += 1
    router = load_router(upstream, 'ta_event_dag_original_' + str(ROUTER_GENERATION))
    def forbidden(*args, **kwargs):
        raise AssertionError('No new path/search/driver calls allowed in a saved-plan replay')
    for name in ['route_gate', 'try_order', 'best_realizable_set_found', 'sim_anneal_route']:
        setattr(router, name, forbidden)
    return router


def replay(case):
    """Replay supply readiness at EVERY clock step, without route feasibility search."""
    program, arch, mapping = (case[k] for k in ['program', 'architecture', 'mapping'])
    record, steps = case['timeline'], case['steps']
    verify_clock(program, arch, mapping, record)
    router = native_router()
    clock = TileClock(program, arch, mapping, router)
    table = {i: program['operations'][sid]['qubits'] for i, sid in enumerate(clock.source_ids)}
    supply_trace, candidate_checks = [], []
    pools = None
    if case['name'].startswith('author_'):
        pools = json.loads((case['directory'] / 'pool.json').read_text())

    def settle_and_supply(executable):
        clock.settle(); clock.local()
        ready = {i: g for i, g in executable.items()
            if set(program['operations'][clock.source_ids[i]]['predecessors']) <= clock.done
            and not set(g) & clock.busy_qubits()}
        ready_t = [i for i in ready if len(ready[i]) == 1]
        supply = sum(s['state'] in {'preparing', 'ready'} for s in clock.factories.values())
        targets = ready_t[:max(0, len(ready_t) - supply)]
        original_prepare = clock.prepare
        emitted = []
        def traced_prepare(factory):
            rid = targets[len(emitted)]
            sid = clock.source_ids[rid]
            free = [f for f, s in clock.factories.items() if s['state'] == 'empty'
                and clock.free(f, clock.now, clock.now + 10, 'new', allow_factory=True)]
            q = program['operations'][sid]['qubits'][0]; tile = clock.mapping[q]
            distance = lambda f: abs(f % clock.width - tile % clock.width) + abs(f // clock.width - tile // clock.width)
            if factory != min(free, key=lambda f: (distance(f), f)):
                raise ValueError('Native demand factory ordering changed')
            parents = sorted({p for i in ready_t for p in program['operations'][clock.source_ids[i]]['predecessors']})
            original_prepare(factory)
            e = clock.events[-1]
            supply_trace.append(dict(owner=e['owner'], start=e['start'], end=e['end'], factory=factory,
                triggering_routed_id=rid, triggering_source_id=sid, ready_t_native_ids=ready_t,
                readiness_source_parents=parents, inventory_before_this_demand=supply,
                free_factories=free, chosen_manhattan_distance=distance(factory)))
            emitted.append(factory)
        clock.prepare = traced_prepare
        try:
            clock.demand_supply(ready)
        finally:
            clock.prepare = original_prepare
        return ready

    if len(steps) != len(record['fronts']):
        raise ValueError('Missing saved native launch')
    for index, (front, step) in enumerate(zip(record['fronts'], steps)):
        executable, remaining = router.executable_subset(table)
        while clock.now < front['time']:
            settle_and_supply(executable); clock.commit()
        ready = settle_and_supply(executable)
        if list(ready) != front['source_ready'] or front['time'] != clock.now:
            raise ValueError('Original executable/source readiness differs')
        if normalized(dict(clock.orientation)) != front['orientations'] or normalized(dict(clock.mapping)) != front['positions']:
            raise ValueError('XZ/position state differs')
        if sorted(clock.active_tiles()) != front['occupied']:
            raise ValueError('Full intermediate occupancy differs')
        feasible = {i: executable[i] for i in front['feasible']}
        if not set(feasible) <= set(ready):
            raise ValueError('Recorded feasible gate is not source ready')
        retained = {**{i: g for i, g in executable.items() if i not in feasible}, **remaining}
        if pools:
            pool = pools[index]
            if pool['time_step'] != clock.now or pool['ready_native_ids'] != list(feasible):
                raise ValueError('Saved native pool differs')
            for ci, row in enumerate(pool['candidates']):
                branch = copy.deepcopy(clock, {id(router): router})
                branch.launch(row['step'])
                join = program['operations'][7]
                parents = join['predecessors']
                join_ready = max(branch.source_events[p]['end'] for p in parents) if all(p in branch.started for p in parents) else None
                candidate_checks.append(dict(front=index, time_step=clock.now, candidate_index=ci,
                    pool_sha256=pool['candidate_pool_sha256'], bound=row['bound'], r1=row['r1'],
                    step=row['step'], first_CX_join_ready=join_ready, legal_saved_candidate=True))
        clock.launch(step); clock.commit()
        chosen = {r[0] for r in step}
        table = {**{i: g for i, g in feasible.items() if i not in chosen}, **retained}
    if table:
        raise ValueError('Saved plan omitted routed gates')
    clock.finish()
    if normalized(clock.record()) != {**record, 'fronts': [], 'scmr_native_launch_fronts': 0}:
        raise ValueError('All-step supply/action/lease/lifetime replay differs')
    return supply_trace, candidate_checks


def longest(nodes, edges):
    """Start-time difference DAG: start(v) >= start(u) + lag(u,v)."""
    incoming, outgoing, degree = defaultdict(list), defaultdict(list), {k: 0 for k in nodes}
    for e in edges:
        a, b = e['from'], e['to']
        if a not in nodes or b not in nodes or a == b or e['lag'] < 0:
            raise ValueError('Invalid event precedence')
        incoming[b].append(e); outgoing[a].append(b); degree[b] += 1
    ready = sorted(k for k in nodes if degree[k] == 0)
    starts, chain, order = {}, {}, []
    while ready:
        v = ready.pop(0); order.append(v)
        pred = max(incoming[v], key=lambda e: (starts[e['from']] + e['lag'], e['from'], e['kind']), default=None)
        starts[v] = starts[pred['from']] + pred['lag'] if pred else 0
        chain[v] = (chain[pred['from']] + [pred]) if pred else []
        for b in outgoing[v]:
            degree[b] -= 1
            if degree[b] == 0:
                ready.append(b); ready.sort()
    if len(order) != len(nodes):
        raise ValueError('Cyclic event dependencies')
    last = max(nodes, key=lambda v: (starts[v] + nodes[v]['duration'], v))
    return dict(makespan=max(starts[v] + nodes[v]['duration'] for v in nodes), starts=starts,
        terminal_node=last, critical_edges=chain[last], terminal_duration=nodes[last]['duration'], topological_order=order)


def event_graph(case, supply_trace):
    """Certificate of the observed supply policy and fixed path/resource order.

    Not a new route, retimed executable schedule, global lower bound, or
    forecast usable before future paths/demand branches are known.
    """
    t = case['timeline']; nodes, owner_nodes, edges = {}, {}, []
    for s in t['complete_source_events']:
        key = 's' + str(s['source_id']); owner = 'source:' + str(s['source_id'])
        nodes[key] = dict(actual_start=s['start'], duration=s['end'] - s['start'], kind='source',
            action=s['name'], qubits=s['qubits'], source_id=s['source_id'], owner=owner)
        owner_nodes[owner] = key
    for i, e in enumerate(t['events']):
        if e['action'] != 'prepare_magic':
            continue
        key = 'p' + str(i)
        nodes[key] = dict(actual_start=e['start'], duration=e['end'] - e['start'], kind='prepare',
            action=e['action'], qubits=[], factory=e['factory'], owner=e['owner'])
        owner_nodes[e['owner']] = key
    actual_prep_owners = {n['owner'] for n in nodes.values() if n['kind'] == 'prepare'}
    if {e['owner'] for e in supply_trace} != actual_prep_owners or len(supply_trace) != len(actual_prep_owners):
        raise ValueError('Missing or duplicated demand-supply trace')
    # Standalone identity Rotate/data Move need additional state-release edges.
    # Reject them here instead of silently certifying unsupported graph semantics.
    if any(e['action'] in {'move', 'rotate'} and 'source_id' not in e for e in t['events']):
        raise ValueError('Standalone compiler Move/Rotate graph adapter not qualified')
    for s in t['complete_source_events']:
        for pred in s['predecessors']:
            edges.append(dict(**{'from': 's' + str(pred), 'to': 's' + str(s['source_id'])},
                lag=nodes['s' + str(pred)]['duration'], kind='source_dependency'))
    for trace in supply_trace:
        key = owner_nodes[trace['owner']]
        for pred in trace['readiness_source_parents']:
            edges.append(dict(**{'from': 's' + str(pred), 'to': key}, lag=nodes['s' + str(pred)]['duration'],
                kind='observed_demand_readiness', scope='Captured inventory/ready-count policy branch, NOT a physical dependency'))
    # Match the actual single-use prepared resource lifecycle, not its text label.
    for factory in case['architecture']['magic_states']:
        events = [(n['actual_start'], 0, k) for k, n in nodes.items() if n['kind'] == 'prepare' and n['factory'] == factory]
        for e in t['events']:
            if e['action'] in {'t', 'tdg'} and e['magic_factory'] == factory:
                k = 's' + str(e['source_id']); events.append((nodes[k]['actual_start'], 1, k))
        held = None
        for _, kind, k in sorted(events):
            if kind == 0:
                if held is not None:
                    raise ValueError('Prepared resource overwritten before use')
                held = k
            else:
                if held is None or nodes[held]['actual_start'] + nodes[held]['duration'] > nodes[k]['actual_start']:
                    raise ValueError('Missing/unready single-use magic resource')
                edges.append(dict(**{'from': held, 'to': k}, lag=nodes[held]['duration'], kind='magic_supply', factory=factory))
                held = None
    by_tile = defaultdict(list)
    for lease in t['reservations']:
        if lease['owner'] not in owner_nodes:
            raise ValueError('Lease has no qualified actor')
        for tile in lease['tiles']:
            by_tile[tile].append(lease)
    for tile, leases in sorted(by_tile.items()):
        leases.sort(key=lambda r: (r['start'], r['end'], r['owner']))
        for a, b in zip(leases, leases[1:]):
            if a['owner'] == b['owner']:
                continue
            if a['end'] > b['start']:
                raise ValueError('Resource overlap')
            u, v = owner_nodes[a['owner']], owner_nodes[b['owner']]
            lag = a['end'] - nodes[u]['actual_start'] - (b['start'] - nodes[v]['actual_start'])
            edges.append(dict(**{'from': u, 'to': v}, lag=lag, kind='fixed_lease_order', tile=tile,
                scope='Observed path/lease order only, not globally mandatory'))
    certificate = longest(nodes, edges)
    residuals = {k: nodes[k]['actual_start'] - certificate['starts'][k] for k in nodes}
    if any(residuals.values()) or certificate['makespan'] != t['time_step']:
        raise ValueError('Unexplained start-time gap; do not add observed-time anchors to hide it: ' + str(residuals))
    # Edge ablations are descriptive relaxations, NOT candidate schedules.
    layers = {'source_spans': {'source_dependency'},
        'with_magic_supply': {'source_dependency', 'magic_supply'},
        'with_observed_demand': {'source_dependency', 'magic_supply', 'observed_demand_readiness'},
        'with_fixed_lease_order': {e['kind'] for e in edges}}
    relaxed = {label: longest(nodes, [e for e in edges if e['kind'] in kinds])['makespan'] for label, kinds in layers.items()}
    return dict(nodes=nodes, edges=edges, **certificate, unexplained_start_gaps=residuals,
        edge_relaxations=relaxed, all_source_operations=len(t['complete_source_events']),
        all_declared_data_lifetimes=len(t['data_lifetimes']), full_source_readouts=sum(op['name']=='measure' for op in case['program']['operations']),
        scope='Ex-post certificate of observed native plan and demand policy. Not a pre-search scorer, causal intervention, physical circuit or universally valid scheduling lower bound.')


def first_join_witness(graphs):
    rows = {}
    for name in ['author_native', 'author_bound']:
        c = read_case(name); data = graphs[name]
        pool = json.loads((c['directory'] / 'pool.json').read_text())
        first, next_front = pool[2], pool[3]
        selected = first['candidates'][first['actual_selected_index']]
        parents = c['program']['operations'][7]['predecessors']
        spans = [s for s in c['timeline']['complete_source_events'] if s['source_id'] in parents]
        branches = [r for r in data['saved_candidate_checks'] if r['front'] == 3]
        rows[name] = dict(first_pool_sha256=first['candidate_pool_sha256'],first_time=first['time_step'],
            selected=selected,next_time=next_front['time_step'],next_native_index=next_front['native_selected_index'],
            next_actual_index=next_front['actual_selected_index'],next_candidates=branches,
            join_source_id=7,join_parents=spans,actual_join_start=c['timeline']['complete_source_events'][7]['start'])
    if rows['author_native']['first_pool_sha256'] != rows['author_bound']['first_pool_sha256']:
        raise ValueError('Not a common-pool prefix')
    return dict(cases=rows,scope='Observed two-decision trajectories and local saved-pool branch checks. Not a single-decision causal intervention or a complete new benchmark schedule.',
        decision='Future source spans alone still rank72vs70 incorrectly;observed supply-readiness graph explains120vs122. Keep stopped selector stopped;no new weight/seed/path trial.')


def artifacts():
    files = {str(Path(__file__).relative_to(ROOT)), 'tests/test_ta_event_graph.py', 'requirements-lock.txt',
        'ta_cost/model.py', 'ta_cost/verify.py', 'ta_cost/run.py', 'native_trace.py'}
    for name in CASES:
        c = read_case(name); d = c['directory']
        for n in ['native.json', 'timeline.json', 'protocol.json', 'program.json', 'pool.json']:
            if (d / n).exists():
                files.add(str((d / n).relative_to(ROOT)))
        files.add(c['protocol']['source'])
    files.update(['results/native_time_pool_2026-12-10/input.json', 'results/native_time_pool_2026-12-10/protocol.json'])
    return {p: sha((ROOT / p).read_bytes()) for p in sorted(files)}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('action', choices=['prepare', 'run', 'verify']); args = ap.parse_args()
    if args.action == 'prepare':
        if (OUT / 'protocol.json').exists():
            raise FileExistsError('Preserve existing design')
        p = dict(base_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
            prepared_utc=datetime.now(timezone.utc).isoformat(), environment=environment(), artifacts=artifacts(),
            cases=CASES, design='Post-hoc diagnosis of already exposed complete sources,not a prospective unseen efficacy test',
            candidate_policy='Retain every saved actual candidate; validate via cloned clock at same recorded state,no new path calls',
            stop='No new routes,seeds,weights,layouts,selector changes,physical compiles or samples;unexplained event gaps reject',
            new_shots=0, mu=0)
        save(OUT/'protocol.json',p); save(OUT/'freeze.json',dict(protocol_sha256=sha((OUT/'protocol.json').read_bytes())))
        return
    p = json.loads((OUT/'protocol.json').read_text())
    if sha((OUT/'protocol.json').read_bytes()) != json.loads((OUT/'freeze.json').read_text())['protocol_sha256'] or artifacts() != p['artifacts']:
        raise ValueError('Frozen analysis inputs/code changed')
    environment()
    results, graphs = [], {}
    for name in CASES:
        c = read_case(name); start = time.perf_counter(); trace, candidates = replay(c); replay_seconds = time.perf_counter()-start
        start = time.perf_counter(); graph = event_graph(c, trace); graph_seconds = time.perf_counter()-start
        graphs[name] = dict(graph=graph, supply_trace=trace, saved_candidate_checks=candidates)
        results.append(dict(case=name,time_step=graph['makespan'],graph_nodes=len(graph['nodes']),graph_edges=len(graph['edges']),
            edge_relaxations=graph['edge_relaxations'],source_operations=graph['all_source_operations'],
            declared_qubits=graph['all_declared_data_lifetimes'],readouts=graph['full_source_readouts'],
            saved_candidates_validated=len(candidates),source_sha256=c['source_sha256'],plan_sha256=sha((c['directory']/'timeline.json').read_bytes()),
            replay_seconds=replay_seconds,graph_seconds=graph_seconds,new_compile_wall_seconds=None,physical_ideal_sha256=None,noisy_sha256=None,dem_sha256=None,
            scmr_routing_slots=None,ls_makespan_tau=None,h_layers=None,template_blocks_z=None,qec_rounds=None,stim_ticks=None))
    if args.action == 'run':
        if (OUT/'summary.json').exists():
            raise FileExistsError('Preserve published analysis')
        for name, data in graphs.items():
            save(OUT/(name+'.json'),data)
        save(OUT/'mechanism.json',first_join_witness(graphs))
        save(OUT/'summary.json',dict(cases=results,new_routes=0,new_physical_compiles=0,new_compile_runs=0,new_shots=0,mu=0,
            decision='Keep stopped selector stopped;adopt observed-policy event DAG and complete supply/readiness replay'))
    else:
        if (OUT/'SNAPSHOT.json').exists():
            for path,h in json.loads((OUT/'SNAPSHOT.json').read_text())['sha256'].items():
                if sha((ROOT/path).read_bytes()) != h:
                    raise ValueError('Snapshot artifact changed:'+path)
        for name, data in graphs.items():
            if normalized(data) != json.loads((OUT/(name+'.json')).read_text()):
                raise ValueError('Full event-DAG/supply/candidate certificate differs:'+name)
        if normalized(first_join_witness(graphs)) != json.loads((OUT/'mechanism.json').read_text()):
            raise ValueError('Same-pool mechanism witness differs')
        print(json.dumps(dict(cases=results,snapshot_checked=(OUT/'SNAPSHOT.json').exists(),new_routes=0,new_compile_runs=0,new_shots=0,mu=0),indent=2))


if __name__ == '__main__':
    main()
