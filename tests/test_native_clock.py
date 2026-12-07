"""Software clock contracts; toy plans are not public research workloads."""
from copy import deepcopy
import pytest
from native_clock import estimate


def example():
    profile=dict(id='native_hfirst_emitted_clock_v1',primitive_emitted_moments=dict(h=70,cx=63,x=0,barrier=0,measure=21))
    ops=[dict(id=0,name='h',qubits=[0],predecessors=[]),dict(id=1,name='h',qubits=[1],predecessors=[]),
         dict(id=2,name='cx',qubits=[0,1],predecessors=[0,1]),dict(id=3,name='measure',qubits=[0],predecessors=[2]),
         dict(id=4,name='measure',qubits=[1],predecessors=[2])]
    plan=dict(mode='native_orientation_exact_xy_v1',spacing=3,layers=[
        dict(kind='h',operation_ids=[0,1],orientation_before=[0,0],orientation_after=[1,1]),
        dict(kind='cx',operation_ids=[2],orientation_before=[1,1],orientation_after=[1,1]),
        dict(kind='virtual_or_readout',operation_ids=[3,4],orientation_before=[1,1],orientation_after=[1,1])])
    routes={'2':dict(source_id=2,qubits=[0,1],reserved_xy=[[0,0],[1,0],[2,0],[3,0],[3,1],[3,2],[3,3]])}
    return dict(operations=ops,logical_qubits=2),plan,routes,profile


def test_parallel_hand_derived_clock_and_full_lifetime():
    p,plan,routes,profile=example();r=estimate(p,plan,routes,profile)
    assert r['metrics']['predicted_emitted_moments']==154 and r['metrics']['predicted_stim_ticks']==153
    assert r['source_DAG_bound']['emitted_moments']==154 and r['source_DAG_bound']['gap']==0
    assert r['metrics']['data_patch_moments']==308 and r['metrics']['protected_idle_patch_moments']==0
    assert r['full_gate_ancilla_face_moments']==315


def test_identical_gate_counts_different_layer_clocks_keep_parallel_control():
    p,plan,routes,profile=example();old=deepcopy(plan['layers'][0]);old['operation_ids']=[0];old['orientation_after']=[1,0]
    second=deepcopy(plan['layers'][0]);second.update(operation_ids=[1],orientation_before=[1,0])
    plan['layers'][:1]=[old,second];r=estimate(p,plan,routes,profile)
    assert r['metrics']['predicted_emitted_moments']==224 and r['source_DAG_bound']['gap']==70
    assert sum(x['protected_idle_moments'] for x in r['data_lifetimes'])==140


@pytest.mark.parametrize('bad',['gate','missing','duplicate','state','dependency','profile'])
def test_invalid_full_source_and_model_are_rejected(bad):
    p,plan,routes,profile=example()
    if bad=='gate':p['operations'][0]['name']='t'
    elif bad=='missing':routes={}
    elif bad=='duplicate':plan['layers'][0]['operation_ids']=[0,0]
    elif bad=='state':plan['layers'][1]['orientation_before']=[0,0]
    elif bad=='dependency':p['operations'][0]['predecessors']=[4]
    else:profile['id']='unqualified_conversion_to_QEC_cycles'
    with pytest.raises(ValueError):estimate(p,plan,routes,profile)
