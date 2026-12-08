"""Complete public S-dagger source on the frozen native TA model.

The shared compiler and native patch are reused byte-for-byte. This wrapper
only supplies a different frozen original input and adds exact logical checks.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import stim
from native_trace import sha
from run_native_trace import cases
from ta_cost import run as compiler
from ta_cost.model import PROFILE

OUT = Path(__file__).resolve().parent
SOURCE = ROOT / 'benchmarks/public_2026-11-02/qasmbench/error_correctiond3_n5.qasm'
LAYOUTS = ('compact', 'square_sparse')
ORIGINAL_HASHES = compiler.code_hashes


def save(path, obj):
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + '\n')


def code_hashes():
    return {**ORIGINAL_HASHES(), str(Path(__file__).relative_to(ROOT)): sha(Path(__file__).read_bytes())}


def configure(layout):
    compiler.SOURCE = SOURCE
    compiler.CASE = 'error_correctiond3_n5_' + layout
    compiler.code_hashes = code_hashes


def weighted_bound(program):
    ends, parents = {}, {}
    for op in program['operations']:
        cost = PROFILE['costs'][op['name']]
        prev = max(op['predecessors'], key=ends.get) if op['predecessors'] else None
        ends[op['id']] = (ends[prev] if prev is not None else 0) + cost
        parents[op['id']] = prev
    tail = max(ends, key=ends.get)
    bound = ends[tail]
    chain = []
    while tail is not None:
        chain.append(tail)
        tail = parents[tail]
    return dict(time_step=bound, critical_source_ids=chain[::-1],
        scope='Fixed full-source DAG and declared primitive costs; ignores resource conflicts/rotations, not global protocol optimum')


NAMES = {'h': 'H', 'cx': 'CX', 's': 'S', 'sdg': 'S_DAG', 'id': 'I', 'x': 'X', 'y': 'Y', 'z': 'Z'}


def logical_certificate(program, timeline):
    """Exact signed Clifford channel and complete joint ideal-output distribution.

These are logical gate circuits, never labelled physical coded circuits. No
sampler, measurement-error model, DEM, matching or physical compiler is used.
"""
    original, emitted = stim.Circuit(), stim.Circuit()
    n = program['logical_qubits']
    original.append('I', list(range(n)))
    emitted.append('I', list(range(n)))
    ops = program['operations']
    for op in ops:
        if op['name'] in NAMES:
            original.append(NAMES[op['name']], op['qubits'])
        elif op['name'] not in {'measure', 'barrier'}:
            raise ValueError('Exact logical Clifford qualification does not support ' + op['name'])
    seen, measurements = set(), []
    for _, e in sorted(enumerate(timeline['events']), key=lambda pair: (pair[1]['start'], pair[0])):
        sid = e.get('source_id')
        if sid is None:
            if e['action'] not in {'commit', 'initialize', 'release', 'move', 'rotate'}:
                raise ValueError('Unexpected non-source action in Clifford example')
            continue
        op = ops[sid]
        if sid in seen or e['action'] != op['name']:
            raise ValueError('Source action missing, duplicated or substituted')
        seen.add(sid)
        if e['action'] in NAMES:
            emitted.append(NAMES[e['action']], op['qubits'])
        elif e['action'] == 'measure':
            if e['clbits'] != op['clbits']:
                raise ValueError('Classical output changed')
            measurements.append(dict(source_id=sid, qubit=op['qubits'][0], clbit=e['clbits'][0], time_step=e['start']))
        elif e['action'] != 'barrier':
            raise ValueError('Unqualified logical action')
    if seen != set(range(len(ops))):
        raise ValueError('Complete source action coverage required')
    a, b = stim.Tableau.from_circuit(original), stim.Tableau.from_circuit(emitted)
    if a != b:
        raise ValueError('Signed full Clifford channel changed')
    measured = {m['clbit']: m['qubit'] for m in measurements}
    if len(measurements) != n or set(measured) != set(range(n)) or set(measured.values()) != set(range(n)):
        raise ValueError('This qualifier requires all original outputs exactly once')
    inverse = a.inverse()
    chars = []
    for mask in range(1 << n):
        p = stim.PauliString(n)
        for c, q in measured.items():
            if mask & (1 << c):
                p[q] = 3
        conjugated = inverse(p)
        expectation = 0 if any(int(v) in {1, 2} for v in conjugated) else int(conjugated.sign.real)
        chars.append(expectation)
    probabilities = []
    for output in range(1 << n):
        numerator = sum(value * (-1 if (mask & output).bit_count() & 1 else 1) for mask, value in enumerate(chars))
        if numerator < 0:
            raise ValueError('Negative exact ideal probability')
        p = Fraction(numerator, 1 << n)
        probabilities.append(dict(bits_c0_first=''.join(str((output >> c) & 1) for c in range(n)),
                                  numerator=p.numerator, denominator=p.denominator))
    if sum(Fraction(p['numerator'], p['denominator']) for p in probabilities) != 1:
        raise ValueError('Joint output distribution not normalized')
    return dict(signed_generators_checked=2 * n, signed_generators=[dict(qubit=q,
        source_x=str(a.x_output(q)), emitted_x=str(b.x_output(q)), source_z=str(a.z_output(q)), emitted_z=str(b.z_output(q))) for q in range(n)],
        complete_source_operations=len(seen), output_map=sorted(measurements, key=lambda m: m['clbit']),
        joint_z_characters=chars, exact_output_probabilities=probabilities,
        original_logical_stim_sha256=sha(str(original).encode()), emitted_logical_stim_sha256=sha(str(emitted).encode()),
        physical_ideal_sha256=None, physical_channel_qualified=False, new_shots=0, mu=0)


def prepare(layout):
    configure(layout)
    directory = OUT / layout
    worktree = ROOT.parent / ('external/wisq-ta-complete-' + layout)
    compiler.prepare(directory, worktree)
    protocol = json.loads((directory / 'protocol.json').read_text())
    c = protocol['native_input']
    protocol.update(resource_scope=dict(width=c['architecture']['width'], height=c['architecture']['height'],
        declared_data=5, factory_sites=len(c['architecture']['magic_states']), factory_policy='Original reserved sites retained even though this source has no T',
        additional_cap=None, mapping=c['mapping']),
        evidence_scope='Necessary full public S-dagger model qualification; no new selector or claim of equal CPU/method gain',
        stop_after='One frozen seed and one execution per mode/layout. No source, seed, layout or weight rescue. If model reaches DAG bound or no candidate competition, stop tuning this source.',
        development='Entire previously exposed QASMBench error-correction family; not a new independent held-out family',
        new_logical_checks='Exact 10 signed Clifford generators and all32 joint original readout probabilities, not physical qualification',
        source_revision='pnnl/QASMBench357b942396d5c2b7cbc1c229c585a6ef5ccaebac')
    save(directory / 'protocol.json', protocol)
    save(directory / 'freeze.json', dict(protocol_sha256=sha((directory / 'protocol.json').read_bytes())))


def analyze(layout):
    configure(layout)
    directory = OUT / layout
    compiler.frozen(directory)
    program = json.loads((directory / 'program.json').read_text())
    timeline = json.loads((directory / 'timeline.json').read_text())
    native = json.loads((directory / 'native.json').read_text())
    start = time.perf_counter()
    raw_replay = compiler.replay(directory)
    replay_seconds = time.perf_counter() - start
    start = time.perf_counter()
    certificate = logical_certificate(program, timeline)
    logical_seconds = time.perf_counter() - start
    bound = weighted_bound(program)
    raw_replay.update(replay_wall_seconds=replay_seconds, logical_qualification_seconds=logical_seconds)
    source_competition = sum(len(f['source_ready']) > len(step) for f, step in zip(timeline['fronts'], native['steps']))
    candidate_competition = sum(len(f['feasible']) > len(step) for f, step in zip(timeline['fronts'], native['steps']))
    summary = json.loads((directory / 'summary.json').read_text())
    summary.update(source_DAG_bound=bound, bound_gap=timeline['time_step'] - bound['time_step'],
        fronts_with_source_ready_not_selected=source_competition,
        fronts_with_feasible_not_selected=candidate_competition,
        max_selected_native_front=max(map(len, native['steps'])), max_feasible_front=max(len(f['feasible']) for f in timeline['fronts']),
        data_patch_steps=sum(l['end'] - l['start'] for l in timeline['data_lifetimes']),
        protected_idle_patch_steps=sum(len(l['protected_idle_steps']) for l in timeline['data_lifetimes']),
        ancilla_tile_steps=sum((r['end'] - r['start']) * sum(t not in dict(directory_mapping(layout)).values() for t in r['tiles'])
                              for r in timeline['reservations']),
        scorer_search_note='Original native parameters retained. Shared300s timeout is a common ceiling, not equal actual CPU. Layouts have different hardware model areas, not a fixed-resource method comparison.',
        decision='STOP source/seed/weight tuning' if candidate_competition == 0 or timeline['time_step'] == bound['time_step'] else 'Resource/timing gap retained; next study requires fair-budget freeze',
        logical_qualification=certificate, independent_validation=raw_replay)
    save(directory / 'analysis.json', summary)
    return summary


def directory_mapping(layout):
    return json.loads((OUT / layout / 'protocol.json').read_text())['native_input']['mapping']


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['prepare', 'run', 'verify', 'analyze'])
    parser.add_argument('layout', choices=LAYOUTS)
    args = parser.parse_args()
    configure(args.layout)
    if args.action == 'prepare':
        prepare(args.layout)
    elif args.action == 'run':
        compiler.execute(OUT / args.layout)
    elif args.action == 'verify':
        print(json.dumps(analyze(args.layout), indent=2))
    else:
        result = analyze(args.layout)
        print(json.dumps({k: result[k] for k in ['time_step', 'compile_wall_seconds', 'source_DAG_bound', 'bound_gap', 'decision']}, indent=2))


if __name__ == '__main__':
    main()
