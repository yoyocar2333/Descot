"""Materialize the peer's deterministic static example without executing its plotting notebook."""
from collections import Counter, defaultdict, deque
from hashlib import sha256
from pathlib import Path
import sys
import time
import json
import lzma

HERE = Path(__file__).resolve().parent
REV = '0d15307785ea3cabe63b443e1079aed04e8e59ed'
QASM = 'adder_n28_clifford_t.qasm'
MOD = 'verify_output/6x5_noRotate'
HASHES = {
    QASM:'674b36f73b1cbcd0388718c15edd544865c280daeee20310293fb7ded65a8b74',
    'scheduler.py':'c76b6cccefd7a43437a744a2335be87a9f6dd3e2570e24cc60335cdf5f36b155',
    'preprocessor.py':'917a14253aa131d0b44c924f3f681f254654b174862202b6b1e0bbdb194c8c4b',
    MOD+'/lattice_6x5_scheduler.py':'bb356c330c845dbdf2c1136b35697a2001825dc1e8ba707b48c5da95373b601d',
    'placements/verify_6x5_noRotate.py':'8141f657fc62f70106b33898d7065771c6f628702aa6d7d596b50bb81f1d7ff3',
}


def generate(root, out):
    for path,h in HASHES.items():
        if sha256((root/path).read_bytes()).hexdigest()!=h:
            raise ValueError(path)
    sys.path[:0] = [str(root),str(root/MOD)]
    import lattice_6x5_scheduler as lat
    import preprocessor as pp
    from scheduler import allowed_dirs
    src = pp.preprocess_circuit(*pp.parse_qasm_file(root/QASM))
    w,h,slots,corners,sites = lat.build_6x5_lattice_grid()
    start = time.perf_counter()
    pos = lat.optimize_6x5_corner_empty_placement(src,slots,corners,sites,allowed_dirs,5)
    elapsed = time.perf_counter()-start
    orientation = lat.build_0_anc_1_orient(pos,set(sites))
    rows = {}
    for tp in [1,3]:
        ticks,_,direct,snaps = lat.simulate_6x5_lattice(src,pos,slots,sites,allowed_dirs,tp)
        # Repeated gates on identical wires must follow original wire order.
        queues = defaultdict(deque)
        for gid,o in src.routable_ops.items():
            queues[o.op,o.qubits].append(gid)
        paths = []
        for snap in snaps:
            for op in snap['active_ops']:
                if op['t_start']==snap['tick']:
                    sid = queues[op['kind'].lower(),tuple(op['qubits'])].popleft()
                    paths.append([sid,snap['tick'],op['path']])
        if any(queues.values()) or len(paths)!=210:
            raise ValueError('partial projection')
        rows[tp] = dict(ticks=ticks,direct=direct,H_events=sum(len(s['h_events']) for s in snaps),
                        paths=paths,done=snaps[-1]['done_cnt'])
    payload = dict(peer=REV,source=(root/QASM).read_bytes().decode(),positions=pos,initial=orientation,
                   board=[w,h],slots=slots,sites=sites,placement_wall_s=elapsed,runs=rows)
    with lzma.open(out,'xt') as stream:
        json.dump(payload,stream,sort_keys=True)


def read():
    with lzma.open(HERE/'peer.json.xz','rt') as stream:
        return json.load(stream)


def inspect(data,program,tp):
    """Check source H parity independently of the peer's frame flags and path-search code."""
    orig = data['runs'][str(tp)]
    ori = dict(data['initial'])
    routes = {gid:(start,path) for gid,start,path in orig['paths']}
    if len(routes)!=210 or set(routes)!=set(program['routed_source_ids']):
        raise ValueError('route IDs')
    state,errors,ends,occupied = Counter(),[],{},set()
    pos = data['positions']
    sites = list(data['sites'])
    used = {tuple(f):set() for f in sites}
    for op in program['operations']:
        sid,k,qs = op['id'],op['name'],list(map(str,op['qubits']))
        start = max((ends[i] for i in op['predecessors']),default=0)
        if k=='h':
            ori[qs[0]] ^= 1
            ends[sid] = start
            continue
        u,path = routes[sid]
        end = u+(2 if k=='cx' else 1)
        if u<start or path[0]!=pos[qs[0]] or len(set(map(tuple,path)))!=len(path):
            raise ValueError('DAG or geometry')
        if k=='cx':
            if path[-1]!=pos[qs[1]] or len(path)<3:
                raise ValueError('CX target')
        else:
            f = tuple(path[-1])
            if any(abs(u-old)<tp for old in used[f]):
                raise ValueError('factory reuse')
            used[f].add(u)
        for a,b in zip(path,path[1:]):
            if sum(abs(x-y) for x,y in zip(a,b))!=1:
                raise ValueError('jump')
        for i,(x,y) in enumerate(path):
            if not (0<=x<13 and 0<=y<11) or (0<i<len(path)-1 and ([x,y] in pos.values() or [x,y] in sites)):
                raise ValueError('occupied tile')
            for tick in range(u,end):
                if (tick,x,y) in occupied:
                    raise ValueError('overlap')
                occupied.add((tick,x,y))
        ends[sid] = end
        vertical = lambda a,b: a[0]==b[0]
        bad = []
        if vertical(*path[:2]) != (ori[qs[0]]==0):
            bad.append('Z')
        if k=='cx' and vertical(*path[-2:]) != (ori[qs[1]]==1):
            bad.append('X')
        if k=='cx' and len(path)==3:
            state['single'] += 1
            state['single_compatible'] += int(not bad)
        state['bad_'+k] += int(bool(bad))
        if bad:
            errors.append([sid,u,bad])
    if orig['direct']!=state['single']:
        raise ValueError('direct count')
    return dict(state,ticks=orig['ticks'],last_end=max(ends.values()),H_events=orig['H_events'],mismatches=errors)


if __name__=='__main__':
    generate(Path(sys.argv[1]).resolve(),Path(sys.argv[2]))
