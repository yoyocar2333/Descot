"""V1 stopped after unit checks, before job 1. Supply the missing frontend binding."""
import json
import lzma
import sys
from unittest.mock import patch

import online as o

PIN = o.HERE/'start.json'
PARTIAL = o.HERE/'unit_only.jsonl.xz'


def contract():
    with lzma.open(PARTIAL,'rt') as f:
        header, *controls = map(json.loads,f)
    o.require(header=={'freeze_sha256':o.rtl.digest(o.FREEZE)} and
              len(controls)==5 and all('unit' in r and 'job' not in r for r in controls),
              'no timed jobs before repair')
    o.require(o.binary(o.design())==o.FREEZE.read_bytes(),'unchanged design')
    o.require(callable(o.h.prior.fix.frontend),'frontend')
    return dict(freeze=header['freeze_sha256'], unit_only=o.rtl.digest(PARTIAL),
                launcher=o.rtl.digest(o.HERE/'start.py'),
                change='Resolve paired.fix to handoff.prior.fix from the frozen 12/22 runner. '
                       'Original unit controls again, then all 56 jobs in the original order.',
                error="AttributeError: module 'paired' has no attribute 'fix'",
                parent='1d5e33fd07ec5de631f1308f8d46ae372482b52e')


if __name__=='__main__':
    if sys.argv[1:]==['freeze']:
        o.m.write(PIN,o.binary(contract()))
    else:
        o.require(o.binary(contract())==PIN.read_bytes(),'launcher')
        with patch.object(o.prior,'fix',o.h.prior.fix,create=True):
            o.run(o.HERE/'raw.jsonl.xz')
