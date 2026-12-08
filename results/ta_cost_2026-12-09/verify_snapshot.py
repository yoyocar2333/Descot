"""Post-run integrity/replay reader; never claims to be the pre-run compiler."""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from ta_cost.run import replay

out = Path(__file__).resolve().parent
snapshot = json.loads((out / 'SNAPSHOT.json').read_text())
for path, expected in snapshot['sha256'].items():
    if hashlib.sha256((ROOT / path).read_bytes()).hexdigest() != expected:
        raise ValueError('Changed snapshot artifact: ' + path)
old = json.loads((ROOT / 'results/native_time_2026-12-08/protocol.json').read_text())
for path, expected in old['code_sha256'].items():
    if hashlib.sha256((ROOT / path).read_bytes()).hexdigest() != expected:
        raise ValueError('Changed prior frozen runtime: ' + path)
print(json.dumps(dict(snapshot_files=len(snapshot['sha256']), old_runtime_unchanged=len(old['code_sha256']),
    replay=replay(out), new_routes=0, new_physical_compiles=0, new_shots=0), indent=2))
