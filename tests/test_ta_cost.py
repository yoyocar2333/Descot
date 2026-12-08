"""TA cost-table contracts: dependency/resource failures must not become results."""
import ast
from copy import deepcopy
import json
from pathlib import Path
import subprocess

import pytest

from native_trace import ROOT, ROUTER, load_router
from ta_cost.model import TileClock, TileMapping, admit
from ta_cost.verify import verify


def program(ops, qubits=2):
    last = {}
    result = []
    for i, (name, qs) in enumerate(ops):
        result.append(dict(id=i, name=name, qubits=qs, clbits=[q for q in qs] if name == 'measure' else [],
                           params=[], predecessors=sorted({last[q] for q in qs if q in last})))
        last.update({q: i for q in qs})
    return dict(logical_qubits=qubits, operations=result)


@pytest.fixture(scope='module')
def router(tmp_path_factory):
    work = tmp_path_factory.mktemp('ta_native')
    subprocess.run(['git', 'init', '-q', str(work)], check=True)
    path = work / ROUTER
    path.parent.mkdir(parents=True)
    path.write_bytes((ROOT.parent / 'external/wisq' / ROUTER).read_bytes())
    (path.parent / 'architecture.py').write_bytes((ROOT.parent / 'external/wisq/src/wisq/architecture.py').read_bytes())
    for patch in ['wisq-native-trace-v1.patch', 'wisq-native-ta-cost-v1.patch']:
        subprocess.run(['git', '-C', str(work), 'apply', str(ROOT / 'patches' / patch)], check=True)
    return load_router(work, 'ta_test')


def clock(router, ops, qubits=2, mapping=None, factories=()):
    p = program(ops, qubits)
    arch = dict(width=7, height=7, magic_states=list(factories), alg_qubits=[8, 12, 36, 40])
    return TileClock(p, arch, mapping or list(enumerate([8, 40, 12, 36][:qubits])), router)


def run(c):
    gates = [c.program['operations'][sid]['qubits'] for sid in c.source_ids]
    result = c.router.sim_anneal_route(gates, c.arch, list(c.mapping.items()), 10, .1, .1, 1, 10,
                                     'random', 'criticality', False, tile_clock=c)
    assert not result[2]
    record = c.record()
    assert verify(c.program, c.arch, c.initial_mapping, record)['valid']
    return record


def test_patch_keeps_native_search_reward_and_dijkstra(router):
    original = ast.parse((ROOT.parent / 'external/wisq' / ROUTER).read_text())
    patched = ast.parse(Path(router.__file__).read_text())
    a = {n.name: ast.dump(n) for n in original.body if isinstance(n, ast.FunctionDef)}
    b = {n.name: ast.dump(n) for n in patched.body if isinstance(n, ast.FunctionDef)}
    assert {k for k in a if a[k] != b[k]} == {'route_gate', 'try_order', 'sim_anneal_route'}
    # Path extraction and shortest-path objective are still the native code.
    assert 'rx.dijkstra_shortest_path_lengths(' in Path(router.__file__).read_text()


def test_two_step_cnot_and_zero_h_measure_full_dependencies(router):
    c = clock(router, [('h', [0]), ('cx', [0, 1]), ('h', [1]), ('measure', [0]), ('measure', [1])], qubits=3)
    r = run(c)
    assert r['time_step'] == 2
    assert r['action_counts']['h'] == 2
    assert r['action_counts']['measure'] == 2
    assert c.orientation == {0: 1, 1: 1, 2: 0}
    assert r['data_lifetimes'][2]['protected_idle_steps'] == [0, 1]
    assert r['complete_source_events'][2]['start'] == 2


def test_independent_parallel_cnot_not_serialized(router):
    c = clock(router, [('cx', [0, 1]), ('cx', [2, 3])], qubits=4,
              mapping=[(0, 8), (1, 10), (2, 36), (3, 38)])
    r = run(c)
    assert r['time_step'] == 2
    assert len(c.fronts) == 1


def test_cold_magic_cost_transport_and_consumption(router):
    c = clock(router, [('t', [0]), ('tdg', [0]), ('measure', [0])], qubits=1, mapping=[(0, 22)], factories=[1])
    r = run(c)
    assert r['action_counts']['prepare_magic'] == 2
    assert r['time_step'] == 20 + r['action_counts']['move'] + 2
    assert r['action_counts']['t'] == r['action_counts']['tdg'] == 1
    assert all(e['start'] >= 10 for e in r['complete_source_events'])
    assert verify(c.program, c.arch, c.initial_mapping, json.loads(json.dumps(r)))['valid']


def test_candidate_trials_do_not_consume_or_double_assign_magic(router):
    c = clock(router, [('t', [0]), ('t', [1])], factories=[1])
    c.prepare(1)
    for _ in range(10):
        c.commit()
    gates = {0: [0], 1: [1]}
    m = TileMapping(c.mapping, c)
    a = router.try_order([0, 1], gates, 7, 7, [1], m, False)
    b = router.try_order([0, 1], gates, 7, 7, [1], m, False)
    assert a == b and len(a) == 1
    assert not m.trial_used and c.factories[1]['state'] == 'ready'


def test_h_swaps_z_side_for_s_and_sdg(router):
    c = clock(router, [('h', [0]), ('s', [0]), ('sdg', [0]), ('measure', [0])], qubits=1)
    r = run(c)
    assert r['time_step'] == 2
    assert [e['tiles'] for e in r['events'] if e['action'] in {'s', 'sdg'}] == [[7, 8], [7, 8]]


def test_blocked_s_requires_real_three_step_rotation(router):
    c = clock(router, [('s', [0]), ('measure', [0])], qubits=3, mapping=[(0, 8), (1, 1), (2, 15)])
    r = run(c)
    assert r['time_step'] == 4
    assert r['action_counts']['rotate'] == 1


def test_rotation_requires_empty_neighbor_for_all_three_steps(router):
    c = clock(router, [], qubits=1)
    c.rotate(0, 9)
    assert c.orientation[0] == 0
    with pytest.raises(ValueError, match='Occupied'):
        c.reserve([9], 1, 2, 'another')
    for _ in range(3):
        c.commit()
    assert c.orientation[0] == 1
    c.finish()
    assert verify(c.program, c.arch, c.initial_mapping, c.record())['valid']


def test_move_changes_position_after_one_step_and_preserves_orientation(router):
    c = clock(router, [], qubits=1)
    c.move(0, 9)
    assert c.mapping[0] == 8
    with pytest.raises(ValueError):
        c.move(0, 10)
    c.commit()
    assert c.mapping[0] == 9 and c.orientation[0] == 0
    with pytest.raises(ValueError):
        c.move(0, 40)
    c.finish()
    assert verify(c.program, c.arch, c.initial_mapping, c.record())['valid']


def test_invalid_cnot_ports_empty_path_and_busy_footprint_rejected(router):
    c = clock(router, [('cx', [0, 1])])
    for path in [[], [9, 10, 11, 12, 19, 26, 33, 40], [15, 16, 17, 18, 19, 26, 33, 39]]:
        with pytest.raises(ValueError):
            c.launch([(0, [0, 1], path)])
    c = clock(router, [('cx', [0, 1])])
    c.reserve([15], 0, 2, 'blocked')
    with pytest.raises(ValueError, match='Occupied'):
        c.launch([(0, [0, 1], [15, 16, 17, 18, 19, 26, 33, 32, 39])])


def test_no_t_without_declared_magic_no_partial_result(router):
    c = clock(router, [('t', [0])], qubits=1)
    with pytest.raises(ValueError, match='factory'):
        run(c)
    with pytest.raises(ValueError, match='incomplete'):
        c.record()
    c = clock(router, [('t', [0])], qubits=1, factories=[1])
    c.max_steps = 3
    with pytest.raises(RuntimeError, match='limit'):
        run(c)


def test_complete_source_rejects_unsupported_feedback_and_missing_inactive_patch(router):
    for name in ['rz', 'if_else', 'ccx']:
        with pytest.raises(ValueError, match='Unsupported'):
            admit(program([(name, [0])]))
    with pytest.raises(ValueError, match='terminal'):
        admit(program([('measure', [0]), ('x', [0])]))
    with pytest.raises(ValueError, match='Every declared'):
        clock(router, [('cx', [0, 1])], qubits=3, mapping=[(0, 8), (1, 40)])


def test_saved_ledger_corruption_is_rejected(router):
    c = clock(router, [('cx', [0, 1]), ('measure', [1])])
    r = run(c)
    bad = deepcopy(r)
    bad['complete_source_events'][1]['start'] = 0
    with pytest.raises(ValueError, match='dependency'):
        verify(c.program, c.arch, c.initial_mapping, bad)
    bad = deepcopy(r)
    bad['events'][2]['end'] += 1
    with pytest.raises(ValueError):
        verify(c.program, c.arch, c.initial_mapping, bad)
