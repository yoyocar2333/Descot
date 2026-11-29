"""Independent full-artifact replay for the common BV PPM experiment.

No compilation or sampler API is used. Recompute circuits, both-output DEMs,
physical fault responses, full occupancy and common-device transformations.
"""
from collections import Counter
import json
import math
from pathlib import Path
import time
import stim
import pymatching

from circls_native_control import evaluate,basis_view,rank,load_author
from circls_partial_control import record_fault
from common_physical_pool import remap
from run_circls_native_control import sha,normalize,save
from run_common_ppm_bv import ROOT,DEFAULT,PROTOCOL


def verify(output=DEFAULT,repo=ROOT.parent/'external/CircLS'):
    load_author(repo)
    from circls.metrics import circuit_stats
    from circls.tools.evaluate import inject_uniform_noise
    start=time.perf_counter()
    freeze=json.loads((output/'freeze.json').read_text())
    for name,h in freeze['common_code_sha256'].items():
        assert sha((ROOT/name).read_bytes())==h,name
    assert json.loads((output/'protocol.json').read_text())==PROTOCOL
    records=[json.loads(p.read_text()) for p in sorted(output.glob('ppm??_m?.json'))]
    assert len(records)==16
    assert {(r['candidate_id'],r['input_mask']) for r in records}=={
        (c['id'],mask) for c in PROTOCOL['candidates'] for mask in range(8)}
    for r in records:
        assert Counter(r['source_instruction_trace'])==Counter(range(13))
        assert len(r['original_output_mapping'])==2
        assert [o['qubit'] for o in r['original_output_mapping']]==[1,2]
        assert r['native_program']['num_data']==3
        assert r['native_placement']==PROTOCOL['common_placement']
        assert r['native_lifetimes']==PROTOCOL['lifetime']
        assert all(g['actual']==g['expected'] for g in r['full_source_generators'])
        assert len(r['full_source_generators'])==6
        objects={}
        for name in ('native_ideal','ideal','noisy','dem'):
            ext='.dem' if name=='dem' else '.stim';h=r[name+'_sha256']
            data=(output/'artifacts'/(h+ext)).read_bytes();assert sha(data)==h
            objects[name]=stim.DetectorErrorModel(data.decode()) if name=='dem' else stim.Circuit(data.decode())
        assert str(basis_view(objects['native_ideal'],r['literal_output_specs']))==str(objects['ideal'])
        assert str(inject_uniform_noise(objects['ideal'],.001))==str(objects['noisy'])
        assert str(objects['noisy'].detector_error_model(decompose_errors=True))==str(objects['dem'])
        assert objects['dem'].num_observables==2
        pymatching.Matching.from_detector_error_model(objects['dem'])
        assert len(objects['noisy'].shortest_graphlike_error())==r['graphlike_distance']==3
        specs=r['literal_output_specs'];got=evaluate(objects['native_ideal'].reference_sample(),specs)
        assert got==r['expected_outputs']==r['physical_outputs']
        assert rank([sum(1<<i for i in ids) for ids,_ in specs])==2
        for fault in r['physical_faults']:
            altered=evaluate(record_fault(objects['native_ideal'],fault['record']).reference_sample(),specs)
            delta=sum((a^b)<<k for k,(a,b) in enumerate(zip(got,altered)))
            assert delta==fault['expected_flip_mask']==fault['actual_flip_mask']
        assert normalize(circuit_stats(objects['native_ideal']))==r['physical_resources']['circuit']
        # Both early and late unused PPM windows are included under common birth/end.
        ledger=r['protected_idle_ledger'];assert ledger['total_lifetime_patch_layers']==6
        assert ledger['protected_idle_patch_layers']==2
        assert all(p['lifetime']==[0,1] for p in ledger['patches'])
        assert r['shots']==0 and r['counts'] is None and r['confidence_interval'] is None
        assert r['units']['qec_rounds'] is None
        t=r['timing'];assert math.isclose(t['physical_compile_inclusive_seconds'],
            t['native_route_result_seconds']+t['compile_other_seconds'],rel_tol=1e-12)
    pool=json.loads((output/'candidate_pool.json').read_text())
    assert {r['candidate_id'] for r in pool}=={'ppm01','ppm10'}
    assert sum(r['is_native_reference'] for r in pool)==1
    device=json.loads((output/'device.json').read_text());assert device['hardware_capacity'] is None
    for row in pool:
        r=next(r for r in records if r['key']==row['candidate_id']+'_m0')
        for name in ('ideal','noisy'):
            original=stim.Circuit((output/'artifacts'/(r[name+'_sha256']+'.stim')).read_text())
            mapped,_=remap(original,device['coordinates'])
            h=row['common_'+name+'_sha256'];assert sha(str(mapped).encode())==h
            assert (output/'artifacts'/(h+'.stim')).read_text()==str(mapped)
            assert str(mapped.detector_error_model(decompose_errors=True))==str(original.detector_error_model(decompose_errors=True))
    events=[json.loads(s) for s in (output/'journal.jsonl').read_text().splitlines()]
    assert Counter(e['event'] for e in events)=={'compile_started':16,'compile_finished':16}
    assert Counter(e['key'] for e in events)==Counter({r['key']:2 for r in records})
    selections=json.loads((output/'selections.json').read_text())
    assert all(s['budget']==s['row_evaluations']==2 for s in selections)
    summary=json.loads((output/'summary.json').read_text())
    assert summary['new_shots']==0 and summary['mu']==0 and not summary['held_out_sampling_allowed']
    result=dict(status='PASS',complete_records=16,original_outputs=2,data_patches=3,
        signed_input_checks=16,source_generator_comparisons=96,physical_fault_probes=32,
        full_noise_dem_replays=16,full_physical_occupancy_replays=16,common_device_dem_replays=4,
        compile_started=16,compile_finished=16,new_compiles=0,new_shots=0,
        counts=None,confidence_interval=None,seconds=time.perf_counter()-start,
        scope='Exact full-artifact replay, not Monte Carlo or decoded-error-rate evidence')
    save(output/'independent_verification.json',result);print(json.dumps(result,indent=2))
    return result


if __name__=='__main__':verify()
