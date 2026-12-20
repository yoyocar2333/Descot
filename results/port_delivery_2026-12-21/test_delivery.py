import pytest

from verify_delivery import Registered, profile, references, simulate, vectors


def test_settle_twice_and_hold():
    c = object.__new__(Registered)
    c.now = 10
    c.factories = {9:dict(state='preparing',ready_at=10)}
    c.pending_attempt = {9:dict(end=10, attempt=1)}
    c.tape,c.pct = 0,100
    c.pending, c.awaiting, c.events, c.reservations = [], {}, [], []
    c.mapping, c.width, c.height = {}, 5, 5
    c.settle()
    c.settle()
    assert len(c.events)==len(c.reservations)==1
    assert c.factories[9]==dict(state='preparing',ready_at=11)
    for u in (11,12):
        c.now = u
        c.settle()
        assert c.factories[9]['state']=='ready'


def test_profiles():
    job = ['simon_n6','square','uniform','overlap']
    a,b = [profile([r,*job]) for r in (0,1)]
    assert b['costs']['register_valid']==1 and 'register_valid' not in a['costs']
    assert a['costs']['prepare_magic']==b['costs']['prepare_magic']==10
    assert a['feedback_delay']==b['feedback_delay']==0


def test_port_gates():
    # Issue ports 0 and 27 simultaneously. Hold the latter, reject overwrite,
    # premature, duplicate and same-boundary registered takes. No completion tape.
    h, v, t, err = 1<<27, 1<<28, 1<<56, 1<<84
    cases = []
    for reg in (0,1):
        req,out = [0]*15,[0]*15
        req[0] = 1+h
        req[2],out[2] = 1,err
        req[9],out[9] = v,err
        req[10] = v
        out[10] = 1+h + (err if reg else (1+h)*v+t)
        req[11] = v
        out[11] = h*v + (v+t if reg else err)
        req[12],out[12] = h,h*(v+err)
        req[13],out[13] = h*v,h*(v+t)
        req[14],out[14] = h*v,h*err
        cases.append((reg,req,out))
    assert simulate(cases)[0]['boundaries']==30


def test_unchanged_plan_is_not_registered_delivery():
    _, row = next(references())
    sites = [f['tile'] for f in row['timeline']['factory_tiles_live']]
    assert vectors(row,sites,0)[1]['consumed']==14
    with pytest.raises(ValueError, match='invisible inventory'):
        vectors(row,sites,1)


@pytest.mark.parametrize('change',['short','failure','missing'])
def test_reject_malformed(change):
    _, row = next(references())
    events = row['timeline']['events']
    e = next(e for e in events if e['action']=='prepare_magic')
    if change=='short':
        e['end'] -= 1
    elif change=='failure':
        e['success'] = False
    else:
        events.remove(next(x for x in events if x['action']=='tdg'))
    with pytest.raises(ValueError):
        vectors(row,[f['tile'] for f in row['timeline']['factory_tiles_live']],0)
