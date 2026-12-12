import importlib.util,signal,time
from pathlib import Path
from types import SimpleNamespace
import pytest

ROOT=Path(__file__).resolve().parents[1];FOLDER=ROOT/'results/native_reward_cpu_2026-12-13'
def load(path,name):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

budget=load(FOLDER/'cpu_budget.py','budget_contract')


@pytest.mark.parametrize('limit',[0,-1,float('nan'),float('inf')])
def test_invalid_cpu_acceptance_limits_rejected(limit):
    with pytest.raises(ValueError):budget.CPUBudget(limit)


def test_final_cpu_check_rejects_result_even_if_timer_delivery_late():
    old=signal.getsignal(signal.SIGPROF);values=iter([0.,1.1]);guard=budget.CPUBudget(1.,cpu_clock=lambda:next(values))
    with pytest.raises(budget.CPUExceeded,match='Final CPU acceptance'):
        with guard:pass
    assert not guard.accepted and guard.record()['consumed_cpu_seconds']==1.1
    assert signal.getitimer(signal.ITIMER_PROF)==(0.,0.) and signal.getsignal(signal.SIGPROF)==old


def test_real_cpu_timer_preempts_busy_work_and_restores_handler():
    old=signal.getsignal(signal.SIGPROF);guard=budget.CPUBudget(.01)
    with pytest.raises(budget.CPUExceeded):
        with guard:
            target=time.process_time()+.2
            while time.process_time()<target:pass
    assert guard.elapsed_cpu<.15 and not guard.accepted
    assert signal.getitimer(signal.ITIMER_PROF)==(0.,0.) and signal.getsignal(signal.SIGPROF)==old


def test_existing_profiling_timer_preserved_without_override():
    old=signal.getitimer(signal.ITIMER_PROF);handler=signal.getsignal(signal.SIGPROF)
    try:
        signal.setitimer(signal.ITIMER_PROF,10)
        with pytest.raises(RuntimeError,match='already-active'):
            with budget.CPUBudget(1):pass
        assert signal.getitimer(signal.ITIMER_PROF)[0]>9
        assert signal.getsignal(signal.SIGPROF)==handler
    finally:signal.setitimer(signal.ITIMER_PROF,*old)


def test_exception_and_checkpoint_restore_all_callbacks():
    callback=lambda *a:42;router=SimpleNamespace(route_gate=callback,try_order=callback,best_realizable_set_found=callback)
    clock=SimpleNamespace(commit=callback);values=iter([0.,.1,1.1,1.2]);guard=budget.CPUBudget(1,cpu_clock=lambda:next(values))
    with pytest.raises(budget.CPUExceeded,match='checkpoint'):
        with guard:
            with guard.checkpoints(router,clock):router.route_gate()
    assert not guard.accepted
    assert all(getattr(router,name) is callback for name in ('route_gate','try_order','best_realizable_set_found'))
    assert clock.commit is callback
    with pytest.raises(ValueError):
        with budget.CPUBudget(1):raise ValueError('synthetic compiler error')
    assert signal.getitimer(signal.ITIMER_PROF)==(0.,0.)


@pytest.mark.parametrize('method,chosen',[('criticality',0),('gates_routed',1)])
def test_literal_native_reward_strict_tie_and_observer_restore(method,chosen):
    run=load(FOLDER/'run.py','native_reward_contract_'+method)
    steps=[[(1,[1],[21])],[(0,[0],[20])]]
    router=SimpleNamespace(criticality_fast=lambda s,r,c:sum(c[x[0]] for x in s),gates_routed=lambda s,r,c:len(s))
    router.try_order=lambda order,*a:steps[order[0]]
    def best(gates,executable,arch,mapping,**kwargs):
        options=[router.try_order([i],executable,0,0,[],mapping,False) for i in range(2)]
        score=router.criticality_fast if kwargs['reward_name']=='criticality' else router.gates_routed
        return max(options,key=lambda s:score(s,{},kwargs['crit_dict'])),2
    router.best_realizable_set_found=best;old_try=router.try_order;old_reward=router.criticality_fast
    clock=SimpleNamespace(now=0,mapping={0:20,1:21},orientation={0:0,1:0},factories={},pending=[],done=set(),started=set(),source_events={},reservations=[])
    with run.observe(router,clock,method) as (rows,timing):
        result,count=router.best_realizable_set_found({0:[0],1:[1]},{0:[0],1:[1]},{}, {},crit_dict={0:10,1:1},reward_name=method)
        assert result[0][0]==chosen and count==2
        assert len(rows[0]['raw_trials'])==len(rows[0]['candidates'])==2
        clock.factories[22]={'state':'ready'}
        assert rows[0]['state']['factories']=={}  # Frozen state must not alias live inventory.
    assert router.try_order is old_try and router.best_realizable_set_found is best and router.criticality_fast is old_reward
