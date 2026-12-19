"""Read-only entry point. Check exact frozen bytes and split a witnessed critical path."""
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter
import lzma
from unittest.mock import patch

from verify_retry import (ADDER, HERE, binary, evaluate, inputs, m, port_stream,
                          references, require, rtl, sha, vt)

RAW = HERE / 'raw.jsonl.xz'
REPORT = HERE / 'summary.json'
PIN = '600cd4a76005775b63d45cf1287fc6160f342aa0fdbefb6acaf0b771c0c12fcc'


def verify_bytes(result):
    # JSON maps numeric site keys to strings. Reuse the producer's serializer
    # (including numeric sort order) and the archived simulator wall times.
    require(rtl.digest(REPORT) == PIN, 'published file changed')
    original = m.read(REPORT)
    require(binary(dict(result, replay_wall=original['replay_wall'])) == REPORT.read_bytes(),
            'non-timing replay mismatch')


def evidence(result):
    data, _ = inputs()
    longest = m.base.graph.longest
    with lzma.open(RAW, 'rt') as stream:
        for _ in range(1 + len(data)):
            next(stream)
        for record, item in zip(result['jobs'], map(json.loads, stream), strict=True):
            job, row = item['job'], item['row']
            name, board, _, mode = job
            prog = data[board if name == ADDER else name][1]['program']
            t = row['timeline']
            events = {e['owner']: e for e in t['events'] if e['action'] != 'commit'}
            # Observe the original graph builder. Do not change any edge or tie.
            with patch.object(m.base.graph, 'longest', wraps=longest) as observe:
                graph = vt.certify_graph(t, prog, row['supply'], mode, 0)
                require(graph == record['graph'] and observe.call_count == 1, 'graph replay')
                proof = longest(*observe.call_args.args)
            steps = Counter()
            chain = [(e['from'],e['lag']) for e in proof['critical_edges']]
            chain.append((proof['terminal_node'],proof['terminal_duration']))
            for owner, lag in chain:
                if lag == 0:
                    continue
                event = events[owner]
                action = event['action']
                if action == 'prepare_magic':
                    action = 'accepted' if event['success'] else 'rejected'
                elif 'parent' in event:
                    action = 'correction'
                elif action in ('t','tdg'):
                    action = 'joint'
                steps[action] += lag
            require(sum(steps.values()) == record['time_step'], 'critical path sum')
            print(*job, dict(steps))
            if name == ADDER and board == 'grid' and mode == 'demand':
                yield row


def first_split(left, right):
    def ids(step):
        return [item[0] for item in step]
    i = next(i for i, (x,y) in enumerate(zip(left['steps'], right['steps'])) if ids(x) != ids(y))
    for row in (left,right):
        pool = row['pools'][i]
        print('front', i, 'step', pool['time_step'], 'orders', [x['order'] for x in pool['raw_trials']],
              'candidates', [(ids(c['step']),c['criticality']) for c in pool['candidates']],
              'selected',pool['selected'])


def netlist(summary):
    """Optional independent comparison of the synthesized controller's entire output."""
    data, _ = inputs()
    iv = Path(os.getenv('IVROOT', '/usr')).resolve()
    ys = Path(os.getenv('YSROOT', '/usr')).resolve()
    lib = iv / 'lib/x86_64-linux-gnu/ivl'
    cells = ys / 'share/yosys/simcells.v'
    require(rtl.digest(ys / 'bin/yosys') == '0e2b5c8f3ba616fa9ac5b05830e86181577ebf60d99401c10993885ff656e3ab'
            and rtl.digest(cells) == '51630ffa3e8dc568e0b1ef288b7c4780e93841be26c2b6de079ccf4a4bbce354',
            'Yosys pin')
    with TemporaryDirectory() as tmp:
        d = Path(tmp)
        source = (HERE/'ports.v').read_text()
        (d/'ports.v').write_text(source)
        (d/'bench.v').write_text(source.split('`ifdef CHECK_PORTS')[1].split('`endif')[0])
        with lzma.open(RAW, 'rt') as f, (d/'ports.hex').open('w') as out:
            for _ in range(1 + len(data)):
                next(f)
            for (key, old), item in zip(references(), map(json.loads,f), strict=True):
                n, b, _, _ = key
                require(list(key) == item['job'], 'job')
                sites = data[b if n == ADDER else n][1]['architecture']['magic_states']
                for row, stress in [(old,False), (item['row'],True)]:
                    (requests, _), _stats = port_stream(row, sites, stress)
                    out.write('1 0\n')
                    out.writelines(f'0 {word:x}\n' for word in requests)
        start = perf_counter()
        subprocess.run([ys/'bin/yosys', '-qp', 'read_verilog -sv ports.v; synth -noabc -top ports; '
                        'check -assert; tee -o stats.json stat -json; write_verilog -noattr -noexpr cells.v'],
                       cwd=d, check=True)
        mapped = perf_counter()
        subprocess.run([iv/'bin/iverilog','-B',lib,'-g2012','-s','bench','-o','sim',cells,'cells.v','bench.v'],
                       cwd=d, check=True)
        built = perf_counter()
        raw = subprocess.check_output([iv/'bin/vvp','-M',lib,'sim'], cwd=d)
        end = perf_counter()
        require(sha(raw) == summary['ports']['output_sha256'], 'gate-level mismatch')
        print('Netlist', rtl.digest(d/'cells.v'), m.read(d/'stats.json')['design']['num_cells_by_type'])
        print('Boundaries', len(raw.splitlines()), 'synthesis/build/simulation seconds',
              mapped-start, built-mapped, end-built)


if __name__ == '__main__':
    summary, wall = evaluate(RAW)
    verify_bytes(summary)
    print('Exact replay. Current RTL wall times:', wall)
    first_split(*list(evidence(summary)))
    if os.getenv('YSROOT'):
        netlist(summary)
