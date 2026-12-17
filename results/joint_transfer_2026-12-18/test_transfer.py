"""Regression and falsification checks on complete archived circuits, with search disabled."""
from copy import deepcopy
import json
import lzma
from pathlib import Path
import sys

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import verify_transfer as check
from transfer import HERE, NAMES, RAW, SIMON, m, binary


@pytest.fixture(scope='module')
def archive():
    with lzma.open(RAW,'rt') as f:
        next(f)
        cases = [json.loads(next(f)) for _ in NAMES]
        rows = [json.loads(line) for line in f]
    return {k['name']:k['case'] for k in cases}, {tuple(k['job']):k['row'] for k in rows}


def test_whole_panel():
    r = check.evaluate(RAW)
    assert binary(r)==(HERE/'summary.json').read_bytes()
    assert len(r['jobs'])==30 and len(r['pairs'])==9
    assert len(r['units'])==3
    assert all(s['time_step']==s['graph']['makespan'] for s in r['jobs'])


def test_mixed_parent_does_not_grant_h_launch(archive):
    cases,rows = archive
    name = '3_17_13'
    row = rows[name,0,0,'overlap']
    orders = deepcopy(row['supply'])
    assert orders[0]['trigger']=='ready' and orders[1]['trigger']=='cx_launch'
    assert set(orders[0]['requested']) < set(orders[1]['requested'])
    orders[0]['trigger']='cx_launch'
    with pytest.raises(ValueError,match='missing CX launch'):
        check.certify_graph(row['timeline'],cases[name]['program'],orders,'overlap',0)


def test_early_request_cannot_be_attributed_to_demand(archive):
    cases,rows = archive
    row = rows[SIMON,0,0,'overlap']
    orders = deepcopy(row['supply'])
    orders[0]['trigger']='ready'
    with pytest.raises(ValueError,match='noncausal request'):
        check.certify_graph(row['timeline'],cases[SIMON]['program'],orders,'overlap',0)


@pytest.mark.parametrize('damage,label',[
    ('output','local action'),('s_guard','conditional S'),('frame','Z correction'),
    ('release','early release'),('idle','idle'),('delay','feedback before results'),
    ('overlap','duplicate lease'),('orientation','orientation in')])
def test_reject_broken_timeline(archive,damage,label):
    cases,rows = archive
    t = deepcopy(rows[SIMON,1,0,'overlap']['timeline'])
    events = {e['owner']:e for e in t['events']}
    if damage=='output':
        next(e for e in t['events'] if e['action']=='measure')['clbits'] = []
    elif damage=='s_guard':
        events['correction:10']['guard'][1] = 0
    elif damage=='frame':
        events['frame:10']['guard'][0] = 'x:12'
    elif damage=='release':
        t['complete_source_events'][10]['end'] -= 1
    elif damage=='idle':
        t['data_lifetimes'][5]['protected_idle_steps'].pop()
    elif damage=='delay':
        events['source:10']['results_at'] -= 1
    elif damage=='overlap':
        t['reservations'].append(next(r for r in t['reservations'] if r['end']>r['start']))
    elif damage=='orientation':
        next(e for e in t['events'] if e['action']=='h')['orientation_before'] = {}
    with pytest.raises(ValueError,match=label):
        check.check_tiles(t,cases[SIMON],1)


def test_incomplete_has_no_score():
    row = dict(error='CPU',time_step=2,budget={'accepted':False})
    with pytest.raises(ValueError,match='partial'):
        check.verify_row([SIMON,0,0,'demand'],row,None,None)


def test_same_triggers_no_conversion(archive):
    cases,rows = archive
    name = 'qec_en_n5'
    for d in (0,1,2):
        x,y = [rows[name,d,0,key] for key in m.MODES]
        assert x['steps']==y['steps'] and x['supply']==y['supply']
        assert [o['trigger'] for o in x['supply']]==['ready']
        for r in (x,y):
            assert all(r['timeline'][k] is None for k in check.NULLS)
