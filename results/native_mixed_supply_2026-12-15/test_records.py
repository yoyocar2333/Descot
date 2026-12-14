"""Post-run regression tests for the published reader and connectivity analysis."""
from copy import deepcopy
import gzip
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import mixed as m
import reader
import connectivity as grid


def records():
    raw,proof = [json.loads(gzip.decompress((m.HERE/f).read_bytes()))['3_17_13']
                 for f in ('raw.json.gz','proof.json.gz')]
    return m.case(m.AUTHOR)[1],raw['overlap0'],proof['overlap']


def test_serialized_keys_and_digest():
    case,row,_ = records()
    t = row['timeline']
    original = deepcopy(t)
    assert m.sha(reader.producer_bytes(t))==row['raw_timeline_sha256']
    assert t == original
    with pytest.raises(ValueError,match='full replay'):
        reader.v.check.replay(case,row,m.base.graph.native_router())
    t['fronts'][0]['positions']['10']+=1
    assert m.sha(reader.producer_bytes(t))!=row['raw_timeline_sha256']


@pytest.mark.parametrize('bad',['01','-0',' 1','1.0'])
def test_ambiguous_key(bad):
    with pytest.raises(ValueError):
        reader.numeric({bad:4,'1':5})


def test_original_proof_and_hash_unchanged():
    data, _ = reader.run(m.HERE)
    assert data==m.read(m.HERE/'summary.json')
    assert reader.v.check.binary is m.binary


def test_stock_dead_end():
    c,row,proof = records()
    result = grid.inspect(c,row,proof)
    assert [e['time'] for e in result['blocked_deliveries']]==list(range(59,68))
    assert all(e['reachable_from_factory']==[0] and e['blocked_horizontal_ports']=={2:'source:21'}
               for e in result['blocked_deliveries'])
    r = next(r for r in row['timeline']['reservations'] if r['owner']=='source:21' and 2 in r['tiles'])
    # Removing the full blocking corridor makes the recorded wait inconsistent.
    r['tiles'].clear()
    with pytest.raises(ValueError, match='unexplained waiting'):
        grid.inspect(c,row,proof)


def test_removing_an_original_parallel_candidate_fails():
    c,row,proof = records()
    f = next(f for f in row['timeline']['fronts'] if f['time']==12)
    f['feasible'].pop()
    with pytest.raises(ValueError,match='competing candidates'):
        grid.inspect(c,row,proof)


def test_same_order_stream_at_first_stock_split():
    raw = json.loads(gzip.decompress((m.HERE/'raw.json.gz').read_bytes()))['3_17_13']
    a,b = [next(x for x in raw[k+'0']['pools'] if x['time_step']==12) for k in m.MODES]
    assert a['ready_native_ids']==b['ready_native_ids']
    assert [x['order'] for x in a['raw_trials']]==[x['order'] for x in b['raw_trials']]
    assert [len(x['step']) for x in a['raw_trials']]==[1]*7
    assert [len(x['step']) for x in b['raw_trials']]==[3]*7


def test_reject_silent_changes_to_producer_time():
    _,row,_ = records()
    e = next(e for e in row['timeline']['events'] if e['action']=='prepare_magic')
    e['end']-=1
    assert m.sha(reader.producer_bytes(row['timeline']))!=row['raw_timeline_sha256']
