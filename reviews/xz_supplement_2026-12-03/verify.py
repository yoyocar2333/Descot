"""Check supplement sources/results and rerun report functions,0 scheduler calls."""
from pathlib import Path
from types import SimpleNamespace as NS
import json
import importlib.metadata
import runpy
import sys
import tempfile
import zipfile

from check import restore,sha,data,HERE


def main():
    p,base=restore()
    for name,version in p['dependencies'].items():assert importlib.metadata.version(name)==version
    hashes=json.loads((HERE/'artifact_hashes.json').read_text())
    with zipfile.ZipFile(HERE/'artifacts.zip') as z:
        assert set(z.namelist())==set(hashes)
        for name,h in hashes.items():
            assert not Path(name).is_absolute() and '..' not in Path(name).parts
            b=z.read(name);assert sha(b)==h;f=HERE/name;f.parent.mkdir(parents=True,exist_ok=True)
            if f.exists():assert f.read_bytes()==b
            else:f.write_bytes(b)
    assert (base/'benchmarks/ghz_n20.qasm').read_bytes()==(base/'clean/benchmarks/ghz_n20.qasm').read_bytes()
    for n in p['cases']:assert (base/f'clean/benchmarks/{n}.qasm').exists()
    assert (base/'recycle/pure2_missing4.json').exists()
    sys.path.insert(0,str(base/'clean'));sys.path.insert(0,str(base/'prior_review'))
    from preprocessor import parse_qasm_file,preprocess_circuit
    from replay import complete_schedule
    s=json.loads((HERE/'summary.json').read_text());assert len(s['cases'])==8
    mismatches=[]
    for row in s['cases']:
        c=preprocess_circuit(*parse_qasm_file(base/f"clean/benchmarks/{row['case']}.qasm"))
        raw=json.loads((HERE/f"raw/{row['case']}_{row['config']}.json").read_text())
        r=NS(total_ticks=raw['total_ticks'],op_records=[NS(**e) for e in raw['op_records']])
        assert data(complete_schedule(c,r))==data(row['completion']) and row['completion']['complete']
        assert raw['total_ticks']==row['metrics']['ticks']
        if row['published_differences']:mismatches.append((row['case'],row['config']))
    assert sorted(mismatches)==[('adder_n28_clifford_t','compact'),('qft_n16','compact')]
    ns=runpy.run_path(str(base/'clean/final_deliverable/build_final_deliverable.py'))
    rows=ns['load_data']()
    with tempfile.TemporaryDirectory(prefix='xz_report_verify_') as tmp:
        ns['write_reports'].__globals__['OUT_DIR']=Path(tmp)
        ns['write_reports'](rows)
        for name in ['final_4way_summary.json','FINAL_4WAY_COMPARISON.md']:
            assert (Path(tmp)/name).read_bytes()==(HERE/'reports'/name).read_bytes()
            assert (Path(tmp)/name).read_bytes()==(base/'clean/final_deliverable'/name).read_bytes()
    print('PASS:five supplements,8 complete raw models with2 retained differences,14-row original report JSON/Markdown byte-identical;0 new scheduler/compile/shots')


if __name__=='__main__':main()
