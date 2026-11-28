"""Run the six fixed presentation examples, without mapping or sampling.

This is a reproducibility demonstration of existing development results.
Every complete schedule must match its frozen reference. It is not a new
performance experiment, and single-run timings must not replace the slides.
"""
import argparse
from datetime import datetime, timezone
from importlib.metadata import version
import json
from pathlib import Path
import platform
import subprocess
import zipfile

from author_two_step import route_native, step_hash
from core import COMMIT, load_core
from lookahead import Config, schedule
from run_original_objective import ROOT, DEFAULT, complete_source, route, sha
from validation import validate


def read(path):
    return json.loads(path.read_text())


def environment():
    if platform.python_version_tuple()[:2] != ('3', '12'):
        raise ValueError('Use Python 3.12 and requirements-lock.txt')
    upstream = ROOT.parent / 'external/wisq'
    router = load_core(upstream)['sarouting']
    if subprocess.check_output(['git', '-C', str(upstream), 'diff', 'HEAD', '--',
                                'src/wisq'], text=True):
        raise ValueError('The pinned upstream source has local changes')
    dependencies = {}
    for line in (ROOT / 'requirements-lock.txt').read_text().splitlines():
        if '==' not in line:
            continue
        name, expected = line.split('==')
        actual = version(name)
        if actual != expected:
            raise ValueError(f'{name}: expected {expected}, got {actual}')
        dependencies[name] = actual
    return router, dict(python=platform.python_version(), wisq_commit=COMMIT,
        upstream_sarouting_sha256=sha((upstream/'src/wisq/sarouting.py').read_bytes()),
        dependency_versions=dependencies)


def demonstrate(output):
    if output.exists():
        raise FileExistsError('Use a fresh --output directory; preserve previous records')
    router, env = environment()
    public = read(DEFAULT/'inputs/3_17_13_compact.json')
    source = ROOT/'benchmarks/original_route_2026-11-30/3_17_13.qasm'
    audited = complete_source(source)
    if audited['source_sha256'] != public['program']['source_sha256']:
        raise ValueError('Public source differs from the frozen source')
    for key in ('operations', 'routing_gates', 'routing_operations', 'routed_source_ids'):
        if audited[key] != public['program'][key]:
            raise ValueError(f'Complete source trace differs: {key}')
    synthetic_path = ROOT/'inputs/held_random24_s41_square_sparse/input.json'
    synthetic = read(synthetic_path)
    references = read(DEFAULT/'index.json')
    native_references = read(ROOT/'results/author_native_two_2026-11-28/index.json')
    with zipfile.ZipFile(ROOT/'archives/phase1_snapshot.zip') as archive:
        frozen_pool = {m: json.loads(archive.read(
            f'dascot_phase1/results/routing/held_random24_s41_square_sparse/{m}_s3.json'))
            for m in ('one_pool16', 'two_pool16')}
    code = ['run_ta_walkthrough.py', 'author_two_step.py', 'lookahead.py',
            'saturation.py', 'run_original_objective.py', 'run_public_audit.py',
            'validation.py', 'core.py', 'requirements-lock.txt']
    output.mkdir(parents=True)
    protocol = dict(purpose=__doc__, created_utc=datetime.now(timezone.utc).isoformat(),
        base_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        environment=env, code_sha256={p: sha((ROOT/p).read_bytes()) for p in code},
        public_input_sha256=sha((DEFAULT/'inputs/3_17_13_compact.json').read_bytes()),
        synthetic_input_sha256=sha(synthetic_path.read_bytes()),
        public_source_sha256=audited['source_sha256'],
        methods=['Author', 'Author+Two', 'One48', 'Two48', 'One-pool16', 'Two-pool16'],
        seeds={'public': 1, 'synthetic': 3}, planned_routing_executions=6,
        mapping='Reuse frozen author mappings. No mapping work.',
        timing='Fresh single-run smoke timings only. Do not replace independently repeated slide timings.',
        new_shots=0, physical_compilations=0)
    (output/'protocol.json').write_text(json.dumps(protocol, indent=2)+'\n')
    records = []
    with (output/'journal.jsonl').open('x') as journal:
        def event(**data):
            journal.write(json.dumps(data)+'\n')
            journal.flush()

        for method, native_mode, bounded in [
                ('Author', 'author', None), ('Author+Two', 'author_two', None),
                ('One48', None, 'one_budget48'), ('Two48', None, 'two_budget48')]:
            event(method=method, status='start')
            if native_mode:
                result = route_native(router, public['program'], public['architecture'],
                                      public['mapping'], 1, native_mode)
                reference = next(r for r in native_references if r['instance']=='3_17_13_compact'
                                 and r['seed']==1 and r['method']==native_mode)
            else:
                result = route({'sarouting': router}, public['program'], public['architecture'],
                               public['mapping'], 1, bounded)
                result['depth'] = result['time_steps']
                reference = next(r for r in references if r['instance']=='3_17_13_compact'
                                 and r['seed']==1 and r['method']==bounded)
            if result['schedule_sha256'] != reference['schedule_sha256']:
                raise AssertionError(f'{method}: frozen schedule mismatch')
            if not result['validation']['valid'] or len(result['source_trace']) != 36:
                raise AssertionError('Incomplete or illegal public route')
            result.update(method=method, seed=1, instance='3_17_13_compact',
                          reference_schedule_sha256=reference['schedule_sha256'])
            records.append(result)
            (output/(method.replace('+', '_')+'.json')).write_text(json.dumps(result, indent=2)+'\n')
            event(method=method, status='complete', depth=result['depth'], schedule_sha256=result['schedule_sha256'])
            print(f'{method:12}  {result["depth"]:2} steps  all 36 source operations retained  frozen hash MATCH', flush=True)

        for method, mode, reference_name in [('One-pool16', 'one_step', 'one_pool16'),
                                              ('Two-pool16', 'two_step', 'two_pool16')]:
            event(method=method, status='start')
            result = schedule(router, synthetic['gates'], synthetic['architecture'],
                              dict(synthetic['mapping']), 3, Config(mode, 48, candidate_cap=16))
            result['depth'] = result['time_steps']
            result['validation'] = validate(synthetic['gates'], synthetic['architecture'],
                                            dict(synthetic['mapping']), result['steps'])
            result['schedule_sha256'] = step_hash(result['steps'])
            expected = step_hash(frozen_pool[reference_name]['steps'])
            if not result['validation']['valid'] or result['schedule_sha256'] != expected:
                raise AssertionError(f'{method}: illegal route or frozen schedule mismatch')
            result.update(method=method, seed=3, instance='held_random24_s41_square_sparse',
                          reference_schedule_sha256=expected)
            records.append(result)
            (output/(method+'.json')).write_text(json.dumps(result, indent=2)+'\n')
            event(method=method, status='complete', depth=result['depth'], schedule_sha256=expected)
            print(f'{method:12}  {result["depth"]:2} steps  complete synthetic route  frozen hash MATCH', flush=True)

    one, two = records[-2:]
    front = 1  # Second decision, the fixed slide witness.
    prefix = lambda r: {g[0] for step in r['steps'][:front] for g in step}
    if prefix(one) != prefix(two):
        raise AssertionError('Witness methods reached different states')
    if [c['order'] for c in one['fronts'][front]['candidates']] != [c['order'] for c in two['fronts'][front]['candidates']]:
        raise AssertionError('Witness does not use the same candidate pool')
    chosen = one['fronts'][front]['chosen']['order']
    rescored_one = next(c for c in two['fronts'][front]['candidates'] if c['order']==chosen)
    chosen_two = two['fronts'][front]['chosen']
    witness = dict(decision=2, same_candidate_orders=16,
                   one_choice={k: rescored_one[k] for k in ('now', 'future', 'score')},
                   two_choice={k: chosen_two[k] for k in ('now', 'future', 'score')},
                   final_depths=[one['depth'], two['depth']])
    if witness['one_choice'] != dict(now=74, future=61, score=135.0) or witness['two_choice'] != dict(now=74, future=62, score=136.0):
        raise AssertionError('The slide score witness did not reproduce')
    summary = dict(status='complete', routing_executions=len(records), all_frozen_hashes_match=True,
        all_legal=True, public_source_operations=36, public_routed_operations=31,
        results=[dict(method=r['method'], instance=r['instance'], seed=r['seed'],
                      depth=r['depth'], schedule_sha256=r['schedule_sha256']) for r in records],
        witness=witness, new_shots=0, physical_compilations=0,
        interpretation='Reproduction demonstration of seen development examples, not new performance evidence.')
    (output/'summary.json').write_text(json.dumps(summary, indent=2)+'\n')
    print('Witness: R1 74/74, next front 61/62, R2 135/136, final route 16/15 steps')
    print(f'PASS: {len(records)} complete routes. 0 new shots. Records: {output}')
    return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    demonstrate(args.output)
