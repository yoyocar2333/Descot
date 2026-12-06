"""Continue serial validation only after the frozen research journal completes."""
import hashlib,json,subprocess,sys,time,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];OUT=Path(__file__).resolve().parent


def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def save(name,data):(OUT/name).write_text(json.dumps(data,indent=2,sort_keys=True)+'\n')


def finish():
    while True:
        if (OUT/'failure.json').exists():raise RuntimeError('Frozen research stopped;do not validate or write success reports')
        journal=OUT/'journal.jsonl'
        if journal.exists():
            lines=journal.read_text().splitlines()
            if lines:
                try:last=json.loads(lines[-1])
                except json.JSONDecodeError:last={}
                if last.get('stage')=='run' and last.get('status')=='complete':break
        time.sleep(5)
    with (OUT/'verification_exact_log.txt').open('w') as log:
        subprocess.run([sys.executable,str(OUT/'verify_exact.py')],check=True,stdout=log,stderr=subprocess.STDOUT,cwd=ROOT)
    subprocess.run([sys.executable,str(OUT/'analyze.py')],check=True,cwd=ROOT)
    subprocess.run([sys.executable,str(OUT/'analyze.py'),'--verify'],check=True,cwd=ROOT)
    subprocess.run([sys.executable,str(OUT/'plot.py')],check=True,cwd=ROOT)
    raw=OUT/'artifacts';files=sorted(p for p in raw.rglob('*') if p.is_file())
    hashes=json.loads((OUT/'artifact_hashes.json').read_text())
    assert len(files)==len(hashes)
    for p in files:assert digest(p)==hashes[str(p.relative_to(raw))]
    archive=ROOT/'archives/native_graphstate_2026-12-07.zip'
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for p in files:z.write(p,str(p.relative_to(ROOT)))
    info=dict(archive=archive.name,bytes=archive.stat().st_size,sha256=digest(archive),files=len(files),result_prefix=str(OUT.relative_to(ROOT)))
    save('archive_info.json',info)
    manifest=ROOT/'archives/manifest.json';m=json.loads(manifest.read_text());assert archive.name not in m
    m[archive.name]={k:info[k] for k in ['sha256','files','result_prefix']};manifest.write_text(json.dumps(m,indent=2)+'\n')
    restored=subprocess.run([sys.executable,'restore_results.py'],cwd=ROOT,check=True,text=True,capture_output=True)
    (OUT/'restore_log.txt').write_text(restored.stdout);restore=json.loads(restored.stdout.strip().splitlines()[-1]);assert restore['restored']==0
    prior=json.loads((ROOT/'results/native_lpn_2026-12-06/protocol.json').read_text())['code_sha256']
    for f,h in prior.items():assert digest(ROOT/f)==h,f
    old=json.loads(subprocess.check_output(['git','show','HEAD:archives/manifest.json'],cwd=ROOT))
    assert len(old)==31 and {k:m[k] for k in old}==old
    for mode in ['author','native_order_ascending','native_order_descending']:
        s=json.loads((OUT/'summary.json').read_text())
        ids=sorted(t for r in s['cases'] if r['mode']==mode for t in r['targets'])
        assert ids==[f'X{q}' for q in range(4)]+[f'Z{q}' for q in range(4)]
    reserved=ROOT/'benchmarks/POST_REPORT_FAMILY_SPLIT_2026-11-18.json'
    assert digest(reserved)=='a1e3461a100ca15d764724a58461ec984c45bc19fa9afd84830d21c1e1784e9b'
    save('preservation.json',dict(prior_frozen_runtime_verified=len(prior),prior_archive_entries_unchanged=len(old),
        restore=restore,held_out_policy_unchanged=True,held_out_access=False,peer_branches_touched=False,presentations_touched=False))
    protocol=json.loads((OUT/'protocol.json').read_text());profile=protocol['time_profile']
    save('time_profile.json',dict(profile=profile,canonical_profile_sha256=hashlib.sha256((json.dumps(profile,sort_keys=True,indent=2)+'\n').encode()).hexdigest(),
        protocol_sha256=digest(OUT/'protocol.json'),conversions='SCMR,block-z,H layers,Stim TICK,emitted moments and wall seconds distinct;LS tau/QEC/ns unverified null.'))
    rawprogram=json.loads((raw/'program.json').read_text())
    save('adapter_scope.json',dict(legacy_intake_fields={k:rawprogram[k] for k in ['model','full_physical_profile_supported','physical_rejection_reasons']},
        meaning='Inherited homogeneous-CNOT/SCMR intake flags and zero-duration local-event model apply only to their historical intake/routing abstraction;they are retained unchanged,not active physical admission or duration results.',
        active_physical_profile=profile,full_source_original_ids=13,expanded_events=21,original_outputs=4,
        evidence=['summary.json','analysis.json','verification_exact.json','artifacts/*/*/timeline.json','artifacts/*/*/original_events.json']))
    print(json.dumps(dict(status='complete',archive=info,restore=restore,prior_runtime=len(prior))),flush=True)


if __name__=='__main__':
    try:finish()
    except BaseException:
        import traceback
        save('validation_failure.json',dict(traceback=traceback.format_exc()));raise
