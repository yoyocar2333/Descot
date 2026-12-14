"""Post hoc grid connectivity certificate. No scheduling, Dijkstra or search over orders."""
import argparse
import gzip
import json
from pathlib import Path

from mixed import HERE, CASES, binary, case, read, require, sha, write


def component(start, free, w):
    todo = list(set(start) & free)
    reached = set(todo)
    while todo:
        node = todo.pop()
        for neighbor in adjacent(node,w,None):
            if neighbor in free and neighbor not in reached:
                reached.add(neighbor)
                todo.append(neighbor)
    return reached


def adjacent(tile, w, vertical):
    if vertical is not False:
        yield tile-w
        yield tile+w
    if vertical is not True:
        if tile % w:
            yield tile-1
        if tile % w < w-1:
            yield tile+1


def inspect(c,r,proof):
    """Reconstruct the pre-trial accessible set for every ready gate, including idle commits."""
    board = c['architecture']
    w = board['width']
    pos = dict(c['mapping'])
    sites = set(board['magic_states'])
    grid = set(range(w*board['height'])) - sites - set(pos.values())
    t = r['timeline']
    src = t['complete_source_events']
    require(not any(e['action']=='rotate' or (e['action']=='move' and 'magic_factory' not in e)
                    for e in t['events']), 'static data positions and H-only boundary changes required')
    require(all(e['name'] in ('x','h','cx','t','tdg','measure') for e in src), 'outside grid check scope')
    routed = [src[i] for i in c['program']['routed_source_ids']]
    fronts = {f['time']:f for f in t['fronts']}
    require(len(fronts)==len(t['fronts']), 'duplicate launch')
    checks,held,epochs = 0,[],[]
    for u in range(max(fronts)+1):
        # At launch, only pre-existing positive-time leases block the new front.
        blocked = {i:a['owner'] for a in t['reservations'] if a['start']<u<a['end'] for i in a['tiles']}
        free = grid - blocked.keys()
        stock = {a['factory'] for a in proof['dag']['inventory'] if a['ready']<=u<=a['take']}
        flipped = {q:sum(e['name']=='h' and e['start']<=u and q in e['qubits'] for e in src)%2
                   for q in pos}
        def ports(q,z):
            return set(adjacent(pos[q],w,z != bool(flipped[q]))) & free
        ready = {i:s for i,s in enumerate(routed) if s['start']>=u
                 and all(src[p]['end']<=u for p in s['predecessors'])}
        feasible = set()
        for i,s in ready.items():
            checks += 1
            reachable = component(ports(s['qubits'][0], True),free,w)
            if s['name']=='cx':
                if reachable & ports(s['qubits'][1],False):
                    feasible.add(i)
            else:
                for factory in stock:
                    ends = set(adjacent(factory,w,False))
                    if ends & reachable:
                        feasible.add(i)
                    else:
                        held.append(dict(time=u,source_id=s['source_id'],site=factory,
                            reachable_from_factory=sorted(component(ends,free,w)),
                            blocked_horizontal_ports={k:blocked[k] for k in ends & blocked.keys()},
                            data_Z_ports=sorted(ports(s['qubits'][0],True))))
        require(bool(feasible)==(u in fronts), f'unexplained waiting at {u}')
        if u in fronts:
            f = fronts[u]
            require(set(f['source_ready'])==ready.keys() and set(f['feasible'])==feasible,
                    f'competing candidates at {u}')
            require(f['orientations']=={str(k):v for k,v in flipped.items()}, 'H orientation')
        if ready:
            epochs.append(dict(time=u,ready=sorted(ready),feasible=sorted(feasible),stock=sorted(stock)))
    require(checks==r['probe_calls'], 'probe count')
    return dict(checked_probes=checks,launch_fronts=len(fronts),blocked_deliveries=held,epochs=epochs)


def generate(out):
    data = (out/'raw.json.gz').read_bytes()
    require(sha(data)==read(out/'summary.json')['raw_sha256'], 'raw bytes')
    raw = json.loads(gzip.decompress(data))
    proof = json.loads(gzip.decompress((out/'proof.json.gz').read_bytes()))
    return {name:{mode:inspect(case(folder)[1],raw[name][mode+'0'],cert)
                  for mode,cert in proof[name].items()} for name,folder in CASES.items()}


def chart(out, detail):
    """One published example, using source start/end times and the factory cut from the record."""
    raw = json.loads(gzip.decompress((out/'raw.json.gz').read_bytes()))['3_17_13']
    a,b = [raw[k+'0']['timeline'] for k in ('demand','overlap')]
    c = case(CASES['3_17_13'])[1]
    cut = detail['3_17_13']['overlap']['blocked_deliveries']
    require([x['time'] for x in cut] == list(range(59,68)) and all(
        x['site']==1 and x['source_id']==22 and x['blocked_horizontal_ports']=={2:'source:21'}
        and x['reachable_from_factory']==[0] for x in cut), 'illustrated cut')
    corridor = next(r['tiles'] for r in b['reservations'] if r['owner']=='source:21' and 2 in r['tiles'])
    navy,teal,blue,rust = '#132e48','#006e65','#2f5a86','#a43d1b'
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="558" viewBox="0 0 1120 558">',
             '<title>3_17_13 第 12 步的並行與第 59 至 68 步的等待</title>',
             '<rect width="1120" height="558" fill="white"/>',
             '<g font-family="Arial, Noto Sans CJK TC, Microsoft JhengHei, sans-serif">']

    def text(x,y,s,size=20,color=navy,anchor='start',bold=400):
        parts.append(f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" '
                     f'font-weight="{bold}" text-anchor="{anchor}">{s}</text>')

    def rect(x,y,w,h,color):
        parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{color}" rx="4"/>')

    text(35,38,'DASCOT   /   3_17_13    •    TA TIME STEPS',17,teal,bold=700)
    text(35,83,'同一張版圖，提前製備如何改變運送',31,bold=700)
    text(1085,83,f"全電路  {a['time_step']} → {b['time_step']} 步",30,teal,'end',700)
    parts.append('<path d="M35 109 H1085 M666 130 V481 M35 498 H1085" stroke="#ccd7de"/>')
    text(35,151,'第 12 步，三條運送可以同時啟動',23,teal,bold=700)
    text(35,183,'色帶包含運送及 T 操作，橫軸為助教模型步數。',17)
    for t in (12,14,15,17,19,21,23):
        x = 155+40*(t-12)
        parts.append(f'<path d="M{x} 222 V432" stroke="#dfe7ea"/>')
        text(x,212,t,16,navy,'middle')
    for t,label,y,color in [(a,'按需',226,blue),(b,'提早',339,teal)]:
        text(35,y+51,label,19,color,bold=700)
        for i,e in enumerate(t['complete_source_events'][4:7]):
            left,right = e['start'],e['end']
            yy = y+33*i
            text(137,yy+20,'q'+str(e['qubits'][0]),17,navy,'end')
            rect(155+40*(left-12),yy,40*(right-left),27,color)
            text(155+20*(left+right-24),yy+20,f'{left} → {right}',16,'white','middle',700)
    text(35,469,'相依於 q1、q2 的下一個 CNOT 從第 23 步提前到第 15 步。',18,navy,bold=700)
    text(698,151,'第 59 步，製備完成卻送不出去',23,rust,bold=700)
    text(698,183,'11×11 版圖左上角，數字為格位編號。',17)
    for y in range(3):
        for x in range(4):
            i = 11*y+x
            fill = (teal if i==1 else rust if i in corridor else
                    '#536779' if i in c['architecture']['magic_states'] or i in dict(c['mapping']).values() else '#e9eff3')
            rect(736+x*77,208+51*y,71,45,fill)
            text(771+x*77,238+51*y,i,21,navy if fill=='#e9eff3' else 'white','middle',700)
    for x,color,label in [(700,teal,'庫存'),(795,rust,'保留通道'),(926,'#536779','其他專用格')]:
        rect(x,375,14,14,color)
        text(x+21,388,label,16)
    text(698,428,'工廠 1 左邊是死角，右邊的格 2 仍在使用。',17)
    text(698,462,'第 68 步通道才釋放，庫存等待 9 步。',18,rust,bold=700)
    text(35,535,'兩組均製備 14 份，每份 10 步。供應時機改變了可用工廠、並行選項與路徑，總收益須看完整事件圖。',19,navy,bold=700)
    return '\n'.join(parts+['</g></svg>',''])


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,default=HERE)
    parser.add_argument('--publish',action='store_true')
    args = parser.parse_args()
    detail = generate(args.out)
    archive = gzip.compress(binary(detail),mtime=0)
    svg = chart(args.out,detail).encode()
    path = args.out/'connectivity.json.gz'
    if args.publish:
        write(path,archive)
        write(args.out/'timing.svg',svg)
    else:
        require((args.out/'timing.svg').read_bytes()==svg, 'figure')
        require(path.read_bytes()==archive, 'connectivity evidence')
    for name, pair in detail.items():
        for mode,row in pair.items():
            print(name,mode,row['checked_probes'],len(row['blocked_deliveries']))
