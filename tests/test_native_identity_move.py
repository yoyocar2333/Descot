from copy import deepcopy
import json
from pathlib import Path

import pytest
import stim

from native_identity_move import (transfer_piece, graph_transfer, boundary_signatures,
                                  boundary_validator, transfer_timeline)
import native_port_validation

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "results/native_port_state_2026-12-02/artifacts"


def inputs():
    case = json.loads((RAW / "input.json").read_text())
    return case, json.loads((RAW / "plan.json").read_text()), json.loads((RAW / "routes.json").read_text())


@pytest.mark.parametrize("orientation,destination", [(0, [1, 0]), (1, [0, 1])])
def test_compatible_identity_transfer_preserves_both_generators(orientation, destination):
    graph, record = transfer_piece([[0, 0]], [orientation], (3, 3), move_qubit=0)
    assert record["identity_generators"] == ["XX", "ZZ"]
    assert record["output_xy"] == [destination]
    assert record["orientation_before"] == record["orientation_after"]
    assert not any(pipe.kind.has_hadamard for pipe in graph.pipes)


def test_transfer_refuses_data_collision_and_board_violation():
    with pytest.raises(ValueError, match="live data"):
        transfer_piece([[0, 0], [0, 1]], [1, 0], (3, 3), move_qubit=0)
    with pytest.raises(ValueError, match="board"):
        transfer_piece([[0, 0]], [1], (1, 1), move_qubit=0)


@pytest.mark.parametrize("move_qubit,expected", [(None, [0, 0]), (0, [0, 1])])
def test_complete_source_and_all_other_live_positions_are_retained(move_qubit, expected):
    case, plan, routes = inputs()
    graph, ports, meta = graph_transfer(case["program"], plan, routes, case["architecture"], "zzzz", "zzzz", move_qubit=move_qubit)
    assert len(meta["instruction_trace"]) == 32 and len(meta["terminal_readout"]) == 4
    assert meta["output_block_xy"][0] == expected
    assert meta["input_block_xy"][1:] == meta["output_block_xy"][1:]
    assert meta["output_z"] == 30 and meta["source_output_z"] == 27
    assert len(meta["compiler_transfer"]["identity_generators"]) == 8
    assert sum(p.kind.has_hadamard for p in graph.pipes) == 20
    assert len(ports) == 8


def test_incompatible_full_source_is_rejected_before_lowering():
    case, plan, routes = inputs()
    case = deepcopy(case); case["program"]["operation_counts"]["t"] = 1
    with pytest.raises(ValueError, match="retained"):
        graph_transfer(case["program"], plan, routes, case["architecture"], "zzzz", "zzzz", move_qubit=0)


def test_position_dependent_input_and_final_fault_boundaries():
    # Small validator-only SWAP fixture. This is not the research transfer gadget.
    circuit = stim.Circuit("""
        QUBIT_COORDS(1, 1) 0
        QUBIT_COORDS(1, 9) 1
        R 0 1
        TICK
        CX 0 1 1 0 0 1
        M 1
    """)
    meta = dict(logical_qubits=1, distance=1, input_block_xy=[[0, 0]], output_block_xy=[[0, 1]],
                input_bases="z", output_bases="z")
    assert boundary_signatures(circuit, meta) == [3]  # Both input sign and final fault.
    with pytest.raises(ValueError, match="unique physical boundary"):
        boundary_signatures(circuit, {**meta, "output_block_xy": [[0, 0]]})


def test_destination_ancilla_measurement_is_not_a_logical_output():
    # Reused XY was an ancilla before a SWAP into its final data role.
    circuit = stim.Circuit("""
        QUBIT_COORDS(1, 1) 0
        QUBIT_COORDS(1, 9) 1
        R 0 1
        TICK
        M 1
        R 1
        CX 0 1 1 0 0 1
        TICK
        M 1
    """)
    meta = dict(logical_qubits=1, distance=1, input_block_xy=[[0, 0]], output_block_xy=[[0, 1]],
                input_bases="z", output_bases="z")
    assert boundary_signatures(circuit, meta) == [0, 3]


def test_boundary_hook_restores_after_exception():
    original = native_port_validation.signatures
    with pytest.raises(RuntimeError):
        with boundary_validator():
            assert native_port_validation.signatures is boundary_signatures
            raise RuntimeError("deliberate")
    assert native_port_validation.signatures is original


def test_position_ledger_keeps_full_lifetimes_and_source_readout_dependencies():
    # Synthetic clocks only, to test ledger geometry separately from compilation.
    case, plan, routes = inputs()
    graph, _, meta = graph_transfer(case["program"], plan, routes, case["architecture"], "zzzz", "zzzz", move_qubit=0)
    chunks = {z: [stim.Circuit("I 0")] for z in range(31)}
    full = stim.Circuit()
    for z in chunks:
        if z: full.append("TICK")
        full += chunks[z][0]
    timeline = transfer_timeline(case["program"], plan, graph, meta, full, chunks)
    assert len(timeline["source_events"]) == 32
    assert all(d["end_moment"] == 31 for d in timeline["data_lifetimes"])
    q0 = timeline["data_lifetimes"][0]["trajectory"]
    assert q0[-1] == [0, 1, 30] and q0[0] == [0, 0, 0]
    assert all(e["start_block_z"] == 30 for e in timeline["source_events"] if e["name"] == "measure")
    assert timeline["compiler_events"][0]["source_ids"] == []
