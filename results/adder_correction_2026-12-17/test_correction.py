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


def archived(job):
    import lzma
    import json
    with lzma.open(c.HERE/'raw.jsonl.xz','rt') as stream:
        next(stream)
        return next(item['row'] for item in map(json.loads,stream) if item['job']==job)


@pytest.fixture(scope='module')
def delayed():
    return archived([1,'grid','uniform','demand'])


@pytest.mark.parametrize('fault,msg',[
    ('lag','feedback before results'),('phase','conditional S'),('readout','Z correction'),
    ('axis','helper footprint'),('idle','protected idle'),('wire','source released'),
    ('lease','duplicate lease'),('budget','CPU')])
def test_reject_corruption(parent,delayed,fault,msg):
    from copy import deepcopy
    import verify_correction as check
    prog,spans,pl,_,_ = parent
    r = deepcopy(delayed)
    t = r['timeline']
    ev = {x['owner']:x for x in t['events']}
    if fault=='lag':
        ev['source:18']['results_at'] -= 1
    if fault=='phase':
        ev['correction:18']['guard'][1] = 0
    if fault=='readout':
        ev['frame:18']['guard'][0] = 'zz:18'
    if fault=='axis':
        ev['correction:18']['helper'] = ev['source:18']['magic_factory']
    if fault=='idle':
        t['data_lifetimes'][0]['protected_idle_steps'].remove(ev['source:18']['end'])
    if fault=='wire':
        t['complete_source_events'][18]['end'] -= 1
    if fault=='lease':
        t['reservations'].append(t['reservations'][0])
    if fault=='budget':
        r['budget']['accepted'] = False
    with pytest.raises(ValueError,match=msg):
        check.validate(r,[1,'grid','uniform','demand'],dict(pl['grid'],program=prog),spans,None)


def test_independent_graph_rejects_skipped_delay(parent,delayed):
    import verify_correction as check
    with pytest.raises(ValueError,match='graph mismatch'):
        check.graph(delayed['timeline'],parent[0],delayed['supply'],0)


def test_only_helper_contention_and_local_alternative(parent):
    """Explanatory only. Do not replace any frozen candidate or claim a new makespan."""
    r = archived([0,'grid','checker','overlap'])
    t = r['timeline']
    ev = {x['owner']:x for x in t['events']}
    assert [ev['correction:'+str(i)]['helper'] for i in (349,350)]==[67,67]
    assert [ev['correction:'+str(i)]['start'] for i in (349,350)]==[491,492]
    assert ev['source:351']['start']==493 and ev['source:351']['action']=='h'
    pl = parent[2]['grid']
    arch,pos = pl['architecture'],dict(pl['mapping'])
    ori = c.a.orientation(pl['mapping'],13,'checker')
    for x in t['events']:
        if x['action']=='h' and x['start']<=491:
            ori[parent[0]['operations'][x['source_id']]['qubits'][0]] ^= 1
    busy = set(pos.values())|set(arch['magic_states'])
    for lease in t['reservations']:
        if lease['start']<=491<lease['end'] and lease['owner']!='correction:349':
            busy.update(lease['tiles'])
    assert ev['correction:349']['qubits']==[21] and ev['correction:350']['qubits']==[9]
    available = {q:set(c.v.previous.grid.adjacent(pos[q],13,ori[q]==0))-busy for q in (21,9)}
    assert available=={21:{67,69},9:{67}}


def test_all_results_preserved():
    summary = c.m.read(c.HERE/'summary.json')
    assert [x['job'] for x in summary['jobs']]==c.m.read(c.HERE/'freeze.json')['jobs']
    assert len(summary['contrasts'])==24
    assert sum(r['helper_wait'] for r in summary['jobs'])==1
    assert all(r['graph']['makespan']==r['time_step'] and
               r['idle_all_padded']-r['idle_all_active']==168 for r in summary['jobs'])
