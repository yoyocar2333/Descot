"""Cheap native-pool scorer contracts; no research routes or quantum samples."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest

spec=importlib.util.spec_from_file_location('time_pool_fixture',Path(__file__).resolve().parents[1]/'results/native_time_pool_2026-12-10/run.py')
reader=importlib.util.module_from_spec(spec);spec.loader.exec_module(reader)


def clock():
    return SimpleNamespace(now=4,source_ids=[0,1],started=set(),source_events={},program=dict(operations=[
        dict(id=0,name='t',qubits=[0],predecessors=[]),dict(id=1,name='cx',qubits=[1,2],predecessors=[]),
        dict(id=2,name='h',qubits=[0],predecessors=[0])]))


def test_transport_is_not_free_t_and_unselected_waits_for_commit():
    c=clock()
    assert reader.projected_bound(c,[(0,[0],[4,5,6,7,8])],[0,1])==9
    assert reader.projected_bound(c,[(1,[1,2],[3])],[0,1])==7


def test_pending_completion_kept_in_bound():
    c=clock();c.started={0};c.source_events={0:dict(end=20)}
    assert reader.projected_bound(c,[(1,[1,2],[3])],[1])==20


def test_native_wins_exact_score_tie():
    rows=[dict(step=[[0]],bound=10,r1=2),dict(step=[[1]],bound=10,r1=2)]
    assert reader.rank_candidates(rows,1)==1


def test_all_tried_candidates_remain_eligible_without_r1_filter():
    rows=[dict(step=[[0],[1]],bound=12,r1=9),dict(step=[[2]],bound=8,r1=2)]
    assert reader.rank_candidates(rows,0)==1
    assert len(rows)==2


def test_equal_bound_retains_higher_native_criticality_and_parallelism():
    rows=[dict(step=[[0]],bound=10,r1=3),dict(step=[[1],[2]],bound=10,r1=4)]
    assert reader.rank_candidates(rows,0)==1


def test_no_empty_or_misidentified_source_candidates():
    with pytest.raises(ValueError):reader.rank_candidates([dict(step=[],bound=0,r1=0)],0)
    with pytest.raises(ValueError):reader.projected_bound(clock(),[(0,[1],[4])],[0,1])
