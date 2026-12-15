from copy import deepcopy
from pathlib import Path
import sys
from unittest.mock import patch

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import verify_public as v
import run_fixed as fix

RAW = v.HERE/'raw.jsonl.xz'


@pytest.fixture(scope='module')
def records():
    return v.read(RAW)


def test_frontend_binding(records,tmp_path):
    dest = tmp_path/'expanded.qasm'
    assert fix.parse_expanded is v.m.complete_source
    with patch.object(v.m,'complete_source',lambda src:v.a.lower(src,dest)[0]):
        with pytest.raises(ValueError,match='public source changed'):
            v.m.complete_source(v.SOURCE)
        with patch.object(v.a,'lower',fix.frontend):
            assert v.m.complete_source(v.SOURCE)==records[0]


def test_full_output_and_ancillary_register(records):
    p,spans,*_ = records
    proof = v.semantics(p['operations'],spans)
    assert (proof['operations'],proof['expanded'],proof['ccx_blocks'])==(117,501,24)
    assert proof['one_bits_meas']==[*range(1,12),24,25,26,27]
    assert p['classical_bits']==56
    assert p['terminal_readout']==[dict(qubit=i,classical_bit=i+28) for i in range(28)]


def test_t_dagger_must_retain_phase(records):
    p,spans,*_ = records
    ops = deepcopy(p['operations'])
    ops[18]['name']='t'
    with pytest.raises(ValueError,match='CCX unitary'):
        v.semantics(ops,spans)


def test_preparation_does_not_unlock_gate(records):
    p,spans,pl,controls,rows = records
    assert all(c['slots']==161 for c in controls.values())
    for item in rows:
        r = item['row']
        s = r['timeline']['complete_source_events']
        assert s[17]['start']==4 and s[17]['end']==6
        assert r['supply'][0]['time']==(4 if r['mode']=='overlap' else 6)
        assert s[18]['start']==r['supply'][0]['time']+10


def test_connectivity_changes_with_equal_length(records):
    p,spans,pl,controls,rows = records
    x,y = [v.witness(d['row'],pl['square']['architecture']) for d in rows[:2]]
    assert x['before']==y['before']==[8,10]
    assert x['after']==[] and y['after']==[8]
    assert len(x['cx210_middle'])==len(y['cx210_middle'])==5
    assert x['choices']==y['choices']==1


@pytest.mark.parametrize('fault,match',[
    ('measure','local or output'),('flip','local or output'),('phase','injection'),
    ('idle','idle'),('collision','duplicate lease'),('cpu','budget'),('wire','wire order')])
def test_reject_broken_record(records,fault,match):
    p,spans,pl,controls,rows = records
    r = deepcopy(rows[0]['row'])
    t = r['timeline']
    byid = {e['source_id']:e for e in t['events'] if 'source_id' in e}
    if fault=='measure':
        byid[500]['clbits']=[27]
    if fault=='flip':
        byid[16]['orientation_after']=byid[16]['orientation_before']
    if fault=='phase':
        byid[18]['correction']='S'
    if fault=='idle':
        t['data_lifetimes'][4]['protected_idle_steps'].pop()
    if fault=='collision':
        t['reservations'].append(t['reservations'][0])
    if fault=='cpu':
        r['budget']['consumed_cpu_seconds']=31
    if fault=='wire':
        t['events'].remove(byid[17])
    with pytest.raises(ValueError,match=match):
        v.check_record(dict(pl['square'],program=p),spans,r,rows[0]['job'],None)


def test_graph_has_no_absolute_start_anchor(records):
    p,spans,pl,controls,rows = records
    r = deepcopy(rows[0]['row'])
    t = r['timeline']
    next(e for e in t['events'] if e.get('source_id')==500)['start']+=1
    with pytest.raises(ValueError,match='unexplained starts'):
        v.graph(t,p,r['supply'])


def test_published_summary():
    assert v.binary(v.evaluate(RAW))==(v.HERE/'summary.json').read_bytes()
