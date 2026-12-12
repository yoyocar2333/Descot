"""Post-hoc complete Simon resource certificate; never a prospective scorer.

Compiler freeze remains unchanged. This reader reuses the already-qualified
12/11 event-DAG implementation; all path/search entry points are forbidden.
"""
import importlib.util,json,gzip,sys,time
from pathlib import Path
OUT=Path(__file__).resolve().parents[1];ROOT=OUT.parents[1]
sys.path.insert(0,str(ROOT))
from native_trace import sha
from run_native_identity_move import binary,save
helper=ROOT/'results/ta_event_graph_2026-12-11/run.py'
spec=importlib.util.spec_from_file_location('ccx_resource_certificate',helper)
reader=importlib.util.module_from_spec(spec);spec.loader.exec_module(reader)


def analyze():
    paths=['input.json','timeline.json','native.json','pool.json.gz','protocol.json']
    identity=dict(design='post-hoc saved-plan certificate,not pre-search prediction or new routing',
        code_sha256=sha(Path(__file__).read_bytes()),qualified_helper_sha256=sha(helper.read_bytes()),
        input_sha256={path:sha((OUT/path).read_bytes()) for path in paths})
    p=OUT/'analysis/protocol.json'
    if p.exists():assert binary(identity)==p.read_bytes()
    else:save(p,identity)
    i=json.loads((OUT/'input.json').read_text());t=json.loads((OUT/'timeline.json').read_text());n=json.loads((OUT/'native.json').read_text())
    case=dict(name='complete_simon',program=i['program'],architecture=i['architecture'],mapping=i['mapping'],timeline=t,steps=n['steps'])
    began=time.perf_counter();supply,_=reader.replay(case);graph=reader.event_graph(case,supply);seconds=time.perf_counter()-began
    pools=json.loads(gzip.decompress((OUT/'pool.json.gz').read_bytes()));rows=[]
    for row in pools:
        geometries={tuple(sorted((rid,tuple(q),tuple(path)) for rid,q,path in c['step'])) for c in row['candidates']}
        source_sets={tuple(sorted(r[0] for r in c['step'])) for c in row['candidates']}
        rows.append(dict(time_step=row['time_step'],ordered_candidates=len(row['candidates']),
            unordered_geometries=len(geometries),source_subsets=len(source_sets),
            raw_orders=len(row['raw_trials'])))
    arch=i['architecture'];data=set(dict(i['mapping']).values());factories=set(arch['magic_states']);allocated=0
    for time_step in range(t['time_step']):
        occupied=data|factories
        for lease in t['reservations']:
            if lease['start']<=time_step<lease['end']:occupied|=set(lease['tiles'])
        allocated+=len(occupied)
    return dict(identity=identity,supply_trace=supply,event_graph=graph,candidate_diagnostics=rows,
        geometry=dict(data_patch_steps=t['time_step']*len(data),protected_idle_patch_steps=sum(len(r['protected_idle_steps']) for r in t['data_lifetimes']),
            allocated_union_tile_steps=allocated,reserved_lease_tile_steps=sum((r['end']-r['start'])*len(r['tiles']) for r in t['reservations']),
            board_area=arch['width']*arch['height'],declared_data=len(data),reserved_factory_sites=len(factories),
            rule='Union of all live data,all reserved original factory sites and all overlapping intermediate leases; no double counting'),
        scope='Ex-post observed demand/resource policy and fixed paths. Source-only36 is not an achievable optimum or proof of102steps improvement potential.',
        new_mapping_calls=0,new_routes=0,new_physical_compiles=0,new_shots=0),seconds


if __name__=='__main__':
    value,seconds=analyze();p=OUT/'analysis/certificate.json'
    if p.exists():assert binary(value)==p.read_bytes();print('PASS saved Simon full event-DAG/resource/pool certificate')
    else:save(p,value);save(OUT/'analysis/timing.json',dict(posthoc_certificate_wall_seconds=seconds));print('Saved posthoc certificate',seconds,'seconds')
