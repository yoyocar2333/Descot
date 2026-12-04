"""Reproduce a source intake screen, never substitute it for backend support."""
import argparse,hashlib,json,subprocess
from pathlib import Path
from qiskit import qasm2


def screen(root):
    assert subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip()=='357b942396d5c2b7cbc1c229c585a6ef5ccaebac'
    rows=[]
    for p in sorted((root/'small').glob('*/*.qasm')):
        if p.stem!=p.parent.name:continue
        row=dict(upstream_path=p.relative_to(root).as_posix(),sha256=hashlib.sha256(p.read_bytes()).hexdigest())
        try:
            q=qasm2.load(p,custom_instructions=qasm2.LEGACY_CUSTOM_INSTRUCTIONS)
            row.update(parse='complete',logical_qubits=q.num_qubits,operations=dict(q.count_ops()),
                alphabet_eligible=set(q.count_ops())<={'h','x','cx','measure','barrier'},physical_qualification_performed=False)
        except Exception as e:row.update(parse='rejected',reason=str(e),physical_qualification_performed=False)
        rows.append(row)
    return dict(source_repository='https://github.com/pnnl/QASMBench',revision='357b942396d5c2b7cbc1c229c585a6ef5ccaebac',
        scope='All42 primary small/*.qasm files, no transpiled siblings; syntax/alphabet screen only, not complete backend coverage or a benchmark substitute.',
        rows=rows,new_research_routes=0,new_physical_compiles=0,new_shots=0)


if __name__=='__main__':
    parser=argparse.ArgumentParser(__doc__);parser.add_argument('source_root',type=Path);parser.add_argument('--verify',type=Path)
    args=parser.parse_args();data=screen(args.source_root)
    if args.verify:assert data==json.loads(args.verify.read_text());print('PASS42 complete intake records;0routing/physical compile/shots')
    else:print(json.dumps(data,indent=2))
