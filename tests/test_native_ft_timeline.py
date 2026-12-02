"""Full-source integrity and corruption rejection without research rerouting."""
import copy
import json
from pathlib import Path
from types import SimpleNamespace
import zipfile

import pytest
import stim
from tqec.compile.tree.node import LayerNode

from run_original_objective import complete_source
from native_ft_timeline import (native_geometry, lower_native_order, parity_records,
                                materialize_pauli_fault, observe_compiler_slices, compiler_timeline)
from public_clifford import load_program, graph_program

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'benchmarks/public_2026-11-02/qasmbench/hs4_n4.qasm'


def fixture():
    p=complete_source(SOURCE);a,m=native_geometry(p)
    left=[11,22,33,34,35];right=[83,94,105,106,107]
    steps=[[[0,[0,1],left],[1,[2,3],right]],[[3,[2,3],right],[2,[0,1],left]]]
    return p,a,m,steps


def test_complete_source_and_native_parallel_groups_retained():
    p,a,m,s=fixture();plan,cert=lower_native_order(p,a,m,s)
    assert sorted(i for l in plan['layers'] for i in l['operation_ids'])==list(range(32))
    assert [l['operation_ids'] for l in plan['layers'] if l['kind']=='cx']==[[8,9],[20,21]]
    assert sum(l['kind']=='h' for l in plan['layers'])==7
    assert len(cert)==4 and cert[0]['native_control_vector']!=cert[0]['backend_control_vector']
    assert p['operation_counts']=={'cx':4,'h':20,'measure':4,'x':4}


def test_wrong_native_port_and_incomplete_route_rejected():
    p,a,m,s=fixture();bad=copy.deepcopy(s);bad[0][0][2][0]=1
    with pytest.raises(ValueError,match='control boundary|non-grid'):
        lower_native_order(p,a,m,bad)
    with pytest.raises(ValueError,match='exactly once'):
        lower_native_order(p,a,m,s[:1])


def test_missing_dependency_and_unsupported_source_rejected(tmp_path):
    p,a,m,s=fixture();bad=copy.deepcopy(p);bad['operations'][0]['predecessors']=[31]
    with pytest.raises(ValueError):lower_native_order(bad,a,m,s)
    for gate in ('t q[0];','measure q[0] -> c[0]; if(c==1) x q[1];'):
        source=tmp_path/'unsupported.qasm'
        source.write_text('OPENQASM 2.0; include "qelib1.inc"; qreg q[2]; creg c[2]; '+gate+' cx q[0],q[1]; measure q -> c;')
        with pytest.raises(ValueError):load_program(source)


def test_observer_restored_after_exception():
    original=LayerNode._generate_circuits_with_potential_polygons_stream
    fake=SimpleNamespace(_root=SimpleNamespace(children=[]))
    with pytest.raises(RuntimeError):
        with observe_compiler_slices(fake):raise RuntimeError('expected')
    assert LayerNode._generate_circuits_with_potential_polygons_stream is original


def test_absolute_measurement_parity_and_deterministic_faults():
    c=stim.Circuit('R 0\nM 0\nOBSERVABLE_INCLUDE(0) rec[-1]\nM 0\nOBSERVABLE_INCLUDE(0) rec[-1]\nDETECTOR rec[-1] rec[-2]')
    assert parity_records(c)==([[0,1]],[[0,1]])
    noisy=stim.Circuit('R 0\nX_ERROR(1) 0\nM 0')
    # Stim flows deliberately ignore noise, so a true Pauli probe is essential.
    assert noisy.has_flow(stim.Flow(measurements=[0]))
    deterministic=materialize_pauli_fault(noisy)
    assert not deterministic.has_flow(stim.Flow(measurements=[0]))
    assert deterministic.has_flow(stim.Flow(input=stim.PauliString('-'),measurements=[0]))
    with pytest.raises(ValueError):materialize_pauli_fault(stim.Circuit('X_ERROR(0.1) 0'))


def test_published_timeline_reconstruction_and_tamper_rejection():
    archive=ROOT/'archives/native_ft_timeline_2026-12-02.zip'
    if not archive.exists():pytest.skip('Fresh pre-execution checkout; published raw test requires artifact ZIP')
    prefix='results/native_ft_timeline_2026-12-02/artifacts/'
    with zipfile.ZipFile(archive) as z:
        def read(name):return json.loads(z.read(prefix+name))
        p=read('input.json')['program'];plan=read('plan.json');meta=read('meta.json')
        circuit=stim.Circuit(z.read(prefix+'ideal.stim').decode())
        chunks={int(Path(n).stem):[stim.Circuit(z.read(n).decode())] for n in z.namelist() if '/slices/' in n}
        expected=read('timeline.json')
    graph,_,_=graph_program(p,plan)
    timeline=compiler_timeline(p,plan,graph,meta,circuit,chunks)
    assert timeline==expected
    metrics=timeline['metrics']
    assert (metrics['scmr_routing_time_steps'],metrics['h_layers'],metrics['template_blocks_z'],metrics['stim_ticks'],metrics['emitted_moments'])==(2,7,27,636,637)
    assert len(timeline['logical_h_wall_changes'])==20 and len(timeline['events'])==32
    assert all(q['start_moment']==0 and q['end_moment']==637 for q in timeline['data_lifetimes'])
    assert metrics['ls_makespan_tau'] is None and metrics['qec_rounds'] is None
    bad=copy.deepcopy(chunks);bad[0][0].append('TICK')
    with pytest.raises(ValueError,match='reconstruct'):
        compiler_timeline(p,plan,graph,meta,circuit,bad)
