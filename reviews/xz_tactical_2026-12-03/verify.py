"""Verify the frozen review without running any scheduler/physical compiler."""
from pathlib import Path
from types import SimpleNamespace as NS
import hashlib
import json
import sys
import zipfile

HERE=Path(__file__).resolve().parent
sha=lambda b:hashlib.sha256(b).hexdigest()


def restore(archive, expected, output):
    with zipfile.ZipFile(archive) as z:
        assert set(z.namelist())==set(expected)
        for name,h in expected.items():
            rel=Path(name)
            assert not rel.is_absolute() and '..' not in rel.parts
            data=z.read(name);assert sha(data)==h
            path=output/rel;path.parent.mkdir(parents=True,exist_ok=True)
            if path.exists():assert path.read_bytes()==data
            else:path.write_bytes(data)


def main():
    p=json.loads((HERE/'protocol.json').read_text())
    assert sha((HERE/'protocol.json').read_bytes())==json.loads((HERE/'freeze.json').read_text())['protocol_sha256']
    assert sha((HERE/'replay.py').read_bytes())==p['script_sha256']
    assert sha((HERE/'source.zip').read_bytes())==p['source_zip_sha256']
    restore(HERE/'source.zip',p['source_sha256'],HERE/'materialized_source')
    hashes=json.loads((HERE/'artifact_hashes.json').read_text())
    restore(HERE/'model_raw.zip',hashes,HERE/'raw')
    sys.path.insert(0,str(HERE/'materialized_source/clean'))
    from preprocessor import parse_qasm_file,preprocess_circuit
    from replay import binary,complete_schedule
    summary=json.loads((HERE/'summary.json').read_text())
    incomplete=[]
    for row in summary['cases']:
        c=preprocess_circuit(*parse_qasm_file(HERE/'materialized_source'/f"clean/benchmarks/{row['case']}.qasm"))
        raw=json.loads((HERE/'raw'/f"{row['case']}_{row['config']}.json").read_text())
        result=NS(total_ticks=raw['total_ticks'],op_records=[NS(**v) for v in raw['op_records']])
        assert binary(complete_schedule(c,result))==binary(row['completion'])
        if not row['completion']['complete']:incomplete.append(row['case'])
    assert len(summary['cases'])==30 and sorted(incomplete)==['mixed_dense_n16','parallel_t_n8']
    assert sum(not r['published_differences'] for r in summary['cases'] if r['config'] in {'compact','throughput'})==20
    print('PASS:30 raw model records,17 source files,20 published model matches,2 incomplete returns retained;0 new scheduler/compile/shots')


if __name__=='__main__':main()
