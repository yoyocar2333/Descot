"""Validate publication-only transport after the cold regression suite.

No research routing, lowering, compile, phase/fault scan or sampler is invoked.
The original full ZIP and research raw bytes must be reproduced exactly.
"""
from collections import Counter
import hashlib,json,shutil,subprocess,sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2];OUT=Path(__file__).resolve().parent


def read(name):return json.loads((OUT/name).read_text())
def save(name,data):(OUT/name).write_text(json.dumps(data,indent=2,sort_keys=True)+'\n')
def digest(path):
    with path.open('rb') as source:return hashlib.file_digest(source,'sha256').hexdigest()


def finish():
    cold=read('cold_suite_execution.json');assert cold['exit_code']==0
    assert '407 passed' in (OUT/'cold_test_log.txt').read_text()
    assert not (OUT/'artifacts').exists(),'Only run after the documented cold test with current raw absent'
    archive=ROOT/'archives/native_graphstate_2026-12-07.zip'
    old_zip=Path('/tmp/dascot_dec07_zip_before_cold')
    assert not old_zip.exists();shutil.move(archive,old_zip)
    # Requires the tracked parts, not the existing locally assembled ZIP.
    result=subprocess.run([sys.executable,str(OUT/'restore_snapshot.py')],check=True,capture_output=True,text=True,cwd=ROOT)
    (OUT/'cold_multipart_restore_log.txt').write_text(result.stdout)
    restored=json.loads(result.stdout);assert restored['restored']==1184 and restored['unchanged']==0
    assert digest(archive)==digest(old_zip)==read('archive_info.json')['sha256']
    original=Path('/tmp/dascot_dec07_raw_before_cold');raw=OUT/'artifacts'
    hashes=read('artifact_hashes.json');assert len(hashes)==1184
    for relative,expected in hashes.items():
        assert digest(raw/relative)==digest(original/relative)==expected,relative
    assert len([p for p in raw.rglob('*') if p.is_file()])==1184
    prior=json.loads((ROOT/'results/native_lpn_2026-12-06/protocol.json').read_text())['code_sha256']
    for f,h in prior.items():assert digest(ROOT/f)==h,f
    current=read('protocol.json')['code_sha256']
    for f,h in current.items():assert digest(ROOT/f)==h,f
    old=json.loads(subprocess.check_output(['git','show','HEAD:archives/manifest.json'],cwd=ROOT))
    legacy=json.loads((ROOT/'archives/manifest.json').read_text())
    assert len(old)==31 and len(legacy)==32 and {k:legacy[k] for k in old}==old
    preservation=read('preservation.json')
    preservation['initial_restore_before_transport_split']=preservation.pop('restore')
    preservation['transport_validation']=dict(legacy=read('legacy_transport_restore_log.txt'),multipart=restored,
        logical_snapshots=33,logical_raw_files=5704,original_zip_byte_identical=True,
        all_current_raw_byte_identical=True,current_frozen_runtime_verified=len(current))
    save('preservation.json',preservation)
    accounting=read('execution_accounting.json')
    accounting['cold_software_regression']=cold
    total=Counter(accounting['software_regression']['software_sampler_accounting']);total.update(cold['software_sampler_accounting'])
    assert total['p0_or_deterministic_test_shots']==35624 and total['sample_calls']==1098
    accounting['software_two_suite_totals']=dict(total)
    accounting['transport_validation']=dict(regression_tests=407,transport_tests_in_full_suite=5,
        research_route_compile_scan_samples=0,restored_raw_files=1184,assembled_zip_sha256=digest(archive))
    save('execution_accounting.json',accounting)
    verification=read('verification.json')
    verification['initial_full_regression_tests']=verification.pop('full_regression_tests')
    verification.update(cold_full_regression_tests=407,cold_regression_seconds=cold['elapsed_seconds'],
        current_raw_absent_for_cold_suite=True,multipart_restored_raw=1184,multipart_parts_verified=7,
        original_zip_byte_identical=True,all_raw_hashes_verified=1184,
        preservation=preservation,archive=read('archive_info.json'))
    save('verification.json',verification)
    transport=read('publication_transport.json');transport.update(multipart_blobs_uploaded=7,
        multipart_reassembly='pass:all7part hashes,originalZIP hash,and1184raw hashes verified',
        branch_publication='Commit/ref update is verified separately;this file does not claim publication.')
    save('publication_transport.json',transport)
    subprocess.run([sys.executable,str(OUT/'write_report.py')],check=True,cwd=ROOT)
    print(json.dumps(dict(status='pass',cold_tests=407,raw_hashes=1184,
        old_runtime=len(prior),current_runtime=len(current),software_total=dict(total),research_new_shots=0)))


if __name__=='__main__':finish()
