"""Read-only native schedule replay and independent two-interface RTL check."""
from collections import Counter
import json
import lzma
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

from handoff import (ADDER, FROZEN, HERE, RAW, Registered, a, binary, design, inputs, m,
                     prior, profile, require, rtl, sha, tr, vt)
from verify_retry import check_prefix, complete, references


def vectors(row, sites, reg):
    """Input is only order and requested transfer. Check every intervening boundary."""
    t = row['timeline']
    require(reg in (0, 1) and len(set(sites)) == len(sites) <= 28, 'interface')
    lane = {f:1 << i for i, f in enumerate(sorted(sites))}
    req, out = [[0]*(t['time_step']+2) for _ in range(2)]
    pipeline = set()
    ledger, pending, gaps = [], {}, []
    for o in row['supply']:
        req[o['time']] |= lane[o['factory']]
    for e in t['events']:
        k, u = e['action'], e['start']
        if k == 'prepare_magic':
            f = e['factory']
            require(e['end']==u+10 and e['success'] is True and f not in pending, 'timer')
            pending[f] = u
            out[u+10] |= lane[f]
        elif k == 'register_valid':
            f = e['factory']
            require(reg and e['tiles']==[f] and e['end']==u+1 and
                    pending[f]+10==u and f not in pipeline, 'register interval')
            pipeline.add(f)
        elif k in ('t','tdg'):
            f = e['magic_factory']
            start = pending.pop(f)
            ready = start + 10 + reg
            require((f in pipeline)==bool(reg) and u>=ready, 'invisible inventory')
            pipeline.discard(f)
            req[u] |= lane[f]<<28
            out[u] |= lane[f]<<56
            for x in range(ready,u+1):
                out[x] |= lane[f]<<28
            ledger.append([f,start,start+10,ready,u,e['source_id']])
            gaps.append(u-ready)
    require(not pending and not pipeline and len(ledger)==len(row['supply']), 'unbalanced')
    return (reg, req, out), dict(consumed=len(ledger), at_first_valid=gaps.count(0),
        held_after_valid=sum(gaps), first_immediate=next((r for r in ledger if r[3]==r[4]),None),
        ledger_sha256=sha(binary(ledger)), simultaneous_completions=max(
            (x & ((1<<28)-1)).bit_count() for x in out))


def simulate(cases):
    iv = Path(os.environ['IVROOT']).resolve()
    ys = Path(os.environ['YSROOT']).resolve()
    lib, cells = iv/'lib/x86_64-linux-gnu/ivl', ys/'share/yosys/simcells.v'
    require(all(rtl.digest(iv/'bin'/k)==v for k,v in rtl.TOOLS.items()), 'Icarus pin')
    require(rtl.digest(ys/'bin/yosys')=='0e2b5c8f3ba616fa9ac5b05830e86181577ebf60d99401c10993885ff656e3ab'
            and rtl.digest(cells)=='51630ffa3e8dc568e0b1ef288b7c4780e93841be26c2b6de079ccf4a4bbce354',
            'Yosys pin')
    wall = {}
    with TemporaryDirectory() as tmp:
        d = Path(tmp)
        source = (HERE/'delivery.v').read_text()
        (d/'delivery.v').write_text(source)
        (d/'bench.v').write_text(source.split('`ifdef TEST_DELIVERY')[1].split('`endif')[0])
        with (d/'input.hex').open('w') as stimulus:
            for reg, req, expected in cases:
                require(len(req)==len(expected), 'trace length')
                print(1,reg,0,file=stimulus)
                stimulus.writelines(f'0 {reg} {w:x}\n' for w in req)
        expected = b''.join(f'{word:028x}\n'.encode() for _,_,case in cases for word in case)
        start = perf_counter()
        subprocess.run([ys/'bin/yosys','-qp','read_verilog -sv delivery.v; synth -noabc -top delivery; '
                        'check -assert; tee -o stats.json stat -json; write_verilog -noattr -noexpr cells.v'],
                       cwd=d,check=True)
        wall['synthesis_s'] = perf_counter()-start
        for label, files in [('rtl',['-DTEST_DELIVERY','delivery.v']),('gates',[cells,'cells.v','bench.v'])]:
            start = perf_counter()
            subprocess.run([iv/'bin/iverilog','-B',lib,'-g2012','-s','bench','-o','sim',*files],
                           cwd=d,check=True)
            built = perf_counter()
            actual = subprocess.check_output([iv/'bin/vvp','-M',lib,'sim'],cwd=d)
            wall[label+'_build_s'] = built-start
            wall[label+'_simulation_s'] = perf_counter()-built
            require(actual==expected, label+' output')
        return dict(input_sha256=rtl.digest(d/'input.hex'), output_sha256=sha(expected),
                    netlist_sha256=rtl.digest(d/'cells.v'), boundaries=len(expected.splitlines()),
                    cells=m.read(d/'stats.json')['design']['num_cells_by_type']),wall


def validate(job, row, case, spans, router, old):
    reg, name, board, style, mode = job
    if 'error' in row:
        return dict(job=job, error=row['error'], budget=row['budget'], time_step=None)
    t, cost, tm = row['timeline'], row['budget'], row['timing']
    limit = a.CPU if name==ADDER else 1
    require(cost['accepted'] and cost['limit_cpu_seconds']==limit and
            tm['compile_cpu_s']==cost['consumed_cpu_seconds']<=limit and
            tm['compile_wall_s']==cost['wall_seconds'], 'CPU')
    require(t['time_profile']==profile(job) and row['mode']==mode and
            all(t[k] is None for k in vt.NULLS) and t['shots']==t['mu']==0 and
            not t['physical_coded_circuit'], 'profile')
    require(sha(vt.audit.reader.producer_bytes(t))==row['raw_timeline_sha256'] and
            sha(binary(row['steps']))==row['plan_sha256'], 'hash')
    check_prefix(row, old)
    if not reg:
        require(t==old['timeline'] and row['steps']==old['steps'] and
                row['pools']==old['pools'] and row['supply']==old['supply'], 'bypass replay')
    geom = complete(t,case,style,spans,name==ADDER)
    pairs = vt.audit.inventory(row,10,100,0)
    require(len(pairs)==len(rtl.extract(t)), 'feedback')

    def build(*args,mode,**kw):
        if reg:
            return Registered(job,*args,mode=mode)
        if name==ADDER:
            return prior.Corrected(*args,board=board,style=style,delay=0,mode=mode)
        return tr.Clock(*args,mode=mode,delay=0)

    with patch.object(a.joint,'Joint',build):
        checked = vt.audit.replay(case,row,(name,10,100,0,mode),router)
    graph = vt.certify_graph(t,case['program'],row['supply'],mode,0)
    trials = [p['raw_trials'] for p in row['pools']]
    require(sum(map(len,trials))==row['tried'], 'orders')
    semantics = (dict(outputs=len(case['program']['terminal_readout']),macros=len(spans))
                 if name==ADDER else vt.semantics(name,case,t))
    return dict(job=job,time_step=t['time_step'],graph=graph,geometry=geom,semantics=semantics,
                timing=tm,checked=checked,orders=row['tried'],launch_fronts=len(row['steps']),
                trial_sha256=sha(binary(trials)),plan_sha256=row['plan_sha256'],
                timeline_sha256=row['raw_timeline_sha256'],profile_sha256=sha(binary(t['time_profile'])),
                actions_sha256=sha(binary(t['events'])),reference_sha256=old['raw_timeline_sha256'])


def evaluate(raw):
    plan = design()
    require(FROZEN.read_bytes()==binary(plan),'freeze')
    cases, spans = inputs()
    router = m.base.graph.native_router()
    summary = dict(freeze_sha256=rtl.digest(FROZEN),raw_sha256=rtl.digest(raw),unit={},jobs=[],
                   pairs=[],new_shots=0,held_out=0,mu=0,clocks=dict.fromkeys(vt.NULLS))
    ports, feedback, matched = [], [], {}
    controls = dict(references())
    with lzma.open(raw,'rt') as stream:
        require(json.loads(next(stream))==dict(freeze_sha256=rtl.digest(FROZEN)), 'header')
        for key,(src,c,ref) in cases.items():
            entry = json.loads(next(stream))
            require(entry['name']==key and len(entry['unit'])==2 and
                    all(r[k]==ref[k] for r in entry['unit'] for k in m.UNIT), 'unit')
            summary['unit'][key] = dict(scmr_time_steps=len(ref['steps']),
                schedule_sha256=ref['schedule_sha256'],source_sha256=rtl.digest(src),
                layout_sha256=sha(binary([c['architecture'],c['mapping']])))
        for job,line in zip(plan['jobs'],stream,strict=True):
            item = json.loads(line)
            require(item['job']==job, 'job order')
            reg,n,b,style,mode = job
            case = cases[b if n==ADDER else n][1]
            row = item['row']
            rec = validate(job,row,case,spans,router,controls[tuple(job[1:])])
            matched[tuple(job)] = rec
            summary['jobs'].append(rec)
            if 'error' in rec:
                continue
            io, rec['delivery'] = vectors(row,case['architecture']['magic_states'],reg)
            ports.append(io)
            t = row['timeline']
            slots = rtl.extract(t)
            live = Counter(u for s in slots for u in range(s.ready,s.grant+1))
            rec['peak_feedback'] = max(live.values())
            rec['controller_fits'] = rec['peak_feedback']<=rtl.LANES
            if rec['controller_fits']:
                bindings,_,_ = rtl.assign(slots)
                feedback.extend(rtl.packs(bindings,t['time_step']))
    for key,left in matched.items():
        if key[-1]!='demand':
            continue
        right = matched[(*key[:-1],'overlap')]
        steps = [left['time_step'],right['time_step']]
        pair = dict(setting=list(key[:-1]),steps=steps,verdict='incomplete')
        if None not in steps:
            u,v = steps
            pair.update(verdict='win' if v<u else 'tie' if v==u else 'loss',delta=v-u,
                        same_trials=left['trial_sha256']==right['trial_sha256'],
                        same_paths=left['plan_sha256']==right['plan_sha256'])
            if key[1]=='qec_en_n5':
                require(left['actions_sha256']==right['actions_sha256'], 'negative control')
        summary['pairs'].append(pair)
    summary['delivery'],times = simulate(ports)
    outputs,wall = rtl.simulate(feedback)
    summary['feedback'] = dict(cases=len(feedback),boundaries=len(outputs.splitlines()),
                               output_sha256=sha(outputs))
    return summary,dict(delivery=times,feedback=wall)


if __name__ == '__main__':
    result, wall = evaluate(Path(sys.argv[1]) if len(sys.argv)>1 else RAW)
    if len(sys.argv)==3:
        m.write(Path(sys.argv[2]), binary(dict(result,replay_wall=wall)))
    else:
        published = m.read(HERE/'summary.json')
        published.pop('replay_wall')
        require(binary(result)==binary(published),'replay mismatch')
    print(result['pairs'],wall)
