"""Known Clifford Pauli algebra used only to bound verifier runtime."""
import pytest
import stim
from verify_native_ft_timeline import pauli_signatures


def test_joint_pauli_signatures_through_h_cx_cz_and_readout():
    c=stim.Circuit('R 0 1\nTICK\nH 0\nCX 0 1\nCZ 0 1\nM 0 1')
    assert pauli_signatures(c,[{0},{1}],[{0},{1}])==[4,10]


def test_reset_erases_a_preceding_probe():
    c=stim.Circuit('R 0\nTICK\nR 0\nM 0')
    assert pauli_signatures(c,[{0}],[{0}])==[2]


@pytest.mark.parametrize('gate',['X_ERROR(1) 0','CX rec[-1] 0'])
def test_unsupported_noise_or_feedback_cannot_be_silently_ignored(gate):
    c=stim.Circuit('R 0\nTICK\nM 0\n'+gate+'\nM 0')
    with pytest.raises(ValueError):pauli_signatures(c,[{0}],[{0}])
