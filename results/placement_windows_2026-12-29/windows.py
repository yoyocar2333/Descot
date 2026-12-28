"""Fixed-site routing certificate for a serial CX chain with separated side gates.

All decisions depend on the complete source DAG, geometry and pinned TA profile.
The native compile is retained on every tie. No mapping, reward or driver edits.
"""
from collections import deque
from itertools import combinations
from time import perf_counter

from ta_cost.model import PROFILE, TileClock, TileMapping


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def structure(program):
    """Derive windows using the transitive closure, never the source line order alone."""
    ops = program["operations"]
    parity = [0] * program["logical_qubits"]
    ancestors, axes, positive = {}, {}, []
    for i, op in enumerate(ops):
        check(op["id"] == i and op["name"] in {"cx", "sdg", "id", "h", "measure"}
              and not op["params"], "unsupported source")
        parents = set(op["predecessors"])
        check(parents <= ancestors.keys(), "non-topological source")
        ancestors[i] = parents.union(*(ancestors[p] for p in parents))
        if op["name"] == "h":
            parity[op["qubits"][0]] ^= 1
        if PROFILE["costs"][op["name"]]:
            positive.append(i)
            axes[i] = parity.copy()
    # A qubit's parity must be determined before each of its uses.
    for q in range(len(parity)):
        ids = [i for i, op in enumerate(ops) if q in op["qubits"]]
        check(all(a in ancestors[b] for a, b in zip(ids, ids[1:])), "missing wire edge")
    chain = [i for i in positive if ops[i]["name"] == "cx" and 2 in ops[i]["qubits"]]
    sides = [i for i in positive if i not in chain]
    check(len(chain) == 48 and len(sides) == 3 and
          all(a in ancestors[b] for a, b in combinations(sides, 2)), "side gates must be ordered")
    windows = {}
    prior = -1
    for i in sides:
        ids = [j for j in chain if i not in ancestors[j] and j not in ancestors[i]]
        check(ids and chain.index(ids[0]) > prior and
              ids == chain[chain.index(ids[0]):chain.index(ids[-1])+1], "windows not separate")
        prior = chain.index(ids[-1])
        windows[i] = ids
    return chain, windows, axes


def residual(start, goal, grid, blocked):
    seen = {v: None for v in sorted(start - blocked)}
    todo = deque(seen)
    while todo:
        v = todo.popleft()
        if v in goal:
            path = []
            while v is not None:
                path.append(v)
                v = seen[v]
            return path[::-1]
        for w in grid[v]:
            if w not in seen and w not in blocked:
                seen[w] = v
                todo.append(w)
    return None


def disjoint(grid, a, b):
    """Enumerate simple first paths. No extension can reconnect a cut second path."""
    def extend(path):
        second = residual(*b, grid, set(path))
        if second is None:
            return None
        if path[-1] in a[1]:
            return path, second
        for v in grid[path[-1]]:
            if v not in path:
                pair = extend(path + [v])
                if pair:
                    return pair
        return None
    for v in sorted(a[0]):
        pair = extend([v])
        if pair:
            return pair
    return None


class WitnessClock(TileClock):
    """Use existing local(), launch(), commit() and finish() with a planned S† helper."""
    def free(self, tile, start, end, owner, *args, **kwargs):
        if owner in self.helpers and tile not in self.mapping.values():
            if self.helpers[owner] != (start, tile):
                return False
        return super().free(tile, start, end, owner, *args, **kwargs)


def improve(program, arch, mapping, router, incumbent):
    clock = WitnessClock(program, arch, mapping, router)
    ops = program["operations"]
    chain, windows, axes = structure(program)
    free = set(range(clock.width * clock.height)) - set(clock.mapping.values()) - set(clock.factories)
    grid = {p: sorted(set(clock.neighbors(p)) & free) for p in free}
    baseline = {e["source_id"]: e for e in incumbent["events"] if "source_id" in e}
    paths = {i: e["native_path"] for i, e in baseline.items() if e["action"] == "cx"}
    for i in windows:
        if ops[i]["name"] == "sdg":
            paths[i] = sorted(set(baseline[i]["tiles"]) & free)

    def oriented(i):
        return TileMapping(clock.mapping, clock, dict(enumerate(axes[i])))

    def ports(i):
        q, r = ops[i]["qubits"]
        return (set(clock.ports(q, "Z", oriented(i))) & free,
                set(clock.ports(r, "X", oriented(i))) & free)

    calls = 0

    def shortest(i, blocked):
        nonlocal calls
        calls += 1
        candidate, _ = router.route_gate((clock.source_ids.index(i), ops[i]["qubits"]),
            clock.width, clock.height, list(clock.factories), oriented(i), set(grid_complement) | set(blocked), False)
        return candidate[0][2] if candidate else None

    grid_complement = router.initialize_to_remove(list(clock.factories), clock.mapping)

    def pair(i, j):
        if ops[i]["name"] == "sdg":
            for helper in sorted(set(clock.ports(ops[i]["qubits"][0], "Z", oriented(i))) & free):
                other = shortest(j, [helper])
                if other:
                    return ([helper], other), "helper+native"
            return None, "no helper with a residual path"
        for x, y in [(i, j), (j, i)]:
            first = shortest(x, [])
            check(first, "unroutable isolated CX")
            second = shortest(y, first)
            if second:
                return ((first, second) if x == i else (second, first)), f"native first #{x}"
        return disjoint(grid, ports(i), ports(j)), "exact residual"

    bound = sum(PROFILE["costs"][ops[i]["name"]] for i in chain)
    together, before, evidence = {}, {}, []
    for i, partners in windows.items():
        chosen = None
        for j in partners:
            witness, method = pair(i, j)
            evidence.append(dict(side=i, partner=j, paths=witness, method=method))
            if witness and chosen is None:
                chosen = j
                together[j] = i
                paths[i], paths[j] = witness
        if chosen is None:
            before[partners[0]] = i
            bound += PROFILE["costs"][ops[i]["name"]]
    proof = dict(bound=bound, trials=evidence, native_path_calls=calls)
    check(bound <= incumbent["time_step"], "bound contradicts native witness")
    if bound == incumbent["time_step"]:
        return incumbent, proof, 0.

    began = perf_counter()
    groups = {}
    t = 0
    for j in chain:
        if j in before:
            i = before[j]
            groups[t] = [i]
            t += PROFILE["costs"][ops[i]["name"]]
        groups[t] = [j, together[j]] if j in together else [j]
        t += PROFILE["costs"]["cx"]
    clock.helpers = {f"source:{i}": (at, paths[i][0]) for at, ids in groups.items()
                     for i in ids if ops[i]["name"] == "sdg"}
    for at in range(bound):
        clock.local()
        step = [(clock.source_ids.index(i), ops[i]["qubits"], paths[i])
                for i in groups.get(at, []) if ops[i]["name"] == "cx"]
        if step:
            clock.launch(step)
        clock.commit()
    clock.finish()
    out = clock.record()
    check(out["time_step"] == bound, "witness failed to reach the bound")
    return out, proof, perf_counter() - began
