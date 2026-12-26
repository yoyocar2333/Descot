"""Change only the target order of strict CX batches in the 12/26 driver."""
from contextlib import contextmanager
from pathlib import Path
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
PREV = HERE.parent / 'online_issue_2026-12-26'
sys.path.insert(0, str(PREV))
import start as launcher
from start import o
from online import binary, require, rtl, sha, m

PIN = HERE / 'freeze.json'
WORK = o.a.UP.parent / 'wisq-port-target-20261227'
BASE = 'a37a108412874016179fdf773bc56673184a059c'
ARMS = ('batch', 'new_first')
RULE = ('Strict batch trigger, membership, shortfall and nearest-port rule unchanged. '
        'Target children of just-started CX first, then all others, stable within groups.')
original_select = o.select


def select(policy, now, starts, stock):
    """Preserve the members even in the graph. Only permute which ones guide siting."""
    require(policy in ARMS, 'unexpected policy')
    ids, targets = original_select('batch', now, starts, stock)
    if policy == 'batch' or not targets:
        return ids, targets
    new = {i for i, (start, end) in starts.items() if start == now < end}
    order = sorted(ids, key=lambda i: i not in new)
    return ids, order[:len(targets)]


@contextmanager
def policies():
    with patch.dict(o.POLICIES, new_first=RULE), patch.object(o, 'select', select):
        yield


def design():
    require(binary(launcher.contract()) == launcher.PIN.read_bytes(), 'parent launcher')
    old = m.read(o.FREEZE)
    previous = m.read(PREV / 'summary.json')
    require(previous['raw_sha256'] == rtl.digest(PREV / 'raw.jsonl.xz') and
            previous['freeze_sha256'] == rtl.digest(o.FREEZE), 'reference')
    settings = [j[:-1] for j in old['jobs'] if j[-1] == 'batch']
    require(len(set(map(tuple, settings))) == len(settings) == 14, 'panel')
    jobs = [[*setting, arm] for i, setting in enumerate(settings)
            for arm in (ARMS[::-1] if i % 2 else ARMS)]
    files = [HERE / name for name in ('target.py', 'verify_target.py', 'test_target.py')]
    files += [PREV / name for name in ('freeze.json', 'summary.json', 'raw.jsonl.xz',
                                       'start.json', 'start.py', 'explain.py')]
    with policies():
        profiles = [sha(binary(o.profile(j))) for j in jobs]
    return dict(base=BASE, files={str(f.relative_to(m.ROOT)): rtl.digest(f) for f in files},
                inherited=old['inherited'], budgets=old['budgets'], fixed=old['fixed'],
                jobs=jobs, axes=old['axes'], profile_sha256=profiles,
                policies={'batch': old['policies']['batch'], 'new_first': RULE},
                primary='Joint makespan new_first vs batch per setting, by feedback. W/T/L or '
                        'incomplete. Three small sources and one adder family. No pooled gains.',
                controls='Original/off vs five unit references. Require all completed batch trials, '
                         'paths and actions identical to 12/26. Keep archived uncapped demand, '
                         'overlap and fresh. Compare new_first to fresh by complete physical-site '
                         'order trace, operations and trials, excluding policy annotations.',
                validation='Independently reconstruct BOTH choices at EVERY observed CX-parent '
                           'launch including zero orders. Same eligibility, count and ports '
                           'available per state, downstream states may diverge. No score change.',
                adoption='Do not promote with any regression, only shorter routes, or no '
                         'reduction in makespan. Development only even with uniform gains.',
                stop=old['stop'], information=old['information'], scope=old['scope'],
                new_shots=0, held_out=0, mu=0)


def run(dest):
    plan = design()
    require(binary(plan) == PIN.read_bytes(), 'freeze')
    # Keep the original unit/off gate, warm-up, counters and full CPU enforcement.
    # Install the verified manifest only for this serial run. No archived path is
    # provided to select(). Restore the parent globals even on a rejected compile.
    with policies(), patch.object(o.prior, 'fix', o.h.prior.fix, create=True), \
            patch.multiple(o, WORK=WORK, FREEZE=PIN, design=lambda: plan), \
            patch.object(m.base, 'WORK', WORK):
        o.run(dest)


if __name__ == '__main__':
    if sys.argv[1:] == ['freeze']:
        m.write(PIN, binary(design()))
    elif len(sys.argv) == 2:
        run(Path(sys.argv[1]))
    else:
        raise SystemExit('target.py freeze | NEW_RAW_PATH')
