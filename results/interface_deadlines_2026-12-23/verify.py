"""Read-only verification of the frozen producer and statistics derived from bus timestamps."""
from collections import Counter
import json
import lzma
from pathlib import Path
from unittest.mock import patch

import capture as c

REPORT = c.HERE/'summary.json'
PIN = '5e7c45cf039a316b8bbc99d6513e838e7b1acec4649efd623cd9e5bc8f1b7517'


def read_numeric(path):
    raw = path.read_bytes()
    report = json.loads(raw)
    if path == REPORT:
        c.require(c.sha(raw)==PIN, 'published bytes')
        # Preserve the producer's numeric ordering of 2 vs 12, etc.
        for j in report['jobs']:
            for key in ('inventory_wait', 'order_slack', 'transfer_slack'):
                hist = j[key]['histogram']
                j[key]['histogram'] = {int(k):n for k,n in hist.items()}
        c.require(c.binary(report)==raw, 'histogram round trip')
    return report


def counts():
    totals, peaks = Counter(),Counter()
    jobs = read_numeric(REPORT)['jobs']
    with lzma.open(c.HERE/'records.jsonl.xz','rt') as f:
        for item,j in zip(map(json.loads,f),jobs,strict=True):
            c.require(item['job']==j['job'], 'order')
            d = j['job'][0]
            a,b = j['peak_tiles']
            peaks['less' if b<a else 'more' if b>a else 'same'] += 1
            held = [0,0]
            for bind,x,y in zip(item['bindings'],item['native_stamps'],item['latest_stamps'],strict=True):
                c.require([v-u for u,v in zip(x,y,strict=True)]==
                          [bind['order_slack']]*3+[bind['transfer_slack']]*6, 'rigid offsets')
                c.require(all(t[2]<=t[3] and t[5]==t[4] and t[6]-t[5]==d for t in (x,y)),
                          'interface chronology')
                held[0] += x[3]-x[2]
                held[1] += y[3]-y[2]
                totals[d,'count'] += 1
                totals[d,'immediate'] += x[2]==x[3]
                totals[d,'immediate_and_movable'] += x[2]==x[3] and x[3]<y[3]
                totals[d,'order_movable'] += x[0]<y[0]
                totals[d,'transfer_movable'] += x[3]<y[3]
            print(*item['job'], 'inventory tile-steps', held)
    print(totals, peaks)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--check-bus',type=Path)
    args = parser.parse_args()
    with patch.object(c.m,'read',read_numeric):
        c.run(external=args.check_bus)
    counts()
