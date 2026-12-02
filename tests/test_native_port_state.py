import copy
import json
from pathlib import Path
import subprocess

import pytest

from native_trace import ROOT,ROUTER,load_router
from run_original_objective import complete_source
from native_ft_timeline import native_geometry
from native_port_state import FrontState,PortMapping,prefix_state,lower_native,graph_native,unchanged_search


def fixture():
    p=complete_source(ROOT/'benchmarks/public_2026-11-02/qasmbench/hs4_n4.qasm');a,m=native_geometry(p)
    steps=[[[0,[0,1],[1,2,13,24,35]],[1,[2,3],[73,74,85,96,107]]],
           [[3,[2,3],[83,84,85,86,97]],[2,[0,1],[11,12,13,14,25]]]]
    adapter=FrontState(p,m);states=[]
    remaining=dict(enumerate(p['routing_gates']))
    for step in steps:
        executable={gid:remaining[gid] for gid,_,_ in step}
        adapter(remaining,executable,dict(m));states.append(adapter.states[-1])
        remaining={gid:g for gid,g in remaining.items() if gid not in executable}
    return p,a,m,steps,states


def test_full_dag_prefix_changes_ports_without_changing_positions():
    p,a,m,s,states=fixture()
    assert states[0]['orientations']==[1,0,1,0]
    assert states[1]['orientations']==[0,1,0,1]
    assert states[0]['mapped_faces']==states[1]['mapped_faces']
    mapping=PortMapping(dict(m),states[0]['orientations'])
    assert dict(mapping)==dict(m) and mapping.orientations==(1,0,1,0)


def test_exact_native_paths_lift_without_new_xy_or_dropped_source():
    p,a,m,s,states=fixture();plan,routes=lower_native(p,a,m,s,states)
    assert sorted(i for l in plan['layers'] for i in l['operation_ids'])==list(range(32))
    for r in routes.values():
        assert set(map(tuple,r['full_native_xy']))=={tuple(v[:2]) for v in r['path3d']}
    graph,_,meta=graph_native(p,plan,routes)
    assert len(meta['instruction_trace'])==32 and meta['output_z']==27
    assert len(graph.cubes)==136 and meta['verified_fault_distance'] is None


def test_corrupt_state_and_original_fixed_ports_fail_closed():
    p,a,m,s,states=fixture();bad=copy.deepcopy(states);bad[0]['orientations'][0]^=1
    with pytest.raises(ValueError,match='port state'):lower_native(p,a,m,s,bad)
    bad=copy.deepcopy(s);bad[0][0][2]=[11,12,23,34,35]
    with pytest.raises(ValueError,match='walls'):lower_native(p,a,m,bad,states)


def test_native_search_functions_unchanged(tmp_path):
    before=(ROOT.parent/'external/wisq'/ROUTER).read_bytes()
    target=tmp_path/ROUTER;target.parent.mkdir(parents=True);target.write_bytes(before)
    subprocess.run(['git','init','-q',str(tmp_path)],check=True)
    for patch in ['wisq-native-trace-v1.patch','wisq-native-port-state-v1.patch']:
        subprocess.run(['git','-C',str(tmp_path),'apply',str(ROOT/'patches'/patch)],check=True)
    after=target.read_bytes()
    unchanged=unchanged_search(before,after)
    assert {'try_order','best_realizable_set_found','criticality_fast','shortest_path'}<=set(unchanged)


def test_frontier_rejects_missing_full_dependency_and_movement():
    p,a,m,s,states=fixture();adapter=FrontState(p,m)
    with pytest.raises(ValueError,match='frontier'):adapter(dict(enumerate(p['routing_gates'])),{0:p['routing_gates'][0]},dict(m))
    bad=dict(m);bad[0]+=1
    with pytest.raises(ValueError,match='Position'):adapter(dict(enumerate(p['routing_gates'])),{0:p['routing_gates'][0],1:p['routing_gates'][1]},bad)
