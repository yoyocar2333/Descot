"""Matched native Joint compiles. Shift visibility, never the ten-step producer."""
import json
import lzma
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'cold_retry_2026-12-20'))
import retry as prev
from retry import ADDER, a, binary, inputs, m, prior, require, rtl, sha, tr, vt

BASE = 'bb3861ab29269a0f949c670f67dc1615efe3a18f'
FROZEN = HERE / 'freeze.json'
RAW = HERE / 'raw.jsonl.xz'
WORK = a.UP.parent / 'wisq-port-delivery-20261221'


def profile(job):
    reg, name, board, style, mode = job
    base = prior.profile(board, style, mode, 0) if name == ADDER else tr.profile(mode, 0)
    if not reg:
        return base
    return dict(base, id=base['id']+'-registered-valid',
                costs=dict(base['costs'], register_valid=1),
                valid='One interface enable per Joint boundary. Produce after ten steps; '
                      'sample completion, expose held valid on the next boundary. No bypass.')


class Registered(prior.Corrected):
    def __init__(self, job, *args, mode, delay=0, **unused):
        reg, _, board, style, expected = job
        require(reg == 1 and mode == expected and delay == 0, 'registered contract')
        super().__init__(*args, board=board, style=style, mode=mode, delay=0)
        self.spec = profile(job)

    def settle(self):
        # First-success only. Joint removes the completed attempts, so a second
        # settle at this boundary must not enqueue another output register.
        due = [f for f, e in self.pending_attempt.items() if e['end'] == self.now]
        super().settle()
        for f in due:
            state = self.factories[f]
            require(state['state'] == 'ready' and f not in self.pending_attempt, 'completion')
            owner = f'valid:{f}:{self.now}'
            end = self.now + 1
            self.reserve([f], self.now, end, owner, allow_factory=True)
            self.events.append(dict(action='register_valid', owner=owner, tiles=[f],
                                    factory=f, start=self.now, end=end))
            state.update(state='preparing', ready_at=end)  # unavailable until the next boundary


def design():
    parent = prev.design()
    require(binary(parent) == prev.FROZEN.read_bytes(), 'parent revision')
    files = [prev.FROZEN, prev.HERE/'verify_retry.py', Path(prev.__file__),
             HERE/'handoff.py', HERE/'delivery.v', HERE/'verify_delivery.py',
             m.ROOT/'requirements-lock.txt', m.base.OLD/'native.diff']
    # Preserve all controls. Reverse the order of policy arms between interfaces.
    jobs = [[0, *j] for j in parent['jobs']] + [[1, *j] for j in reversed(parent['jobs'])]
    return dict(base=BASE, files={str(f.relative_to(m.ROOT)):rtl.digest(f) for f in files},
        inherited=parent['inherited'], budgets=parent['budgets'], jobs=jobs,
        profile_sha256=[sha(binary(profile(j))) for j in jobs],
        parent_archives=parent['reference_summaries'],
        intervention='First success. From empty at each port, ten steps. Bypass (0) vs '
                     'registered valid (1) with one enable per Joint boundary. Feedback delay 0.',
        primary='Within each registered board/style: demand vs overlap makespan, W/T/L/incomplete. '
                'Keep all three development sources and four settings of one public adder separate.',
        diagnostics='Repeat first-success bypass controls vs archive. Compare exact old ordered '
                    'trials and paths, first invalid same-boundary consumption, critical path '
                    'breakdown, geometry, compile wall. H-only encoder is a negative control.',
        validation='Paired off vs native first. Rebuild geometry, states, all trials, complete DAG, '
                   'per-site production from orders only, register and take pulses at RTL and '
                   'synthesized gates. Check feedback fit post hoc. No caps or ranking change.',
        scope='Model sensitivity. No physical factory, decoder rate, clock or unit conversion.',
        mu=0, new_shots=0, held_out=0)


def compile_job(job, path, case, router, params, out):
    reg, name, board, style, mode = job

    def build(*args, **kwargs):
        if reg:
            return Registered(job, *args, **kwargs)
        return prior.Corrected(*args, delay=0, **kwargs)

    if name == ADDER:
        with patch.object(a, 'Clock', build), patch.object(a, 'lower', prior.fix.frontend):
            return a.compile_job(case, [board, style, mode], out, router, params)
    if not reg:
        return tr.compile_one(name, path, case, mode, 0, router, params)
    with patch.object(tr, 'Clock', build):
        return tr.compile_one(name, path, case, mode, 0, router, params)


def run(out):
    plan = design()
    require(binary(plan) == FROZEN.read_bytes(), 'freeze')
    m.base.WORK = WORK
    m.base.rig()
    native = m.load_router(a.UP, 'delivery_original')
    router = m.load_router(WORK, 'delivery_patched')
    data, _ = inputs()
    with TemporaryDirectory() as tmp, lzma.open(out, 'xt') as f:
        def save(item):
            print(json.dumps(item, separators=(',', ':')), file=f, flush=True)
        save(dict(freeze_sha256=rtl.digest(FROZEN)))
        for name, (_, case, ref) in data.items():
            unit = [m.route(r, case, 1, False) for r in (native, router)]
            save(dict(name=name, unit=unit))
            require(all(m.base.graph.normalized(x[k]) == ref[k] for x in unit for k in m.UNIT),
                    'unit '+name)
        m.base.lower(m.base.SRC)
        for job in plan['jobs']:
            _, n, b, _, _ = job
            path, case, _ = data[b if n == ADDER else n]
            row = compile_job(job, path, case, router, plan['inherited'], Path(tmp)/'expanded.qasm')
            save(dict(job=job, row=row))
            print(*job, row.get('error', row.get('timeline', {}).get('time_step')),
                  row.get('timing', {}).get('compile_wall_s'), flush=True)


if __name__ == '__main__':
    if sys.argv[1:] == ['freeze']:
        m.write(FROZEN, binary(design()))
    else:
        run(Path(sys.argv[1]))
