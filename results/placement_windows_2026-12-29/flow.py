"""Independent disjoint path decision. Nothing here is called inside compile."""
from itertools import combinations
from pysat.solvers import Solver


def feasible(domain, terminals, width):
    """Two unit flows with capacity one per vertex, including both endpoints.

    Either commodity can use a single vertex if it belongs to both port sets.
    Any cycles can be dropped. For S†, identical start/end sets suffice:
    truncating the first flow to its first vertex only frees tiles.
    """
    clauses = []
    incoming = {v: [] for v in domain}
    variable = 0

    def at_most_one(edges):
        for a, b in combinations(edges, 2):
            clauses.append([-a, -b])

    for sources, sinks in terminals:
        entry, exit_ = [], []
        ins, outs = ({v: [] for v in domain} for _ in range(2))
        for u in sorted(domain):
            if u in sources:
                variable += 1
                entry.append(variable)
                ins[u].append(variable)
            if u in sinks:
                variable += 1
                exit_.append(variable)
                outs[u].append(variable)
            for v in (u-width, u-1, u+1, u+width):
                if v in domain and abs(u%width-v%width) + abs(u//width-v//width) == 1:
                    variable += 1
                    outs[u].append(variable)
                    ins[v].append(variable)
        for group in (entry, exit_):
            clauses.append(group)
            at_most_one(group)
        for u in sorted(domain):
            incoming[u].extend(ins[u])
            at_most_one(outs[u])
            for edge in ins[u]:
                clauses.append([-edge, *outs[u]])
            for edge in outs[u]:
                clauses.append([-edge, *ins[u]])
    for edges in incoming.values():
        at_most_one(edges)
    with Solver(name="g3", bootstrap_with=clauses) as solver:
        return solver.solve()


def audit(program, arch, sites, proof):
    """Independent of clock. Infer each port axis from earlier operations on its wire."""
    w = arch["width"]
    free = set(range(w * arch["height"])) - set(sites) - set(arch["magic_states"])
    ops = program["operations"]

    def ports(i, q, z):
        flips = sum(op["name"] == "h" and q in op["qubits"] for op in ops[:i])
        v = sites[q]
        if z ^ (flips % 2):
            return {v-w, v+w} & free
        return {u for u in (v-1, v+1) if u//w == v//w} & free

    def ends(i):
        qs = ops[i]["qubits"]
        start = ports(i, qs[0], True)
        return start, (start if len(qs) == 1 else ports(i, qs[1], False))

    # Independent DAG reachability, going forward from each positive-cost gate.
    def successors(i):
        seen = {i}
        for op in ops[i+1:]:
            if seen.intersection(op["predecessors"]):
                seen.add(op["id"])
        return seen

    live = [op["id"] for op in ops if op["name"] in ("cx", "sdg")]
    chain = [i for i in live if 2 in ops[i]["qubits"]]
    side = set(live) - set(chain)
    reach = {i: successors(i) for i in live}
    required = {(i,j) for i in side for j in chain if i not in reach[j] and j not in reach[i]}
    if len(chain) != 48 or len(required) != 9 or len(proof["trials"]) != 9:
        raise ValueError("unexpected support")
    blocked = side.copy()
    for trial in proof["trials"]:
        i, j = trial["side"], trial["partner"]
        if (i,j) not in required:
            raise ValueError("missing or duplicate overlap")
        required.remove((i,j))
        terminals = [ends(i), ends(j)]
        paths = trial["paths"]
        if feasible(free, terminals, w) != bool(paths):
            raise ValueError("independent flow disagrees")
        if paths:
            blocked.discard(i)
            used = set()
            for path, (src, dst) in zip(paths, terminals, strict=True):
                if (not path or path[0] not in src or path[-1] not in dst or
                        len(path) != len(set(path)) or set(path) - free or used.intersection(path) or
                        any(abs(a%w-b%w)+abs(a//w-b//w) != 1 for a,b in zip(path, path[1:]))):
                    raise ValueError("invalid pair witness")
                used.update(path)
            if ops[i]["name"] == "sdg" and len(paths[0]) != 1:
                raise ValueError("invalid S helper")
    lower = 2 * len(chain) + sum(len(ops[i]["qubits"]) for i in blocked)
    if required or lower != proof["bound"]:
        raise ValueError("bound or coverage")
    return sorted(blocked)
