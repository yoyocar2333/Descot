import pytest
import stim

from native_fault_distance import certify, forward_signature, local_faults, read_circuit


REPETITION_READOUT = """
R 0 1 2
TICK
M 0 1 2
DETECTOR rec[-3] rec[-2]
DETECTOR rec[-2] rec[-1]
OBSERVABLE_INCLUDE(0) rec[-3]
"""


def split_fixture_measure_resets(circuit):
    """Explicit equivalent ideal M;R fixture, with the declared separate faults."""
    result = stim.Circuit()
    for instruction in circuit.flattened():
        if instruction.name in ("MR", "MRX"):
            basis = "X" if instruction.name == "MRX" else ""
            result.append("M" + basis, instruction.targets_copy())
            result.append("R" + basis, instruction.targets_copy())
        else:
            result.append(instruction)
    return result


def test_complete_single_and_pair_scan_finds_distance_three():
    result, catalog = certify(stim.Circuit(REPETITION_READOUT), crosscheck_ticks=[0])
    assert result["exact_distance_in_declared_fault_set"] == 3
    assert not result["weight1_undetected_logical"] and not result["weight2_undetected_logical"]
    assert len(result["witness_by_observable"]["0"]) == 3
    assert sum(row["multiplicity"] for row in catalog) == result["fault_channels"]


def test_replay_serialization_preserves_fault_coordinates_and_signed_masks():
    import json
    from run_native_fault_distance import binary
    result, _ = certify(stim.Circuit(REPETITION_READOUT))
    assert binary(result) == binary(json.loads(binary(result)))


def test_correlated_two_qubit_fault_has_one_location_not_two_paulis():
    circuit = stim.Circuit(REPETITION_READOUT.replace("TICK", "CX 0 1\nTICK"))
    result, _ = certify(circuit, crosscheck_ticks=[0])
    assert result["exact_distance_in_declared_fault_set"] == 2
    assert result["channels_by_kind"]["after_gate"] == 3 * 3 + 15


def test_unprotected_output_fails_with_single_local_fault():
    result, _ = certify(stim.Circuit("R 0\nM 0\nOBSERVABLE_INCLUDE(0) rec[-1]"))
    assert result["exact_distance_in_declared_fault_set"] == 1
    assert result["independent_forward_witness_checks"][0]["observable_flip_mask"] == 1


def test_reverse_masks_match_independent_forward_replay_for_every_fault():
    circuit = stim.Circuit("""
        R 0 1 2
        TICK
        CX 0 1
        H 2
        CZ 1 2
        TICK
        H 2
        CX 0 1
        M 0 1 2
        DETECTOR rec[-3]
        DETECTOR rec[-2]
        OBSERVABLE_INCLUDE(0) rec[-1]
    """)
    for fault, signature in local_faults(circuit, crosscheck_ticks=[0, 1]):
        assert forward_signature(circuit, [fault]) == signature


def test_actual_generated_memory_has_three_fault_witness():
    circuit = split_fixture_measure_resets(stim.Circuit.generated("surface_code:rotated_memory_z", distance=3, rounds=3))
    result, _ = certify(circuit, crosscheck_ticks=[0, 2, circuit.num_ticks - 1])
    assert result["exact_distance_in_declared_fault_set"] == 3


def test_lower_bound_is_not_fabricated_exact_distance_without_witness():
    circuit = split_fixture_measure_resets(stim.Circuit.generated("surface_code:rotated_memory_x", distance=5, rounds=3))
    result, _ = certify(circuit)
    assert result["lower_bound"] == 3
    assert result["upper_bound"] is None
    assert result["exact_distance_in_declared_fault_set"] is None


@pytest.mark.parametrize("source", ["R 0\nM(0.001) 0", "R 0\nM 0\nCX rec[-1] 1", "R 0\nT 0"])
def test_noise_feedback_and_unsupported_physical_gate_fail_closed(source):
    # Stim itself rejects T; the domain scanner rejects the other two forms.
    with pytest.raises(ValueError):
        read_circuit(stim.Circuit(source))


@pytest.mark.parametrize("source", ["R 0 1 2\nCX 0 1 1 2\nM 0 1 2", "R 0\nH 0 0\nM 0"])
def test_overlapping_bulk_targets_do_not_silently_shift_fault_locations(source):
    with pytest.raises(ValueError, match="Non-disjoint"):
        read_circuit(stim.Circuit(source))
