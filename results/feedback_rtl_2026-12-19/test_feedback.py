from dataclasses import replace
import json
import lzma
import pytest

from replay import HERE, Slot, assign, extract, packs, simulate, vectors


A = Slot(9, 2, True, 0, 0, 38)
B = Slot(10, 1, False, 0, 0, 40)
FAULT = 1 << 220


def test_all_signs_hold_reuse_and_frame_at_horizon():
    # Lane 0 receives B at the very boundary where the previous frame exits.
    waiting = replace(A, grant=3)
    other = replace(B, ready=4, grant=4)
    bindings, width, time = assign([other, waiting])
    assert (width, time) == (1, 0)
    simulate(list(packs(bindings, 5)))


@pytest.mark.parametrize('first,second', [
    (A.authorize(), 0),                                    # unavailable
    (A.receive(3) | B.authorize(), 0),                      # wrong tag
    (A.receive(0), B.receive(1)),                           # overwrite
    (A.receive(2) | (A.receive(3) << 43), 0),              # two users of same wire
    (A.receive(0) | A.authorize() |
     ((B.receive(3) | replace(B, helper=A.helper).authorize()) << 43), 0),
])
def test_fail_stop_and_reset(first, second):
    valid = vectors([(0, A)], 1, [3])
    if second:
        bad = ([first, second, 0], [0, FAULT | (1 << 43), FAULT])
    else:
        bad = ([first, 0], [FAULT, FAULT])
    simulate([bad, valid])


def test_replay_detects_missing_command_and_swapped_polarity():
    for changed in (0, replace(A, dagger=False).receive(3) | A.authorize()):
        req, expected = vectors([(0, A)], 1, [3])
        req[0] = changed
        with pytest.raises(ValueError, match='RTL'):
            simulate([(req, expected)])


def test_no_truncation_or_synthetic_queue():
    with pytest.raises(ValueError, match='insufficient'):
        assign([replace(A, wire=i, sid=i, helper=i+20) for i in range(6)])


@pytest.mark.parametrize('field', ['guard', 'otherwise', 'parent'])
def test_reject_corrupt_control(field):
    with lzma.open(HERE.parent / 'joint_transfer_2026-12-18/raw.jsonl.xz', 'rt') as stream:
        for _ in range(4):
            next(stream)
        t = json.loads(next(stream))['row']['timeline']
    assert len(extract(t)) == 14
    next(e for e in t['events'] if e['owner'].startswith('correction:'))[field] = None
    with pytest.raises(ValueError, match='slot binding'):
        extract(t)
