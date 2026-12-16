from pathlib import Path
import sys
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import correction as c


@pytest.fixture(scope='module')
def parent():
    return c.v.read(c.OLD)


def started(parent, delay):
    # Exercise the real public source's first injection, initializing only its local preconditions.
    prog,_,placements,_,rows = parent
    pl = placements['square']
    t = c.Corrected(prog,pl['architecture'],pl['mapping'],c.m.base.graph.native_router(),
                    board='square',style='uniform',mode='demand',delay=delay)
    op = prog['operations'][18]
    event = next(e for e in rows[0]['row']['timeline']['events'] if e.get('source_id')==18)
    for earlier in prog["operations"][:18]:
        if earlier["name"]=="h":
            t.orientation[earlier["qubits"][0]] ^= 1
    t.done.update(op['predecessors'])
    t.factories[event['magic_factory']].update(state='ready',ready_at=0)
    t.launch([(t.source_ids.index(18),op['qubits'],event['native_path'])])
    return t


@pytest.mark.parametrize('delay',c.DELAYS)
def test_data_waits_but_corridor_released(parent,delay):
    t = started(parent,delay)
    q = 0
    assert t.source_events[18]['end'] is None
    for _ in range(delay):
        t.commit()
        assert not t.active_tiles() and q in t.busy_qubits() and 18 not in t.done and t.future()
    t.commit()
    s,z = t.events[-2:]
    assert s['action']=='sdg' and s['guard']==['zz:18',1] and s['otherwise']=='pad'
    assert s['helper'] in t.ports(q,'Z') and t.active_tiles()=={s['helper'],t.mapping[q]}
    assert z['action']=='z' and z['guard']==['x:18',1] and z['start']==2+delay
    assert q in t.busy_qubits() and t.source_events[18]['end']==2+delay and 18 not in t.done
    t.commit()
    assert 18 in t.done and q not in t.busy_qubits() and not t.active_tiles()


def test_z_port_conflict_waits_and_recovers(parent):
    t = started(parent,1)
    t.commit()
    helpers = [v for v in t.ports(0,'Z') if t.free(v,1,3,'other')]
    assert helpers
    t.reserve(helpers,1,3,'other')
    t.commit()
    assert t.awaiting=={18:2} and 18 not in t.done and t.source_events[18]['end'] is None
    t.commit()
    assert not t.awaiting and t.source_events[18]['end']==4 and t.events[-2]['helper']==min(helpers)


@pytest.mark.parametrize('bad',[-1,0.5,True,3])
def test_unfrozen_delay_rejected(bad):
    with pytest.raises(ValueError,match='unregistered delay'):
        c.profile('square','uniform','overlap',bad)


def test_instrument_and_freeze():
    errors = c.v.previous.injection()
    assert len(errors)==8 and max(errors)<1e-12
    p = c.plan()
    assert len({tuple(j) for j in p['jobs']})==24
    assert c.binary(p)==(c.HERE/'freeze.json').read_bytes()
