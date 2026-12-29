"""Check live choices without calling wisq, using only the recorded event prefix."""
from collections import deque


def require(ok, message):
    if not ok:
        raise ValueError(message)


def edges(tile, w, h, vertical=None):
    x, y = tile % w, tile // w
    return [j*w+i for i, j in ((x,y-1),(x,y+1),(x-1,y),(x+1,y))
            if 0 <= i < w and 0 <= j < h and (vertical is None or (j != y) == vertical)]


def distance(w, h, free, src, dst):
    todo = deque((a, 1) for a in src & free)
    seen = src & free
    while todo:
        cell, n = todo.popleft()
        if cell in dst:
            return n
        for nxt in edges(cell, w, h):
            if nxt in free and nxt not in seen:
                seen.add(nxt)
                todo.append((nxt, n+1))
    return 0


def audit(ops, arch, sites, record, decisions, allow_yield):
    w, h = arch["width"], arch["height"]
    events = record["events"]
    index = {e["source_id"]:e for e in events if "source_id" in e}
    seen = set()
    for choice in decisions:
        t, n, sid, cx = (choice[k] for k in ("time","prefix","phase","cx"))
        require(sid not in seen and 0 < n < len(events), "duplicate decision or bad prefix")
        seen.add(sid)
        before = events[:n]
        require(sum(e["action"] == "commit" for e in before) == t, "clock prefix")
        starts = {e["source_id"]:e for e in before if "source_id" in e}
        done = {i for i,e in starts.items() if e["end"] <= t}
        ready = [o for o in ops if o["id"] not in starts and set(o["predecessors"]) <= done]
        require(ops[sid] in ready and ops[sid]["name"] == "sdg" and
                [o["id"] for o in ready if o["name"]=="cx"] == [cx], "frontier")
        q, = ops[sid]["qubits"]
        a,b = ops[cx]["qubits"]
        require(q not in (a,b), "dependent")
        free = set(range(w*h)) - set(sites) - set(arch["magic_states"])
        for e in before:
            if e["start"] <= t < e["end"]:
                free.difference_update(e["tiles"])

        def ports(i, z):
            flip = sum(ops[j]["name"]=="h" and i in ops[j]["qubits"] for j in done) % 2
            return [r for r in edges(sites[i],w,h,z ^ flip) if r in free]

        helpers = ports(q, True)
        require(helpers and helpers == choice["free"], "helper set")
        src, dst = set(ports(a, True)), set(ports(b, False))
        trials = []
        want = helpers[0]
        for p in helpers + ([None] if allow_yield else []):
            cells = free - {p}
            length = distance(w, h, cells, src, dst)
            trials.append((p,length))
            if length:
                want = p
                break
        require(choice["chosen"] == want and len(trials) == len(choice["probes"]), "decision")
        for (p,length),(probe,path) in zip(trials, choice["probes"], strict=True):
            require(probe == p and len(path) == length, "connectivity or shortest length")
            if path:
                require(path[0] in src and path[-1] in dst and set(path) <= free-{p}
                        and all(y in edges(x,w,h) for x,y in zip(path,path[1:])), "invalid path")
        phase, route = index[sid], index[cx]
        if want is None:
            require(phase["start"] > t and route["start"] == t, "unproductive deferral")
        else:
            require(phase["start"] == t and set(phase["tiles"]) == {sites[q],want}, "phase launch")
        if trials[-1][1]:
            require(route["start"] == t and route["native_path"] == choice["probes"][-1][1], "lost CX")
