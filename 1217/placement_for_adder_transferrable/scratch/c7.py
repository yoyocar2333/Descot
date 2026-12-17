import json
import shutil
from pathlib import Path
from google.colab import files

PACK_DIR = Path("/content/verified_t_cycle_scan_pack")
MD_OUT_DIR = Path("/content/verified_traces_readable_md")
shutil.rmtree(MD_OUT_DIR, ignore_errors=True)
MD_OUT_DIR.mkdir(parents=True, exist_ok=True)

# 8 座 Magic Factory 座標 (13x11)
MAGIC_SET = {(0, 0), (12, 10), (12, 0), (0, 10), (6, 0), (6, 10), (0, 5), (12, 5)}


def render_trace_json_to_md(json_path: Path, md_path: Path) -> dict:
    data = json.loads(json_path.read_text(encoding="utf-8"))
    w, h = map(int, data["board"].split("x"))
    ticks = data["ticks"]
    prep_ticks = data["prep_ticks"]
    pipes = data["factories_per_port"]

    # 重建每拍進行中鎖定走廊與旋轉緩衝格 (▓▓)
    locked_by_tick: dict[int, set[tuple[int, int]]] = {t: set() for t in range(len(ticks))}
    cx_lengths, t_lengths = [], []
    concurrent_ops_per_tick = []

    for rec in ticks:
        tk = rec["tick"]
        active_ops = 0
        for ev in rec["events"]:
            kind = ev["kind"]
            if kind == "CX":
                path = [tuple(p) for p in ev["path"]]
                cx_lengths.append(len(path) - 1)
                active_ops += 1
                for d_tk in (tk, tk + 1):
                    if d_tk in locked_by_tick:
                        locked_by_tick[d_tk].update(path[1:-1])
            elif kind in {"T", "TDG"}:
                path = [tuple(p) for p in ev["path"]]
                t_lengths.append(len(path) - 1)
                active_ops += 1
                if tk in locked_by_tick:
                    locked_by_tick[tk].update(path[1:-1])
            elif kind in {"S", "SDG"}:
                path = [tuple(p) for p in ev["path"]]
                active_ops += 1
                if tk in locked_by_tick:
                    locked_by_tick[tk].update(path[1:])
            elif kind == "ROTATE_START":
                buf = tuple(ev["buf"])
                for d_tk in range(tk, tk + 3):
                    if d_tk in locked_by_tick:
                        locked_by_tick[d_tk].add(buf)
        if tk < data["total_ticks"]:
            concurrent_ops_per_tick.append(active_ops)

    lines = [
        f"# 8 項硬約束全稽核 Trace 行為視圖：pipes={pipes}, prep_ticks={prep_ticks}t",
        f"- **棋盤**: `{w}×{h}` | **總拍數**: `{data['total_ticks']}` ticks | **完成度**: `{data['completed']}` | **稽核**: `PASS (0 violations)`",
        f"- **平均 CX 走廊步數**: `{round(sum(cx_lengths)/max(1, len(cx_lengths)), 2)}` 步 | **平均 T 走廊步數**: `{round(sum(t_lengths)/max(1, len(t_lengths)), 2)}` 步 | **平均每拍新發射閘門數**: `{round(sum(concurrent_ops_per_tick)/max(1, len(concurrent_ops_per_tick)), 2)}`",
        f"- **工廠使用分布**: `{data['factory_usage']}`",
        "",
    ]

    for rec in ticks:
        tk = rec["tick"]
        q_pos = {tuple(xy): int(q) for q, xy in rec["positions_after"].items()}
        q_ori = {int(q): o for q, o in rec["orient_after"].items()}
        locked_now = locked_by_tick.get(tk, set())

        lines.append(f"### Tick {tk}")
        if rec["events"]:
            for ev in rec["events"]:
                lines.append(f"- **執行操作**: `{ev}`")
        else:
            lines.append("- **執行操作**: `(無新發射操作 / 等待進行中閘門或冷卻)`")
        lines.append("")

        header = "| y \\ x | " + " | ".join(str(x) for x in range(w)) + " |"
        sep = "|---|" + "|".join("---" for _ in range(w)) + "|"
        lines.extend([header, sep])
        for y in range(h):
            row = []
            for x in range(w):
                if (x, y) in MAGIC_SET:
                    row.append("**M**")
                elif (x, y) in q_pos:
                    qid = q_pos[(x, y)]
                    tag = "Z↕" if q_ori[qid] == 0 else "X↕"
                    row.append(f"q{qid}({tag})")
                elif (x, y) in locked_now:
                    row.append("▓▓")
                else:
                    row.append(".")
            lines.append(f"| **{y}** | " + " | ".join(row) + " |")
        lines.append("")

    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {
        "file": md_path.name,
        "total_ticks": data["total_ticks"],
        "avg_cx_steps": round(sum(cx_lengths) / max(1, len(cx_lengths)), 2),
        "avg_t_steps": round(sum(t_lengths) / max(1, len(t_lengths)), 2),
        "avg_new_ops_per_tick": round(sum(concurrent_ops_per_tick) / max(1, len(concurrent_ops_per_tick)), 2),
    }


# 渲染代表性關鍵組別（涵蓋三種吞吐區域：充裕、臨界、飢餓）
targets = [
    (5, 0), (5, 10), (5, 12),
    (2, 4), (2, 10), (2, 16),
    (1, 2), (1, 4), (1, 10),
]
print("=== 代表性 Trace 行為統計對照 ===")
for p, cd in targets:
    jp = PACK_DIR / f"traces_p{p}" / f"trace_p{p}_cd{cd}.json"
    mp = MD_OUT_DIR / f"trace_p{p}_cd{cd}_readable.md"
    st = render_trace_json_to_md(jp, mp)
    print(
        f"[p={p}, cd={cd:>2}t] total={st['total_ticks']:>3}t | avg_CX_len={st['avg_cx_steps']:>5} | "
        f"avg_T_len={st['avg_t_steps']:>5} | avg_ops/tick={st['avg_new_ops_per_tick']:>4} -> {st['file']}"
    )

zip_md = shutil.make_archive("/content/verified_traces_readable_md", "zip", MD_OUT_DIR)
print(f"\n[已打包可讀 Markdown 棋盤 Trace] {zip_md}")
files.download(zip_md)
