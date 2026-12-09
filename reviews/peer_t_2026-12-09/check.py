"""Pinned peer T-claim review: reproduce geometry/distance, audit semantics.

The peer's script is imported unchanged and its main()/visual exporters are
never called. No samples, noise models, DEMs, decoder or routing are run.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import gzip
import importlib.metadata
import importlib.util
import json
from pathlib import Path
import platform
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np
import stim
import tqec
from native_fault_distance import certify, PROFILE
from native_trace import sha

OUT = Path(__file__).resolve().parent
SOURCE = OUT / 'source'
PEER = '9e2e9a0de9782477860b66b6e8eed539fea8edef'


def save(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n')


def peer_module():
    spec = importlib.util.spec_from_file_location('peer_t_frozen', SOURCE / 'run_t_gate_qualification.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def inventory(circuit):
    counts = Counter()
    feedback = []
    complex_unitaries = []
    for index, inst in enumerate(circuit.flattened()):
        counts[inst.name] += 1
        targets = inst.targets_copy()
        if inst.name not in {'DETECTOR', 'OBSERVABLE_INCLUDE'} and any(t.is_measurement_record_target for t in targets):
            feedback.append(dict(instruction=index, operation=str(inst)))
        data = stim.gate_data(inst.name)
        if data.is_unitary:
            matrix = np.asarray(data.unitary_matrix)
            if not np.allclose(matrix.imag, 0):
                complex_unitaries.append(inst.name)
    return dict(instruction_counts=dict(counts), physical_qubits=circuit.num_qubits,
        detector_count=circuit.num_detectors, observable_count=circuit.num_observables,
        measurement_count=circuit.num_measurements, stim_ticks=circuit.num_ticks,
        record_controlled_operations=feedback, complex_phase_unitary_names=sorted(set(complex_unitaries)),
        resource_scope='Known R/RX initializations plus real Clifford operations and Pauli measurements; no declared external magic-state resource')


def graph_inventory(graph):
    zx = graph.to_zx_graph().g
    return dict(num_ports=graph.num_ports, conditional_cubes=graph.has_conditional_cubes,
        cube_kinds=[str(c.kind) for c in graph.cubes],
        cubes=[dict(position=str(c.position), kind=str(c.kind), label=c.label) for c in graph.cubes],
        hadamard_pipes=sum(p.kind.has_hadamard for p in graph.pipes),
        zx_phases_pi_units=[str(zx.phase(v)) for v in zx.vertices()],
        external_magic_resource_present=False,
        arbitrary_input_output_channel_present=graph.num_ports > 0,
        branch_selection='Compile-time Python boolean; no measurement outcome selected or postselected')


def injection_reference():
    """Gate-level specification only; this does not qualify the peer gadget."""
    w = np.exp(1j * np.pi / 4)
    T = np.diag([1, w])
    S = np.diag([1, 1j])
    H = np.array([[1, 1], [1, -1]], complex) / np.sqrt(2)
    X = np.array([[0, 1], [1, 0]], complex)
    Y = np.array([[0, -1j], [1j, 0]], complex)
    Z = np.diag([1, -1])
    # CNOT(data control, |A> target), followed by ancilla Z measurement.
    K0 = T / np.sqrt(2)
    K1 = np.diag([w, 1]) / np.sqrt(2)
    states = {'0': [1, 0], '1': [0, 1], '+': [1, 1], '-': [1, -1], '+i': [1, 1j], '-i': [1, -1j]}
    checks = []
    for outcome, K in [(0, K0), (1, S @ K1)]:
        for name, values in states.items():
            psi = np.array(values, complex)
            psi /= np.linalg.norm(psi)
            got = K @ psi
            p = float(np.vdot(got, got).real)
            expected = T @ psi
            overlap = abs(np.vdot(expected, got / np.sqrt(p))) ** 2
            if not np.isclose(p, .5) or not np.isclose(overlap, 1):
                raise ValueError('Reference injection branch equation fails')
            checks.append(dict(outcome=outcome, input=name, probability=p, fidelity_up_to_global_phase=float(overlap)))
    magic = T @ np.array([1, 1], complex) / np.sqrt(2)
    bloch = [float(np.vdot(magic, P @ magic).real) for P in (X, Y, Z)]
    return dict(scope='Independent desired logical-injection specification; not peer circuit validation',
        magic_state_bloch_xyz=bloch, corrected_branch_state_checks=checks,
        kraus_equations=['K0=T/sqrt(2)', 'K1=exp(i*pi/4)*T_dagger/sqrt(2)', 'S*K1=exp(i*pi/4)*T/sqrt(2)'],
        correction_sends_x_to_y=bool(np.allclose(S @ X @ S.conj().T, Y)),
        hadamard_sends_x_to_z=bool(np.allclose(H @ X @ H.conj().T, Z)),
        hadamard_equals_s_up_to_global_phase=bool(np.isclose(abs(np.trace(S.conj().T @ H)), 2)),
        t_sends_x_to_nonpauli=bool(np.allclose(T @ X @ T.conj().T, (X + Y) / np.sqrt(2))),
        new_shots=0)


def environment():
    if platform.python_version_tuple()[:2] != ('3', '12') or stim.__version__ != '1.16.0':
        raise ValueError('Match main Python3.12 / Stim1.16.0')
    direct = json.loads(importlib.metadata.distribution('tqec').read_text('direct_url.json'))
    if direct['vcs_info']['commit_id'] != '50fa2210597632a79bd266b56a5fb8d9b00747bb':
        raise ValueError('Match pinned TQEC50fa221')
    versions = {}
    for line in (ROOT / 'requirements-lock.txt').read_text().splitlines():
        if '==' in line:
            name, expected = line.split('==')
            versions[name] = importlib.metadata.version(name)
            if versions[name] != expected:
                raise ValueError('Fixed dependency differs: ' + name)
    return dict(python=platform.python_version(), dependencies=versions, tqec=direct)


def code_hashes():
    paths = [Path(__file__), ROOT / 'native_fault_distance.py', ROOT / 'requirements-lock.txt',
             SOURCE / 'run_t_gate_qualification.py']
    import tqec.computation.cube
    import tqec.computation.pipe
    import tqec.interop.pyzx.positioned
    for m in [tqec.computation.cube, tqec.computation.pipe, tqec.interop.pyzx.positioned]:
        paths.append(Path(m.__file__))
    return {str(p): sha(p.read_bytes()) for p in paths}


def prepare():
    if (OUT / 'protocol.json').exists():
        raise FileExistsError('Preserve frozen review protocol')
    protocol = dict(peer_commit=PEER, prepared_utc=datetime.now(timezone.utc).isoformat(),
        environment=environment(), code_sha256=code_hashes(), source_manifest_sha256=sha((OUT / 'source_manifest.json').read_bytes()),
        source_artifacts_sha256={str(p.relative_to(OUT)): sha(p.read_bytes()) for p in sorted(SOURCE.rglob('*')) if p.is_file() and '__pycache__' not in p.parts},
        physical_recompiles=2, certificate_scans=2, new_routes=0, new_shots=0, mu=0,
        policy='Two unchanged peer graphs compiled once each; certify the saved raw once each with exact original ticks. Hash-equal compiled circuits reuse those exact certificates; no second scan counted.',
        stop='Any mismatch retained and reported; no changed graph/convention/k/basis or new seeds to rescue hashes',
        convention='FIXED_BULK_CONVENTION', k=1,
        fault_profile=PROFILE, peer_claim='T injection with corrected branch and distance3',
        gate_semantics_required=['Non-Clifford resource with declared preparation/error support',
            'Arbitrary source input/output channel or equivalent complete process contract',
            'Actual measurement outcome selection and correct S correction/frame transformation',
            'Both branches compose to intended T up to declared corrections', 'Fault qualification covering the actual implementation'])
    save(OUT / 'protocol.json', protocol)
    save(OUT / 'freeze.json', dict(protocol_sha256=sha((OUT / 'protocol.json').read_bytes())))


def frozen():
    if sha((OUT / 'protocol.json').read_bytes()) != json.loads((OUT / 'freeze.json').read_text())['protocol_sha256']:
        raise ValueError('Changed protocol')
    p = json.loads((OUT / 'protocol.json').read_text())
    if p['code_sha256'] != code_hashes():
        raise ValueError('Changed frozen code')
    for path, h in p['source_artifacts_sha256'].items():
        if sha((OUT / path).read_bytes()) != h:
            raise ValueError('Changed original peer artifact')
    return p


def execute():
    frozen()
    if (OUT / 'journal.jsonl').exists():
        raise FileExistsError('Already started: preserve run')
    m = peer_module()
    summary = json.loads((SOURCE / 'summary.json').read_text())
    results = []
    with (OUT / 'journal.jsonl').open('x') as log:
        def event(**kw):
            log.write(json.dumps(dict(utc=datetime.now(timezone.utc).isoformat(), **kw)) + '\n')
            log.flush()
        for i, claimed in enumerate(summary['cases']):
            label = claimed['id']
            saved = stim.Circuit.from_file(SOURCE / 'artifacts' / (label + '.stim'))
            graph = m.build_t_gate_injection_graph(i == 1)
            inv, topology = inventory(saved), graph_inventory(graph)
            ticks = sorted({0, 1, 2, saved.num_ticks // 2, saved.num_ticks - 2, saved.num_ticks - 1})
            event(action='certify_saved', case=label, status='start')
            began = time.perf_counter()
            cert, catalog = certify(saved, crosscheck_ticks=ticks)
            cert_seconds = time.perf_counter() - began
            canonical = lambda value: json.loads(json.dumps(value))
            cert_matches = canonical(cert) == json.loads((SOURCE / 'artifacts' / (label + '_cert.json')).read_text())
            catalog_matches = canonical(catalog) == json.loads(gzip.decompress((SOURCE / 'artifacts' / (label + '_signature_classes.json.gz')).read_bytes()))
            event(action='certify_saved', case=label, status='complete', seconds=cert_seconds,
                  certificate_exact_match=cert_matches, catalog_exact_match=catalog_matches)
            event(action='physical_recompile', case=label, status='start')
            began = time.perf_counter()
            generated = m.compile_graph_to_ideal_stim(graph, k=1)
            compile_seconds = time.perf_counter() - began
            (OUT / (label + '_recompiled.stim')).write_text(str(generated))
            exact = str(generated).encode() == (SOURCE / 'artifacts' / (label + '.stim')).read_bytes()
            event(action='physical_recompile', case=label, status='complete', seconds=compile_seconds, byte_exact_match=exact)
            result = dict(id=label, claimed=claimed, inventory=inv, graph=topology,
                source_ideal_sha256=sha((SOURCE / 'artifacts' / (label + '.stim')).read_bytes()),
                recompiled_ideal_sha256=sha(str(generated).encode()), recompile_byte_exact=exact,
                certificate_exact_match=cert_matches, signature_catalog_exact_match=catalog_matches,
                recomputed_certificate=cert, compile_wall_seconds=compile_seconds, certificate_scan_seconds=cert_seconds,
                geometry_distance_adopt=bool(exact and cert_matches and catalog_matches),
                t_injection_claim_adopt=False,
                reasons=['No external non-Clifford magic state in graph or physical circuit',
                    'Closed preparation/measurement graph with zero arbitrary-input ports',
                    'Compile-time boolean is not measured branch selection/postselection',
                    'Corrected graph adds a Hadamard pipe, not an S transformation',
                    'Distance cert covers one measured observable under a no-magic-state fault profile, not the T process'])
            save(OUT / (label + '_review.json'), result)
            results.append(result)
    save(OUT / 'reference_injection_spec.json', injection_reference())
    save(OUT / 'summary.json', dict(peer_commit=PEER, cases=results, decision='Partial adoption: two compiled stabilizer-geometry distance certificates and visualization resources; T injection/feedforward remains unsupported',
        main_support_promoted=False, physical_recompiles=2, certificate_scans=2, new_routes=0,
        new_shots=0, mu=0, noise_or_dem_pilots=0))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['prepare', 'run'])
    args = parser.parse_args()
    prepare() if args.action == 'prepare' else execute()
