"""Independent replay's predicate adapter,checked against Stim on small circuits."""
import importlib.util
from pathlib import Path
import pytest
import stim

path=Path('results/native_graphstate_2026-12-07/verify_exact.py')
spec=importlib.util.spec_from_file_location('graphstate_exact_replay',path)
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)


@pytest.mark.parametrize('body,records',[
    ('R 0\nM 0',[0]),('R 0\nX 0\nM 0',[0]),('R 0\nH 0\nM 0',[0]),
    ('R 0 1\nH 0\nCX 0 1\nM 0 1',[0,1]),
    ('R 0 1\nH 0\nS 0\nCX 0 1\nM 0 1',[0,1]),
    ('R 0\nH 0\nM 0\nX 0\nM 0',[0,1]),
    ('R 0 1\nH 0\nCX 0 1\nM 0 1',[0])])
def test_exact_measurement_predicate_matches_independent_stim_baseline(body,records):
    c=stim.Circuit(body);flows=[stim.Flow(measurements=records)]
    assert module.ExactFlowCircuit(c).has_all_flows(flows,unsigned=False)==c.has_all_flows(flows,unsigned=False)


def test_exact_adapter_refuses_unhandled_quantum_or_unsigned_flow():
    c=module.ExactFlowCircuit(stim.Circuit('R 0\nM 0'))
    with pytest.raises(ValueError,match='Measurement-only'):c.has_all_flows([stim.Flow('Z -> Z')])
    with pytest.raises(ValueError,match='Signed exact'):c.has_all_flows([],unsigned=True)
