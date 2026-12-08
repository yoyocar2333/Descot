"""Read-only snapshot/clock/full-logical replay. Never rewrites frozen analysis."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
sys.path.insert(0, str(ROOT))

# The previous delivery included live entry pages in its manifest. Preserve
# that manifest and read those five exact bytes from its publication commit;
# all research code/data continue to be checked against the current checkout.
PREVIOUS_COMMIT = '36eab532ea0abb1566dd47888367facd7f02cc20'
LIVE_PAGES = {'AGENTS.md', 'README.md', 'docs/README.md', 'results/README.md',
              'docs/POST_REPORT_DIRECTION_2026-11-30_ZH.md'}


def previous_integrity():
    old_dir = ROOT / 'results/ta_cost_2026-12-09'
    manifest = json.loads((old_dir / 'SNAPSHOT.json').read_text())
    current, historical = 0, 0
    for path, expected in manifest['sha256'].items():
        if path in LIVE_PAGES:
            data = subprocess.check_output(['git', 'show', PREVIOUS_COMMIT + ':' + path], cwd=ROOT)
            historical += 1
        else:
            data = (ROOT / path).read_bytes()
            current += 1
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError('Changed previous frozen artifact: ' + path)
    runtime = json.loads((ROOT / 'results/native_time_2026-12-08/protocol.json').read_text())['code_sha256']
    for path, expected in runtime.items():
        if hashlib.sha256((ROOT / path).read_bytes()).hexdigest() != expected:
            raise ValueError('Changed previous runtime: ' + path)
    return dict(current_artifact_hashes=current, historical_live_pages=historical,
                historical_commit=PREVIOUS_COMMIT, old_runtime_unchanged=len(runtime))


def one(layout):
    spec = importlib.util.spec_from_file_location('ta_complete_frozen', OUT / 'run.py')
    reader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reader)
    reader.configure(layout)
    directory = OUT / layout
    protocol = reader.compiler.frozen(directory)
    program = json.loads((directory / 'program.json').read_text())
    source = reader.compiler.inspect_qasm(ROOT / protocol['source'])
    if source != program:
        raise ValueError('Saved complete program differs from actual source')
    timeline = json.loads((directory / 'timeline.json').read_text())
    analysis = json.loads((directory / 'analysis.json').read_text())
    replay = reader.compiler.replay(directory)
    logical = reader.logical_certificate(program, timeline)
    if logical != analysis['logical_qualification'] or reader.weighted_bound(program) != analysis['source_DAG_bound']:
        raise ValueError('Exact logical certificate or DAG bound changed')
    for mode in ['original_unit_time', 'patched_off_unit_time']:
        r = json.loads((directory / (mode + '.json')).read_text())
        if r['schedule_sha256'] != protocol['native_input']['reference']['1']:
            raise ValueError('Default native reference hash changed')
    return dict(layout=layout, clock=replay, signed_generators=logical['signed_generators_checked'],
                joint_readout_probabilities=len(logical['exact_output_probabilities']), time_step=analysis['time_step'],
                bound_gap=analysis['bound_gap'], new_routes=0, new_physical_compiles=0, new_shots=0)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--layout', choices=['compact', 'square_sparse'])
    args = parser.parse_args()
    if args.layout:
        print(json.dumps(one(args.layout), indent=2))
        return
    snapshot_path = OUT / 'SNAPSHOT.json'
    if snapshot_path.exists():
        snapshot = json.loads(snapshot_path.read_text())
        for path, expected in snapshot['sha256'].items():
            if hashlib.sha256((ROOT / path).read_bytes()).hexdigest() != expected:
                raise ValueError('Changed snapshot artifact: ' + path)
    old = previous_integrity()
    records = []
    for layout in ['compact', 'square_sparse']:
        raw = subprocess.check_output([sys.executable, str(Path(__file__)), '--layout', layout], text=True, cwd=ROOT)
        records.append(json.loads(raw))
    print(json.dumps(dict(snapshot_checked=snapshot_path.exists(), previous=old, records=records, new_routes=0,
                         new_physical_compiles=0, new_shots=0), indent=2))


if __name__ == '__main__':
    main()
