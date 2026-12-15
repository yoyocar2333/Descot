"""Replay the saved native computations without route/search calls or new samples."""
from collections import Counter
from math import ceil
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import argparse
import json
import lzma

from qiskit import QuantumCircuit
from qiskit.quantum_info import Operator

import public_adder as a
from public_adder import HERE, SOURCE, binary, joint, m, require, sha
import audit as previous


def semantics(ops, spans):
    """Local operator proof extended by identity on the 25 untouched wires of each CCX."""
    src = a.inspect_qasm(SOURCE)
    require([i for lo,hi in spans for i in range(lo,hi)]==list(range(len(ops))), 'macro partition')
    states = [0]*28
    out, errors = {}, []
    expected = QuantumCircuit(3)
    expected.ccx(0,1,2)
    ideal = Operator(expected).data
    for o,(lo,hi) in zip(src['operations'],spans,strict=True):
        nodes = ops[lo:hi]
        name, qs = o['name'],o['qubits']
        if name=='ccx':
            require(hi-lo==17 and all(x['name']=='barrier' and x['qubits']==qs
                    for x in (nodes[0],nodes[-1])), 'CCX fences')
            local = QuantumCircuit(3)
            for x in nodes[1:-1]:
                require(x['name'] in ('cx','h','t','tdg') and not x['clbits'] and not x['params'],'gate')
                getattr(local,x['name'])(*[qs.index(q) for q in x['qubits']])
            error = float(abs(Operator(local).data-ideal).max())
            require(error<1e-12,'CCX unitary')
            errors.append(error)
            states[qs[2]] ^= states[qs[0]] & states[qs[1]]
        else:
            require(len(nodes)==1 and all(o[k]==nodes[0][k] for k in ('name','qubits','clbits','params')),
                    'original gate or readout')
            if name=='cx':
                states[qs[1]] ^= states[qs[0]]
            elif name=='x':
                states[qs[0]] ^= 1
            elif name=='measure':
                out[o['clbits'][0]] = states[qs[0]]
            else:
                require(name=='barrier','unknown source')
    require(len(errors)==24 and sorted(out)==list(range(28,56)), 'full outputs')
    return dict(operations=len(spans),expanded=len(ops),ccx_blocks=len(errors),
                max_ccx_error=max(errors),one_bits_meas=[i-28 for i,x in out.items() if x])


def graph(t, program, requests):
    """Difference constraints of this actual plan, no observed-start anchors or Commit chain."""
    nodes, edges, last, inventory = {}, [], {}, {}
    ids = program['routed_source_ids']
    def edge(u,v,kind,lag=None):
        edges.append({'from':u,'to':v,'lag':nodes[u]['duration'] if lag is None else lag,'kind':kind})
    for e in t['events']:
        if e['action'] in ('commit','release','initialize'):
            continue
        k = e['owner']
        require(k not in nodes,'duplicate actor')
        nodes[k] = dict(start=e['start'],duration=e['end']-e['start'],action=e['action'])
        if e['action']=='prepare_magic':
            inventory[e['factory']] = k
        if e['action'] in ('t','tdg'):
            edge(inventory.pop(e['magic_factory']),k,'stock')
        if e['end']>e['start']:
            for tile in e['tiles']:
                if tile in last:
                    edge(last[tile],k,'tile')
                last[tile] = k
    source = lambda i:f'source:{i}'
    src = t['complete_source_events']
    for s in src:
        for p in s['predecessors']:
            edge(source(p),source(s['source_id']),'wire')
    for r in requests:
        for rid in r['requested']:
            p, = src[ids[rid]]['predecessors']
            require(src[p]['name']=='cx','trigger')
            edge(source(p),r['owner'],r['trigger'],0 if r['trigger']=='cx_launch' else 2)
    def longest(types):
        return m.base.graph.longest(nodes,[e for e in edges if e['kind'] in types])
    all_edges = m.base.graph.longest(nodes,edges)
    gaps = {k:n['start']-all_edges['starts'][k] for k,n in nodes.items() if n['start']!=all_edges['starts'][k]}
    require(not gaps and all_edges['makespan']==t['time_step'], 'unexplained starts '+str(list(gaps.items())[:6]))
    parts = Counter()
    for e in all_edges['critical_edges']:
        parts[nodes[e['from']]['action']] += e['lag']
    parts[nodes[all_edges['terminal_node']]['action']] += all_edges['terminal_duration']
    require(sum(parts.values())==t['time_step'],'critical length')
    return dict(actors=len(nodes),edges=len(edges),makespan=all_edges['makespan'],
                graph_sha256=sha(binary(dict(nodes=nodes,edges=edges))),
                source_only=longest({'wire'})['makespan'],
                without_tile_order=longest({'wire','stock','ready','cx_launch'})['makespan'],
                critical_steps_by_action=dict(parts))



def next_port(arch,state,step,q,site,vertical_factory):
    """Connectivity at now+1 using only reservations known now and the given two-step CXs."""
    pos,ori = dict(state['positions']),dict(state['orientations'])
    t = state['now']+1
    w = arch['width']
    adjacent = previous.grid.adjacent
    available = set(range(w*arch['height']))-set(pos.values())-set(arch['magic_states'])
    for r in state['future_leases']:
        if r['start']<=t<r['end']:
            available.difference_update(r['tiles'])
    for _,qs,path in step:
        if len(qs)==2:
            available.difference_update(path)
    reachable = set(adjacent(pos[q],w,ori[q]==0)) & available
    stack = list(reachable)
    while stack:
        v = stack.pop()
        for x in adjacent(v,w,None):
            if x in available and x not in reachable:
                reachable.add(x)
                stack.append(x)
    return sorted(reachable.intersection(adjacent(site,w,vertical_factory)))


def opportunities(r,c):
    """Post hoc diagnostic. Scan every pool for imminent, currently deterministic supply."""
    ids = c['program']['routed_source_ids']
    vertical = r['timeline']['time_profile']['factory_Z_vertical']
    tests = lost = alternatives = 0
    for front,p in zip(r['timeline']['fronts'],r['pools'],strict=True):
        state = p['state']
        ports = [int(f) for f,b in state['factories'].items() if b['state']=='preparing'
                 and b['ready_at']==state['now']+1]
        selected = {i for i,_,_ in p['selected']}
        for rid in front['source_ready']:
            op = c['program']['operations'][ids[rid]]
            if op['name'] not in ('t','tdg') or rid in selected:
                continue
            for f in ports:
                tests += 1
                def open_to(step):
                    return next_port(c['architecture'],state,step,op['qubits'][0],f,f in vertical)
                if open_to([]) and not open_to(p['selected']):
                    lost += 1
                    alternatives += int(any(open_to(x['step']) for x in p['candidates']))
    return dict(ready_gate_site_pairs=tests,blocked_by_selected=lost,other_trial_connected=alternatives)


def witness(r,arch):
    # This time and these IDs are explanatory, selected after the run. No new path search.
    p = next(x for x in r['pools'] if x['time_step']==365)
    state = p['state']
    require(state['factories']['9']==dict(state='preparing',ready_at=366),'known supply')
    require(len(p['selected'])==1 and p['selected'][0][0]==155,'same CX')
    src = r['timeline']['complete_source_events']
    require(src[130]['end']==356 and src[131]['qubits']==[1] and src[131]['name']=='tdg'
            and src[210]['start']==365 and src[210]['end']==367, 'witness gates')
    return dict(before=next_port(arch,state,[],1,9,False),
                after=next_port(arch,state,p['selected'],1,9,False),
                cx210_middle=p['selected'][0][2],choices=len(p['candidates']),
                tdg131_start=src[131]['start'],t211_start=src[211]['start'])


def check_record(c,spans,row,job,router):
    board,style,mode = job
    t = row['timeline']
    b = row['budget']
    require(b['accepted'] and b['limit_cpu_seconds']==a.CPU and
            b['consumed_cpu_seconds']==row['timing']['compile_cpu_s']<=a.CPU and
            b['wall_seconds']==row['timing']['compile_wall_s'],'budget')
    require(t['time_profile']==a.profile(*job) and row['mode']==mode and t['mu']==t['shots']==0
            and not t['physical_coded_circuit'],'profile')
    program,arch,pos = c['program'],c['architecture'],dict(c['mapping'])
    width = arch['width']
    sites = set(arch['magic_states'])
    empty = set(range(width*arch['height']))-sites-set(pos.values())
    require(len(pos)==len(set(pos.values()))==28 and set(pos.values())<=set(arch['alg_qubits'])
            and not set(pos.values())&sites,'placement')
    src = t['complete_source_events']
    horizon = t['time_step']
    actual, leases, claimed = {}, {}, {}
    for e in t['events']:
        if 'source_id' in e:
            i = e['source_id']
            require(i not in actual and set(program['operations'][i]['predecessors'])<=actual.keys(),'wire order')
            actual[i] = e
        if e['action']!='commit':
            for u in range(e['start'],e['end']):
                for tile in e['tiles']:
                    require((u,tile) not in leases,'overlap')
                    leases[u,tile] = e['owner']
    for r in t['reservations']:
        for u in range(r['start'],r['end']):
            for tile in r['tiles']:
                require((u,tile) not in claimed,'duplicate lease')
                claimed[u,tile] = r['owner']
    require(claimed==leases and len(actual)==len(src)==501 and horizon==max(e['end'] for e in src),'coverage')
    require([e['start'] for e in t['events'] if e['action']=='commit']==list(range(horizon)),'clock')
    ori = a.orientation(pos.items(),width,style)
    metrics = Counter()
    adjacent = previous.grid.adjacent
    for i,(s,o) in enumerate(zip(src,program['operations'],strict=True)):
        e = actual[i]
        u,v,kind,qs = s['start'],s['end'],s['name'],s['qubits']
        require(s['source_id']==i and all(s[k]==o[k] for k in ('name','qubits','clbits','predecessors'))
                and (e['action'],e['start'],e['end'])==(kind,u,v) and u>=0
                and v-u==m.PROFILE['costs'][kind] and all(src[p]['end']<=u for p in o['predecessors']),'DAG')
        q = qs[0]
        if kind not in ('t','tdg','cx'):
            if kind=='h':
                ori[q] ^= 1
            require(e['clbits']==o['clbits'] and e['orientation_after']=={str(x):ori[x] for x in qs}
                    and set(e['tiles'])=={pos[x] for x in qs},'local or output')
            continue
        path = e['native_path']
        middle = path if kind=='cx' else path[:-1]
        require(middle and set(middle)<=empty and len(path)==len(set(path)) and
                set(e['tiles'])==set(path)|{pos[x] for x in qs} and path[0] in adjacent(pos[q],width,ori[q]==0)
                and all(y in adjacent(x,width,None) for x,y in zip(path,path[1:])), 'footprint or data Z')
        contacts = [pos[q],*path]
        if kind=='cx':
            require(path[-1] in adjacent(pos[qs[1]],width,ori[qs[1]]==1),'target X')
            contacts.append(pos[qs[1]])
            metrics['direct_cx'] += int(len(path)==1)
        else:
            f = path[-1]
            require(f in sites and e['magic_factory']==f and e['correction']==('S' if kind=='t' else 'Sdg')
                    and path[-2] in adjacent(f,width,f in t['time_profile']['factory_Z_vertical']), 'injection')
        label = 'cx' if kind=='cx' else 'magic'
        metrics[label+'_middle'] += len(middle)
        metrics[label+'_bends'] += sum((j-i)!=(k-j) for i,j,k in zip(contacts,contacts[1:],contacts[2:]))
    original = a.inspect_qasm(SOURCE)['operations']
    for op,(start,stop) in zip(original,spans,strict=True):
        require(all(max(x['end'] for x in src[slice(*spans[p])])<=min(x['start'] for x in src[start:stop])
                    for p in op['predecessors']),'macro predecessor')
    require(len(t['data_lifetimes'])==28 and
            {s['tile'] for s in t['factory_tiles_live'] if s['start']==0 and s['end']==horizon}==sites,'lifetimes')
    for q,life in enumerate(t['data_lifetimes']):
        busy = {u for s in src if q in s['qubits'] for u in range(s['start'],s['end'])}
        require(life==dict(qubit=q,start=0,end=horizon,initial_tile=pos[q],final_tile=pos[q],
                busy_steps=sorted(busy),protected_idle_steps=sorted(set(range(horizon))-busy)), 'idle')
        metrics['data_idle'] += horizon-len(busy)
    pairs = previous.inventory(row,10,100,0)
    require(len(pairs)==168 and len(sites)>0,'inventory')
    require(sha(previous.reader.producer_bytes(t))==row['raw_timeline_sha256']
            and sha(binary(row['steps']))==row['plan_sha256'],'hash')
    def factory(*args,mode,**kw):
        return a.Clock(*args,board=board,style=style,mode=mode)
    with patch.object(joint,'Joint',factory):
        checks = previous.replay(c,row,('public',10,100,0,mode),router)
    proof = graph(t,program,row['supply'])
    return dict(port_test=opportunities(row,c),job=job,time_step=horizon,compile_s=row['timing']['compile_wall_s'],
                cpu_s=row['timing']['compile_cpu_s'],timing=row['timing'],graph=proof,
                stock_lower_bound=ceil(len(pairs)/len(sites))*11,holds=sum(p['take']-p['ready'] for p in pairs),
                early=sum(r['trigger']=='cx_launch' for r in row['supply']),trials_checked=checks,
                actual_orders=sum(len(p['raw_trials']) for p in row['pools']),launch_fronts=len(row['steps']),
                plan_sha256=row['plan_sha256'],timeline_sha256=row['raw_timeline_sha256'],
                profile_sha256=sha(binary(t['time_profile'])),**metrics)


def read(raw):
    import run_fixed
    require(sha(run_fixed.STOP.read_bytes())==run_fixed.STOP_SHA,'stopped record')
    with lzma.open(raw,'rt') as r, lzma.open(run_fixed.STOP,'rt') as stopped:
        require(all(next(r)==next(stopped) for _ in range(7)),'reuse native controls and placements')
    p = a.plan()
    require(binary(p)==(HERE/'freeze.json').read_bytes(),'frozen protocol')
    with lzma.open(raw,'rt') as stream:
        first = json.loads(next(stream))
        with TemporaryDirectory() as tmp:
            dest = Path(tmp)/'expanded.qasm'
            prog,spans = a.lower(SOURCE,dest)
            require(first==dict(expanded=dest.read_text(),spans=spans),'expansion')
        placements,controls = {},{}
        for board in a.BOARDS:
            info = json.loads(next(stream))
            require(info['board']==board and info['architecture']==p['boards'][board] and
                    info['placement_sha256']==sha(binary(info['mapping'])),'placement identity')
            placements[board] = info
            native,off = json.loads(next(stream))
            require(all(native[k]==off[k] for k in m.UNIT) and
                    sha(json.dumps(native['steps']).encode())==native['schedule_sha256'] and
                    sorted(i for step in native['steps'] for i,_,_ in step)==list(range(363)), 'unit projection')
            controls[board] = dict(slots=len(native['steps']),schedule_sha256=native['schedule_sha256'])
        old = m.reference(m.AUTHOR)
        for _ in range(2):
            ctrl = json.loads(next(stream))
            require(all(ctrl[k]==old[k] for k in m.UNIT),'previous schedule')
        rows = list(map(json.loads,stream))
        require([x['job'] for x in rows]==p['jobs'],'job sequence')
    return prog,spans,placements,controls,rows


def evaluate(raw):
    import run_fixed
    prog,spans,placements,controls,rows = read(raw)
    seen = {}
    result = dict(source=semantics(prog['operations'],spans),raw_sha256=sha(raw.read_bytes()),
                  freeze_sha256=sha((HERE/'freeze.json').read_bytes()),reader_sha256=sha(Path(__file__).read_bytes()),
                  binding_sha256=sha(Path(run_fixed.__file__).read_bytes()),
                  replay_sha256=sha(Path(previous.__file__).read_bytes()),
                  branch_error=max(previous.injection()),unit=controls,
                  mapping={k:{field:v[field] for field in ('wall_s','cpu_s','placement_sha256','depth')}
                           for k,v in placements.items()},
                  jobs=[],contrasts=[],clocks=dict(ls_tau=None,h_layers=None,source_h=48,template_blocks_z=None,
                    qec_rounds=None,stim_ticks=None,physical_ns=None),mu=0,new_shots=0)
    router = m.base.graph.native_router()
    for item in rows:
        job,r = item['job'],item['row']
        if 'error' in r:
            require(r['time_step'] is None,'partial score')
            stats = dict(job=job,error=r['error'],time_step=None,budget=r['budget'],done=len(r.get('done',[])))
        else:
            c = dict(placements[job[0]],program=prog)
            stats = check_record(c,spans,r,job,router)
            if raw==HERE/'raw.jsonl.xz' and job[0]=='square' and job[2]=='demand':
                stats['posthoc_witness'] = witness(r,c['architecture'])
        result['jobs'].append(stats)
        seen[tuple(job)] = stats['time_step']
    for board in a.BOARDS:
        for name,ref,alt in [
            *[(mode,('uniform',mode),('checker',mode)) for mode in m.MODES],
            *[(style,(style,'demand'),(style,'overlap')) for style in ('uniform','checker')]]:
            u,v = seen[board,*ref],seen[board,*alt]
            verdict = 'incomplete' if None in (u,v) else 'win' if v<u else 'tie' if v==u else 'loss'
            result['contrasts'].append(dict(board=board,fixed=name,reference=u,alternative=v,verdict=verdict))
    return result


if __name__=='__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('raw',nargs='?',type=Path,default=HERE/'raw.jsonl.xz')
    cli.add_argument('--save',type=Path)
    args = cli.parse_args()
    summary = evaluate(args.raw)
    if args.save:
        m.write(args.save,binary(summary))
    elif args.raw==HERE/'raw.jsonl.xz':
        require((HERE/'summary.json').read_bytes()==binary(summary),'published record')
    for row in summary['jobs']:
        print(*row['job'],row['time_step'],row.get('compile_s',row.get('error')))
