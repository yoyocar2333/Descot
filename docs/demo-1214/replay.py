"""Read-only Simon demonstration from the pinned 5183c45 records. Python 3.12, stdlib."""
import hashlib
import json
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RUN = ROOT / 'results/native_reward_cpu_2026-12-13'
SOURCE = ROOT / 'benchmarks/public_2026-11-02/qasmbench/simon_n6.qasm'
sys.path.insert(0, str(ROOT))
from ta_cost.verify import verify
from ta_cost.model import PROFILE

def require(ok, what):
    if not ok:
        raise ValueError(what)

def checked(path, digest):
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == digest, path)
    return data

def replay():
    protocol = json.loads(checked(RUN/'protocol.json', '98683433998426e690b799859f83b6f383ec0cfbaacf7ee0715ee1ccce7047c9'))
    summary = json.loads(checked(RUN/'summary.json', 'a49a11d69e6b73d5304c387f8fd1e33d54d0f0b50dfbf421f5d36a0ebb126e06'))
    checked(SOURCE, protocol['source_sha256'])
    checked(RUN/'native.diff', 'f1f44c0d71ec441e993056004d94e2ba8e41ceb143682b785d91f3e4bc2583fc')
    require(PROFILE == protocol['time_profile'], 'profile')
    case = protocol['case']
    output = []
    for method in ('criticality', 'gates_routed'):
        records = [r for r in summary['repeat_records'] if r['method'] == method]
        require([r['repeat'] for r in records] == [0,1,2], 'repeats')
        require(len({r['timeline_sha256'] for r in records}) == 1, 'unstable timeline')
        wall = []
        for row in records:
            folder = RUN / method / f"repeat_{row['repeat']}"
            timing = json.loads((folder/'timing.json').read_bytes())
            budget = json.loads((folder/'budget.json').read_bytes())
            t = json.loads(checked(folder/'timeline.json', row['timeline_sha256']))
            result = verify(case['program'], case['architecture'], case['mapping'], t)
            require(result['complete_source_operations'] == 56 and result['outputs'] == 6, 'source')
            require(t['time_step'] == row['time_step'] == max(e['end'] for e in t['complete_source_events']), 'makespan')
            require(budget['accepted'] and budget['limit_cpu_seconds'] == protocol['cpu_limit_seconds'] == 1, 'budget')
            require(row['compile_cpu_seconds'] == timing['compile_cpu_seconds'] == budget['consumed_cpu_seconds'] <= 1, 'cpu')
            require(row['compile_wall_seconds'] == timing['compile_wall_seconds'] == budget['wall_seconds'], 'wall')
            wall.append(timing['compile_wall_seconds'])
        median = statistics.median(wall)
        require(median == summary['methods'][method]['compile_wall_median_seconds'], 'median')
        # Compact projection for the offline viewer. All 56 source rows remain in the ledger.
        events = [[e['action'], e['start'], e['end'],
                   [e['from_tile'], e['to_tile']] if e['action'] == 'move' else e['tiles'],
                   e.get('source_id')]
                  for e in t['events'] if e['action'] != 'commit']
        holds = [[r['start'], r['end'], r['tiles']] for r in t['reservations'] if r['kind']=='transport_corridor']
        output.append(dict(name=method, steps=t['time_step'], wall=wall, median=median, events=events,
                           holds=holds, ledger=t['complete_source_events'], sha=row['timeline_sha256']))
    return dict(mapping=case['mapping'], factories=case['architecture']['magic_states'],
                methods=output, choice=summary['first_divergence'])

def main():
    data = replay()
    html = (HERE/'Simon.html').read_text(encoding='utf8')
    require(json.loads(html.split('<script id="records" type="application/json">')[1].split('</script>')[0]) == data,
            'viewer differs from frozen traces')
    files = json.loads(html.split('<script id="files" type="application/json">')[1].split('</script>')[0])
    require(files['diff'] == (RUN/'native.diff').read_text() and files['source'] == SOURCE.read_text(), 'viewer files')
    require(files['code'] in (ROOT/'ta_cost/model.py').read_text(), 'viewer model')
    for m in data['methods']:
        print(f"{m['name']:14}  time step = {m['steps']}   compile time = {m['median']:.6f} s")
    print('PASS | 6 archived runs | 56 events + 6 outputs each | recorded wall medians | no recompilation')

if __name__ == '__main__':
    main()
