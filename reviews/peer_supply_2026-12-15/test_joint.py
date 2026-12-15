from pathlib import Path
import sys
import lzma
import json
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import joint as j
import audit


def test_no_oracle_retry_and_hold(monkeypatch):
    _,c = j.m.case(j.m.AUTHOR)
    clock = j.Joint(c['program'],c['architecture'],c['mapping'],j.m.base.graph.native_router(),
                    mode='demand',tau=2,pct=40,tape=7)
    site = min(clock.factories)
    calls = []
    def draw(tape,f,k,pct):
        calls.append((clock.now,f,k))
        return k==2
    monkeypatch.setattr(j,'accepted',draw)
    clock.prepare(site)
    clock.commit()
    assert not calls
    clock.commit()
    assert calls==[(2,site,1)] and clock.factories[site]['state']=='preparing'
    clock.commit()
    clock.commit()
    clock.commit()
    assert calls==[(2,site,1),(4,site,2)] and clock.factories[site]['state']=='ready'
    with pytest.raises(ValueError,match='collision'):
        clock.prepare(site)


@pytest.mark.parametrize('tau,pct',[(0,90),(2,0),(3,101)])
def test_reject_bad_supply(tau,pct):
    with pytest.raises(ValueError):
        j.profile(tau,pct,'demand')


def test_branch_phase():
    assert len(audit.injection())==8


@pytest.mark.parametrize('fault,reason',[('retry','outcome'),('timing','source DAG'),
                                          ('lease','footprint'),('port','path footprint'),('idle','idle')])
def test_corruption(fault,reason):
    with lzma.open(j.HERE/'raw.jsonl.xz','rt') as stream:
        next(stream)
        data = json.loads(next(stream))
    r = data['row']
    t = r['timeline']
    e = next(x for x in t['events'] if x['action']=='t')
    if fault=='retry':
        next(x for x in t['events'] if 'success' in x)['success'] = False
    if fault=='timing':
        t['complete_source_events'][e['source_id']]['end'] += 1
    if fault=='lease':
        t['reservations'].pop()
    if fault=='idle':
        t['data_lifetimes'][-1]['protected_idle_steps'].pop()
    if fault=='port':
        e['native_path'][-1] = e['tiles'][0]
    with pytest.raises(ValueError,match=reason):
        audit.check(j.m.case(j.m.AUTHOR)[1],r,data['job'])
