"""Paired, fixed-path supply release ablation. No routing or sampling."""
import argparse
import json
import lzma
from pathlib import Path
from time import perf_counter, process_time

from retime import (HERE, RULES, c, certificate, check_plan, earliest, graph,
                    materialize, release, require)
from capture import binary, m, rtl, sha
import paired

FREEZE = HERE/'freeze.json'
PREVIOUS = c.HERE/'summary.json'
CEILING = 1.0


def design():
    p = c.parent.design()
    files = [HERE/f for f in ('retime.py','experiment24.py','test_retime.py')]
    files += [c.HERE/f for f in ('capture.py','deadlines.py','freeze.json','summary.json')]
    files += [c.SUMMARY,c.RAW,c.parent.FROZEN,m.ROOT/'requirements-lock.txt']
    return dict(base='85cfda5c7cc882195e05219d87d13c2b2a0bc933',
        sha256={str(f.relative_to(m.ROOT)):rtl.digest(f) for f in files},
        original=p['inherited']['environment'], jobs=p['jobs'], native_budget=p['budgets'],
        analysis='Offline on each of the 28 development schedules. One sweep per rule, alternate '
                 'rule order by job. No rerouting or physical clock interpretation.',
        compare='Finish vs launch of sole CX parent for every listed request. H after completion. '
                'Static earliest eligibility, not an online callback. All demand and overlap '
                'assignments included. Retain ready set membership, batch equality, port-consumer '
                'pairing, tile and lane order, feedback offsets. No artificial start anchors.',
        controls='Reference constraints must reproduce all original starts. The H-only encoder '
                 'must tie. Check cumulative released demand, all gates, geometry, actors, RTL '
                 'and generic netlist for four sign vectors. No external production/decoder log.',
        metrics='Per-plan W/T/L and steps, wait, live tiles, idle; group by assignment and '
                'interface. Infeasibility retained. Launch only relaxes constraints; no claim '
                'of finding a better route. No family pooling, no retuning or caps.',
        limits='CPU seconds per projection including graph, solve and materialization. '
               'One pass per arm. Keep timeout/positive cycle, stop on any integrity error.',
        projection_cpu_s=CEILING, max_steps=10000, native_seed=p['inherited']['seed'],
        mu=0, new_shots=0, held_out=0)


def project(job,row,case,spans,rule,graph_hash):
    before, cpu = perf_counter(), process_time()
    ref,dur,edges,actor,orders,signature = graph(job,row,case,spans)
    require(signature == graph_hash, '12/23 parent constraints')
    edges = release(edges,row['timeline']['complete_source_events'],rule)
    built = perf_counter()
    try:
        start = earliest(ref,edges)
    except ValueError as exc:
        if 'positive cycle' not in str(exc):
            raise
        return dict(error=str(exc)), None, [], dict(cpu_s=process_time()-cpu,wall_s=perf_counter()-before)
    solved = perf_counter()
    horizon = max(start[k]+d for k,d in dur.items())
    delta = {k:start[k]-ref[k] for k in ref}
    if horizon > 10000:
        return dict(error='horizon'),None,[],dict(cpu_s=process_time()-cpu,wall_s=perf_counter()-before)
    new = materialize(row,actor,delta,horizon,rule)
    end = perf_counter()
    timing = dict(cpu_s=process_time()-cpu,wall_s=end-before,graph_s=built-before,
                  solve_s=solved-built,materialize_s=end-solved)
    if timing['cpu_s'] > CEILING:
        return dict(error='projection CPU'),None,[],timing
    proof = certificate(start, edges, dur)
    lanes = c.channel_map(row['timeline'])
    geo,leads,held,bindings,vectors = check_plan(job,row,new,case,spans,orders,lanes,rule)
    timing['validation_s'] = perf_counter()-end
    t = new['timeline']
    rec = dict(job=job,rule=rule,delta=delta,edges=edges,proof=proof,bindings=bindings,**new)
    note = dict(time_step=horizon, geometry=geo, order_lead_0_1_2=leads,
                inventory_wait=held, profile_sha256=sha(binary(t['time_profile'])),
                timeline_sha256=sha(binary(t)), graph_sha256=sha(binary(edges)),
                critical_chain_sha256=sha(binary(proof)), moved_actors=sum(bool(x) for x in delta.values()))
    return note,rec,vectors,timing


def analyze():
    prior = m.read(PREVIOUS)
    jobs = c.parent.design()["jobs"]
    rows, ledger, tests, timings = [], [], [], []
    inputs = zip(c.read_inputs(),prior['jobs'],strict=True)
    for idx, ((old,row,case,spans),prev) in enumerate(inputs):
        job = old['job']
        require(job == prev['job'] and job == jobs[idx], 'assignment order')
        ref,dur,edges,_,_,signature = graph(job,row,case,spans)
        require(prev['constraints_sha256']==signature and earliest(ref,edges)==ref and
                certificate(ref,edges,dur)['time_step']==old['time_step'], 'reference reconstruction')
        info = {k:old[k] for k in ('job','time_step','plan_sha256','trial_sha256','profile_sha256',
                                    'timeline_sha256','timing','orders')}
        info['unit_key'] = job[2] if job[1]==c.ADDER else job[1]
        for rule in (RULES if idx%2==0 else RULES[::-1]):
            note,record,vectors,timing = project(job,row,case,spans,rule,signature)
            info[rule] = note
            timings.append(dict(job=job,rule=rule,**timing))
            if record:
                ledger.append(record)
                tests.extend(vectors)
        info['verdict'] = 'incomplete'
        if all('time_step' in info[r] for r in RULES):
            u,v = (info[r]['time_step'] for r in RULES)
            info.update(saved=u-v,verdict='win' if v<u else 'loss' if v>u else 'tie')
            require(v<=old['time_step']<=u,'relaxation order')
            if job[1]=='qec_en_n5':
                require(u==v,'encoder')
        rows.append(info)
        print(job, info['verdict'], [info[r].get('time_step') for r in RULES], flush=True)
    return rows,ledger,tests,timings


def run(out=None, saved=False):
    require(FREEZE.read_bytes()==binary(design()), 'frozen inputs')
    require(c.HERE.joinpath('freeze.json').read_bytes()==binary(c.design()),'parent version')
    m.base.WORK = paired.WORK
    m.base.rig()
    start = perf_counter()
    rows,ledger,tests,timings = analyze()
    analysis = perf_counter()-start
    require(len(rows)==28 and len(tests)==4*len(ledger), 'coverage')
    if saved:
        published = m.read(HERE/'summary.json')
        bridge = published['bridge']
        data = lzma.decompress((HERE/'bus.txt.xz').read_bytes())
        require(sha(data)==published['bus_sha256'], 'bus hash')
        replay = {}
    else:
        t0 = perf_counter()
        data = c.capture(tests)
        monitor = perf_counter()-t0
        bridge,replay = c.parent.simulate(tests)
        replay['monitor_s'] = monitor
    lines = iter(data.splitlines())
    require(sha(b''.join(line.split()[0]+b'\n' for line in data.splitlines()))==
            bridge['output_sha256'],'public output')
    for i,rec in enumerate(ledger):
        observations = [c.timestamps(lines,vec,rec['bindings'],False) for vec in tests[4*i:4*i+4]]
        require(all(r==observations[0] for r in observations), 'phase timing')
        rec['stamps'] = observations[0]
    require(next(lines,None) is None, 'trailing boundary')
    raw = b''.join(json.dumps(r,separators=(',',':')).encode()+b'\n' for r in ledger)
    source = m.read(c.SUMMARY)
    result = dict(freeze_sha256=rtl.digest(FREEZE),jobs=rows,source_and_layout=source['unit'],
                  clocks=source['clocks'],unit='Joint model step',new_native_compiles=0,
                  bridge=bridge,bus_sha256=sha(data),raw_sha256=sha(raw),stamp_columns=c.STAMPS,
                  projections=len(ledger),injections=sum(len(r['bindings']) for r in ledger),
                  mu=0,held_out=0,new_shots=0)
    artifacts = {'bus.txt.xz':data,'raw.jsonl.xz':raw}
    if out:
        out.mkdir(exist_ok=True)
        for name,payload in artifacts.items():
            with lzma.open(out/name,'xb') as f:
                f.write(payload)
        result['analysis_timing'] = dict(projections=timings,analysis_inclusive_s=analysis,**replay)
        m.write(out/'summary.json',binary(result))
    else:
        reported = m.read(HERE/'summary.json')
        reported.pop('analysis_timing')
        require(binary(reported)==binary(result),'report')
        for name,payload in artifacts.items():
            require(lzma.decompress((HERE/name).read_bytes())==payload,name)
    print(len(ledger),result['injections'],bridge['boundaries'],replay)



if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    args = parser.add_mutually_exclusive_group()
    args.add_argument('--freeze',action='store_true')
    args.add_argument('--publish',type=Path)
    args.add_argument('--saved-bus',action='store_true')
    options = parser.parse_args()
    if options.freeze:
        m.write(FREEZE,binary(design()))
    else:
        run(options.publish,options.saved_bus)
