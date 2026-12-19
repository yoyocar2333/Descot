"""One prospective per-port rejection, no changes to wisq search, scoring or placements."""
from functools import partial
import json
import lzma
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / 'joint_transfer_2026-12-18'),
                str(HERE.parent / 'feedback_rtl_2026-12-19')]
import transfer as tr
import verify_transfer as vt
import replay as rtl
from transfer import a, binary, m, prior, require, sha

BASE = 'fd9f33934e4a1e912e85b7cd180d97f73d63e9b3'
WORK = a.UP.parent / 'wisq-cold-retry-20261220'
FROZEN = HERE / 'freeze.json'
ADDER = 'adder_n28'
DESCRIPTION = ('Each cold port rejects its first completed attempt once. Only at completion '
               'restart there immediately. Every later attempt succeeds. Single inventory, '
               'independent ports, no foresight. Deterministic stress only.')


def accepted(tape, site, attempt, pct):
    # The parent calls this hook only in Joint.settle, after ten reserved steps.
    # Neither the router nor the scorer receives an acceptance tape.
    require((tape, pct) == (0, 100) and attempt >= 1, 'unexpected parent settings')
    return attempt > 1


def profile(job):
    name, board, style, mode = job
    base = prior.profile(board, style, mode, 0) if name == ADDER else tr.profile(mode, 0)
    return dict(base, id=base['id'] + '-reject-first-per-port', magic_supply=DESCRIPTION)


def make_clock(job, *args, mode, **unused):
    name, board, style, expected = job
    require(mode == expected, 'policy')
    if name == ADDER:
        clock = prior.Corrected(*args, mode=mode, delay=0, board=board, style=style)
    else:
        clock = tr.Clock(*args, mode=mode, delay=0)
    clock.spec = profile(job)
    return clock


def inputs():
    data = {n: tr.inputs(n) for n in tr.NAMES}
    program, spans, placements, controls, _ = prior.v.read(prior.OLD)
    with lzma.open(prior.OLD, 'rt') as f:
        next(f)
        for board in a.BOARDS:
            info = placements[board]
            require(json.loads(next(f)) == info, 'placement')
            ref = json.loads(next(f))[0]
            require(ref['schedule_sha256'] == controls[board]['schedule_sha256'], 'control')
            data[board] = a.SOURCE, dict(program=program, architecture=info['architecture'],
                                         mapping=info['mapping']), ref
    return data, spans


def design():
    parent = tr.plan()
    adder = prior.plan()
    require(binary(parent) == tr.FROZEN.read_bytes() and
            binary(adder) == (prior.HERE / 'freeze.json').read_bytes(), 'frozen parent code')
    require(sys.version_info[:3] == (3, 12, 16) and
            rtl.digest(m.ROOT / 'requirements-lock.txt') == rtl.LOCK, 'Python/lock')
    for name, _, _, pinned in rtl.PARENTS:
        path = HERE.parent / name
        require(rtl.digest(path / 'summary.json') == pinned and
                rtl.digest(path / 'raw.jsonl.xz') == m.read(path / 'summary.json')['raw_sha256'],
                'control archive')
    jobs = [[n, 'square', 'uniform', mode] for n, d, rep, mode in parent['jobs'] if not d and not rep]
    jobs += [[ADDER, b, s, t] for d, b, s, t in adder['jobs'] if not d]
    files = [HERE / f for f in ('retry.py', 'ports.v', 'verify_retry.py')]
    files += [tr.FROZEN, prior.HERE / 'freeze.json', Path(vt.__file__), Path(rtl.__file__),
              rtl.HERE / 'feedback.v', rtl.HERE / 'summary.json', m.ROOT / 'requirements-lock.txt']
    return dict(base=BASE, files={str(f.relative_to(m.ROOT)): rtl.digest(f) for f in files},
        reference_summaries=rtl.PARENTS, inherited=parent['inherited'], jobs=jobs,
        profile_sha256=[sha(binary(profile(j))) for j in jobs],
        stress=DESCRIPTION, primary='Joint steps, demand vs overlap per source/board/style at delay 0. '
        'Report all W/T/L/incomplete, small sources separate from adder settings. No pooling.',
        secondary='Versus archived first-success controls. Include terminal outputs, holds, retries, '
        'tile and controller demand. Check exact pre-outcome prefixes and negative H-only control.',
        budgets='One serial warm compile per arm. Seed 1. Same within-pair native parameters and '
        'CPU acceptance ceilings (1 s small, 30 s adder), driver 300 s, max 10000 steps. '
        'Keep failures, no repeat compiles. No resource or path caps. Not same global pools.',
        validation='Unit off vs originals first. Replay complete front trials, supply, corrections, '
        'event graph, inventory and geometry. Gate a claimed result on valid records. Five feedback '
        'lanes only checked for fit, never used for admission. Deterministic contracts, not rates.',
        mu=0, new_shots=0, held_out=0)


def run(out):
    plan = design()
    require(binary(plan) == FROZEN.read_bytes() and not out.exists(), 'new output and frozen design')
    m.base.WORK = WORK
    m.base.rig()
    original = m.load_router(a.UP, 'retry_original')
    router = m.load_router(WORK, 'retry_patched')
    data, _ = inputs()
    with TemporaryDirectory() as tmp, lzma.open(out, 'xt') as f:
        def save(obj):
            print(json.dumps(obj, separators=(',', ':')), file=f, flush=True)
        save(dict(freeze_sha256=rtl.digest(FROZEN)))
        for key, (_, case, ref) in data.items():
            controls = [m.route(r, case, 1, False) for r in (original, router)]
            save(dict(name=key, unit=controls))
            require(all(m.base.graph.normalized(x[k]) == ref[k] for x in controls for k in m.UNIT),
                    'unit control ' + key)
        m.base.lower(m.base.SRC)
        for job in plan['jobs']:
            name, board, style, mode = job
            path, case, _ = data[board if name == ADDER else name]
            with patch.object(a.joint, 'accepted', accepted):
                if name == ADDER:
                    with patch.object(a, 'Clock', partial(make_clock, job)), patch.object(a, 'lower', prior.fix.frontend):
                        row = a.compile_job(case, [board, style, mode], Path(tmp) / 'expanded.qasm',
                                            router, plan['inherited'])
                else:
                    # Keep transfer.compile_one's budget, exception ledger and native calls.
                    with patch.object(tr, 'Clock', partial(small_clock, job, tr.Clock)):
                        row = tr.compile_one(name, path, case, mode, 0, router, plan['inherited'])
            save(dict(job=job, row=row))
            print(*job, row.get('error', row.get('timeline', {}).get('time_step')),
                  row.get('timing', {}).get('compile_wall_s'), flush=True)


def small_clock(job, cls, *args, **kwargs):
    clock = cls(*args, **kwargs)
    clock.spec = profile(job)
    return clock


if __name__ == '__main__':
    if sys.argv[1:] == ['freeze']:
        m.write(FROZEN, binary(design()))
    else:
        run(Path(sys.argv[1]))
