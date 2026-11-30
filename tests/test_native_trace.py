"""Observer integrity and corruption rejection on complete frozen public routes."""
import copy
import json
from pathlib import Path
import subprocess
import zipfile

import pytest

from core import load_core
from native_trace import ROOT, PATCH, ROUTER, observer_only, ledger
from run_original_objective import trace_source


@pytest.fixture
def public_route():
    router = load_core(ROOT.parent/'external/wisq')['sarouting']
    with zipfile.ZipFile(ROOT/'archives/author_native_two_2026-11-28.zip') as z:
        cases = json.loads(z.read('results/author_native_two_2026-11-28/inputs.json'))
        case = next(c for c in cases if c['id']=='3_17_13_compact')
        r = json.loads(z.read('results/author_native_two_2026-11-28/records/3_17_13_compact_author_s01.json'))
    remaining = dict(enumerate(case['program']['routing_gates'])); observed = []
    for slot, step in enumerate(r['steps']):
        ready, rest = router.executable_subset(remaining); selected = {g[0] for g in step}
        after = {**{i:g for i,g in ready.items() if i not in selected}, **rest}
        observed.append(dict(slot_index=slot,remaining_before=tuple(remaining),ready_ids=tuple(ready),
                             selected=step,remaining_after=tuple(after),orders_tried=1))
        remaining = after
    return router, case, r['steps'], observed


def test_native_patch_only_adds_optional_observer(tmp_path):
    original = (ROOT.parent/'external/wisq'/ROUTER).read_bytes()
    target = tmp_path/ROUTER; target.parent.mkdir(parents=True); target.write_bytes(original)
    subprocess.run(['git','init','-q',str(tmp_path)],check=True)
    subprocess.run(['git','-C',str(tmp_path),'apply','--check',str(PATCH)],check=True)
    subprocess.run(['git','-C',str(tmp_path),'apply',str(PATCH)],check=True)
    patched = target.read_bytes()
    assert observer_only(original,patched)
    with pytest.raises(ValueError,match='Non-observer'):
        observer_only(original,patched.replace(b'temperature *= 1 - cooling_rate',b'temperature *= 0.5'))


def test_full_public_ledger_preserves_source_and_all_mapped_memory(public_route):
    router, c, steps, events = public_route
    result = ledger(router,c['program'],c['architecture'],c['mapping'],steps,events)
    source = trace_source(c['program'],steps)
    assert len(source)==36 and len([o for o in source if o['routed_id'] is not None])==31
    assert {r['source_id'] for slot in result['slots'] for r in slot['routes']}==set(c['program']['routed_source_ids'])
    assert result['data_face_slots']==len(c['mapping'])*len(steps)
    assert all(len(q['routed_busy_slots'])+len(q['unrouted_slots'])==len(steps) for q in result['data_lifetimes'])
    assert all(slot['data_faces_live']==sorted(dict(c['mapping']).values()) for slot in result['slots'])
    assert result['ls_makespan_tau'] is None and result['rotation_events'] is None
    assert all(r['data_entry_vector'][0]==0 and abs(r['data_entry_vector'][1])==1 for s in result['slots'] for r in s['routes'])
    assert all(r['target_exit_vector'][1]==0 for s in result['slots'] for r in s['routes'] if r['target_exit_vector'])


def test_corrupt_transition_rejected(public_route):
    router,c,steps,events=public_route; bad=copy.deepcopy(events)
    bad[0]['remaining_after']=()
    with pytest.raises(ValueError,match='Incorrect observed transition'):
        ledger(router,c['program'],c['architecture'],c['mapping'],steps,bad)


def test_corrupt_ready_set_and_missing_slot_rejected(public_route):
    router,c,steps,events=public_route; bad=copy.deepcopy(events); bad[0]['ready_ids']=()
    with pytest.raises(ValueError,match='Incorrect observed input state'):
        ledger(router,c['program'],c['architecture'],c['mapping'],steps,bad)
    with pytest.raises(ValueError,match='Missing native slot'):
        ledger(router,c['program'],c['architecture'],c['mapping'],steps,events[:-1])


def test_route_tampering_cannot_be_hidden_by_trace(public_route):
    router,c,steps,events=public_route; bad=copy.deepcopy(steps); bad[0][0][2][0]=10**6
    with pytest.raises((ValueError,AssertionError)):
        ledger(router,c['program'],c['architecture'],c['mapping'],bad,events)
