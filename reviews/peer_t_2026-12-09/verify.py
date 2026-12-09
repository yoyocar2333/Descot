"""Read-only replay of the pinned peer evidence; no compile/routing/sampling."""
import argparse
import gzip
import importlib.util
import json
from pathlib import Path
import sys

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
sys.path.insert(0, str(ROOT))
import stim
from native_fault_distance import certify
from native_trace import sha


def zz_reference():
    """Desired ZZ+magic-X instrument, not the peer's physical circuit."""
    import numpy as np
    w = np.exp(1j * np.pi / 4)
    T, S, Z = np.diag([1, w]), np.diag([1, 1j]), np.diag([1, -1])
    checks = []
    for parity in (0, 1):
        for magic_x in (0, 1):
            K = np.diag([1, w * (-1)**magic_x]) / 2 if parity == 0 else np.diag([w * (-1)**magic_x, 1]) / 2
            correction = np.linalg.matrix_power(S, parity) @ np.linalg.matrix_power(Z, magic_x)
            expected = (-1)**(parity * magic_x) * w**parity * T / 2
            if not np.allclose(correction @ K, expected, atol=1e-12, rtol=0):
                raise ValueError('Desired ZZ injection equation fails')
            for name, values in {'0':[1,0], '1':[0,1], '+':[1,1], '-':[1,-1], '+i':[1,1j], '-i':[1,-1j]}.items():
                psi = np.array(values, complex)
                psi /= np.linalg.norm(psi)
                state = correction @ K @ psi
                probability = float(np.vdot(state, state).real)
                fidelity = float(abs(np.vdot(T @ psi, state / np.sqrt(probability)))**2)
                if not np.isclose(probability, .25) or not np.isclose(fidelity, 1):
                    raise ValueError('Desired ZZ branch state check fails')
                checks.append(dict(zz_parity_bit=parity, magic_x_bit=magic_x, input=name,
                                   probability=probability, fidelity_up_to_global_phase=fidelity))
    return dict(scope='Post-run desired-spec algebra for ZZ parity plus magic X readout, not peer T qualification',
        requires_external_magic_state=True, classical_bits=['ZZ parity p', 'magic X measurement b'],
        correction='S**p Z**b, with global phase (-1)**(p*b) exp(i*pi*p/4)',
        branch_checks=checks, logical_cases=24, new_physical_compiles=0, new_shots=0)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--rescan', action='store_true', help='Recompute two exact local-Pauli certificates; no samples or compiles')
    args = parser.parse_args()
    snapshot_path = OUT / 'SNAPSHOT.json'
    if snapshot_path.exists():
        snapshot = json.loads(snapshot_path.read_text())
        for path, expected in snapshot['sha256'].items():
            if sha((ROOT / path).read_bytes()) != expected:
                raise ValueError('Changed peer-review snapshot: ' + path)
    spec = importlib.util.spec_from_file_location('peer_t_reader', OUT / 'check.py')
    reader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reader)
    reader.environment()
    protocol = json.loads((OUT / 'protocol.json').read_text())
    if sha((OUT / 'protocol.json').read_bytes()) != json.loads((OUT / 'freeze.json').read_text())['protocol_sha256']:
        raise ValueError('Protocol changed')
    def portable(path):
        if '/site-packages/' in path:
            return path.split('/site-packages/')[-1]
        for relative in ['reviews/peer_t_2026-12-09/check.py',
                         'reviews/peer_t_2026-12-09/source/run_t_gate_qualification.py',
                         'native_fault_distance.py', 'requirements-lock.txt']:
            if path == relative or path.endswith('/' + relative):
                return relative
        raise ValueError('Unexpected frozen code path: ' + path)
    if {portable(p): h for p, h in reader.code_hashes().items()} != {portable(p): h for p, h in protocol['code_sha256'].items()}:
        raise ValueError('Frozen review/verifier/backend changed')
    summary = json.loads((OUT / 'summary.json').read_text())
    records = []
    for i, saved in enumerate(summary['cases']):
        label = saved['id']
        raw_path = OUT / 'source/artifacts' / (label + '.stim')
        if sha(raw_path.read_bytes()) != saved['source_ideal_sha256']:
            raise ValueError('Original peer circuit changed')
        if raw_path.read_bytes() != (OUT / (label + '_recompiled.stim')).read_bytes():
            raise ValueError('Recompiled geometry differs')
        circuit = stim.Circuit.from_file(raw_path)
        graph = reader.peer_module().build_t_gate_injection_graph(i == 1)
        if reader.inventory(circuit) != saved['inventory'] or reader.graph_inventory(graph) != saved['graph']:
            raise ValueError('Semantic inventory changed')
        if args.rescan:
            ticks = saved['recomputed_certificate']['independent_stim_region_ticks']
            cert, catalog = certify(circuit, crosscheck_ticks=ticks)
            if json.loads(json.dumps(cert)) != saved['recomputed_certificate']:
                raise ValueError('Certificate changed')
            original = json.loads(gzip.decompress((OUT / 'source/artifacts' / (label + '_signature_classes.json.gz')).read_bytes()))
            if json.loads(json.dumps(catalog)) != original:
                raise ValueError('Complete signature catalog changed')
        records.append(dict(id=label, ticks=circuit.num_ticks, fault_channels=saved['recomputed_certificate']['fault_channels'],
                            exact_distance_in_declared_fault_set=saved['recomputed_certificate']['exact_distance_in_declared_fault_set'],
                            geometry_distance_adopt=saved['geometry_distance_adopt'], t_injection_claim_adopt=saved['t_injection_claim_adopt']))
    reference = reader.injection_reference()
    if reference != json.loads((OUT / 'reference_injection_spec.json').read_text()):
        raise ValueError('Reference logical equations changed')
    if zz_reference() != json.loads((OUT / 'zz_reference_spec.json').read_text()):
        raise ValueError('Desired ZZ reference equations changed')
    print(json.dumps(dict(snapshot_checked=snapshot_path.exists(), cases=records, new_physical_compiles=0,
                         deterministic_rescans=2 if args.rescan else 0, new_routes=0, new_shots=0), indent=2))


if __name__ == '__main__':
    main()
