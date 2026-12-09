"""Keep geometry/distance certificates separate from non-Clifford semantics."""
import importlib.util
from pathlib import Path

import numpy as np
import pytest
import stim

spec = importlib.util.spec_from_file_location('peer_t_review', Path(__file__).resolve().parents[1] / 'reviews/peer_t_2026-12-09/check.py')
reader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reader)


def test_detectors_are_not_classical_feedback():
    circuit = stim.Circuit('R 0\nM 0\nDETECTOR rec[-1]\nOBSERVABLE_INCLUDE(0) rec[-1]')
    assert reader.inventory(circuit)['record_controlled_operations'] == []
    circuit += stim.Circuit('CX rec[-1] 1')
    assert len(reader.inventory(circuit)['record_controlled_operations']) == 1


def test_real_h_is_not_complex_phase_s():
    assert reader.inventory(stim.Circuit('H 0'))['complex_phase_unitary_names'] == []
    assert reader.inventory(stim.Circuit('S 0'))['complex_phase_unitary_names'] == ['S']


def test_reference_injection_requires_s_for_the_second_branch():
    r = reader.injection_reference()
    assert len(r['corrected_branch_state_checks']) == 12
    assert r['correction_sends_x_to_y'] and r['hadamard_sends_x_to_z']
    assert not r['hadamard_equals_s_up_to_global_phase']
    assert r['t_sends_x_to_nonpauli']
    assert np.allclose(r['magic_state_bloch_xyz'], [1 / np.sqrt(2), 1 / np.sqrt(2), 0])


@pytest.mark.parametrize('corrected,expected_h', [(False, 0), (True, 1)])
def test_unchanged_peer_graph_has_no_magic_or_branch_contract(corrected, expected_h):
    graph = reader.peer_module().build_t_gate_injection_graph(corrected)
    r = reader.graph_inventory(graph)
    assert r['num_ports'] == 0 and not r['conditional_cubes']
    assert r['hadamard_pipes'] == expected_h
    assert set(r['zx_phases_pi_units']) == {'0'}
