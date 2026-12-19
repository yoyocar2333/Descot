import pytest
from verify_retry import accepted, check_prefix, port_stream, references, simulate_ports


def test_cold_by_site():
    assert [accepted(0,f,n,100) for f in (1,11) for n in (1,2,3)] == [False,True,True]*2


def test_local_retry_parallel_success_and_hold():
    # Both sites start together. Site 0 restarts, site 1 holds for one step.
    valid, ok, take, error = (1 << i for i in (28,56,84,84))
    req, out = [0]*22, [0]*22
    req[0] = out[0] = 3
    req[10] = 3*valid + 2*ok
    out[10] = 1 + 2*valid
    req[11], out[11] = 2*take, 2*(valid+ok)
    req[20], out[20] = valid+ok+take, valid+ok
    req[21], out[21] = take, error
    simulate_ports([(req,out)])


@pytest.mark.parametrize('word', [1, 1<<28, 1<<56, 1<<84])
def test_port_busy_early_status_or_take(word):
    simulate_ports([([1,word], [1,1<<84])])


def test_missing_completion_faults_at_deadline():
    simulate_ports([([1]+[0]*10, [1]+[0]*9+[1<<84])])


def test_no_foresight_or_invented_states():
    _,row = next(references())
    assert check_prefix(row,row)==16
    with pytest.raises(ValueError, match='completion contract'):
        port_stream(row, [x['tile'] for x in row['timeline']['factory_tiles_live']])
    row2 = dict(row, supply=row['supply'][1:])
    with pytest.raises(ValueError, match='before first completion'):
        check_prefix(row2,row)
