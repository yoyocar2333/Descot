import pytest

from online import select, profile, prior


def test_mixed_batch():
    parents = {0:(1,3), 3:(2,4), 7:(3,5), 9:(3,5)}
    assert select('batch',3,parents,2)==([],[])
    assert select('fresh',3,parents,2)==([7,9],[7,9])
    assert select('fresh',3,parents,3)==([7,9],[7])
    assert select('fresh',3,parents,4)==([7,9],[])


def test_same_boundary_h_and_old_deficit():
    parents = {4:(2,2), 6:(0,2), 8:(2,4)}
    assert select('batch',2,parents,2)==([4,6,8],[4])
    assert select('fresh',2,parents,0)==([8],[8])


@pytest.mark.parametrize('policy',['batch','fresh'])
def test_no_future(policy):
    with pytest.raises(ValueError,match='unlaunched'):
        select(policy,4,{0:(5,7)},0)


def test_controls():
    for d in (0,1):
        key = [d,'adder_n28','grid','uniform']
        assert profile(key+['demand'])==prior.profile(key+['demand'])
        ref = prior.profile(key+['overlap'])
        for mode in ('batch','fresh'):
            candidate = profile(key+[mode])
            assert candidate['id']!=ref['id']
            assert all(candidate[k]==ref[k] for k in ref if k!='id')
