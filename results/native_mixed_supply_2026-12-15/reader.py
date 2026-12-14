"""Post-run byte-order adapter. No change to the producer, records, digests or frozen verifier."""
from copy import deepcopy
import argparse
import gzip
import json
from pathlib import Path
import time

import validate as v
from mixed import HERE, binary, read, require, sha, write


def numeric(mapping):
    result = {int(k): value for k, value in mapping.items()}
    require(len(result) == len(mapping) and all(str(int(k)) == str(k) for k in mapping),
            'noncanonical or duplicate tile index')
    return result


def producer_bytes(value):
    """Only full timelines have typed qubit and factory dictionaries.
    Trial arrays and normalized observer states retain their original serialization.
    """
    if not isinstance(value,dict) or 'time_profile' not in value or 'fronts' not in value:
        return binary(value)
    t = deepcopy(value)
    for front in t['fronts']:
        for field in ('positions','orientations'):
            front[field] = numeric(front[field])
    for event in t['events']:
        for field in ('orientation_before','orientation_after'):
            if isinstance(event.get(field),dict):
                event[field] = numeric(event[field])
    t['factory_states'] = numeric(t['factory_states'])
    return binary(t)


def run(out):
    v.m.frozen(out)
    raw = json.loads(gzip.decompress((out/'raw.json.gz').read_bytes()))
    logs = [json.loads(x) for x in (out/'journal.jsonl').read_text().splitlines()]
    digests = {(x['case'],x['key']):x['sha256'] for x in logs if x['kind']=='compiled'}
    for (name,key),digest in digests.items():
        row = raw[name][key]
        data = producer_bytes(row['timeline'])
        require(sha(data)==row['raw_timeline_sha256']==digest, 'original timeline bytes')
        if key.startswith('demand'):
            require(data==v.m.baseline(v.m.CASES[name]).read_bytes(), 'uncapped bytes')
    # The old private reader copies JSON fronts into a native-clock result.
    # Normalize only at its byte boundary. The independent event equality,
    # immutable protocol, journal and all other SHA checks remain enabled.
    old = v.check.binary
    try:
        v.check.binary = producer_bytes
        return v.evaluate(out)
    finally:
        v.check.binary = old


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,default=HERE)
    parser.add_argument('--publish',action='store_true')
    args = parser.parse_args()
    start = time.perf_counter()
    report,proofs = run(args.out)
    for name,data in [('proof.json.gz',gzip.compress(binary(proofs),mtime=0)),('summary.json',binary(report))]:
        if args.publish:
            write(args.out/name,data)
        else:
            require((args.out/name).read_bytes()==data,name)
    print('PASS',report['WTL'],'validation wall s',time.perf_counter()-start)
