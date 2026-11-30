"""Recheck archived native observer records, with zero new routing or shots."""
import json
from pathlib import Path
import subprocess
import zipfile

from core import COMMIT
from native_trace import ROOT, ROUTER, ORIGINAL_SHA, sha, load_router, ledger
from run_native_trace import cases, OUT
from run_original_objective import trace_source


def verify(out=OUT):
    protocol=json.loads((out/'protocol.json').read_text())
    frozen=json.loads((out/'freeze.json').read_text())
    assert sha((out/'protocol.json').read_bytes())==frozen['protocol_sha256']
    for f,h in protocol['code_sha256'].items():
        assert sha((ROOT/f).read_bytes())==h,f
    assert sha((ROOT.parent/'external/wisq'/ROUTER).read_bytes())==ORIGINAL_SHA
    assert subprocess.check_output(['git','-C',str(ROOT.parent/'external/wisq'),'rev-parse','HEAD'],text=True).strip()==COMMIT
    assert sha((ROOT.parent/'external/wisq/src/wisq/architecture.py').read_bytes())==protocol['architecture_sha256']
    router=load_router(ROOT.parent/'external/wisq','native_trace_verification')
    source_cases={c['id']:c for c in cases()}
    index=json.loads((out/'index.json').read_text())
    assert len(index)==84 and len({(r['instance'],r['seed']) for r in index})==84
    events=[json.loads(s) for s in (out/'journal.jsonl').read_text().splitlines()]
    assert len(events)==504
    keys=[(e['instance'],e['seed'],e['mode'],e['status']) for e in events]
    assert len(set(keys))==504
    archive=ROOT/'archives/native_trace_2026-11-30.zip'
    manifest=json.loads((ROOT/'archives/manifest.json').read_text())[archive.name]
    assert sha(archive.read_bytes())==manifest['sha256']
    slots=operations=0
    with zipfile.ZipFile(archive) as z:
        assert len(z.namelist())==84
        for row in index:
            name=row['instance']+f'_s{row["seed"]:02}.json'
            raw=z.read('results/native_trace_2026-11-30/records/'+name)
            assert sha(raw)==row['record_sha256']
            r=json.loads(raw);c=source_cases[r['instance']]
            for k in ['program','architecture','mapping','input_sha256']:
                assert r[k]==c[k],k
            assert set(r['variants'])=={'untouched','patched_off','patched_on'}
            for mode,v in r['variants'].items():
                assert sha(json.dumps(v['steps']).encode())==v['schedule_sha256']==c['reference'][str(r['seed'])]
                assert (r['instance'],r['seed'],mode,'start') in keys
                assert (r['instance'],r['seed'],mode,'complete') in keys
                assert v['orders_tried']==v['order_evaluations']
                assert abs(v['timing']['routing_wall_seconds']-v['timing']['scorer_inclusive_seconds']-v['timing']['search_other_seconds'])<1e-9
            for k in ['rng_final_sha256','orders_tried','order_evaluations','gate_route_calls','score_calls','schedule_sha256']:
                assert len({v[k] for v in r['variants'].values()})==1,k
            v=r['variants']['patched_on']
            assert ledger(router,c['program'],c['architecture'],c['mapping'],v['steps'],v['observed'])==r['ledger']
            assert trace_source(c['program'],v['steps'])==r['source_trace']
            assert len(r['source_trace'])==len(c['program']['operations'])
            assert len(v['steps'])==row['slots']==row['depth']
            slots+=row['slots'];operations+=len(r['source_trace'])
    summary=json.loads((out/'summary.json').read_text())
    assert summary['routing_executions']==252 and summary['observed_slots']==slots
    assert summary['source_operation_occurrences']==operations
    assert summary['new_shots']==summary['physical_compilations']==summary['mu']==0
    print(f'PASS:84 frozen schedules ×3 variants;252 completed routes;{slots} slots;{operations} source-operation occurrences. Replay:0 new routing executions,0 new shots.')


if __name__=='__main__':
    verify()
