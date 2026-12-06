from copy import deepcopy
from itertools import permutations
from pathlib import Path
from types import SimpleNamespace

import pytest
import stim

from native_graphstate import expand_source, native_order_control, original_event_ledger, qualify_boundary, surfaces_for
from native_random_readout import qualification_cases

SOURCE=Path('benchmarks/public_2026-12-07/mqt/graphstate_n4_d2_s1.qasm')


def test_complete_public_cz_decomposition_preserves_every_macro_and_output(tmp_path):
    p=expand_source(SOURCE,tmp_path/'expanded.qasm')
    assert p['original_operation_counts']=={'h':4,'cz':4,'barrier':1,'measure':4}
    assert p['operation_counts']=={'h':12,'cx':4,'barrier':1,'measure':4}
    assert len(p['source_expansion'])==13 and len(p['operations'])==21
    assert sorted(i for row in p['source_expansion'] for i in row['expanded_ids'])==list(range(21))
    for row in p['source_expansion']:
        parts=[p['operations'][i] for i in row['expanded_ids']]
        if row['name']=='cz':assert [o['name'] for o in parts]==['h','cx','h']
        for pred in row['original_predecessors']:
            assert p['source_expansion'][pred]['expanded_ids'][-1] in parts[0]['predecessors']
    cases=qualification_cases(p)
    assert len(cases)==9 and sorted(t['id'] for c in cases for t in c['targets'])==[f'X{q}' for q in range(4)]+[f'Z{q}' for q in range(4)]
    assert next(c for c in cases if c['id']=='original_z')['targets']==[]


def test_unsupported_original_source_cannot_be_admitted_as_a_clifford_kernel(tmp_path):
    p=tmp_path/'input.qasm';p.write_text(SOURCE.read_text().replace('h q[0];','t q[0];',1))
    with pytest.raises(ValueError,match='Unsupported full'):expand_source(p,tmp_path/'expanded.qasm')


def fake_router(omit=False):
    r=SimpleNamespace()
    r.try_order=lambda order,front: [[i,front[i],[10+i]] for i in order]
    def best(gates,front):
        choices=[r.try_order(list(order),front) for order in permutations(range(len(front))) if not omit or order[0]==0]
        return choices[0],len(choices)
    r.best_realizable_set_found=best
    return r


@pytest.mark.parametrize('mode,expected',[
    ('author',[0,1]),('native_order_ascending',[0,1]),('native_order_descending',[1,0])])
def test_controls_choose_only_actually_tested_native_orders_without_extra_search(mode,expected):
    r=fake_router();best=r.best_realizable_set_found;trial=r.try_order
    with native_order_control(r,mode) as record:
        step,count=r.best_realizable_set_found({0:[0,2],1:[1,3]},{0:[0,2],1:[1,3]})
    assert [row[0] for row in step]==expected and count==2
    assert len(record['all_trial_calls'])==2 and len(record['fronts'])==1
    assert r.best_realizable_set_found is best and r.try_order is trial


def test_absent_native_order_is_rejected_and_hooks_restore():
    r=fake_router(omit=True);best=r.best_realizable_set_found;trial=r.try_order
    with pytest.raises(ValueError,match='absent'):
        with native_order_control(r,'native_order_descending'):
            r.best_realizable_set_found({0:[0,2],1:[1,3]},{0:[0,2],1:[1,3]})
    assert r.best_realizable_set_found is best and r.try_order is trial


def test_original_event_ledger_rejects_macro_dependency_violation(tmp_path):
    p=expand_source(SOURCE,tmp_path/'expanded.qasm')
    timeline=dict(events=[dict(**o,start_moment=o['id'],end_moment=o['id']+1) for o in p['operations']])
    result=original_event_ledger(p,timeline)
    assert len(result['source_events'])==13
    bad=deepcopy(timeline)
    row=next(r for r in p['source_expansion'] if r['name']=='cz' and any(p['source_expansion'][i]['name']=='cz' for i in r['original_predecessors']))
    bad['events'][row['expanded_ids'][0]]['start_moment']=0
    with pytest.raises(ValueError,match='macro gate'):original_event_ledger(p,bad)


def test_zero_deterministic_rank_is_not_a_missing_original_output_basis():
    c=stim.Circuit('QUBIT_COORDS(1,1) 0\nQUBIT_COORDS(1,9) 1\nR 0 1\nTICK\nH 0 1\nTICK\nM 0 1')
    meta=dict(logical_qubits=2,distance=1,logical_block_xy=[[0,0],[0,1]],input_bases='zz',output_bases='zz',external_flows=[])
    p=dict(logical_qubits=2)
    q=qualify_boundary(c,meta,p,[])
    assert q['deterministic_correlation_rank']==0 and q['original_readout_bits']==2
    with pytest.raises(ValueError,match='Missing required'):qualify_boundary(c,meta,p,[dict(id='Z0')])
    with pytest.raises(ValueError,match='Empty basis'):qualify_boundary(c,{**meta,'input_bases':'xz'},p,[])


def test_empty_observable_api_requires_both_uniform_source_and_empty_backend(tmp_path,monkeypatch):
    p=expand_source(SOURCE,tmp_path/'expanded.qasm');g=SimpleNamespace(to_zx_graph=lambda:None)
    spec=next(c for c in qualification_cases(p) if c['id']=='original_z')
    monkeypatch.setattr('native_graphstate.find_correlation_surfaces',lambda g:[])
    assert surfaces_for(g,p,spec)==[]
    wrong=deepcopy(p);wrong['operations']=[o for o in wrong['operations'] if o['name'] not in ('h','cx')]
    with pytest.raises(ValueError,match='empty observable list forbidden'):surfaces_for(g,wrong,spec)
    monkeypatch.setattr('native_graphstate.find_correlation_surfaces',lambda g:['unexpected'])
    with pytest.raises(ValueError,match='rank-zero mismatch'):surfaces_for(g,p,spec)
