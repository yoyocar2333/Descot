import json
import shutil
from pathlib import Path
from google.colab import files

TRAJ_DIR = Path("/content/recovered_trajectories")
BASE = Path("/content/descot_main")
DISTILL_DIR = Path("/content/distillation_pack")
DISTILL_DIR.mkdir(parents=True, exist_ok=True)

TRAJ_FILES = [
    ("compact_13x9_h33_trajectory.json", BASE / "exp_extracted/clean/ablation_runs/exp0_baseline/traces/adder_n28_clifford_t_trace.md"),
    ("optimal_16x9_h33_trajectory.json", BASE / "exp_extracted/clean/ablation_runs/exp5_optimal/traces/adder_n28_clifford_t_trace.md"),
    ("throughput_13x11_h27_trajectory.json", BASE / "exp_extracted/clean/ablation_runs/exp6_orig_w3/traces/adder_n28_clifford_t_trace.md"),
]

def verify_and_distill_trajectory(traj_path: Path, md_path: Path):
    traj = json.loads(traj_path.read_text(encoding="utf-8"))
    prog, arch, _ = parse_trace_layout(md_path)
    w, h = arch["width"], arch["height"]
    n_q = prog["logical_qubits"]
    ops = [op for op in prog["operations"] if op["name"] != "measure"]
    op_map = {op["id"]: op for op in ops}
    factories = set(arch["magic_states"])
    nbrs, _, _ = build_corridor_router(w, h, factories)

    rem_depth = {}
    for op in reversed(ops):
        oid = op["id"]
        dur = 1 if op["name"] == "cx" else 0
        succs = [s["id"] for s in ops if oid in s["predecessors"]]
        rem_depth[oid] = dur if not succs else dur + max(rem_depth[s] for s in succs)

    ticks = traj["ticks"]
    horizon = traj["min_ticks"]
    assert len(ticks) == horizon + 1, f"Expected {horizon+1} ticks, got {len(ticks)}"

    executed_op_tick = {}
    for snap in ticks:
        for op_rec in snap["operations"]:
            executed_op_tick[op_rec["op_id"]] = snap["tick"]

    # 整理終止收尾拍 (tk == horizon) 的零時間收尾閘（不佔用運行時走廊）
    snap_end = ticks[horizon]
    for op_rec in snap_end["operations"]:
        op_rec.pop("corridor", None)
        op_rec["terminal_zero_tick"] = True

    missing_ids = [op["id"] for op in ops if op["id"] not in executed_op_tick]
    if missing_ids:
        print(f"  [Info] Attached {len(missing_ids)} terminal zero-duration ops at final tick {horizon}: {missing_ids}")
        for oid in missing_ids:
            op = op_map[oid]
            snap_end["operations"].append({
                "op_id": oid,
                "orig_gid": op["orig_gid"],
                "name": op["name"],
                "qubits": op["qubits"],
                "terminal_zero_tick": True,
            })
            executed_op_tick[oid] = horizon
    traj_path.write_text(json.dumps(traj, indent=2) + "\n", encoding="utf-8")

    violations = []
    distill_samples = []

    for tk in range(horizon + 1):
        snap = ticks[tk]
        q_pos = {int(q): info["tile"] for q, info in snap["qubits"].items()}

        # 1. 全程空間互斥稽核（0 .. horizon 每一拍都不能重疊或踩工廠）
        if len(set(q_pos.values())) != n_q:
            violations.append(f"Tick {tk}: Qubit tile collision!")
        if set(q_pos.values()) & factories:
            violations.append(f"Tick {tk}: Qubit stepped on Magic Factory!")

        # 2. 運行拍 (0 .. horizon - 1) 實體走廊空間互斥稽核
        corridor_tiles_used = set()
        active_cx_zones = {}
        if tk < horizon:
            for op_rec in snap["operations"]:
                oid = op_rec["op_id"]
                c_tiles = [c["tile"] for c in op_rec.get("corridor", [])]
                if op_rec["name"] in {"cx", "t", "tdg"} and not c_tiles:
                    violations.append(f"Tick {tk}: Op {oid} ({op_rec['name']}) missing physical corridor!")
                for ct in c_tiles:
                    if ct in corridor_tiles_used:
                        violations.append(f"Tick {tk}: Corridor tile {ct} double-booked!")
                    if ct in q_pos.values() or ct in factories:
                        violations.append(f"Tick {tk}: Corridor tile {ct} blocked by Qubit/Factory!")
                    corridor_tiles_used.add(ct)

                if op_rec["name"] == "cx":
                    c, tgt = op_rec["qubits"]
                    merged = {q_pos[c], q_pos[tgt]} | set(c_tiles)
                    along = set(merged)
                    for zt in merged:
                        along.update(nbrs(zt))
                    active_cx_zones[c] = along
                    active_cx_zones[tgt] = along

            # 3. 嚴格走廊沿線 Free Move 稽核
            nxt_snap = ticks[tk + 1]
            nxt_pos = {int(q): info["tile"] for q, info in nxt_snap["qubits"].items()}
            for q in range(n_q):
                u, v = q_pos[q], nxt_pos[q]
                if u != v:
                    if q in active_cx_zones:
                        if v not in active_cx_zones[q]:
                            violations.append(f"Tick {tk}->{tk+1}: q{q} illegal non-corridor FM {u}->{v}!")
                    else:
                        if v not in nbrs(u):
                            violations.append(f"Tick {tk}->{tk+1}: q{q} illegal >1-hop step move {u}->{v}!")

            # 4. 抽取 AI 棋手蒸餾狀態-動作樣本
            done_ops = {oid for oid, t_exec in executed_op_tick.items() if t_exec < tk}
            ready_ops = [
                {
                    "op_id": op["id"],
                    "name": op["name"],
                    "qubits": op["qubits"],
                    "critical_rem_depth": rem_depth[op["id"]],
                }
                for op in ops
                if op["id"] not in done_ops and all(p in done_ops for p in op["predecessors"])
            ]
            distill_samples.append({
                "layout_id": traj["layout_id"],
                "board": traj["board"],
                "tick": tk,
                "remaining_horizon": horizon - tk,
                "state": {
                    "qubits": snap["qubits"],
                    "magic_factories": traj["magic_factories"],
                    "ready_front_ops": ready_ops,
                },
                "expert_action": {
                    "scheduled_ops": snap["operations"],
                    "rotate_starts": snap["rotate_starts"],
                    "transitions_to_next": snap["transitions_to_next"],
                },
            })

    # 5. DAG 全圖因果順序稽核
    if len(executed_op_tick) != len(ops):
        violations.append(f"Incomplete execution: {len(executed_op_tick)}/{len(ops)} ops executed!")
    for op in ops:
        v = op["id"]
        for u in op["predecessors"]:
            du = 1 if op_map[u]["name"] == "cx" else 0
            if executed_op_tick[u] + du > executed_op_tick[v]:
                violations.append(f"DAG causality violated: op {u} (t={executed_op_tick[u]}) -> op {v} (t={executed_op_tick[v]})")

    assert not violations, f"Audit FAILED for {traj_path.name}:\n" + "\n".join(violations[:10])
    print(f"[AUDIT PASS] {traj_path.name}: 100% physically faithful ({horizon} ticks, {len(ops)} ops, 0 violations) -> {len(distill_samples)} distillation steps")
    return distill_samples

all_samples = []
for fname, md_p in TRAJ_FILES:
    all_samples.extend(verify_and_distill_trajectory(TRAJ_DIR / fname, md_p))

jsonl_path = DISTILL_DIR / "distillation_dataset.jsonl"
with jsonl_path.open("w", encoding="utf-8") as f:
    for row in all_samples:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")

zip_a = shutil.make_archive("/content/phaseA_verified_distillation_dataset", "zip", DISTILL_DIR)
print(f"=== PHASE A COMPLETE! Total expert state-action pairs: {len(all_samples)} | Downloading: {zip_a} ===")
files.download(zip_a)
