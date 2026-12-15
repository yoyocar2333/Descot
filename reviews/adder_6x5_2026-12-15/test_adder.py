import json
import lzma
from pathlib import Path
import sys
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import adder as a
import verify_adder as audit_adder


def test_complete_results():
    result = audit_adder.audit(a.HERE/'raw.jsonl.xz')
    assert result['raw_sha256']=='02195e10b62167d9e80aaee20b1ffb917aae082bf4476413a7d555f2b8aa64e7'
    assert result['native_slots']==28
    failed,*rows = result['jobs']
    assert failed['time_step'] is None and failed['done']==241 and set(failed['stock'])==a.SIDE
    assert [r['single_cx'] for r in rows]==[10,19,18,10]
    assert all(r['time_step']==r['lower_bound']==143 for r in rows)
    for tp,n in [(1,54),(3,56)]:
        x = result['original'][tp]
        assert (x['ticks'],x['H_events'],x['single'],x['single_compatible'])==(46,0,n,16)
        assert (x['bad_cx'],x['bad_t'])==(76,64)
        assert [26,6,['Z']] in x['mismatches']
        assert not any(i==27 for i,_,_ in x['mismatches'])


def test_peer_missing_operation(tmp_path):
    data = a.peer.read()
    data['source'] = data['source'].replace('h q[0];','',1)
    with pytest.raises(ValueError,match='source bytes'):
        a.case(data,tmp_path/a.peer.QASM)


def test_peer_missing_path(tmp_path):
    data = a.peer.read()
    program = a.case(data,tmp_path/a.peer.QASM)['program']
    data['runs']['3']['paths'].pop()
    with pytest.raises(ValueError,match='route IDs'):
        a.peer.inspect(data,program,3)


@pytest.mark.parametrize('fault,reason',[('h','H transition'),('lease','coverage'),('idle','idle'),
                                          ('factory','factory Z'),('cx','source$')])
def test_reject_corruption(tmp_path,fault,reason):
    with lzma.open(a.HERE/'raw.jsonl.xz','rt') as f:
        for _ in range(3):
            next(f)
        d = json.loads(next(f))
    r = d['row']
    t = r['timeline']
    if fault=='h':
        next(e for e in t['events'] if e['action']=='h')['orientation_after'] = {}
    if fault=='lease':
        t['reservations'].pop()
    if fault=='idle':
        t['data_lifetimes'][2]['protected_idle_steps'].pop()
    if fault=='factory':
        next(e for e in t['events'] if e['action']=='t')['correction'] = None
    if fault=='cx':
        t['complete_source_events'][0]['end'] -= 1
    with pytest.raises(ValueError,match=reason):
        audit_adder.verify(a.case(a.peer.read(),tmp_path/a.peer.QASM),r,d['job'],None)
