from itertools import product
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from target import ARMS, PREV, o, policies, select
from verify_target import audit, allocate, prior


def test_fixed_count_all_small_states():
    # completed, zero-duration H, mid-CX, newly launched
    choices = [(0, 2), (2, 2), (1, 3), (2, 4)]
    for times in product(choices, repeat=4):
        parents = dict(zip([9, 1, 5, 2], times))
        for stock in range(6):
            ids, old = select('batch', 2, parents, stock)
            members, new = select('new_first', 2, parents, stock)
            assert (ids, old) == o.select('batch', 2, parents, stock)
            assert ids == members and len(old) == len(new)
            assert new == sorted(ids, key=lambda i: parents[i] != (2, 4))[:len(old)]


def test_keep_old_shortfall_and_zero_cost_h():
    starts = {9: (2, 2), 1: (0, 2), 4: (2, 4)}
    assert select('new_first', 2, starts, 0) == ([9, 1, 4], [4, 9, 1])
    assert select('new_first', 2, starts, 2) == ([9, 1, 4], [4])
    assert select('new_first', 2, starts, 3) == ([9, 1, 4], [])


@pytest.mark.parametrize('arm', ARMS)
def test_never_release_midway_or_before_start(arm):
    assert select(arm, 2, {0: (1, 3), 1: (2, 4)}, 0) == ([], [])
    with pytest.raises(ValueError, match='unlaunched'):
        select(arm, 2, {0: (3, 5)}, 0)


def test_closest_site_and_stable_ties():
    assert allocate([1, 2], {1: 4, 2: 5}, {7, 5, 3}, 3) == [3, 5]


def test_profiles_and_hook_restoration():
    assert Path(prior.__file__).resolve() == PREV / 'check.py'
    before = o.select
    params = [0, o.ADDER, 'grid', 'uniform']
    base = o.profile(params + ['batch'])
    with policies():
        b = o.profile(params + ['new_first'])
        assert o.select is select and o.profile(params + ['batch']) == base
        assert {k for k in b if b[k] != base[k]} == {'id', 'issue'}
    assert o.select is before and 'new_first' not in o.POLICIES


def test_missing_and_misdirected_orders():
    case = dict(architecture=dict(width=3, magic_states=[0, 2]), mapping=[(0, 1)],
                program=dict(routed_source_ids=[0, 1]))
    src = [dict(name='cx', start=0, end=2),
           dict(name='t', qubits=[0], predecessors=[0], start=11)]
    row = dict(timeline=dict(complete_source_events=src,
                             events=[dict(action='t', start=11, magic_factory=0)]),
               supply=[])
    with pytest.raises(ValueError, match='issue count'):
        audit(row, 'batch', case)
    row['supply'].append(dict(time=0, requested=[1], factory=2, trigger='cx_launch'))
    with pytest.raises(ValueError, match='port choice'):
        audit(row, 'new_first', case)
    row['supply'][0]['factory'] = 0
    assert audit(row, 'new_first', case)['early'] == 1
    row['timeline']['events'][0]['start'] = 10
    with pytest.raises(ValueError, match='missing valid'):
        audit(row, 'batch', case)
