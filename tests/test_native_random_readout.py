from copy import deepcopy
from fractions import Fraction
import pytest
import stim
from native_random_readout import (measurement_constraints,expectation,qualify_distribution,
    load_complete,qualification_cases,original_output_rows)


@pytest.mark.parametrize('tableau',list(stim.Tableau.iter_all(1)))
def test_exact_flow_elimination_matches_independent_tableau_expectation(tableau):
    unitary=tableau.to_circuit();c=stim.Circuit('R 0');c+=unitary;c.append('M',[0])
    constraints,_=measurement_constraints(c)
    sim=stim.TableauSimulator();sim.do(unitary)
    assert expectation(1,constraints)==sim.peek_z(0)


def program(names,n):
    ops=[dict(id=i,name=name,qubits=qs,clbits=[],params=[],predecessors=[] if not i else [i-1]) for i,(name,qs) in enumerate(names)]
    return dict(logical_qubits=n,operations=ops,terminal_readout=[dict(qubit=q,classical_bit=q) for q in range(n)])


def metadata(n,flows):
    return dict(logical_qubits=n,distance=1,logical_block_xy=[[0,q] for q in range(n)],
                input_bases='z'*n,output_bases='z'*n,external_flows=flows,frame_x=[0]*n,frame_z=[0]*n)


def test_no_correlations_does_not_erase_random_original_bit():
    c=stim.Circuit('QUBIT_COORDS(1,1) 0\nR 0\nTICK\nH 0\nTICK\nM 0')
    r=qualify_distribution(c,metadata(1,[]),program([('h',[0])],1))
    assert r['independent_original_output_bits']==1 and r['intrinsic_random_bits']==1
    assert r['all_original_output_characters']==[1,0]
    assert [Fraction(x['probability']) for x in r['zero_input_joint_distribution']]==[Fraction(1,2),Fraction(1,2)]


def bell(branch=False):
    c=stim.Circuit('QUBIT_COORDS(1,1) 0\nQUBIT_COORDS(1,9) 1\nR 0 1 2\nTICK\nH 0\nCX 0 1')
    if branch:c+=stim.Circuit('H 2\nCX 2 0')
    c+=stim.Circuit('TICK\nM 0 1 2')
    c.append('OBSERVABLE_INCLUDE',[stim.target_rec(-3),stim.target_rec(-2)]+([stim.target_rec(-1)] if branch else []),0)
    return c


@pytest.mark.parametrize('branch',[False,True])
def test_complete_correlated_distribution_and_measurement_byproduct(branch):
    r=qualify_distribution(bell(branch),metadata(2,['IZZZ']),program([('h',[0]),('cx',[0,1])],2))
    assert r['readout']['correlation_rank']==1 and r['independent_original_output_bits']==2
    assert r['intrinsic_random_bits']==1 and r['total_exact_character_checks']==16
    assert [x['classical_bits'] for x in r['zero_input_joint_distribution']]==[[0,0],[1,1]]


def test_wrong_source_gate_or_missing_original_output_rejected():
    with pytest.raises(ValueError,match='joint distribution'):
        qualify_distribution(bell(),metadata(2,['IZZZ']),program([('h',[0])],2))
    p=program([('h',[0]),('cx',[0,1])],2);p['terminal_readout'].pop()
    with pytest.raises(ValueError,match='Incomplete source'):
        qualify_distribution(bell(),metadata(2,['IZZZ']),p)


def test_original_virtual_x_frame_and_signs_are_preserved():
    c=stim.Circuit('QUBIT_COORDS(1,1) 0\nR 0\nTICK\nTICK\nM 0\nOBSERVABLE_INCLUDE(0) rec[-1]')
    p=program([('x',[0])],1);m=metadata(1,['ZZ']);m['frame_x']=[1]
    r=qualify_distribution(c,m,p)
    assert r['zero_input_joint_distribution']==[dict(classical_bits=[1],probability='1')]
    with pytest.raises(ValueError,match='joint distribution'):qualify_distribution(c,metadata(1,['ZZ']),p)


def test_noisy_or_classically_controlled_circuit_is_not_ideal_qualified():
    for c in [stim.Circuit('R 0\nX_ERROR(0.01) 0\nM 0'),stim.Circuit('R 0\nM(0.001) 0'),stim.Circuit('R 0\nM 0\nCX rec[-1] 0')]:
        with pytest.raises(ValueError,match='nois|noise|feedback'):measurement_constraints(c)


def test_complete_public_lpn_keeps_reverse_cx_and_all_ten_generators():
    p=load_complete('benchmarks/public_2026-12-06/qasmbench/lpn_n5.qasm')
    assert p['operation_counts']=={'h':9,'cx':2,'measure':5}
    assert p['routing_gates']==[[3,2],[0,2]] and p['logical_qubits']==5
    cases=qualification_cases(p)
    assert len(cases)==7 and sorted(t['id'] for c in cases for t in c['targets'])==[f'X{q}' for q in range(5)]+[f'Z{q}' for q in range(5)]


@pytest.mark.parametrize('gates',[
    'H 0\nCX 0 1','H 0\nS 0\nCX 0 1','H 0 1\nS 1\nCX 1 0\nH 0',
    'H 0\nCX 0 1\nS 0 1\nH 0 1','X 0\nH 1\nS 1\nCX 1 0\nH 1',
    'H 0 1\nS 0\nCX 0 1\nS_DAG 1\nH 0','Y 1\nH 0\nCX 0 1',
    'H 0\nS 0\nCX 0 1\nH 1\nCX 1 0\nS 1'])
def test_signed_entangled_choi_elimination_matches_independent_quantum_tableau(gates):
    u=stim.Circuit(gates);c=stim.Circuit('R 0 1');c+=u;c.append('M',[0,1])
    constraints,_=measurement_constraints(c);sim=stim.TableauSimulator();sim.set_num_qubits(2);sim.do(u)
    for mask in range(4):
        p=stim.PauliString(2)
        for q in range(2):
            if mask>>q&1:p[q]=3
        assert expectation(mask,constraints)==sim.peek_observable_expectation(p)


@pytest.mark.parametrize('body,values',[
    ('R 0\nH 0\nM 0\nH 0\nM 0',[1,0,0,0]),
    ('R 0\nH 0\nM 0\nR 0\nX 0\nM 0',[1,0,-1,0])])
def test_measurement_record_history_survives_reset_or_new_random_measurement(body,values):
    c=stim.Circuit(body);constraints,_=measurement_constraints(c)
    assert [expectation(i,constraints) for i in range(4)]==values
