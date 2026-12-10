"""Complete saved sources plus rejection tests for event-DAG qualification."""
import copy
import importlib.util
from pathlib import Path

import pytest

path = Path(__file__).resolve().parents[1] / 'results/ta_event_graph_2026-12-11/run.py'
spec = importlib.util.spec_from_file_location('ta_event_graph_tests', path)
graph = importlib.util.module_from_spec(spec)
spec.loader.exec_module(graph)


@pytest.mark.parametrize('name,steps,ops,qubits,outputs', [
    ('author_native',120,36,16,0), ('author_bound',122,36,16,0),
    ('qec_en',33,30,5,5), ('error_compact',96,119,5,5), ('error_sparse',96,119,5,5)])
def test_full_source_exact_clock_and_supply_readiness(name,steps,ops,qubits,outputs):
    case = graph.read_case(name)
    trace, candidates = graph.replay(case)  # all route/search functions are forbidden
    cert = graph.event_graph(case,trace)
    assert cert['makespan'] == steps
    assert cert['all_source_operations'] == ops
    assert cert['all_declared_data_lifetimes'] == qubits
    assert cert['full_source_readouts'] == outputs
    assert set(cert['unexplained_start_gaps'].values()) == {0}
    assert all(row['legal_saved_candidate'] for row in candidates)


def test_missing_cold_magic_prepare_is_not_a_valid_t_schedule():
    case = graph.read_case('qec_en'); trace,_ = graph.replay(case)
    case = copy.deepcopy(case)
    case['timeline']['events'] = [e for e in case['timeline']['events'] if e['action'] != 'prepare_magic']
    with pytest.raises(ValueError,match='demand-supply trace'):
        graph.event_graph(case,trace)


def test_no_absolute_start_anchors_to_hide_missing_demand_dependencies():
    case = graph.read_case('author_native');trace,_ = graph.replay(case)
    altered = copy.deepcopy(trace)
    for e in altered:e['readiness_source_parents'] = []
    with pytest.raises(ValueError,match='Unexplained start-time gap'):
        graph.event_graph(case,altered)


def test_parallel_gates_and_zero_time_h_do_not_sum_to_serial_depth():
    nodes = {'h':{'duration':0},'a':{'duration':2},'b':{'duration':2}}
    r = graph.longest(nodes,[{'from':'h','to':'a','lag':0,'kind':'source'}])
    assert r['makespan'] == 2 and r['starts']['a'] == 0 and r['starts']['b'] == 0


def test_zero_lag_cycles_reject_instead_of_inventing_a_clock():
    nodes = {'a':{'duration':0},'b':{'duration':0}}
    with pytest.raises(ValueError,match='Cyclic'):
        graph.longest(nodes,[{'from':'a','to':'b','lag':0,'kind':'source'},
            {'from':'b','to':'a','lag':0,'kind':'source'}])


def test_common_prefix_future_pool_can_compensate_without_reversing_loss():
    rows = {}
    for name in ['author_native','author_bound']:
        c = graph.read_case(name);trace,candidates = graph.replay(c)
        rows[name] = {'graph':graph.event_graph(c,trace),'saved_candidate_checks':candidates}
    w = graph.first_join_witness(rows)['cases']
    assert w['author_native']['first_pool_sha256'] == w['author_bound']['first_pool_sha256']
    assert w['author_native']['actual_join_start'] == 23
    assert w['author_bound']['actual_join_start'] == 25
    assert [c['first_CX_join_ready'] for c in w['author_bound']['next_candidates']] == [31,25]
