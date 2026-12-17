"""Prospective CX-triggered supply on previously mapped, complete T workloads."""
from functools import partial
import json
import lzma
from pathlib import Path
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent / 'adder_correction_2026-12-17'
sys.path.insert(0, str(PREVIOUS))
import correction as prior
from correction import a, binary, m, require, sha

BASE = '86ad47795285df133398108c67edbdd3173c5d28'
SIMON = 'simon_n6'
NAMES = (SIMON, *m.CASES)
FROZEN = HERE / 'freeze.json'
RAW = HERE / 'raw.jsonl.xz'


def inputs(name):
    if name == SIMON:
        _, case = m.base.frozen(m.YESTERDAY)
        return m.base.SRC, case, m.read(m.base.OLD / 'default_off.json')
    folder = m.CASES[name]
    return *m.case(folder), m.reference(folder)


def profile(mode, delay):
    return dict(prior.profile('square', 'uniform', mode, delay),
                id=f'joint-uniform-{mode}-feedback-{delay}',
                initial_orientation='Z vertical, X horizontal. H immediately swaps axes.',
                policy='Native criticality, fixed position. Cold demand. Overlap may issue at '
                       'sole CX parent launch. H parent must finish. No rotation or movement.')


class Clock(prior.Corrected):
    """Reuse the entire padded implementation. No adder-specific port overrides."""
    def __init__(self, *args, mode, delay, **kwargs):
        super().__init__(*args, board='square', style='uniform', mode=mode, delay=delay, **kwargs)
        self.spec = profile(mode, delay)


def plan():
    p = m.frozen(m.HERE)
    files = [Path(__file__), PREVIOUS/'correction.py', PREVIOUS/'freeze.json',
             PREVIOUS/'verify_correction.py', a.HERE/'public_adder.py', a.JOINT/'joint.py',
             a.JOINT/'audit.py', m.HERE/'mixed.py', m.HERE/'protocol.json', m.HERE/'reader.py',
             m.HERE/'connectivity.py', m.HERE/'validate.py', m.YESTERDAY/'experiment.py']
    cases = {}
    for name in NAMES:
        path, case, ref = inputs(name)
        prog = case['program']
        ops, ids = prog['operations'], prog['routed_source_ids']
        pred = m.parents(prog, ids)
        cases[name] = dict(source=str(path.relative_to(m.ROOT)), source_sha256=sha(path.read_bytes()),
            revision=p['native_revision'] if name == '3_17_13' else m.read(m.YESTERDAY/'protocol.json')['source_revision'],
            layout_sha256=sha(binary([case['architecture'], case['mapping']])),
            program_sha256=sha(binary(prog)), unit_sha256=ref['schedule_sha256'],
            data=len(case['mapping']), sites=len(case['architecture']['magic_states']),
            original_ops=24 if name == SIMON else len(ops), expanded_counts=prog['operation_counts'],
            T_children={k:[ids[i] for i,j in pred.items() if ops[j]['name']==k] for k in ('cx','h')})
    inherited = {k:p[k] for k in ('native_revision','patched_router_sha256','native_parameters',
                                   'seed','cpu_limit_seconds','max_steps','environment')}
    jobs = [[name, d, rep, mode] for d in prior.DELAYS for index,name in enumerate(NAMES)
            for rep in range(3 if d==0 else 1)
            for mode in m.MODES[::(-1 if (d+index+rep)%2 else 1)]]
    return dict(base=BASE, inputs={str(f.relative_to(m.ROOT)):sha(f.read_bytes()) for f in files},
        cases=cases, inherited=inherited, jobs=jobs, profiles=[profile(t,d) for d in prior.DELAYS for t in m.MODES],
        primary='At delay 0, compare full event makespan of overlap vs demand once per source. '
                'Three serial warm repeats, median wall. Require deterministic timelines per mode. '
                'H-only qec_en is a negative control: identical events and paths required.',
        secondary='One pair per source at each extra delay 1,2. Count W/T/L separately. No pooling.',
        controls='Original and patched-off match all three frozen unit schedules, counts and RNG before activation.',
        validation='All source gates/outputs incl CCX, ideal conditional instrument, full leases, '
                   'factory/feedback, all saved trials and event DAG must replay. Reject incomplete pairs.',
        stop='Per job final process CPU <= 1s including frontend, driver, timing and ledger. '
             'Imports, fixed mapping, controls, validation, archive excluded. 10000 commits. '
             'Keep failures, no retries, no path/parallel caps. No new seeds or tuning.',
        scope='Seen development only, paired within each old native layout. No physical T or new selector.',
        mu=0, new_shots=0)


def compile_one(name, path, case, mode, delay, router, p):
    guard = m.CPUBudget(p['cpu_limit_seconds'])
    clocks = []

    def build(*args, **kw):
        clock = Clock(*args, delay=delay, **kw)
        clocks.append(clock)
        return clock

    try:
        if name == SIMON:
            with patch.object(m.base, 'SupplyClock', build):
                return m.base.compile_one(p, case, router, mode, guard)
        with patch.object(m, 'MixedClock', build):
            return m.compile_one(p, path, case, mode, router, guard)
    except (RuntimeError, ValueError) as exc:
        r = dict(error=str(exc), time_step=None, budget=guard.record())
        if clocks:
            t = clocks[0]
            r.update(at=t.now, events=t.events, reservations=t.reservations,
                     fronts=t.fronts, done=sorted(t.done), supply=t.orders)
        return r


def run(dest):
    require(not dest.exists(), 'new path required')
    freeze = plan()
    require(binary(freeze) == FROZEN.read_bytes(), 'freeze changed')
    p = freeze['inherited']
    m.base.WORK = a.UP.parent/'wisq-joint-transfer-20261218'
    m.base.rig()
    up = m.load_router(a.UP, 'transfer_original')
    router = m.load_router(m.base.WORK, 'transfer_patched')
    data = {k:inputs(k) for k in NAMES}
    with lzma.open(dest, 'xt') as archive:
        save = lambda x: print(json.dumps(x, separators=(',',':')), file=archive, flush=True)
        save(dict(freeze_sha256=sha(binary(freeze))))
        for k,(path,c,ref) in data.items():
            pair = [m.route(r,c,p['seed'],False) for r in (up,router)]
            save(dict(name=k, case=c, unit=pair))
            require(all(m.base.graph.normalized(r[key])==ref[key] for key in m.UNIT for r in pair),
                    'unit control '+k)
        m.base.lower(m.base.SRC)  # warm the CCX frontend before either policy
        for job in freeze['jobs']:
            name,d,rep,mode = job
            path,c,_ = data[name]
            row = compile_one(name,path,c,mode,d,router,p)
            save(dict(job=job,row=row))
            print(*job,row.get('error',row.get('timeline',{}).get('time_step')),flush=True)


if __name__ == '__main__':
    if sys.argv[1:] == ['freeze']:
        m.write(FROZEN,binary(plan()))
    else:
        run(Path(sys.argv[1]))
