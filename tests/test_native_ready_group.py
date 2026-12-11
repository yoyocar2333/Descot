"""Generic live-clock contracts; no benchmark lookahead is run before freeze."""
import importlib.util
from pathlib import Path
import subprocess

import pytest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('ready_group_tests',ROOT/'results/native_ready_group_2026-12-12/run.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
helpers=m.module('tests/test_ta_cost.py','ready_group_test_helpers')


@pytest.fixture(scope='module')
def routers(tmp_path_factory):
    work=tmp_path_factory.mktemp('ready_group_native')
    subprocess.run(['git','init','-q',str(work)],check=True)
    path=work/m.ROUTER;path.parent.mkdir(parents=True)
    path.write_bytes((m.UPSTREAM/m.ROUTER).read_bytes())
    (path.parent/'architecture.py').write_bytes((m.UPSTREAM/'src/wisq/architecture.py').read_bytes())
    for patch in ['wisq-native-trace-v1.patch','wisq-native-ta-cost-v1.patch']:
        subprocess.run(['git','-C',str(work),'apply',str(ROOT/'patches'/patch)],check=True)
    return m.load_router(work,'ready_group_test_actual'),m.load_router(work,'ready_group_test_future')


def setup(c,router):
    table={i:c.program['operations'][sid]['qubits'] for i,sid in enumerate(c.source_ids)}
    executable,remaining=router.executable_subset(table)
    front,_,mapping=c.front(table,executable,remaining,c.mapping)
    step=router.try_order(list(front),front,c.width,c.height,list(c.factories),mapping,False)
    kw=dict(order_fraction=1,crit_dict=router.build_crit_dict_fast(list(table.values())),
        temperature=10,cooling_rate=.1,termination_temp=.1,initial_order='random',reward_name='criticality',take_first_ms=False)
    return table,front,step,kw


def test_real_cold_supply_forecast_keeps_actual_state_and_rng(routers):
    actual,future=routers
    c=helpers.clock(actual,[('t',[0]),('t',[1])],factories=[1])
    table,front,step,kw=setup(c,actual)
    assert len(step)==1 and c.now==10
    state=m.state_hash(c);rng=m.rng_hash()
    r=m.forecast(c,step,table,front,kw,future)
    assert r['complete'] and r['native_decisions']==1
    assert sum(e['action']=='prepare_magic' for e in r['new_events'])==1
    assert r['group_finish']>c.now+10
    assert state==m.state_hash(c) and rng==m.rng_hash() and r['rng_before_sha256']==r['rng_restored_sha256']


def test_future_decision_budget_never_reports_partial_quality(routers):
    actual,future=routers
    c=helpers.clock(actual,[('t',[0]),('t',[1])],factories=[1])
    table,front,step,kw=setup(c,actual)
    r=m.forecast(c,step,table,front,kw,future,{**m.LIMITS,'future_native_decisions':0})
    assert not r['complete'] and r['group_finish'] is None
    assert r['reason']=='future native decision budget'


def test_future_clock_budget_does_not_become_a_hardware_cap(routers):
    actual,future=routers
    c=helpers.clock(actual,[('t',[0]),('t',[1])],factories=[1])
    table,front,step,kw=setup(c,actual)
    r=m.forecast(c,step,table,front,kw,future,{**m.LIMITS,'future_clock_steps':0})
    assert not r['complete'] and r['group_finish'] is None
    assert c.max_steps==10000


def test_parallel_group_scores_completion_not_just_launch_count(routers):
    actual,future=routers
    c=helpers.clock(actual,[('cx',[0,1]),('cx',[2,3])],qubits=4,
        mapping=[(0,8),(1,10),(2,36),(3,38)])
    table,front,step,kw=setup(c,actual)
    assert len(step)==2
    r=m.forecast(c,step,table,front,kw,future)
    assert r['complete'] and r['group_finish']==2 and r['final_now']==1
    assert r['native_decisions']==0


def test_pool_fallback_preserves_all_candidates_and_native_choice():
    rows=[dict(step=[1],r1=10,forecast=dict(complete=True,group_finish=2)),
        dict(step=[2],r1=1,forecast=dict(complete=False,group_finish=None))]
    assert m.group_rank(rows,1)==1 and len(rows)==2


def test_earlier_completion_can_win_without_native_r1_filter_and_ties_keep_native():
    rows=[dict(step=[1],r1=10,forecast=dict(complete=True,group_finish=20)),
        dict(step=[2],r1=1,forecast=dict(complete=True,group_finish=10))]
    assert m.group_rank(rows,0)==1
    rows[0]['forecast']['group_finish']=10;rows[1]['r1']=10
    assert m.group_rank(rows,1)==1


def test_original_remaining_gate_order_retains_infeasible_front(routers):
    actual,_=routers
    table={0:[0],1:[0],2:[1],3:[1]}
    retained=m.retained_table(actual,table,{2:[1]})
    assert list(retained)==[0,1,3]
    assert list(m.after_table(table,{2:[1]},retained,[(2,[1],[4,5])]))==[0,1,3]
