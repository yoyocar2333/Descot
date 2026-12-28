"""Post hoc sufficiency check, limited to all strict improvements. No new routing."""
from collections import Counter
import json
import lzma
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import experiment as ex
from windows import WitnessClock, check


def indexed(record):
    return {e["source_id"]:e for e in record["events"] if "source_id" in e}


def isolate(program, arch, sites, router, record):
    old, better = record["baseline"],record["replacement"]
    native = indexed(old)
    phase = indexed(better)[20]
    start = native[20]["start"]
    check(old["time_step"] == better["time_step"]+1 and
          start == 8 and native[13]["start"] == start+1, "different first mismatch")
    # Freeze every CX path and every relative CX start. Remove just the gap before #13.
    mapping = list(enumerate(sites))
    clock = WitnessClock(program, arch, mapping, router)
    helper = lambda e: next(iter(set(e["tiles"])-set(sites)))
    clock.helpers = {"source:20": (phase["start"],helper(phase)),
                     "source:110": (native[110]["start"]-1,helper(native[110]))}
    starts = {}
    for e in old["events"]:
        if e["action"] == "cx":
            sid = e["source_id"]
            qs = program["operations"][sid]["qubits"]
            starts.setdefault(e["start"]-int(e["start"]>start),[]).append(
                (clock.source_ids.index(sid),qs,e["native_path"]))
    for at in range(better["time_step"]):
        clock.local()
        if at in starts:
            clock.launch(starts[at])
        clock.commit()
    clock.finish()
    out = clock.record()
    check(out["time_step"] == record["proof"]["bound"], "not sufficient")
    logical = ex.verify_record(program, arch, sites, out)
    new = indexed(out)
    check(all(new[i]["native_path"] == native[i]["native_path"] for i in clock.source_ids)
          and len(clock.source_ids) == 49, "changed CX")
    return dict(sites=sites, old=old["time_step"], new=out["time_step"],
                old_start_helper=[start,helper(native[20])],
                new_start_helper=[phase["start"],helper(phase)],
                clock=ex.digest(out), logical=logical)


def run():
    cases,manifest = ex.inputs()
    check(manifest == json.loads((ex.HERE/"manifest.json").read_text()), "frozen files")
    router = ex.load_router(ex.UP,"unchanged_neighbors")
    program = ex.ta.inspect_qasm(ex.SOURCE)
    rows = []
    raw = ex.HERE/"raw.jsonl.xz"
    check(ex.sha(raw.read_bytes())==json.loads((ex.HERE/"summary.json").read_text())["raw_sha256"],
          "archive hash")
    with lzma.open(raw,"rt") as f:
        for line in f:
            k,m,r = json.loads(line)
            if "replacement" in r:
                rows.append(isolate(program,cases[k]["architecture"],m,router,r))
    return dict(raw_sha256=ex.sha(raw.read_bytes()),script_sha256=ex.sha(Path(__file__).read_bytes()),
                counts=dict(Counter(str(r["new_start_helper"]) for r in rows)), checks=rows)


if __name__=="__main__":
    data = run()
    dest = ex.HERE/"isolate.json"
    if sys.argv[1:]==["--save"]:
        with dest.open("x") as f:
            json.dump(data,f,indent=2)
            f.write("\n")
    else:
        check(json.loads(dest.read_text())==data,"isolation replay")
    print(len(data["checks"]),data["counts"])
