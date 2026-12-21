"""Matched native DASCOT with a registered supply port and a bypass/registered result bus."""
import json
import lzma
from functools import partial
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'port_delivery_2026-12-21'))
import handoff as h
from handoff import ADDER, a, binary, m, prior, require, rtl, sha, tr

FROZEN = HERE / 'freeze.json'
WORK = a.UP.parent / 'wisq-registered-feedback-20261222'


def profile(job):
    delay, *setting = job
    require(type(delay) is int and delay in (0, 1), 'feedback register')
    base = h.profile([1, *setting])
    if not delay:
        return base
    return dict(base, id=base['id'].replace('feedback-0', 'feedback-1')+'-return-flop',
                feedback_delay=1, controller='One enabled register after immediate decoded ZZ/X. '
                'One enable per Joint step. No decoder compute or frequency calibration.')


def clock(job, *args, mode, **kwargs):
    # Registered inherits the padded correction scheduler, whose source()
    # consults spec on each launch. Keep the full native state and search.
    delay, *setting = job
    require(kwargs.get('delay', delay) == delay and mode == setting[-1], 'clock arm')
    c = h.Registered([1, *setting], *args, mode=mode)
    c.spec = profile(job)
    return c


def design():
    parent = h.design()
    require(binary(parent) == h.FROZEN.read_bytes() and
            rtl.digest(h.RAW) == m.read(h.HERE/'summary.json')['raw_sha256'], 'parent binding')
    files = [h.FROZEN, h.RAW, h.HERE/'summary.json', HERE/'paired.py', HERE/'verify_pair.py',
             HERE/'bridge.v', HERE/'test_pair.py', h.HERE/'verify_delivery.py',
             rtl.HERE/'feedback.v', m.ROOT/'requirements-lock.txt']
    # Repeat the policy order of the registered-supply archive, then reverse.
    settings = [j[1:] for j in parent['jobs'] if j[0] == 1]
    jobs = [[0, *s] for s in settings] + [[1, *s] for s in reversed(settings)]
    return dict(base='62cbc844a8840f44fc5c22e3d4e8c470ddf5520f',
        files={str(p.relative_to(m.ROOT)):rtl.digest(p) for p in files},
        jobs=jobs, profile_sha256=[sha(binary(profile(j))) for j in jobs],
        inherited=parent['inherited'], budgets=parent['budgets'],
        axes=['feedback_register','source','board','orientation','supply_policy'],
        fixed='Registered output after ten-step first-success at each site. Complete Joint ZZ/X, '
              'ideal signs at end, one free Z helper for S/Sdg or padding, conditional Z.',
        primary='Demand vs sole-CX-launch overlap with both registers. W/T/L/incomplete by '
                'setting. Three small sources separately from four settings of one public adder.',
        controls='Five original vs off pairs first. Recompile registered port + bypass return. '
                 'Require same timeline, trials, supply and paths as archived. H-parent encoder tie.',
        diagnostics='Four-corner mixed difference in steps by policy, using 12/17-18 bypass '
                    'archives (delay 0,1, first repeat). Saved plans may change. No CPU pooling.',
        verification='All events, leases, full graphs, trials and signs. RTL and synthesized bridge '
                     'on 4 sign phases per plan. No trimming if bank insufficient. No tuning.',
        scope='Development, not physical. No decoder, factory throughput, clock conversion or LER.',
        held_out=0, mu=0, new_shots=0)


def run(dest):
    plan = design()
    require(not dest.exists() and binary(plan)==FROZEN.read_bytes(), 'new output and frozen code')
    p = plan['inherited']
    require(m.base.deps()==p['environment'], 'dependencies')
    m.base.WORK = WORK
    m.base.rig()
    native, router = m.load_router(a.UP,'dual_native'), m.load_router(WORK,'dual_patch')
    data, _ = h.inputs()
    with TemporaryDirectory() as tmp, lzma.open(dest,'xt') as stream:
        def save(rec):
            print(json.dumps(rec,separators=(',', ':')), file=stream, flush=True)
        save(dict(freeze_sha256=rtl.digest(FROZEN)))
        for name, (_, c, ref) in data.items():
            unit = [m.route(r,c,p['seed'],False) for r in (native, router)]
            save(dict(name=name,unit=unit))
            require(all(m.base.graph.normalized(x[k])==ref[k] for x in unit for k in m.UNIT), name)
        m.base.lower(m.base.SRC)
        for job in plan['jobs']:
            d, name, board, style, mode = job
            src, case, _ = data[board if name==ADDER else name]
            build = partial(clock, job)
            if name==ADDER:
                with patch.object(a,'Clock',build), patch.object(a,'lower',prior.fix.frontend):
                    row = a.compile_job(case,[board,style,mode],Path(tmp)/'expanded.qasm',router,p)
            else:
                with patch.object(tr,'Clock',build):
                    row = tr.compile_one(name,src,case,mode,d,router,p)
            save(dict(job=job,row=row))
            print(*job,row.get('error',row.get('timeline',{}).get('time_step')), flush=True)


if __name__ == '__main__':
    if sys.argv[1:] == ['freeze']:
        m.write(FROZEN,binary(design()))
    else:
        run(Path(sys.argv[1]))
