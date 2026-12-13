"""Read-only, no routing. Reconstruct cold supply, check all trials, and certify event times."""
from collections import defaultdict
from copy import deepcopy
import gzip
import json
from pathlib import Path
from statistics import median
import time

import experiment as ex
from experiment import require, read, sha, binary, graph, prev
from native_trace import bend_count, load_router
from ta_cost.model import TileClock, PROFILE
from ta_cost.verify import verify
from overlap import EARLY
from lowering import logical_certificate, lower


def replay(case, record, router):
    """Use the original clock only. Independently reconstruct the extra requests."""
    t, mode = record['timeline'], record['mode']
    c = TileClock(case['program'], case['architecture'], case['mapping'], router)
    ops = c.program['operations']
    table = dict(enumerate(c.program['routing_gates']))
    crit = router.build_crit_dict_fast(list(table.values()))
    requests, checks = [], 0

    def supply(ids, phase):
        waiting = [i for i in ids if len(c.program['routing_gates'][i]) == 1]
        count = sum(f['state'] != 'empty' for f in c.factories.values())
        for i in waiting[:max(0, len(waiting)-count)]:
            loc = c.mapping[c.program['routing_gates'][i][0]]
            free = [f for f, v in c.factories.items() if v['state']=='empty' and
                    c.free(f, c.now, c.now+10, 'check', allow_factory=True)]
            if not free:
                break
            f = min(free, key=lambda a: (abs(a%c.width-loc%c.width)+abs(a//c.width-loc//c.width),a))
            c.prepare(f)
            requests.append(dict(trigger=phase, owner=c.events[-1]['owner'], factory=f, time=c.now,
                                 requested=waiting, parents=sorted({p for j in waiting for p in ops[c.source_ids[j]]['predecessors']})))

    for front, row, step in zip(t['fronts'], record['pools'], record['steps'], strict=True):
        executable, remaining = router.executable_subset(table)
        while True:
            c.settle()
            c.local()
            ready = {i:g for i,g in executable.items() if set(ops[c.source_ids[i]]['predecessors']) <= c.done
                     and not set(g) & c.busy_qubits()}
            supply(ready, 'ready')
            if c.now >= front['time']:
                break
            c.commit()
        require(c.now == row['time_step'] == front['time'] and list(ready) == front['source_ready'], 'readiness')
        require(front['positions'] == graph.normalized(c.mapping) and front['orientations'] == graph.normalized(c.orientation)
                and front['occupied'] == sorted(c.active_tiles()), 'ports and leases')
        require(prev.state(c,table) == row['state'] and sha(binary(row['state'])) == row['state_sha256'], 'state')
        feasible = front['feasible']
        require(feasible == row['ready_native_ids'] and set(feasible) <= ready.keys(), 'feasible')
        unique = []
        for trial in row['raw_trials']:
            require(sorted(trial['order']) == list(range(len(feasible))), 'permutation')
            candidate = trial['step']
            require(candidate and all(i in feasible and qs == table[i] for i,qs,path in candidate), 'tried gates')
            if candidate not in unique:
                unique.append(candidate)
                trial_clock = deepcopy(c, {id(router):router})
                trial_clock.launch(candidate)
                checks += 1
        require(sha(binary(unique)) == row['pool_sha256'] and len(row['raw_trials']) == row['orders_tried'], 'pool')
        require(row['candidates'] == [dict(step=s, criticality=sum(crit[i] for i,_,_ in s), gates_routed=len(s)) for s in unique], 'scores')
        require(max(unique, key=lambda s: sum(crit[i] for i,_,_ in s)) == row['selected'] == step, 'native R1')
        c.launch(step)
        if mode == 'overlap':
            new_cx = {c.source_ids[i] for i,qs,_ in step if len(qs)==2}
            demand = []
            for j,sid in enumerate(c.source_ids):
                op = ops[sid]
                if op['name'] in ('t','tdg') and sid not in c.started and all(p in c.started for p in op['predecessors']):
                    demand.append(j)
            if any(new_cx.intersection(ops[c.source_ids[i]]['predecessors']) for i in demand):
                supply(demand, 'cx_launch')
        c.commit()
        table = {**{i:table[i] for i in feasible if i not in {x[0] for x in step}},
                 **{i:g for i,g in executable.items() if i not in feasible}, **remaining}
    require(not table and requests == record['supply'], 'supply ledger')
    c.finish()
    expected = c.record()
    expected['fronts'] = t['fronts']
    expected['scmr_native_launch_fronts'] = len(t['fronts'])
    if mode == 'overlap':
        expected.update(profile=EARLY['id'], time_profile=EARLY)
    require(graph.normalized(expected) == t and sha(binary(expected)) == record['raw_timeline_sha256'], 'full replay')
    return checks


def certify(t, requests):
    """Difference constraints on actual primitive starts, including every transport edge."""
    nodes, edges, chains, owner = {}, [], defaultdict(list), {}
    states, life, factory_events = {}, [], []
    src = t['complete_source_events']
    def edge(a,b,kind,lag=None):
        edges.append({'from':a,'to':b,'kind':kind,'lag':nodes[a]['duration'] if lag is None else lag})
    for idx,e in enumerate(t['events']):
        kind = e['action']
        if kind == 'commit':
            continue  # common time markers, not makespan anchors
        key = str(idx)
        nodes[key] = dict(action=kind, start=e['start'], duration=e['end']-e['start'], tiles=e['tiles'])
        if 'source_id' in e:
            chains[e['source_id']].append(key)
        if kind == 'prepare_magic':
            owner[e['owner']] = key
            factory_events.append((e['start'], e['factory'], 'prepare', key))
        if kind == 'move' and e['from_tile'] == e['magic_factory']:
            factory_events.append((e['start'], e['magic_factory'], 'take', key))
    for s in src:
        chain = chains[s['source_id']]
        owner['source:'+str(s['source_id'])] = chain[0]
        for a,b in zip(chain, chain[1:]):
            edge(a,b,'transport')
        for pred in s['predecessors']:
            edge(chains[pred][-1],chain[0],'source')
    for k,n in nodes.items():
        if n['action']=='release':
            for chain in chains.values():
                edge(chain[-1],k,'complete_data_lifetime')
    for request in requests:
        for pred in request['parents']:
            edge(chains[pred][-1],owner[request['owner']],request['trigger'],
                 0 if request['trigger']=='cx_launch' else None)
    for at,f,kind,k in sorted(factory_events):
        if kind=='prepare':
            require(f not in states, 'overwritten stock')
            states[f] = k
        else:
            require(f in states, 'no prepared stock')
            q = states.pop(f)
            ready = nodes[q]['start']+nodes[q]['duration']
            require(ready <= at, 'premature consumption')
            edge(q,k,'magic_supply')
            life.append(dict(factory=f,start=nodes[q]['start'],ready=ready,take=at,hold=at-ready))
    require(not states and len(life)==len(requests), 'unused or missing stock')
    leases = defaultdict(list)
    for r in t['reservations']:
        require(nodes[owner[r['owner']]]['start'] == r['start'], 'unsupported delayed lease')
        for pos in r['tiles']:
            leases[pos].append(r)
    for rs in leases.values():
        rs.sort(key=lambda r:r['start'])
        for a,b in zip(rs,rs[1:]):
            require(a['end'] <= b['start'], 'tile collision')
            edge(owner[a['owner']],owner[b['owner']],'lease',a['end']-a['start'])
    result = graph.longest(nodes, edges)
    require(result['makespan']==t['time_step'] and all(result['starts'][k]==n['start'] for k,n in nodes.items()),
            'unexplained event time')
    return dict(nodes=nodes,edges=edges,**result,inventory=life)


def stats(case, row, dag):
    t = row['timeline']
    data = dict(case['mapping'])
    alloc = set(data.values()) | set(case['architecture']['magic_states'])
    union = 0
    for tick in range(t['time_step']):
        occupied = alloc.copy()
        for r in t['reservations']:
            if r['start']<=tick<r['end']:
                occupied.update(r['tiles'])
        union += len(occupied)
    bends = {'cx':0,'magic':0}
    for rid,qs,path in (g for step in row['steps'] for g in step):
        contacts = [data[qs[0]], *path] + ([data[qs[1]]] if len(qs)==2 else [])
        bends['cx' if len(qs)==2 else 'magic'] += bend_count(contacts,case['architecture']['width'])
    return dict(time_step=t['time_step'], native_launch_fronts=len(row['steps']), source_H=t['action_counts']['h'],
        scmr_unit_projection_slots=22, LS_tau=None, H_layers=None, template_blocks_z=None, qec_rounds=None, stim_tick=None, ns=None,
        orders=row['tried'], native_route_calls=row['counters']['gate_route_calls'], model_probe_calls=row['probe_calls'],
        path_bends=bends, moves=t['action_counts']['move'], data_patch_steps=len(data)*t['time_step'],
        idle=sum(len(x['protected_idle_steps']) for x in t['data_lifetimes']), allocated_union_tile_steps=union,
        lease_tile_steps=sum(len(r['tiles'])*(r['end']-r['start']) for r in t['reservations']),
        preparations=len(dag['inventory']), preparation_tile_steps=sum(r['ready']-r['start'] for r in dag['inventory']),
        peak_preparing=max(sum(r['start']<=t0<r['ready'] for r in dag['inventory']) for t0 in range(t['time_step'])),
        held_inventory_steps=sum(r['hold'] for r in dag['inventory']),
        cx_triggered=sum(r['trigger']=='cx_launch' for r in row['supply']),
        plan_sha256=row['plan_sha256'], timeline_sha256=row['raw_timeline_sha256'],
        critical_chain_cx_triggers=sum(e['kind']=='cx_launch' for e in dag['critical_edges']))


def evaluate(out):
    p,case = ex.frozen(out)
    data = (out/'raw.json.gz').read_bytes()
    require(sha(data)==json.loads((out/'journal.jsonl').read_text().splitlines()[-1])['raw_sha256'], 'raw digest')
    raw = json.loads(gzip.decompress(data))
    ref = read(ex.OLD/'default_off.json')
    for k in ('original','off'):
        for field in ('steps','schedule_sha256','orders_tried','gate_route_calls','order_evaluations','rng_final_sha256'):
            require(raw[k][field]==ref[field], 'unit hash/paths/counts/RNG')
    require(len(ref['steps'])==22,'slot count')
    router = graph.native_router()  # driver, search, order and route calls disabled
    _,meta = lower(ex.SRC)
    records, proofs, aggregate, pools = [], {}, {}, {}
    for mode in ('demand','overlap'):
        rows = [raw[mode+str(i)] for i in range(3)]
        for i,r in enumerate(rows):
            b,t = r['budget'],r['timeline']
            require(r['mode']==mode and sha(binary(t['time_profile']))==p['profiles'][mode], 'profile')
            require(b['accepted'] and b['consumed_cpu_seconds']<=b['limit_cpu_seconds']==p['cpu_limit_seconds'], 'budget')
            require(r['timing']['compile_wall_s']==b['wall_seconds'] and r['timing']['compile_cpu_s']==b['consumed_cpu_seconds'], 'timing')
            require(sha(binary(r['steps']))==r['plan_sha256'] and sha(binary(meta))==r['meta_sha256'], 'hash')
            require(r['pools']==rows[0]['pools'] and r['timeline']==rows[0]['timeline'], 'unstable schedule')
            if mode=='demand':
                require(r['raw_timeline_sha256']==sha((ex.CCX/'timeline.json').read_bytes()), 'baseline')
            clock = verify(case['program'],case['architecture'],case['mapping'],t)
            logical,_ = logical_certificate(ex.SRC,ex.CCX/'lowered.qasm',case['program'],t,meta)
            checks = replay(case,r,router)
            dag = certify(t,r['supply'])
            records.append(dict(mode=mode, repeat=i, checks=checks, time_step=dag['makespan'],
                operator_error=logical['scheduled_operator_error'],
                output_error=max(e['max_error'] for e in logical['full_output_povm_effects']),**r['timing']))
            if i==0:
                proofs[mode] = dict(dag=dag,logical=logical,clock=clock)
                pools[mode] = [x['raw_trials'] for x in r['pools']]
                aggregate[mode] = stats(case,r,dag)
        aggregate[mode]['wall_median_s'] = median(x['timing']['compile_wall_s'] for x in rows)
        aggregate[mode]['cpu_median_s'] = median(x['timing']['compile_cpu_s'] for x in rows)
    d = aggregate['overlap']['time_step'] - aggregate['demand']['time_step']
    return dict(total_routes=8, projection_controls=2, TA_compiles=6, raw_sha256=sha(data),
        summary=aggregate, overlap_minus_demand=d, same_all_ordered_trials=pools['demand']==pools['overlap'],
        same_selected_paths=raw['demand0']['steps']==raw['overlap0']['steps'],
        win_tie_loss=[int(d<0),int(d==0),int(d>0)], records=records, mu=0, new_shots=0,
        source_pairs=1, physical_T_qualified=False, physical_compiles=0, mapping_calls=0, held_out=0,
        scope='Seen Simon only. TA supply-policy comparison at fixed native score, no decoded or physical time claim.'),proofs


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,default=ex.HERE)
    parser.add_argument('--publish',action='store_true')
    args=parser.parse_args()
    start=time.perf_counter()
    summary,proof=evaluate(args.out)
    seconds=time.perf_counter()-start
    for name,content in [('summary.json',binary(summary)),('proof.json.gz',gzip.compress(binary(proof),mtime=0))]:
        path=args.out/name
        if args.publish:
            ex.write(path,content)
        else:
            require(path.read_bytes()==content,name)
    print('PASS',summary['summary'],'verification_wall_seconds',seconds)
