from types import SimpleNamespace as NS
import pytest
from common_ppm_contract import permute_joint_program,lifetime_ledger,native_route_meter


def program():
    return NS(num_data=3,gadgets=[],ops=[NS(kind='mpp',targets={0:'Z',1:'Z'}),
        NS(kind='mpp',targets={0:'Z',2:'Z'})],
        out_bits=[NS(rec=0,flip=1,gadgets=[]),NS(rec=1,flip=0,gadgets=[])])


def test_permutation_preserves_original_signed_classical_outputs():
    p=program();o,trace=permute_joint_program(p,[1,0],[1,0])
    assert trace==[0,1] and [b.rec for b in o.out_bits]==[0,1]
    assert [b.flip for b in o.out_bits]==[0,1]
    for a in (0,1):
        for b in (0,1):
            before=[None,None];after=[None,None]
            for i,j in enumerate([1,0]):before[j]=[a,b][i]^p.out_bits[i].flip
            for i,j in enumerate(trace):after[j]=[b,a][i]^o.out_bits[i].flip
            assert before==after
    assert p.out_bits[0].flip==1 and p.ops[0].targets=={0:'Z',1:'Z'}


@pytest.mark.parametrize('perm',[[0,0],[0],[0,2]])
def test_incomplete_or_nonbijective_orders_fail(perm):
    with pytest.raises(ValueError,match='bijective'):permute_joint_program(program(),[0,1],perm)


def test_unsupported_measurement_is_not_silently_removed():
    p=program();p.ops[1].targets[2]='X'
    with pytest.raises(ValueError,match='joint Z'):permute_joint_program(p,[0,1],[1,0])


def test_full_lifetimes_keep_early_and_late_idle_on_both_orders():
    p=program();a=lifetime_ledger(p);q,_=permute_joint_program(p,[0,1],[1,0]);b=lifetime_ledger(q)
    assert a['total_lifetime_patch_layers']==b['total_lifetime_patch_layers']==6
    assert a['protected_idle_patch_layers']==b['protected_idle_patch_layers']==2
    assert a['patches'][1]['protected_idle_segments']==[[1,2]]
    assert b['patches'][1]['protected_idle_segments']==[[0,1]]
    assert all(r['lifetime']==[0,1] for r in a['patches']+b['patches'])


def test_native_meter_restores_callback_after_failure():
    class Router:
        def _route_result(self):raise RuntimeError('deliberate')
    original=Router._route_result
    with pytest.raises(RuntimeError,match='deliberate'):
        with native_route_meter(Router) as stats:Router()._route_result()
    assert Router._route_result is original and stats['route_requests']==1
