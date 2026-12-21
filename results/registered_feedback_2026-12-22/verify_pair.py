"""Reconstruct the event graph, native choices and the entire supply-to-correction pipeline."""
from collections import Counter
from functools import partial
import json
import lzma
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

from paired import ADDER, FROZEN, HERE, a, binary, clock, design, h, m, profile, require, rtl, sha
import verify_delivery as base
from handoff import vt

MASK = (1 << 28) - 1


def streams(row, sites, delay):
    """Inputs have no port completions, feedback arrival enables or outcomes in advance."""
    t = row['timeline']
    (_, orders, ports), supply = base.vectors(row, sites, 1)
    slots = rtl.extract(t)
    require(len(slots)==len(vt.audit.inventory(row,10,100,0))==supply['consumed'], 'injection count')
    peak = max(Counter(u for s in slots for u in range(s.ready,s.grant+1)).values())
    info = dict(supply=supply, peak=peak, fits=peak<=rtl.LANES,
                earliest_grants=sum(s.grant==s.ready for s in slots))
    if not info['fits']:
        return [], info
    bindings, _, info['peak_at'] = rtl.assign(slots)
    joint = {e['source_id']:e for e in t['events'] if e['action'] in ('t','tdg')}
    tx = [r & MASK for r in orders]
    for lane, s in bindings:
        e = joint[s.sid]
        port = sorted(sites).index(e['magic_factory'])
        u = e['start']
        require(s.ready==e['end']+delay==u+1+delay and orders[u] & (1<<(28+port)), 'launch')
        launch = (1<<20) | (port<<15) | (s.tag<<1) | s.dagger
        tx[u] |= launch << (28+21*lane)
        tx[s.grant] |= (s.authorize()>>18) << (218+25*lane)

    cases = []
    for phase, (expected_bus, cmds) in enumerate(rtl.packs(bindings,t['time_step'])):
        stimulus = tx.copy()
        for lane, s in bindings:
            signs = (phase+s.sid+lane)%4
            # Exogenous signs become available only at measurement completion.
            stimulus[joint[s.sid]['end']] |= ((1<<16)|(s.tag<<2)|signs) << (133+17*lane)
        expected = []
        for p, b, c in zip(ports, expected_bus, cmds, strict=True):
            arrivals = sum(((b>>(43*i)) & 0x3ffff) << (18*i) for i in range(rtl.LANES))
            expected.append(p | (arrivals<<112) | (c<<202))
        cases.append((delay, stimulus, expected))
    return cases, info


def simulate(cases):
    iv, ys = (Path(os.environ[k]).resolve() for k in ('IVROOT','YSROOT'))
    lib, cells = iv/'lib/x86_64-linux-gnu/ivl', ys/'share/yosys/simcells.v'
    require(all(rtl.digest(iv/'bin'/k)==v for k,v in rtl.TOOLS.items()), 'Icarus')
    require(rtl.digest(ys/'bin/yosys')=='0e2b5c8f3ba616fa9ac5b05830e86181577ebf60d99401c10993885ff656e3ab'
            and rtl.digest(cells)=='51630ffa3e8dc568e0b1ef288b7c4780e93841be26c2b6de079ccf4a4bbce354','Yosys')
    wall = {}
    with TemporaryDirectory() as tmp:
        d = Path(tmp)
        for src in (h.HERE/'delivery.v',rtl.HERE/'feedback.v',HERE/'bridge.v'):
            (d/src.name).write_bytes(src.read_bytes())
        bench = (d/'bridge.v').read_text().split('`ifdef CHECK_BRIDGE')[1].split('`endif')[0]
        (d/'bench.v').write_text(bench)
        with (d/'tape.hex').open('w') as f:
            for delay, req, expected in cases:
                require(len(req)==len(expected) and delay in (0,1), 'stimulus')
                print(1,delay,0,file=f)
                f.writelines(f'0 {delay} {word:x}\n' for word in req)
        srcs = ['delivery.v','feedback.v','bridge.v']
        start = perf_counter()
        subprocess.run([ys/'bin/yosys','-qp','read_verilog -sv '+' '.join(srcs)+
                       '; synth -noabc -top bridge; check -assert; tee -o stats.json stat -json; '
                       'write_verilog -noattr -noexpr net.v'],cwd=d,check=True)
        wall['synthesis_s'] = perf_counter()-start
        for label, files in [('rtl',['-DCHECK_BRIDGE',*srcs]),('net',[cells,'net.v','bench.v'])]:
            start = perf_counter()
            subprocess.run([iv/'bin/iverilog','-B',lib,'-g2012','-s','bench','-o','sim',*files],
                           cwd=d,check=True)
            built = perf_counter()
            data = subprocess.check_output([iv/'bin/vvp','-M',lib,'sim'],cwd=d)
            wall[label+'_build_s'],wall[label+'_simulation_s'] = built-start,perf_counter()-built
            if label=='rtl':
                reference = data
            require(data==reference, 'synthesized output')
            words = iter(data.splitlines())
            for i, (_, _, expected) in enumerate(cases):
                for u, golden in enumerate(expected):
                    word = int(next(words),16)
                    if golden is None:  # negative tests only
                        require(word>>422==1 and (word>>202)&((1<<220)-1)==0, 'fault inhibit')
                    else:
                        require(word==golden, f'{label} trace {i} step {u}')
            require(next(words,None) is None, 'extra output')
        return dict(boundaries=len(data.splitlines()), cases=len(cases), output_sha256=sha(data),
                    tape_sha256=rtl.digest(d/'tape.hex'), netlist_sha256=rtl.digest(d/'net.v'),
                    cells=m.read(d/'stats.json')['design']['num_cells_by_type']), wall


def validate(job, row, case, spans, router, old):
    d, name, board, style, mode = job
    if 'error' in row:
        return dict(job=job,time_step=None,error=row['error'],budget=row['budget']), []
    t, timing, budget = row['timeline'],row['timing'],row['budget']
    limit = a.CPU if name==ADDER else 1
    require(budget['accepted'] and budget['limit_cpu_seconds']==limit and
            budget['consumed_cpu_seconds']==timing['compile_cpu_s']<=limit and
            budget['wall_seconds']==timing['compile_wall_s'], 'CPU')
    require(t['time_profile']==profile(job) and row['mode']==mode and t['shots']==t['mu']==0 and
            not t['physical_coded_circuit'] and all(t[k] is None for k in vt.NULLS), 'profile')
    require(sha(vt.audit.reader.producer_bytes(t))==row['raw_timeline_sha256'] and
            sha(binary(row['steps']))==row['plan_sha256'], 'plan hashes')
    base.check_prefix(row,old)
    if not d:
        require(all(row[k]==old[k] for k in ('timeline','steps','supply','pools')), 'registered control')

    # The 12/20 full checker passes a literal zero to validate_slot. Use the
    # same independent slot constraints with the prospectively specified delay.
    original = vt.corr.validate_slot
    def slot(i, op, e, events, legacy, *args):
        require(legacy==0,'legacy contract')
        return original(i,op,e,events,d,*args)
    with patch.object(vt.corr,'validate_slot',slot):
        geometry = base.complete(t,case,style,spans,name==ADDER)
    with patch.object(a.joint,'Joint',partial(clock,job)):
        checked = vt.audit.replay(case,row,(name,10,100,0,mode),router)
    graph = vt.certify_graph(t,case['program'],row['supply'],mode,d)
    semantics = (dict(outputs=len(case['program']['terminal_readout']),macros=len(spans))
                 if name==ADDER else vt.semantics(name,case,t))
    trials = [p['raw_trials'] for p in row['pools']]
    require(sum(map(len,trials))==row['tried'],'trials')
    vectors, interface = streams(row,case['architecture']['magic_states'],d)
    return dict(job=job,time_step=t['time_step'],timing=timing,geometry=geometry,graph=graph,
                interface=interface,semantics=semantics,checked=checked,orders=row['tried'],
                plan_sha256=row['plan_sha256'],trial_sha256=sha(binary(trials)),
                profile_sha256=sha(binary(t['time_profile'])),timeline_sha256=row['raw_timeline_sha256'],
                actions_sha256=sha(binary(t['events']))), vectors


def compare(records):
    # For the other two corners use fixed matched archives, never their compile times.
    prior = {}
    for parent, _, offset, pinned in rtl.PARENTS:
        summary = HERE.parent/parent/'summary.json'
        require(rtl.digest(summary)==pinned,'bypass reference')
        for r in m.read(summary)['jobs']:
            if offset==4:
                name,d,rep,mode = r['job']
                if rep:
                    continue
                board, style = 'square','uniform'
            else:
                name = ADDER
                d,board,style,mode = r['job']
            if d in (0,1):
                prior[d,name,board,style,mode] = r['time_step']
    paired, cross = [], []
    for job,left in records.items():
        d, name, board, style, mode = job
        if mode=='demand':
            right = records[(*job[:-1],'overlap')]
            u,v = left['time_step'],right['time_step']
            pair = dict(setting=list(job[:-1]),steps=[u,v],verdict='incomplete')
            if None not in (u,v):
                fits = all(x['interface']['fits'] for x in (left,right))
                pair.update(delta=v-u,verdict=('win' if v<u else 'loss' if v>u else 'tie'),
                            fits=fits, same_trials=left['trial_sha256']==right['trial_sha256'],
                            same_paths=left['plan_sha256']==right['plan_sha256'])
                if name=='qec_en_n5':
                    require(left['actions_sha256']==right['actions_sha256'],'H-only control')
            paired.append(pair)
        if d==1:
            other = (0,*job[1:])
            a0,a1 = prior[other],prior[job]
            b0,b1 = records[other]['time_step'],left['time_step']
            cross.append(dict(setting=list(job[1:]),bypass_port=[a0,a1],registered_port=[b0,b1],
                mixed=None if None in (a0,a1,b0,b1) else (b1-b0)-(a1-a0)))
    return paired,cross


def evaluate(raw):
    plan = design()
    require(binary(plan)==FROZEN.read_bytes() and m.base.deps()==plan['inherited']['environment'],'freeze')
    cases, spans = h.inputs()
    router = m.base.graph.native_router()
    result = dict(freeze_sha256=rtl.digest(FROZEN), raw_sha256=rtl.digest(raw),
                  unit={},clocks=dict.fromkeys(vt.NULLS),held_out=0,new_shots=0,mu=0)
    refs, records, tests = {}, {}, []
    with lzma.open(h.RAW,'rt') as f:
        for _ in range(6):
            next(f)
        for rec in map(json.loads,f):
            if rec['job'][0]:
                refs[tuple(rec['job'][1:])] = rec['row']
    with lzma.open(raw,'rt') as f:
        require(json.loads(next(f))==dict(freeze_sha256=rtl.digest(FROZEN)),'header')
        for name,(source,c,ref) in cases.items():
            unit = json.loads(next(f))
            require(unit['name']==name and len(unit['unit'])==2 and
                    all(x[k]==ref[k] for x in unit['unit'] for k in m.UNIT),'off vs original')
            result['unit'][name] = dict(scmr_time_steps=len(ref['steps']),schedule_sha256=ref['schedule_sha256'],
                source_sha256=rtl.digest(source),layout_sha256=sha(binary([c['architecture'],c['mapping']])))
        for job, item in zip(plan['jobs'],map(json.loads,f),strict=True):
            require(item['job']==job and tuple(job) not in records,'job order')
            _, name, board, _, _ = job
            case = cases[board if name==ADDER else name][1]
            record, batches = validate(job,item['row'],case,spans,router,refs[tuple(job[1:])])
            records[tuple(job)] = record
            tests.extend(batches)
    result['jobs'] = list(records.values())
    result['pairs'],result['interaction'] = compare(records)
    result['bridge'],wall = simulate(tests)
    return result,wall


if __name__ == '__main__':
    result,wall = evaluate(Path(sys.argv[1]) if len(sys.argv)>1 else HERE/'raw.jsonl.xz')
    if len(sys.argv)==3:
        m.write(Path(sys.argv[2]),binary(dict(result,replay_wall=wall)))
    else:
        published = m.read(HERE/'summary.json')
        published.pop('replay_wall')
        require(binary(result)==binary(published),'replay')
    print(result['pairs'], result['bridge'], wall)
