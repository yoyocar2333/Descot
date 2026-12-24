"""Discrete factory issue on fixed integer schedules. No changes to native search."""
from collections import defaultdict
from pathlib import Path
import sys
from time import process_time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'joint_trace_2026-12-24'))
import retime as rt
from retime import require

RULES = ('defer', 'boundary')
MAX_NODES = 10000


def contacts(edges, duration):
    pairs = set()
    for a,b,w,kind in edges:
        if kind == 'release_cx':
            require(duration[a] == 2 and w == 0, 'expected two-step CX at launch')
            pairs.add((a,b))
    return sorted(pairs)


def middle(pairs, starts):
    return [(a,b) for a,b in pairs if starts[b] == starts[a]+1]


def tighten(starts, out, edge):
    """Each branch violates one new inequality by exactly one integer step.

    All tight successors must advance. Other inequalities have at least one
    spare step. A tight return path closes a positive cycle with the new edge.
    """
    a,b,w,_ = edge
    require(starts[a]+w == starts[b]+1, 'non-unit tightening')
    reached = {b}
    todo = [b]
    while todo:
        u = todo.pop()
        if u == a:
            return None
        for v,lag in out[u]:
            if v not in reached and starts[v] == starts[u]+lag:
                reached.add(v)
                todo.append(v)
    moved = starts.copy()
    for v in reached:
        moved[v] += 1
    return moved


def solve(duration, edges, rule, deadline=float('inf'), limit=MAX_NODES):
    """Return a feasible timing, selected arcs and the complete decision tree.

    'defer' always waits for the first conflict to finish. 'boundary' also
    explores simultaneous launch. A bound prunes only equal or longer plans.
    """
    require(rule in RULES, 'rule')
    pairs = contacts(edges, duration)
    root = rt.earliest(duration, edges)
    out = defaultdict(list)
    for u,v,w,_ in edges:
        out[u].append((v,w))
    best = float('inf')
    chosen = None
    log = []

    def visit(starts, added):
        nonlocal best, chosen
        if len(log) >= limit or process_time() > deadline:
            raise TimeoutError('node or CPU budget')
        if starts is None:
            log.append(['cycle'])
            return
        bound = max(starts[k]+d for k,d in duration.items())
        if bound >= best:
            log.append(['bound',bound])
            return
        conflicts = middle(pairs, starts)
        if not conflicts:
            log.append(['leaf',bound])
            best = bound
            chosen = starts, added
            return
        cx,order = min(conflicts, key=lambda p:(starts[p[1]],p))
        log.append(['split',bound,cx,order])
        options = [(cx,order,2,'wait')]
        if rule == 'boundary':
            options.insert(0,(order,cx,0,'sync'))
        for arc in options:
            u,v,w,_ = arc
            child = tighten(starts, out, arc)
            out[u].append((v,w))
            visit(child,added+[arc])
            out[u].pop()

    visit(root,[])
    require(chosen is not None, 'no feasible boundary assignment')
    return root, *chosen, log


def validate_members(new, ids, pairs):
    """Derive every CX contact from the order's full list, independent of graph."""
    ops = new['timeline']['complete_source_events']
    expected = set()
    for order in new['supply']:
        for rid in order['requested']:
            op = ops[ids[rid]]
            parent, = op['predecessors']
            p = ops[parent]
            if p['name']=='cx':
                expected.add((f'source:{parent}',order['owner']))
                require(p['end']-p['start']==2 and
                        (order['time']==p['start'] or order['time']>=p['end']), 'CX boundary')
            else:
                require(p['name']=='h' and order['time']>=p['end'], 'H finish')
    require(expected==set(pairs),'missing or extra CX contact')
