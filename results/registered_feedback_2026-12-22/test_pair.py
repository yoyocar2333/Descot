import json
import lzma

import pytest

from verify_pair import h, profile, simulate, streams


def control():
    with lzma.open(h.RAW,'rt') as f:
        for _ in range(6):
            next(f)
        for item in map(json.loads,f):
            if item['job'][:2]==[1,'simon_n6']:
                row = item['row']
                return row, [e['tile'] for e in row['timeline']['factory_tiles_live']]


@pytest.mark.parametrize('bad',[-1,2,True,0.0])
def test_unfrozen_register(bad):
    with pytest.raises(ValueError):
        profile([bad,'simon_n6','square','uniform','overlap'])


def test_arms():
    for job in h.design()['jobs'][14:]:
        a,b = [profile([d,*job[1:]]) for d in range(2)]
        assert a==h.profile(job) and a['feedback_delay']==0 and b['feedback_delay']==1
        assert a['id']!=b['id'] and a['costs']==b['costs']
        assert b['costs']['register_valid']==1


def test_control_has_no_return_stage():
    row,sites = control()
    with pytest.raises(ValueError, match='launch'):
        streams(row,sites,1)


def test_reject_missing_dagger():
    row,sites = control()
    e = next(x for x in row['timeline']['events'] if x['action']=='tdg')
    e['action'] = 't'
    with pytest.raises(ValueError):
        streams(row,sites,0)


def test_faults_inhibit_commands():
    # Corrupt a single transaction of an archived full plan. Observe both
    # models through the next boundary, without injecting fault expectations.
    row,sites = control()
    valid,_ = streams(row,sites,0)
    _,req,golden = valid[0]
    u = next(i for i,r in enumerate(req) if (r>>28)&(1<<20))
    cases = list(valid)
    for delta, mask in [(0,1<<48), (1,1<<149), (1,1<<135)]:
        # Suppressing issue removes its transfer pulse, so that the result
        # on the next boundary is unsolicited. Also test omission and tag.
        inp, prefix = req[:u+3], golden[:u+1]
        inp[u+delta] ^= mask
        if delta==0:
            port = (req[u]>>43)&31
            prefix[u] ^= 1<<(56+port)
        cases.append((0,inp,prefix+[None,None]))
    # Same grant cannot fire when the result must traverse a register.
    cases.append((1,req[:u+3],golden[:u+1]+[None,None]))
    for descriptor in [(1<<20)|(31<<15), ((1<<20)<<21)|(1<<20)]:
        tape = [1]+[0]*10+[descriptor<<28,0]
        cases.append((1,tape,[0]*10+[1,None,None]))
    assert simulate(cases)[0]['cases']==len(cases)


def test_registered_frame_time_and_signed_command():
    # Launch T-dagger at 11 on port 0. Pair ready externally at 12,
    # reaches helper 7 at 13. Z update at 14 and idle at 15.
    tag = 33
    tape, out = [0]*16, [0]*16
    tape[0] = 1
    tape[11] = ((1<<20)|(tag<<1)|1)<<28
    tape[12] = ((1<<16)|(tag<<2)|3)<<133
    tape[13] = ((7<<15)|(tag<<1)|1)<<218
    out[10],out[11] = 1,(1<<28)|(1<<56)
    out[13] = (((1<<17)|(tag<<3)|7)<<112) | (((7<<17)|(tag<<3)|4)<<202)
    out[14] = ((1<<15)|(tag<<1)|1)<<(202+27)
    assert simulate([(1,tape,out)])[0]['boundaries']==16
