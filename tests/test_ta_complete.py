"""Full signed-channel/readout checks for the native TA public-source adapter."""
from copy import deepcopy
import importlib.util
from pathlib import Path

import pytest


spec = importlib.util.spec_from_file_location('ta_complete_reader', Path(__file__).resolve().parents[1] / 'results/ta_complete_2026-12-09/run.py')
reader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reader)


def fixture():
    ops = [dict(id=0, name='h', qubits=[0], clbits=[], predecessors=[]),
           dict(id=1, name='sdg', qubits=[0], clbits=[], predecessors=[0]),
           dict(id=2, name='cx', qubits=[0, 1], clbits=[], predecessors=[1]),
           dict(id=3, name='measure', qubits=[0], clbits=[1], predecessors=[2]),
           dict(id=4, name='measure', qubits=[1], clbits=[0], predecessors=[2])]
    events = [dict(action=o['name'], source_id=o['id'], start=i, clbits=o['clbits']) for i, o in enumerate(ops)]
    return dict(logical_qubits=2, operations=ops), dict(events=events)


def test_signed_sdg_and_complete_classical_map():
    p, t = fixture()
    c = reader.logical_certificate(p, t)
    assert c['signed_generators_checked'] == 4
    assert [(m['clbit'], m['qubit']) for m in c['output_map']] == [(0, 1), (1, 0)]
    probs = {r['bits_c0_first']: (r['numerator'], r['denominator']) for r in c['exact_output_probabilities']}
    assert probs == {'00': (1, 2), '10': (0, 1), '01': (0, 1), '11': (1, 2)}
    assert c['physical_ideal_sha256'] is None and c['new_shots'] == 0


def test_missing_sdg_or_replacing_it_by_s_rejected():
    p, t = fixture()
    missing = deepcopy(t)
    missing['events'].pop(1)
    with pytest.raises(ValueError, match='coverage'):
        reader.logical_certificate(p, missing)
    changed = deepcopy(t)
    changed['events'][1]['action'] = 's'
    with pytest.raises(ValueError, match='substituted'):
        reader.logical_certificate(p, changed)


def test_exact_signed_channel_detects_illegal_reordering():
    p, t = fixture()
    t['events'][0]['start'] = 1
    t['events'][1]['start'] = 0
    with pytest.raises(ValueError, match='Signed'):
        reader.logical_certificate(p, t)


def test_zero_basis_probability_not_enough_for_channel():
    p, t = fixture()
    # Replacing Sdg by S can preserve computational output probabilities, but
    # the channel signs differ; source-action substitution is rejected first.
    bad = deepcopy(p)
    bad['operations'][1]['name'] = 's'
    t['events'][1]['action'] = 's'
    expected = reader.logical_certificate(p, fixture()[1])
    altered = reader.logical_certificate(bad, t)
    assert expected['exact_output_probabilities'] == altered['exact_output_probabilities']
    assert expected['signed_generators'] != altered['signed_generators']


def test_weighted_dag_bound_has_no_false_serial_barrier():
    p, _ = fixture()
    p['operations'].insert(0, dict(id=5, name='sdg', qubits=[2], clbits=[], predecessors=[]))
    result = reader.weighted_bound(p)
    assert result['time_step'] == 3  # Sdg1 + CX2, independent Sdg overlaps.


def test_cannot_qualify_t_as_clifford_or_drop_output():
    p, t = fixture()
    p['operations'][1]['name'] = 't'
    with pytest.raises(ValueError, match='does not support'):
        reader.logical_certificate(p, t)
    p, t = fixture()
    p['operations'][4]['clbits'] = [1]
    t['events'][4]['clbits'] = [1]
    with pytest.raises(ValueError, match='all original outputs'):
        reader.logical_certificate(p, t)
