"""Apply the review guard in a temporary copy; preserve the peer checkout."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile

p = argparse.ArgumentParser(__doc__)
p.add_argument("--peer", type=Path, required=True)
a = p.parse_args()
root = Path(__file__).resolve().parents[2]
patch = root / "patches/peer-plan1202-input-guard-v1.patch"
peer = a.peer.resolve()
checks = []
with tempfile.TemporaryDirectory() as directory:
    folder = Path(directory)
    target = folder / "clean/preprocessor.py"
    target.parent.mkdir()
    target.write_bytes((peer / "clean/preprocessor.py").read_bytes())
    subprocess.run(["git", "init", "-q", str(folder)], check=True)
    subprocess.run(["git", "-C", str(folder), "apply", str(patch)], check=True)
    spec = importlib.util.spec_from_file_location("peer_guard_test", target)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    for name in ["spec_36gates_q3", "bell_n4", "cat_state_n4", "hs4_n4", "qec_en_n5"]:
        try:
            parsed = module.parse_qasm_file(peer / "clean/benchmarks" / (name + ".qasm"))
            assert name == "spec_36gates_q3" and len(parsed[2]) == 36
            checks.append(dict(case=name, result="retained_all36", passed=True))
        except ValueError as exc:
            assert name != "spec_36gates_q3"
            checks.append(dict(case=name, result="rejected_without_dropping", detail=str(exc), passed=True))
    for body in ["s q[0];", "if(c==1) x q[0];", "cx q[0];", "cx q[0],q[0];"]:
        source = folder / "probe.qasm"
        source.write_text('OPENQASM 2.0; include "qelib1.inc"; qreg q[3]; creg c[3]; ' + body)
        try:
            module.parse_qasm_file(source)
        except ValueError as exc:
            checks.append(dict(case=body, result="rejected", detail=str(exc), passed=True))
        else:
            raise AssertionError(body)
print(json.dumps(dict(passed=len(checks), checks=checks,
                     patch_sha256=hashlib.sha256(patch.read_bytes()).hexdigest(),
                     scope="Input refusal guard only; no new FT support or performance claim."), indent=2))
