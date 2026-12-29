from copy import deepcopy
from pathlib import Path
import sys

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(HERE)]
from phase_audit import audit, distance
from helper import LivePhase, isolated_clock
from native_trace import load_router
from ta_cost.model import TileClock


@pytest.fixture(scope="module")
def implementation():
    class Clock(LivePhase, isolated_clock(ROOT)):
        pass
    return Clock, load_router(ROOT.parent/"external/wisq", "phase_test_neighbors")


def fixture(implementation, paths, allow=True, prior=False, many=False):
    def operation(i, name, qs, preds):
        return dict(id=i, name=name, qubits=qs, predecessors=preds, params=[], clbits=[])
    items = [operation(0, "h", [0], []), operation(1,"sdg",[0],[0]),
             operation(2,"cx",[1,2],[0] if not prior else [1])]
    if many:
        items.append(operation(3,"cx",[3,4],[]))
    cls,router = implementation
    sites = [4,0,8,2,6] if many else [4,0,8]
    clock = cls(dict(logical_qubits=len(sites),operations=items),
                dict(width=3,height=3,magic_states=[]), list(enumerate(sites)),router,allow_yield=allow)
    clock.frontier = {i:items[s]["qubits"] for i,s in enumerate(clock.source_ids)}
    clock.path = lambda i,qs,t: paths[t]
    return clock


def test_preserves_first_and_stops(implementation):
    c = fixture(implementation,{3:[3]})
    c.local()
    assert c.decisions[0]["chosen"] == 3 and len(c.decisions[0]["probes"]) == 1
    assert "choose_sdg" not in TileClock.__dict__


def test_switch_if_needed(implementation):
    c = fixture(implementation,{3:[],5:[3,6,7]})
    c.local()
    assert c.events[-1]["tiles"] == [4,5]
    c.launch([(0,[1,2],[3,6,7])])
    args = c.program["operations"],c.arch,[4,0,8],dict(events=c.events)
    audit(*args,c.decisions,True)
    for key,value in [("chosen",3),("cx",0),("free",[5]),("probes",[[3,[]],[5,[3,7]]])]:
        bad = deepcopy(c.decisions)
        bad[0][key] = value
        with pytest.raises(ValueError):
            audit(*args,bad,True)


@pytest.mark.parametrize("multi,blocked", [(True,False),(False,True)])
def test_requires_unique_ready(implementation,multi,blocked):
    c = fixture(implementation,{},prior=blocked,many=multi)
    c.local()
    assert c.decisions == [] and c.events[-1]["tiles"] == [3,4]


@pytest.mark.parametrize("allow,alone", [(False,True),(True,False),(True,True)])
def test_defer_at_most_once(implementation,allow,alone):
    c = fixture(implementation,{3:[],5:[],None:[3,6,7] if alone else []},allow)
    c.local()
    c.local()
    assert (1 not in c.started) == (allow and alone)
    c.commit()
    c.local()
    assert 1 in c.started and len(c.decisions) == 1


def test_respects_active_and_factory(implementation):
    c = fixture(implementation,{})
    c.reserve([3],0,1,"busy")
    c.factories[5] = {"state":"empty","ready_at":None}
    c.local()
    assert 1 not in c.started and c.decisions == []


def test_unsupported_gate_fails(implementation):
    cls, router = implementation
    with pytest.raises(ValueError,match="Outside static"):
        cls(dict(logical_qubits=1,operations=[dict(id=0,name="t",qubits=[0],predecessors=[],params=[])]),
            dict(width=2,height=2,magic_states=[3]),[(0,0)],router,allow_yield=True)


def test_no_row_wrap_and_one_cell():
    assert distance(3,2,{2,3},{2},{3})==0
    assert distance(3,2,{2},{2},{2})==1
