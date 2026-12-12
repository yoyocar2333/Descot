from copy import deepcopy
import importlib.util
from pathlib import Path
import pytest

ROOT=Path(__file__).resolve().parents[1]
P=ROOT/'results/native_terminal_feedback_2026-12-13'
spec=importlib.util.spec_from_file_location('terminal_feedback',P/'feedback.py')
f=importlib.util.module_from_spec(spec);spec.loader.exec_module(f)
SOURCE=ROOT/'benchmarks/public_2026-11-02/qasmbench/qec_sm_n5.qasm'


def test_full_original_macro_and_all_classical_dependencies_preserved():
    ir,_=f.load(SOURCE)
    assert ir['original_instructions']==11 and ir['expanded_instructions']==14
    assert ir['operation_counts']==dict(x=1,barrier=1,cx=4,measure=5,if_else=3)
    assert sorted(i for m in ir['macro_map'] for i in m['expanded_ids'])==list(range(14))
    assert ir['macro_map'][2]['expanded_ids']==[2,3,4,5]
    for g in ir['guards']:
        assert g['condition_clbits_lsb_first']==[3,4]
        assert set(g['measurement_predecessors'])<=set(ir['operations'][g['source_id']]['predecessors'])
    assert all(p<o['id'] for o in ir['operations'] for p in o['predecessors'])


@pytest.mark.parametrize('syndrome,target',[(0,None),(1,0),(2,2),(3,1)])
def test_controller_register_endianness_all_four_branches(syndrome,target):
    ir,_=f.load(SOURCE)
    raw=[0,0,0,syndrome&1,syndrome>>1]
    expected=raw.copy()
    if target is not None:expected[target]=1
    assert f.controller(ir,raw)==expected


def test_full_arbitrary_input_povm_and_any_error_bijection():
    ir,c=f.load(SOURCE);proof=f.qualify_povm(ir,c)
    assert proof['complete_joint_outputs']==32 and proof['any_error_pair_checks']==1024
    assert proof['worst_effect_error']==0 and {e['rank'] for e in proof['effects']}=={1}
    with pytest.raises(ValueError,match='POVM differs'):
        f.qualify_povm(ir,c.replace('x q[0];',''))
    uncorrected=deepcopy(ir)
    uncorrected['operations']=[o for o in uncorrected['operations'] if o['name']!='if_else']
    bad=f.qualify_povm(uncorrected,c)
    assert [e['effect_sha256'] for e in bad['effects']]!=[e['effect_sha256'] for e in proof['effects']]


@pytest.mark.parametrize('before,after',[
    ('if(syn==1) x q[0];','if(syn==1) h q[0];'),
    ('measure q -> c;','h q[0]; measure q -> c;'),
    ('x q[0]; // error','t q[0]; // error'),
    ('measure q -> c;','measure q[0] -> c[0];'),
    ('if(syn==1) x q[0];','if(syn==1) x a[0];'),
])
def test_general_feedback_unsupported_gates_and_partial_outputs_fail_closed(before,after):
    text=SOURCE.read_text();assert before in text
    with pytest.raises(ValueError):f.parse_text(text.replace(before,after))


def test_incomplete_or_nonbinary_controller_inputs_rejected():
    ir,_=f.load(SOURCE)
    for raw in [[0]*4,[0,0,0,0,2],[0,0,0,0,None]]:
        with pytest.raises(ValueError):f.controller(ir,raw)
