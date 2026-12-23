"""Change only supply release times on a frozen assignment, never the native search."""
from collections import Counter, defaultdict, deque
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'interface_deadlines_2026-12-23'))
import capture as c
from deadlines import MAGIC, require

RULES = ('finish', 'launch')


def earliest(nodes, edges):
    """Least nonnegative starts satisfying start[v] >= start[u] + lag.

    Signed offsets arise from mid-operation tile contacts. Batches can have
    zero cycles. An improvement on pass |V| implies a positive cycle.
    """
    start = dict.fromkeys(nodes, 0)
    for _ in start:
        changed = False
        for u, v, lag, _ in edges:
            if start[u] + lag > start[v]:
                start[v] = start[u] + lag
                changed = True
        if not changed:
            return start
    raise ValueError('positive cycle in fixed orders')


def certificate(start, edges, durations):
    """Every start must be reachable from time zero along tight inequalities."""
    require(set(start) == set(durations) and
            all(type(v) is int and v >= 0 for v in start.values()), 'actors/time')
    out = defaultdict(list)
    for i, (u, v, lag, _) in enumerate(edges):
        require(start[v] >= start[u]+lag, 'precedence')
        if start[v] == start[u]+lag:
            out[u].append((v, i))
    proof = {k: None for k in start if start[k] == 0}
    q = deque(proof)
    while q:
        u = q.popleft()
        for v, i in out[u]:
            if v not in proof:
                proof[v] = i
                q.append(v)
    require(len(proof) == len(start), 'unanchored starts')
    last = max(start, key=lambda k: start[k]+durations[k])
    end = start[last]+durations[last]
    chain = []
    node = last
    while proof[node] is not None:
        edge = edges[proof[node]]
        chain.append(edge)
        node = edge[0]
    require(sum(e[2] for e in chain)+durations[last] == end, 'chain length')
    return dict(time_step=end, last=last, tail=durations[last], chain=chain[::-1])


def graph(job, row, case, spans):
    """Convert archived displacement inequalities to absolute start constraints."""
    bounds, gaps, actor, orders = c.constraints(job, row, case, spans)
    t = row['timeline']
    ops = t['complete_source_events']
    ref = {f"source:{i}": op['start'] for i, op in enumerate(ops)}
    ref.update({r['owner']: r['time'] for r in row['supply']})
    duration = {k: t['time_step']-slack-ref[k] for k, slack in bounds.items()}
    require(set(ref) == set(bounds) and min(duration.values()) >= 0, 'actor domain')
    edges = [(u,v,ref[v]-ref[u]-gap,k) for u,v,gap,k in gaps]
    require(all(g >= 0 for _,_,g,_ in gaps), 'native feasibility')
    return ref, duration, edges, actor, orders, c.sha(c.binary([bounds,gaps]))


def release(edges, ops, rule):
    require(rule in RULES, 'release rule')
    result = []
    for u,v,lag,k in edges:
        if k in ('ready','cx_launch'):
            op = ops[int(u.split(':')[1])]
            require(op['name'] in ('cx','h'), 'parent')
            duration = op['end']-op['start']
            require(lag == (0 if k == 'cx_launch' else duration), 'native release')
            lag = 0 if rule == 'launch' and op['name'] == 'cx' else duration
            k = 'release_'+op['name']
        result.append((u,v,lag,k))
    return result


def materialize(row, actor, delta, horizon, rule):
    """Rebuild the full clock, including terminal release and protected idle."""
    result = c.shift(row, actor, delta)
    t = result['timeline']
    t['time_step'] = horizon
    t['events'] = [e for e in t['events'] if e['action'] != 'commit']
    for e in t['events']:
        if e['action'] == 'release':
            e['start'] = e['end'] = horizon
    t['events'].extend(dict(action='commit', start=i, end=i+1, tiles=[], owner='clock')
                       for i in range(horizon))
    t['events'].sort(key=lambda e: e['start'])
    t['action_counts']['commit'] = horizon
    require(dict(Counter(e['action'] for e in t['events'])) == t['action_counts'], 'counts')
    for site in t['factory_tiles_live']:
        site['end'] = horizon
    for life in t['data_lifetimes']:
        life['end'] = horizon
        life['protected_idle_steps'] = sorted(set(range(horizon))-set(life['busy_steps']))
    t['parent_launch_fronts'] = t.pop('scmr_native_launch_fronts', None)
    t['profile'] = 'fixed-order-'+rule+'-from-'+t['profile']
    t['time_profile'].update(id=t['profile'], policy='Offline fixed requests, paths, helpers and lanes',
        magic_supply='Original registered production and inventory. CX release at '+rule+', H at finish.')
    for r in result['supply']:
        r['parent_trigger'] = r.pop('trigger')
        r['release_rule'] = rule
    return result


def check_requests(t, requests, ids, rule):
    """Independently check per-request releases and the pooled stock balance."""
    ops = t['complete_source_events']
    eligible = Counter()
    for s in ops:
        if s['name'] in MAGIC:
            p, = s['predecessors']
            op = ops[p]
            require(op['name'] in ('h','cx'), 'direct parent')
            eligible[op['start'] if rule == 'launch' and op['name']=='cx' else op['end']] += 1
    leads = Counter()
    for r in requests:
        now = r['time']
        require(bool(r['requested']), 'empty request')
        parents = []
        for rid in r['requested']:
            s = ops[ids[rid]]
            p, = s['predecessors']
            op = ops[p]
            release_at = op['start'] if rule=='launch' and op['name']=='cx' else op['end']
            require(s['name'] in MAGIC and release_at <= now <= s['start'], 'request membership')
            parents.append(op['end'])
        leads[max(0, max(parents)-now)] += 1
        eligible[now] -= 1
    balance = 0
    for tick in sorted(eligible):
        balance += eligible[tick]
        require(balance >= 0, 'orders exceed released T demand')
    require(balance == 0, 'unserved demand')
    return [leads[i] for i in (0,1,2)]


def check_plan(job, row, new, case, spans, orders, lanes, rule):
    t = new['timeline']
    geometry = c.check_shift(job, new, case, spans)
    leads = check_requests(t, new['supply'], case['program']['routed_source_ids'], rule)
    require(sum(leads)==len(orders), 'unexpected lead')
    active = {e['owner']:e for e in t['events'] if e['action'] not in ('commit','release')}
    for e in row['timeline']['events']:
        if e['action'] in ('commit','release'):
            continue
        other = active[e['owner']]
        for key in ('tiles','native_path','magic_factory','helper','guard','action','source_id'):
            require(e.get(key) == other.get(key), 'static binding')
    sites = sorted(case['architecture']['magic_states'])
    vectors = c.fixed_vectors(new,sites,job[0],lanes)
    bindings = []
    held = 0
    for s in c.rtl.extract(t):
        o = active[orders[s.sid]['owner']]
        e = active[f'source:{s.sid}']
        require(o['factory'] == e['magic_factory'], 'site identity')
        wait = e['start']-o['end']-1
        require(wait >= 0, 'late stock')
        held += wait
        bindings.append(dict(sid=s.sid,tag=s.tag,lane=lanes[s.sid],channel=sites.index(o['factory']),
            order=o['start'],transfer=e['start'],grant=s.grant,dagger=s.dagger,
            order_slack=0,transfer_slack=0))
    return geometry, leads, held, bindings, vectors
