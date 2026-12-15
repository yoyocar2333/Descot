"""Fix the frontend binding before any full routing. Reuse both frozen native maps."""
import json
import lzma
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import public_adder as a
from public_adder import HERE, m, sha, require, binary
from run_original_objective import complete_source as parse_expanded

STOP = HERE/'frontend_stop.jsonl.xz'
STOP_SHA = '915134a2445306d32baa1c2a15fed4bc31ee34f031f947b5d742ed0389e0c893'


original_lower = a.lower


def frontend(source,expanded):
    # m.compile_one calls the complete frontend. Inside lower only parse the expansion.
    with patch.object(m,'complete_source',parse_expanded):
        return original_lower(source,expanded)


def run(out):
    p = a.plan()
    require(binary(p)==(HERE/'freeze.json').read_bytes() and sha(STOP.read_bytes())==STOP_SHA,'freeze')
    require(not out.exists(),'fresh file required')
    m.base.rig()
    patched = m.load_router(m.base.WORK,'public_fixed')
    with lzma.open(STOP,'rt') as handle:
        lines = handle.readlines()
    prefix = list(map(json.loads,lines[:7]))
    failed = list(map(json.loads,lines[7:]))
    require([x['job'] for x in failed]==p['jobs'] and all(x['row']['error']=='public source changed'
            and not x['row']['budget']['checkpoint_calls'] and x['row']['time_step'] is None for x in failed),
            'only pre-routing frontend failure is eligible')
    with TemporaryDirectory() as d, lzma.open(out,'xt') as f:
        expanded = Path(d)/'expanded.qasm'
        prog,spans = a.lower(a.SOURCE,expanded)
        require(prefix[0]==dict(expanded=expanded.read_text(),spans=spans),'expansion')
        cases = {}
        for i,b in enumerate(a.BOARDS):
            info = prefix[2*i+1]
            require(info['board']==b and info['architecture']==p['boards'][b]
                    and info['placement_sha256']==sha(binary(info['mapping'])),'mapping')
            x,y = prefix[2*i+2]
            require(all(x[k]==y[k] for k in m.UNIT),'unit control')
            cases[b] = dict(program=prog,architecture=info['architecture'],mapping=info['mapping'])
        ref = m.reference(m.AUTHOR)
        require(all(x[k]==ref[k] for x in prefix[5:] for k in m.UNIT),'historical control')
        f.writelines(lines[:7])
        # Use the same compile_job, only handling its inner call on the expanded file.
        for job in p['jobs']:
            with patch.object(a,'lower',frontend):
                r = a.compile_job(cases[job[0]],job,expanded,patched,p['inherited'])
            print(json.dumps(dict(job=job,row=r),separators=(',',':')),file=f,flush=True)
            print(job,r.get('error',r.get('timeline',{}).get('time_step')),flush=True)


if __name__=='__main__':
    run(Path(sys.argv[1]))
