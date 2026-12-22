"""Capture site, measurement and feedback timestamps from the unmodified bridge."""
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

from deadlines import (ADDER, BASE, HERE, binary, check_shift, constraints, h, latest, m,
                       parent, require, rtl, sha, shift, verify_maximum, vt)

RAW = BASE/'raw.jsonl.xz'
SUMMARY = BASE/'summary.json'
STAMPS = ('order', 'produced', 'valid', 'transfer', 'measured', 'external', 'arrival',
          'command', 'frame')


def design():
    files = [BASE/'freeze.json', SUMMARY, RAW, HERE/'deadlines.py', HERE/'capture.py',
             HERE/'test_deadlines.py', m.ROOT/'requirements-lock.txt']
    return dict(base='5ddec28dabb071c3e2ee4b156c61ab16de02f7ed',
                sha256={f.name:rtl.digest(f) for f in files}, jobs=parent.design()['jobs'],
                start='Recheck 12/22 original and off, native panel and bridge before analysis.',
                scope='Offline development replay of every existing assignment and both interfaces. '
                      'No fresh search, no arm tuning, no caps. No hardware latency calibration.',
                limit='Static nonnegative shifts, same finish, paths, tile and feedback lane orders, '
                      'request batches and release constraints. Rigid injection and producer offsets.',
                measure='For each tagged injection compare first usable versus transfer, then latest '
                        'order and latest transfer with all shifts applied jointly. Report zero margin '
                        'counts and maxima per plan. Retain all controls and parent costs.',
                validate='Require full source, resources, tight paths, four sign phases per schedule, '
                         'observed bridge taps and synthesized responses. Stop on any mismatch.',
                unit='Joint boundary', new_shots=0, mu=0, held_out=0)


def channel_map(t):
    return {s.sid:lane for lane,s in rtl.assign(rtl.extract(t))[0]}


def fixed_vectors(row, sites, delay, lanes):
    """Preserve the original feedback lane for each tag, even when intervals shift."""
    def frozen(slots):
        bindings = [(lanes[s.sid], s) for s in slots]
        occupied = [(lane, b) for lane,s in bindings for b in range(s.ready,s.grant+1)]
        require(len(occupied)==len(set(occupied)), 'feedback collision')
        counts = Counter(b for _,b in occupied)
        peak = max(counts.values())
        return bindings, peak, min(b for b in counts if counts[b]==peak)

    with patch.object(rtl, 'assign', frozen):
        vectors, info = parent.streams(row, sites, delay)
    require(info['fits'] and len(vectors)==4, 'all sign phases')
    return vectors


def read_inputs():
    require(parent.FROZEN.read_bytes()==binary(parent.design()), 'parent freeze')
    require(m.base.deps()==parent.design()['inherited']['environment'], 'dependencies')
    prior = m.read(SUMMARY)
    require(rtl.digest(RAW)==prior['raw_sha256'], 'parent data')
    cases, spans = h.inputs()
    with lzma.open(RAW, 'rt') as f:
        require(json.loads(next(f))==dict(freeze_sha256=rtl.digest(parent.FROZEN)), 'raw header')
        for key, (_, c, ref) in cases.items():
            item = json.loads(next(f))
            require(item['name']==key and len(item['unit'])==2 and
                    all(rec[k]==ref[k] for rec in item['unit'] for k in m.UNIT), 'unit')
        for old, rec, job in zip(prior['jobs'], map(json.loads, f), parent.design()['jobs'], strict=True):
            row = rec['row']
            require(job==old['job']==rec['job'] and row['budget']['accepted'] and
                    sha(binary(row['steps']))==old['plan_sha256'] and
                    sha(binary(row['timeline']['time_profile']))==old['profile_sha256'] and
                    sha(vt.audit.reader.producer_bytes(row['timeline']))==old['timeline_sha256'], 'lineage')
            case = cases[job[2] if job[1]==ADDER else job[1]][1]
            yield old, row, case, spans


def analyze():
    original, retimed, entries, schedules = [], [], [], []
    for old, row, case, spans in read_inputs():
        job = old['job']
        delay = job[0]
        t = row['timeline']
        sites = sorted(case['architecture']['magic_states'])
        lanes = channel_map(t)
        bounds, edges, actor, orders = constraints(job,row,case,spans)
        dx = latest(bounds,edges)
        verify_maximum(bounds,edges,dx)
        new = shift(row,actor,dx)
        geo = check_shift(job,new,case,spans)
        require(all(geo[k]==v for k,v in old['geometry'].items()
                    if k not in ('peak_live_tiles',)), 'resource totals')
        original.extend(fixed_vectors(row,sites,delay,lanes))
        retimed.extend(fixed_vectors(new,sites,delay,lanes))
        bindings = []
        for s in rtl.extract(t):
            o = orders[s.sid]
            u = t['complete_source_events'][s.sid]['start']
            start = o['start']
            move = dx[o['owner']]
            launch = dx[f'source:{s.sid}']
            bindings.append(dict(sid=s.sid,tag=s.tag,lane=lanes[s.sid],site=o['factory'],
                channel=sites.index(o['factory']),order=start,transfer=u,grant=s.grant,
                inventory_wait=u-start-11,order_slack=move,transfer_slack=launch,
                helper=s.helper,dagger=s.dagger))
        metrics = {}
        for key in ('inventory_wait','order_slack','transfer_slack'):
            values = [r[key] for r in bindings]
            metrics[key] = dict(zero=values.count(0),positive=len(values)-values.count(0),
                                maximum=max(values),histogram=dict(sorted(Counter(values).items())))
        entries.append(dict(job=job,time_step=t['time_step'],injections=len(bindings),**metrics,
                            peak_tiles=[old['geometry']['peak_live_tiles'],geo['peak_live_tiles']],
                            plan_sha256=old['plan_sha256'],timeline_sha256=old['timeline_sha256'],
                            profile_sha256=old['profile_sha256'],parent_timing=old['timing'],
                            latest_sha256=sha(binary(new)),constraints_sha256=sha(binary([bounds,edges]))))
        schedules.append(dict(job=job,shifts=dx,bindings=bindings,latest=new))
    return entries,schedules,original,retimed


def capture(vectors):
    """Read the registered measurement tag before each enabled edge as well as the public bus."""
    iv = Path(os.environ['IVROOT']).resolve()
    require(all(rtl.digest(iv/'bin'/k)==v for k,v in rtl.TOOLS.items()), 'Icarus')
    lib = iv/'lib/x86_64-linux-gnu/ivl'
    bench = (BASE/'bridge.v').read_text().split('`ifdef CHECK_BRIDGE')[1].split('`endif')[0]
    taps = ','.join(f'dut.pipe[{i}].measured' for i in reversed(range(5)))
    monitor = '$display("%h %h %h",out, {'+taps+'}, tape)'
    require(bench.count('$display("%h",out)')==1, 'testbench pin')
    with TemporaryDirectory() as tmp:
        d = Path(tmp)
        (d/'monitor.v').write_text(bench.replace('$display("%h",out)', monitor))
        with (d/'tape.hex').open('w') as f:
            for delay, words, _ in vectors:
                print(1,delay,0,file=f)
                f.writelines(f'0 {delay} {w:x}\n' for w in words)
        subprocess.run([iv/'bin/iverilog','-B',lib,'-g2012','-s','bench','-o','sim',
                        h.HERE/'delivery.v',rtl.HERE/'feedback.v',BASE/'bridge.v','monitor.v'],
                       cwd=d,check=True)
        return subprocess.check_output([iv/'bin/vvp','-M',lib,'sim'],cwd=d)


def timestamps(lines, vector, bindings, late):
    """Extract pulses by port, lane and tag. Valid may stay high for multiple boundaries."""
    delay, tx, golden = vector
    reads = {}
    def pulse(k, u):
        require(k not in reads, 'duplicate pulse')
        reads[k] = u

    valid_since = {}
    for u,(req, expected) in enumerate(zip(tx,golden,strict=True)):
        out, measured, tape = (int(v,16) for v in next(lines).split())
        require(tape==req and out==expected, f'bus boundary {u}')
        for i in range(28):
            bit = 1 << i
            if tape & bit:
                require(i not in valid_since, 'overwrite')
                valid_since[i] = [u]
            if out & bit:
                require(len(valid_since[i])==1, 'production sequence')
                valid_since[i].append(u)
            if out & (bit<<28):
                if len(valid_since[i])==2:
                    valid_since[i].append(u)
            if out & (bit<<56):
                order, done, ready = valid_since.pop(i)
                pulse(('port',i,u), (order,done,ready,u))
        for lane in range(5):
            marker = (measured>>(16*lane)) & 65535
            result = (tape>>(133+17*lane)) & 0x1ffff
            pair = (out>>(112+18*lane)) & 0x3ffff
            cmd = (out>>(202+44*lane)) & 0x7ffffff
            frame = (out>>(229+44*lane)) & 0xffff
            if marker:
                require(marker>>15==1, 'measurement valid')
                pulse(('measured',lane,(marker>>1)&16383), (u,marker&1))
            if result:
                pulse(('external',lane,(result>>2)&16383),u)
            if pair:
                pulse(('arrival',lane,(pair>>3)&16383),u)
            if cmd:
                pulse(('command',lane,(cmd>>3)&16383),u)
            if frame:
                pulse(('frame',lane,(frame>>1)&16383),u)
    require(not valid_since,'trailing inventory')
    stamps = []
    for b in bindings:
        lane, tag = b['lane'],b['tag']
        u = b['transfer'] + late*b['transfer_slack']
        order = b['order'] + late*b['order_slack']
        g = b['grant'] + late*b['transfer_slack']
        port = reads.pop(('port',b['channel'],u))
        finish, dagger = reads.pop(('measured',lane,tag))
        observed = [*port,finish, *(reads.pop((k,lane,tag)) for k in STAMPS[5:])]
        require(dagger==b['dagger'] and observed==[order,order+10,order+11,u,u+1,u+1,u+1+delay,g,g+1],
                'delivery contract')
        stamps.append(observed)
    require(not reads,'unclaimed tag')
    return stamps


def monitor_replay(data, schedules, original, retimed, signatures):
    lines = iter(data.splitlines())
    require(len(original)==len(retimed)==4*len(schedules), 'missing case')
    for late, vectors in enumerate((original, retimed)):
        outputs = []
        for j, rec in enumerate(schedules):
            phases = []
            for case in vectors[j*4:j*4+4]:
                def observe():
                    for line in lines:
                        outputs.append(line.split()[0]+b'\n')
                        yield line
                phases.append(timestamps(observe(),case,rec['bindings'],late))
            require(all(x==phases[0] for x in phases), 'phase-dependent timing')
            rec['latest_stamps' if late else 'native_stamps'] = phases[0]
        require(sha(b''.join(outputs))==signatures[late], 'RTL signature')
    require(next(lines,None) is None,'extra boundary')


def run(out=None, external=None):
    freeze = HERE/'freeze.json'
    require(freeze.read_bytes()==binary(design()), 'frozen code and panel')
    prior = m.read(SUMMARY)
    wall = {}
    start = perf_counter()
    entries, schedules, original, retimed = analyze()
    wall['analysis_and_validation_s'] = perf_counter()-start
    info = prior['bridge']
    if external:
        # The checker is for a controlled pattern in Joint units only.
        data = lzma.decompress(Path(external).read_bytes())
        latest_bridge = m.read(HERE/'summary.json')['latest_bridge']
    else:
        start = perf_counter()
        data = capture(original+retimed)
        wall['instrumented_iverilog_build_and_capture_s'] = perf_counter()-start
        # Synthesis/simulation times are distinct from the parent compiler costs.
        latest_bridge, wall['latest_bridge'] = parent.simulate(retimed)
    start = perf_counter()
    monitor_replay(data,schedules,original,retimed,
                   [info['output_sha256'],latest_bridge['output_sha256']])
    wall['timestamp_binding_s'] = perf_counter()-start
    ledger = b''.join((json.dumps(rec,separators=(',',':'))+'\n').encode() for rec in schedules)
    result = dict(freeze_sha256=rtl.digest(freeze), source_and_layout=prior['unit'],
                  parent_pairs=prior['pairs'], clocks=prior['clocks'], jobs=entries,
                  native_bridge=info, latest_bridge=latest_bridge,
                  stamp_columns=STAMPS, unit='Joint boundary', ledger_uncompressed_sha256=sha(ledger),
                  bus_uncompressed_sha256=sha(data), new_native_compiles=0, physical_captures=0,
                  held_out=0, mu=0, new_shots=0)
    if out:
        out = Path(out)
        out.mkdir(exist_ok=True)
        for filename, payload in [('bus.txt.xz',data), ('records.jsonl.xz',ledger)]:
            with lzma.open(out/filename,'xb') as f:
                f.write(payload)
        with (out/'summary.json').open('xb') as f:
            f.write(binary(dict(result,replay_wall=wall)))
    else:
        published = m.read(HERE/'summary.json')
        published.pop('replay_wall')
        require(binary(result)==binary(published),'published result')
        for filename, payload in [('bus.txt.xz',data), ('records.jsonl.xz',ledger)]:
            require(lzma.decompress((HERE/filename).read_bytes())==payload, filename)
    print('Matched',len(entries),'schedules x 2,',sum(r['injections'] for r in entries),
          'transactions per version.',wall)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--freeze', action='store_true')
    mode.add_argument('--publish', type=Path)
    mode.add_argument('--check-bus', type=Path)
    args = parser.parse_args()
    if args.freeze:
        with (HERE/'freeze.json').open('xb') as f:
            f.write(binary(design()))
    else:
        run(args.publish,args.check_bus)
