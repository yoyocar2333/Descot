"""Recreate all input vectors from the published bindings and replay generic logic cells."""
from hashlib import sha256
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
import json
import lzma
import os
import subprocess

from replay import HERE, TOOLS, Slot, check, digest, packs


def unpack(lane, **fields):
    return lane, Slot(**fields)


def stimuli(summary, rows):
    for row, job in zip(rows, summary['jobs'], strict=True):
        check(row['job'] == job['job'], 'trace order')
        bindings = [unpack(**entry) for entry in row['slots']]
        for words, _ in packs(bindings, job['joint_steps']):
            yield words
    for w in summary['local_exhaustive']:
        # The isolated spot tests use only same-boundary arrivals and grants.
        group = [unpack(**s) for s in rows[w['job_index']]['slots']
                 if s['ready'] == s['grant'] == w['boundary']]
        check(len(group) == w['simultaneous'], 'witness size')
        for signs in product(range(4), repeat=len(group)):
            yield [sum((s.receive(bits) | s.authorize()) << (43*i)
                       for (i, s), bits in zip(group, signs, strict=True)), 0, 0]


def main():
    ys = Path(os.getenv('YSROOT', '/usr')).resolve()
    iv = Path(os.getenv('IVROOT', '/usr')).resolve()
    cells = ys / 'share/yosys/simcells.v'
    lib = iv / 'lib/x86_64-linux-gnu/ivl'
    check(digest(ys / 'bin/yosys') == '0e2b5c8f3ba616fa9ac5b05830e86181577ebf60d99401c10993885ff656e3ab'
          and digest(cells) == '51630ffa3e8dc568e0b1ef288b7c4780e93841be26c2b6de079ccf4a4bbce354',
          'Yosys or generic cells changed')
    check(all(digest(iv / 'bin' / f) == sha for f, sha in TOOLS.items()), 'Icarus changed')
    summary = json.loads((HERE / 'summary.json').read_bytes())
    trace = lzma.decompress((HERE / 'trace.xz').read_bytes())
    check(sha256(trace).hexdigest() == summary['trace_sha256'] and
          all(digest(HERE / f) == sha for f, sha in summary['code_sha256'].items()), 'trace binding')
    header, expected = trace.split(b'\n', 1)
    with TemporaryDirectory() as tmp:
        d = Path(tmp)
        (d / 'feedback.v').write_bytes((HERE / 'feedback.v').read_bytes())
        bench = (HERE / 'feedback.v').read_text().split('`ifdef REPLAY')[1].split('`endif')[0]
        (d / 'bench.v').write_text(bench)
        with (d / 'stimulus.hex').open('w') as stream:
            for words in stimuli(summary, json.loads(header)):
                stream.write('1 0\n')
                stream.writelines(f'0 {word:x}\n' for word in words)
        start = perf_counter()
        subprocess.run([ys / 'bin/yosys', '-qp', 'read_verilog -sv feedback.v; '
                        'synth -noabc -top feedback; check -assert; tee -o stats.json stat -json; '
                        'write_verilog -noattr -noexpr cells.v'], cwd=d, check=True)
        built = perf_counter()
        subprocess.run([iv / 'bin/iverilog', '-B', lib, '-g2012', '-s', 'bench', '-o', 'sim',
                        cells, 'cells.v', 'bench.v'], cwd=d, check=True)
        ready = perf_counter()
        actual = subprocess.check_output([iv / 'bin/vvp', '-M', lib, 'sim'], cwd=d)
        end = perf_counter()
        check(actual == expected, 'gate-level output mismatch')
        stats = json.loads((d / 'stats.json').read_bytes())['design']
        print(stats['num_cells_by_type'], digest(d / 'cells.v'))
        print(len(actual.splitlines()), 'matched boundaries. Synthesis, build, simulation seconds:',
              built-start, ready-built, end-ready)


if __name__ == '__main__':
    main()
