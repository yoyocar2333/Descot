"""Bind a lossless feedback controller to *existing*, fully checked Joint schedules."""
from collections import Counter
from dataclasses import dataclass, asdict
from hashlib import sha256
from itertools import product
import json
import lzma
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
# Directory, verifier, unit/header lines, pinned summary (transitively binds raw and freeze).
PARENTS = (
    ('joint_transfer_2026-12-18', 'verify_transfer.py', 4,
     '442fd527e4846e82bf7a032116271becdf0f453f49a10f8299df36c0bfbe4495'),
    ('adder_correction_2026-12-17', 'verify_correction.py', 1,
     'e631321bf08fa4a0514f0bf5e475277fc5d2e7f4467cfd3ef4259652f0b41508'),
)
LANES = 5  # Common bank for the observed panel, never a scheduler admission rule.
LOCK = '140e7ad5273ee3ac59347cd775c49bdcd2b1e978936e56bc7e1ab205eccaebf9'
TOOLS = {
    'iverilog': '99633b21371b5fc6ddc3156c9402c10e2915a94feb99ddc5eb01ba8f02758462',
    'vvp': 'dc287630d71c187dcf258a9d3c7d4aa77d2c3c2c4c7515debe91d000ea40c1df',
}


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


@dataclass(frozen=True)
class Slot:
    sid: int
    wire: int
    dagger: bool
    ready: int
    grant: int
    helper: int

    @property
    def tag(self):
        return (self.sid << 5) | self.wire

    def receive(self, bits):
        return (1 << 17) | (self.tag << 3) | (self.dagger << 2) | bits

    def authorize(self):
        return (self.helper << 33) | (self.tag << 19) | (1 << 18)


def extract(t):
    """Static control words use source IDs, never the as-yet unknown branch."""
    ops = t['complete_source_events']
    relevant = [e for e in t['events'] if e['action'] in ('t', 'tdg') or 'parent' in e]
    events = {e['owner']: e for e in relevant}
    slots = []
    for i, op in enumerate(ops):
        check(op['source_id'] == i, 'source index')
        if op['name'] not in ('t', 'tdg'):
            continue
        joint, s, z = (events[f'{owner}:{i}'] for owner in ('source', 'correction', 'frame'))
        ready = joint['end'] + t['time_profile']['feedback_delay']
        dagger = op['name'] == 'tdg'
        wire, = op['qubits']
        check(joint['action'] == op['name'] and joint['outputs'] == [f'zz:{i}', f'x:{i}']
              and joint['results_at'] == ready == s['available'] <= s['start'], 'arrival')
        check(s['action'] == ('sdg' if dagger else 's') and s['guard'] == [f'zz:{i}', 1]
              and s['otherwise'] == 'pad' and s['helper'] in s['tiles']
              and s['parent'] == z['parent'] == i and z['qubits'] == s['qubits'] == [wire],
              'slot binding')
        check(z['guard'] == [f'x:{i}', 1] and z['action'] == 'z' and z['otherwise'] == 'identity'
              and s['start'] + 1 == s['end'] == z['start'] == z['end'] == op['end'] <= t['time_step'],
              'frame binding')
        check(i < 512 and 0 <= wire < 32 and 0 <= s['helper'] < 1024, 'tag overflow')
        slots.append(Slot(i, wire, dagger, ready, s['start'], s['helper']))
    check(len(relevant) == len(events) == 3 * len(slots) > 0, 'incomplete feedback')
    return slots


def assign(slots):
    """Color [arrival, end of padded correction). No waiting added by this pass."""
    ends, bindings = [], []
    occupancy = Counter()
    for s in sorted(slots, key=lambda x: (x.ready, x.sid)):
        lane = next((i for i, end in enumerate(ends) if end <= s.ready), len(ends))
        if lane == len(ends):
            ends.append(0)
        ends[lane] = s.grant + 1
        occupancy.update(range(s.ready, s.grant + 1))
        bindings.append((lane, s))
    peak = max(occupancy.values())
    check(len(ends) == peak, 'allocation not tight')
    check(peak <= LANES, 'bank insufficient: retain schedule, fail entire replay')
    return bindings, peak, min(k for k, v in occupancy.items() if v == peak)


def vectors(bindings, horizon, pairs):
    """Build expected actions directly at the certified timestamps, not from DUT state."""
    request, expected = [0] * (horizon + 2), [0] * (horizon + 2)
    for (lane, slot), bits in zip(bindings, pairs, strict=True):
        a, g = slot.ready, slot.grant
        request[a] |= slot.receive(bits) << (43 * lane)
        request[g] |= slot.authorize() << (43 * lane)
        shift = 44 * lane
        for tick in range(a + 1, g + 1):
            expected[tick] |= 1 << (43 + shift)
        # Contract indexed by (ZZ sign, X sign). Pad=1, S=2, Sdg=4.
        opcode = ((1, 1, 2, 2), (1, 1, 4, 4))[slot.dagger][bits]
        expected[g] |= ((slot.helper << 17) | (slot.tag << 3) | opcode) << shift
        frame = 0x8000 | (slot.tag << 1) | (bits % 2)
        expected[g + 1] |= frame << (27 + shift)
    # Include completion at horizon and one empty boundary to expose stale outputs.
    return request, expected


def packs(bindings, horizon):
    for phase in range(4):
        bits = [(phase + s.sid + lane) % 4 for lane, s in bindings]
        yield vectors(bindings, horizon, bits)


def simulate(cases):
    """Run the same Icarus binary for all plans, with synchronous reset per test."""
    root = Path(os.getenv('IVROOT', '/usr')).resolve()
    lib = str(root / 'lib/x86_64-linux-gnu/ivl')
    for tool, sha in TOOLS.items():
        check(digest(root / 'bin' / tool) == sha, f'unpinned {tool}')
    with TemporaryDirectory() as tmp:
        with (Path(tmp) / 'stimulus.hex').open('w') as f:
            for request, _ in cases:
                f.write('1 0\n')
                f.writelines(f'0 {w:x}\n' for w in request)
        start = perf_counter()
        subprocess.run([root / 'bin/iverilog', '-B', lib, '-g2012', '-DREPLAY', '-s', 'bench',
                        '-o', 'sim', HERE / 'feedback.v'], cwd=tmp, check=True)
        compiled = perf_counter()
        raw = subprocess.check_output([root / 'bin/vvp', '-M', lib, 'sim'], cwd=tmp)
        end = perf_counter()
    outputs = iter(raw.splitlines())
    for case_id, (request, expected) in enumerate(cases):
        check(len(request) == len(expected), 'partial case')
        for tick, word in enumerate(expected):
            actual = next(outputs, b'')
            check(actual == f'{word:056x}'.encode(), f'RTL case {case_id}, boundary {tick}: {actual!r}')
    check(next(outputs, None) is None, 'extra output')
    return raw, dict(iverilog_wall_s=compiled-start, vvp_wall_s=end-compiled)


def archives():
    for name, script, offset, pinned in PARENTS:
        d = HERE.parent / name
        check(digest(d / 'summary.json') == pinned, 'parent summary')
        summary = json.loads((d / 'summary.json').read_bytes())
        for file, key in [('raw.jsonl.xz', 'raw'), ('freeze.json', 'freeze'), (script, 'verifier')]:
            check(digest(d / file) == summary[key + '_sha256'], file)
        # Recheck original complete graphs, lifetimes, paths, admission and hashes.
        subprocess.run([sys.executable, d / script], cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
        freeze = json.loads((d / 'freeze.json').read_bytes())
        with lzma.open(d / 'raw.jsonl.xz', 'rt') as stream:
            for _ in range(offset):
                next(stream)
            for record, meta in zip(map(json.loads, stream), summary['jobs'], strict=True):
                job, row = record['job'], record['row']
                check(job == meta['job'] and row['raw_timeline_sha256'] == meta['timeline_sha256']
                      and row['plan_sha256'] == meta.get('plan_sha256', meta.get('schedule_sha256')),
                      'parent binding')
                if 'cases' in freeze:
                    source = job[0]
                    src = freeze['cases'][source]
                    unit = summary['units'][source]['scmr_routing_time_steps']
                else:
                    source, src, unit = 'adder_n28', freeze, summary['unit'][job[1]]['slots']
                yield row['timeline'], dict(archive=name, job=job, source=source,
                    source_sha256=src['source_sha256'], plan_sha256=row['plan_sha256'],
                    profile_sha256=meta['profile_sha256'], timeline_sha256=meta['timeline_sha256'],
                    original_scmr_slots=unit, original_compile_wall_s=meta['timing']['compile_wall_s'])


def run():
    check(sys.version_info[:3] == (3, 12, 16) and digest(ROOT / 'requirements-lock.txt') == LOCK,
          'Python or dependency lock')
    jobs, cases, peaks, traces = [], [], {}, []
    lowering = 0.0
    for timeline, record in archives():
        start = perf_counter()
        slots = extract(timeline)
        bindings, peak, tick = assign(slots)
        horizon = timeline['time_step']
        batches = list(packs(bindings, horizon))
        lowering += perf_counter() - start
        cases.extend(batches)
        counts = Counter(s.ready for s in slots)
        grants = Counter(s.grant for s in slots)
        record.update(joint_steps=horizon, launch_fronts=timeline['scmr_native_launch_fronts'],
                      delay=timeline['time_profile']['feedback_delay'], pairs=len(slots),
                      dagger=sum(s.dagger for s in slots), arrival_peak=max(counts.values()),
                      grant_peak=max(grants.values()), min_lanes=peak, first_peak=tick,
                      peak_ids=[s.sid for _, s in bindings if s.ready <= tick <= s.grant],
                      held_steps=sum(s.grant - s.ready for s in slots))
        for time, size in sorted(counts.items()):
            if size in peaks:
                continue
            instant = [(lane, Slot(s.sid, s.wire, s.dagger, 0, 0, s.helper))
                       for lane, s in bindings if s.ready == s.grant == time]
            if len(instant) == size:
                peaks[size] = (len(jobs), time, instant)
        jobs.append(record)
        traces.append(dict(job=record['job'], slots=[dict(lane=l, **asdict(s)) for l, s in bindings]))
    check(len(jobs) == 54 and LANES in peaks, 'incomplete panel or no full bank witness')
    extras = []
    for n, (idx, time, instant) in sorted(peaks.items()):
        extras.append(dict(job_index=idx, boundary=time, simultaneous=n, cases=4**n))
        cases.extend(vectors(instant, 1, bits) for bits in product(range(4), repeat=n))
    raw, wall = simulate(cases)
    wall['control_lowering_and_vectors_wall_s'] = lowering
    # Bind tagged slot assignments and every simulator reply in case order.
    header = json.dumps(traces, sort_keys=True, separators=(',', ':')).encode() + b'\n'
    trace = header + raw
    result = dict(base='d3d08d4424142f98b3c10116c700ff4400902e6b',
                  code_sha256={f: digest(HERE / f) for f in ('feedback.v', 'replay.py', 'test_feedback.py')},
                  lock_sha256=LOCK, tools_sha256=TOOLS, parent_summary_sha256={p[0]: p[3] for p in PARENTS},
                  width=LANES, jobs=jobs, full_traces=4*len(jobs), local_exhaustive=extras,
                  boundaries=len(raw.splitlines()), pairs=sum(j['pairs'] for j in jobs),
                  held_steps=sum(j['held_steps'] for j in jobs), trace_sha256=sha256(trace).hexdigest(),
                  mismatches=0, new_shots=0, mu=0, new_route_searches=0,
                  new_dascot_compile_s=None, new_routing_s=None, new_scorer_s=None,
                  physical_compile_s=None, monte_carlo_s=None, decode_s=None,
                  ls_tau=None, h_layers=None, template_blocks_z=None, qec_rounds=None, stim_ticks=None)
    return result, wall, trace


if __name__ == '__main__':
    check(len(sys.argv) <= 2, 'optional argument: NEW output directory')
    result, wall, trace = run()
    if len(sys.argv) == 2:
        out = Path(sys.argv[1])
        out.mkdir(exist_ok=False)
        (out / 'trace.xz').write_bytes(lzma.compress(trace))
        (out / 'summary.json').write_text(json.dumps(dict(result, wall=wall), indent=2) + '\n')
    else:
        expected = json.loads((HERE / 'summary.json').read_bytes())
        expected.pop('wall')
        check(result == expected and trace == lzma.decompress((HERE / 'trace.xz').read_bytes()),
              'published controller replay')
    print(len(result['jobs']), 'plans,', result['pairs'], 'pairs,', result['boundaries'],
          'RTL boundaries, no mismatch.', wall)
