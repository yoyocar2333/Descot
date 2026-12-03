"""Check five peer supplements against the unchanged XZ prototype and report."""
from pathlib import Path
from dataclasses import asdict
import argparse
import hashlib
import importlib.metadata
import json
import platform
import runpy
import subprocess
import sys
import time
import zipfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
XZ='55d85e4385d5ebb3f6f455d96f97e97910079192'
SUP='eed8107d0e657193f33a99edc1e7462d265ec260'
NAMES=['qft_n16','ghz_n20','adder_n28_clifford_t','random_clifford_t_n32']
CONFIGS={'compact':dict(mode='move_plus_freemove',layout_mode='compact_quad',center_width=1),
         'throughput':dict(mode='move_plus_freemove',layout_mode='quad_island',center_width=3)}
PATHS=['clean/benchmarks/qft_n16.qasm','benchmarks/ghz_n20.qasm',
       'clean/benchmarks/adder_n28_clifford_t.qasm','clean/benchmarks/random_clifford_t_n32.qasm',
       'recycle/pure2_missing4.json']


def sha(b):return hashlib.sha256(b).hexdigest()
def data(v):return (json.dumps(v,sort_keys=True,indent=2)+'\n').encode()
def save(name,v):(HERE/name).write_bytes(data(v))
def git(ref,path):return subprocess.check_output(['git','show',ref+':'+path],cwd=ROOT)


def prepare():
    if (HERE/'protocol.json').exists():raise FileExistsError('Frozen review already exists')
    prior=ROOT/'reviews/xz_tactical_2026-12-03'
    with zipfile.ZipFile(prior/'source.zip') as z:files={n:z.read(n) for n in z.namelist()}
    origins={n:dict(commit=XZ,path=n) for n in files}
    for n in ['clean/final_deliverable/build_final_deliverable.py','clean/final_deliverable/FINAL_4WAY_COMPARISON.md']:
        files[n]=git(XZ,n);origins[n]=dict(commit=XZ,path=n)
    for n in PATHS:files[n]=git(SUP,n);origins[n]=dict(commit=SUP,path=n)
    files['clean/benchmarks/ghz_n20.qasm']=files['benchmarks/ghz_n20.qasm']
    origins['clean/benchmarks/ghz_n20.qasm']=dict(commit=SUP,path='benchmarks/ghz_n20.qasm',alias_only=True)
    for n in ['summary.json','protocol.json','replay.py']:
        files['prior_review/'+n]=(prior/n).read_bytes();origins['prior_review/'+n]=dict(commit='bdd1011d03cc711f5273825698a4e685f94c5773',path='reviews/xz_tactical_2026-12-03/'+n)
    with zipfile.ZipFile(HERE/'source.zip','w',zipfile.ZIP_DEFLATED) as z:
        for n,b in files.items():z.writestr(n,b)
    old=git(XZ,'clean/benchmarks/mixed_dense_n16.qasm');new=git(SUP,'clean/benchmarks/mixed_dense_n16.qasm')
    p=dict(xz_commit=XZ,supplement_commit=SUP,python=platform.python_version(),
           dependencies={n:importlib.metadata.version(n) for n in ['numpy','matplotlib']},
           sources_sha256={n:sha(b) for n,b in files.items()},origins=origins,cases=NAMES,configs=CONFIGS,
           source_zip_sha256=sha((HERE/'source.zip').read_bytes()),script_sha256=sha(Path(__file__).read_bytes()),
           planned_model_calls=8,planned_report_data_rebuilds=1,previous_model_records_reused=20,
           stopping='Fixed four missing sources/two unchanged configurations; save mismatches and completion failures, no parameter/seed/source rescue.',
           ghz_path_alias='benchmarks/ghz_n20.qasm -> clean/benchmarks/ghz_n20.qasm; byte-identical alias only in isolated copy',
           mixed_other_change=dict(byte_identical=old==new,normalized_lf_identical=old.replace(b'\r\n',b'\n')==new.replace(b'\r\n',b'\n'),used_version=XZ),
           native_routing_calls=0,physical_compilations=0,new_shots=0,mu=0,
           scope='Composite snapshot: unchanged XZ code plus supplements from dev; parsed-model/data report reproducibility only, not FT or MiniFlash/Pure2 runtime reproduction.')
    save('protocol.json',p);save('freeze.json',dict(protocol_sha256=sha(data(p))))


def restore():
    p=json.loads((HERE/'protocol.json').read_text());assert sha((HERE/'protocol.json').read_bytes())==json.loads((HERE/'freeze.json').read_text())['protocol_sha256']
    assert sha(Path(__file__).read_bytes())==p['script_sha256'] and platform.python_version()==p['python']
    assert sha((HERE/'source.zip').read_bytes())==p['source_zip_sha256']
    base=HERE/'materialized_source'
    with zipfile.ZipFile(HERE/'source.zip') as z:
        assert set(z.namelist())==set(p['sources_sha256'])
        for name,h in p['sources_sha256'].items():
            assert not Path(name).is_absolute() and '..' not in Path(name).parts
            b=z.read(name);assert sha(b)==h;f=base/name;f.parent.mkdir(parents=True,exist_ok=True)
            # The report builder writes into its own isolated derived directory.
            f.write_bytes(b)
    return p,base


def run():
    p,base=restore();raw=HERE/'raw';raw.mkdir(exist_ok=False)
    sys.path.insert(0,str(base/'clean'))
    from preprocessor import parse_qasm_file,preprocess_circuit
    from scheduler import run_scheduler
    sys.path.insert(0,str(base/'prior_review'))
    from replay import complete_schedule
    published=json.loads((base/'clean/final_deliverable/final_4way_summary.json').read_text())
    pub={r['name']:r for r in published['circuits']};rows=[];audits=[]
    log=(HERE/'journal.jsonl').open('x')
    for name in p['cases']:
        f=base/f'clean/benchmarks/{name}.qasm';c=preprocess_circuit(*parse_qasm_file(f))
        audits.append(dict(name=name,parser_summary=c.summary,omitted_measurements=sum(s.strip().startswith('measure') for s in f.read_text().split(';'))))
        for key,conf in p['configs'].items():
            log.write(json.dumps(dict(case=name,config=key,status='start'))+'\n');log.flush()
            t=time.perf_counter();r=run_scheduler(c,**conf);elapsed=time.perf_counter()-t
            (raw/f'{name}_{key}.json').write_bytes(data(asdict(r)))
            m=dict(grid=f'{r.width}x{r.height}',tiles=r.width*r.height,ticks=r.total_ticks,rotations=r.rotation_count,
                   free_moves=r.free_move_count,pure_moves=r.pure_move_count,turns=r.total_turns,volume=r.width*r.height*r.total_ticks)
            expected=pub[name]['ours_'+('compact' if key=='compact' else 'throughput')]
            mismatch={k:dict(actual=v,expected=expected.get(k)) for k,v in m.items() if expected.get(k)!=v}
            valid=complete_schedule(c,r)
            rows.append(dict(case=name,config=key,metrics=m,completion=valid,published_differences=mismatch,elapsed_seconds=elapsed))
            log.write(json.dumps(dict(case=name,config=key,status='complete',parsed_complete=valid['complete']))+'\n');log.flush()
            save('partial.json',rows);print(name,key,m['ticks'],'complete',valid['complete'],'differences',mismatch,flush=True)
    log.close()
    for name,version in p['dependencies'].items():assert importlib.metadata.version(name)==version
    expected_json=(base/'clean/final_deliverable/final_4way_summary.json').read_bytes()
    expected_md=(base/'clean/final_deliverable/FINAL_4WAY_COMPARISON.md').read_bytes()
    ns=runpy.run_path(str(base/'clean/final_deliverable/build_final_deliverable.py'))
    t=time.perf_counter();rebuilt=ns['load_data']();ns['write_reports'](rebuilt);report_seconds=time.perf_counter()-t
    reports=HERE/'reports';reports.mkdir(exist_ok=False)
    for name in ['final_4way_summary.json','FINAL_4WAY_COMPARISON.md']:
        (reports/name).write_bytes((base/'clean/final_deliverable'/name).read_bytes())
    prior=json.loads((base/'prior_review/summary.json').read_text())
    prior_rows=[r for r in prior['cases'] if r['config'] in ['compact','throughput']]
    assert len(prior_rows)==20 and all(not r['published_differences'] and r['completion']['complete'] for r in prior_rows)
    save('summary.json',dict(cases=rows,source_audit=audits,new_model_calls=len(rows),previous_model_records_reused=20,
          all_fourteen_sources_available=True,all_five_supplements_present=True,
          report_json_structurally_identical=json.loads(expected_json)==json.loads((reports/'final_4way_summary.json').read_text()),
          report_json_byte_identical=expected_json==(reports/'final_4way_summary.json').read_bytes(),
          report_markdown_byte_identical=expected_md==(reports/'FINAL_4WAY_COMPARISON.md').read_bytes(),
          original_report_functions=['load_data','write_reports'],report_rebuild_seconds=report_seconds,
          miniflash_new_runs=0,published_pure2_new_runs=0,native_routing_calls=0,physical_compilations=0,new_shots=0,mu=0))
    save('artifact_hashes.json',{str(f.relative_to(HERE)):sha(f.read_bytes()) for folder in [raw,reports] for f in sorted(folder.glob('*')) if f.is_file()})


if __name__=='__main__':
    a=argparse.ArgumentParser(__doc__);a.add_argument('action',choices=['prepare','run']);args=a.parse_args()
    prepare() if args.action=='prepare' else run()
