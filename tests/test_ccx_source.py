import importlib.util
from pathlib import Path
from copy import deepcopy
import numpy as np
import pytest
from qiskit import qasm2,QuantumCircuit
from qiskit.quantum_info import Operator
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('ccx_source',ROOT/'results/ta_ccx_2026-12-13/lowering.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
HEADER='OPENQASM 2.0; include "qelib1.inc"; qreg q[3]; creg c[3]; '


@pytest.mark.parametrize('args',[(0,1,2),(2,0,1),(1,2,0)])
def test_ccx_exact_arbitrary_input_channel_and_atomic_barriers(args):
    text=HEADER+'ccx '+','.join('q['+str(q)+']' for q in args)+'; measure q -> c;'
    expanded,meta=m.lower_text(text)
    a=qasm2.loads(text);b=qasm2.loads(expanded)
    assert np.max(np.abs(Operator(a.remove_final_measurements(inplace=False)).data-Operator(b.remove_final_measurements(inplace=False)).data))<1e-12
    assert meta['original_counts']=={'ccx':1,'measure':3}
    assert meta['lowered_counts']=={'cx':6,'t':4,'tdg':3,'h':2,'barrier':2,'measure':3}
    row=meta['source_map'][0];assert row['lowered_ids']==list(range(17))
    assert b.data[0].operation.name==b.data[16].operation.name=='barrier'
    assert [b.find_bit(q).index for q in b.data[0].qubits]==list(args)
    assert sorted(i for r in meta['source_map'] for i in r['lowered_ids'])==list(range(20))


@pytest.mark.parametrize('extra',['rx(0.2) q[0];','reset q[0];','if(c==1) x q[0];'])
def test_unimplemented_gates_are_not_silently_dropped(extra):
    with pytest.raises(ValueError):m.lower_text(HEADER+'ccx q[0],q[1],q[2]; '+extra+' measure q -> c;')


def test_missing_outputs_mid_measurement_and_non_ccx_sources_rejected():
    for body in ['ccx q[0],q[1],q[2]; measure q[0] -> c[0];',
                 'measure q[0] -> c[0]; ccx q[0],q[1],q[2]; measure q[1] -> c[1]; measure q[2] -> c[2];',
                 'cx q[0],q[1]; measure q -> c;']:
        with pytest.raises(ValueError):m.lower_text(HEADER+body)


def test_all_declared_wires_and_permuted_classical_outputs_preserved():
    text=HEADER.replace('q[3]','q[4]').replace('c[3]','c[4]')+'ccx q[0],q[1],q[2]; measure q[0] -> c[3]; measure q[1] -> c[2]; measure q[2] -> c[1]; measure q[3] -> c[0];'
    expanded,meta=m.lower_text(text)
    assert meta['declared_qubits']==4
    assert [r['qubit'] for r in meta['readout_map']]==[3,2,1,0]
    assert qasm2.loads(expanded).num_qubits==4


def test_full_qualification_keeps_transport_owner_without_duplicate_logical_t(tmp_path):
    from run_public_audit import inspect_qasm
    text=HEADER+'ccx q[0],q[1],q[2]; measure q -> c;'
    expanded,meta=m.lower_text(text)
    source=tmp_path/'source.qasm';source.write_text(text)
    lowered=tmp_path/'lowered.qasm';lowered.write_text(expanded)
    program=inspect_qasm(lowered);events=[];clock=0
    for op in program['operations']:
        if op['name'] in {'t','tdg'}:
            events.append(dict(action='move',source_id=op['id'],start=clock,end=clock+1,magic_factory=20));clock+=1
        duration=2 if op['name']=='cx' else 1 if op['name'] in {'t','tdg'} else 0
        events.append(dict(action=op['name'],source_id=op['id'],start=clock,end=clock+duration,clbits=op['clbits']));clock+=duration
    timeline=dict(events=events,data_lifetimes=[dict(qubit=q) for q in range(3)])
    result,_=m.logical_certificate(source,lowered,program,timeline,meta)
    assert result['lowered_operations']==20 and len(result['full_output_povm_effects'])==8
    assert result['scheduled_operator_error']<1e-12
    missing=deepcopy(timeline);missing['events']=[e for e in events if e['source_id']!=3]
    with pytest.raises(ValueError,match='Missing source event'):m.logical_certificate(source,lowered,program,missing,meta)
    wrong=deepcopy(timeline);next(e for e in wrong['events'] if e['action']=='t')['action']='tdg'
    with pytest.raises(ValueError,match='substituted'):m.logical_certificate(source,lowered,program,wrong,meta)
