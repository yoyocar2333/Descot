"""Build final 4-way comparison report, JSON, and 3 independent PNG charts in clean/final_deliverable/."""
from __future__ import annotations

import json
from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np

OUT_DIR = Path(__file__).resolve().parent
CLEAN = OUT_DIR.parent
ROOT = CLEAN.parent

ORDER = [
    "spec_36gates_q3",
    "bell_n4",
    "cat_state_n4",
    "hs4_n4",
    "qec_en_n5",
    "t_factory_bottleneck_n8",
    "parallel_t_n8",
    "dense_cx_n12",
    "qft_n16",
    "mixed_dense_n16",
    "ghz_n20",
    "dense_cx_n24",
    "adder_n28_clifford_t",
    "random_clifford_t_n32",
]

SHORT = {
    "spec_36gates_q3": "spec_q3",
    "bell_n4": "bell_n4",
    "cat_state_n4": "cat_n4",
    "hs4_n4": "hs4_n4",
    "qec_en_n5": "qec_n5",
    "t_factory_bottleneck_n8": "t_bot_n8",
    "parallel_t_n8": "par_t_n8",
    "dense_cx_n12": "dcx_n12",
    "qft_n16": "qft_n16",
    "mixed_dense_n16": "mix_n16",
    "ghz_n20": "ghz_n20",
    "dense_cx_n24": "dcx_n24",
    "adder_n28_clifford_t": "adder_n28",
    "random_clifford_t_n32": "rand_n32",
}


def load_data() -> list[dict]:
    old_res = json.loads((CLEAN / "results_summary.json").read_text(encoding="utf-8"))
    old_map = {c["name"]: c for c in old_res["circuits"]}
    p2_miss = json.loads((ROOT / "recycle" / "pure2_missing4.json").read_text(encoding="utf-8"))

    exp0_data = json.loads((CLEAN / "ablation_runs" / "exp0_baseline" / "summary.json").read_text(encoding="utf-8"))
    exp0_map = {c["name"]: c for c in exp0_data["circuits"]}

    exp6_data = json.loads((CLEAN / "ablation_runs" / "exp6_orig_w3" / "summary.json").read_text(encoding="utf-8"))
    exp6_map = {c["name"]: c for c in exp6_data["circuits"]}

    rows = []
    for name in ORDER:
        e0 = exp0_map[name]
        e6 = exp6_map[name]
        mf = e0["miniflash"]
        if name in old_map:
            p2_raw = old_map[name]["modes"]["pure_2step"]
            pw, ph = p2_raw["width"], p2_raw["height"]
            p2 = {
                "grid": f"{pw}x{ph}",
                "tiles": pw * ph,
                "ticks": p2_raw["total_ticks"],
                "rotations": p2_raw["rotation_count"],
                "volume": pw * ph * p2_raw["total_ticks"],
                "routing_time_ms": round(float(p2_raw["routing_time_ms"]), 3),
            }
        else:
            p2 = p2_miss[name]

        rows.append({
            "name": name,
            "qubits": e0["qubits"],
            "routable_ops": e0["routable_ops"],
            "pure2": p2,
            "miniflash": {
                "grid": mf["grid"],
                "tiles": mf["tiles"],
                "ticks": mf["steps"],
                "volume": mf["volume"],
                "routing_time_ms": mf.get("time_ms") or 0.0,
            },
            "ours_compact": e0["ours"],
            "ours_throughput": e6["ours"],
        })
    return rows


def write_reports(rows: list[dict]) -> None:
    (OUT_DIR / "final_4way_summary.json").write_text(
        json.dumps({"circuits": rows}, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    p2_ticks = [r["pure2"]["ticks"] for r in rows]
    e0_ticks = [r["ours_compact"]["ticks"] for r in rows]
    e6_ticks = [r["ours_throughput"]["ticks"] for r in rows]
    mf_ticks = [r["miniflash"]["ticks"] for r in rows]

    p2_vol = [r["pure2"]["volume"] for r in rows]
    e0_vol = [r["ours_compact"]["volume"] for r in rows]
    e6_vol = [r["ours_throughput"]["volume"] for r in rows]

    p2_rot = sum(r["pure2"]["rotations"] for r in rows)
    e0_rot = sum(r["ours_compact"]["rotations"] for r in rows)
    e6_rot = sum(r["ours_throughput"]["rotations"] for r in rows)

    # Per-circuit average reductions vs Pure2
    e0_t_red = np.mean([(p - o) / p * 100.0 for p, o in zip(p2_ticks, e0_ticks)])
    e6_t_red = np.mean([(p - o) / p * 100.0 for p, o in zip(p2_ticks, e6_ticks)])
    e0_v_red = np.mean([(p - o) / p * 100.0 for p, o in zip(p2_vol, e0_vol)])
    e6_v_red = np.mean([(p - o) / p * 100.0 for p, o in zip(p2_vol, e6_vol)])
    e6_beats_mf_ticks = sum(1 for o, m in zip(e6_ticks, mf_ticks) if o <= m)
    e0_beats_mf_vol = sum(1 for o, m in zip(e0_vol, [r["miniflash"]["volume"] for r in rows]) if o <= m)

    lines = [
        "# 最終四方基準對決報告（`Pure2` vs. `MiniFlash` vs. `Ours-Compact [exp0]` vs. `Ours-Throughput [exp6]`）",
        "",
        "> **公平性與範式說明**：`Pure2`（DASCOT 雙體基準）、`Ours-Compact (exp0)` 與 `Ours-Throughput (exp6)` 遵守**完全相同的物理硬體規則**（僅允許 `weight <= 2` 雙體量測、無 Twist、完整計入 `X/Z` 邊界旋轉）；`MiniFlash` 則為允許無限多體 Pauli 量測與 `T-hoisting` 的跨範式參考上限。",
        "",
        "| 電路名稱 | `Pure2` (雙體基準)<br>`Grid` / Ticks / Rot / `V` / ms | `MiniFlash` (PBC上限)<br>`Grid` / Steps / `V` / ms | `Ours-Compact (exp0)`<br>`Grid` / Ticks / Rot / `V` / ms | `Ours-Throughput (exp6)`<br>`Grid` / Ticks / Rot / `V` / ms |",
        "|---|---|---|---|---|",
    ]
    for r in rows:
        p, m, c, t = r["pure2"], r["miniflash"], r["ours_compact"], r["ours_throughput"]
        lines.append(
            f"| `{r['name']}` | `{p['grid']}` / {p['ticks']}t / r={p['rotations']} / {p['volume']} / {p['routing_time_ms']:.1f}ms "
            f"| `{m['grid']}` / {m['ticks']}t / {m['volume']} / {m['routing_time_ms']:.1f}ms "
            f"| `{c['grid']}` / **{c['ticks']}t** / r={c['rotations']} / **{c['volume']}** / {c['routing_time_ms']:.1f}ms "
            f"| `{t['grid']}` / **{t['ticks']}t** / r={t['rotations']} / {t['volume']} / {t['routing_time_ms']:.1f}ms |"
        )

    lines.extend([
        "",
        "## 核心量化對比摘要（14 個基準電路）",
        f"- **同規則架構增益（vs. `Pure2`）**：",
        f"  - `Ours-Compact (exp0)`：平均 `Ticks` 縮減 **{e0_t_red:.1f}%**、平均 `Space-Time Volume` 縮減 **{e0_v_red:.1f}%**、總旋轉次數由 `{p2_rot}` 次降至 `{e0_rot}` 次（**-{(1 - e0_rot / max(1, p2_rot)) * 100:.1f}%**）。",
        f"  - `Ours-Throughput (exp6)`：平均 `Ticks` 縮減 **{e6_t_red:.1f}%**、平均 `Space-Time Volume` 縮減 **{e6_v_red:.1f}%**、總旋轉次數由 `{p2_rot}` 次降至 **`{e6_rot}` 次**（**-{(1 - e6_rot / max(1, p2_rot)) * 100:.1f}%**，13/14 電路達成 `Rot = 0`）。",
        f"- **跨範式對決（vs. `MiniFlash`）**：",
        f"  - `Ours-Throughput (exp6)` 在 **{e6_beats_mf_ticks}/14** 個電路中於執行步數（`Ticks <= MF Steps`）追平或擊敗多體 `MiniFlash`（包含 `adder_n28`: `30t` vs `36t`、`dense_cx_n12`: `12t` vs `20t`、`t_factory_bottleneck_n8`: `19t` vs `27t`）。",
        f"  - `Ours-Compact (exp0)` 在 **{e0_beats_mf_vol}/14** 個電路中達成更優或打平的 `Space-Time Volume`（如 `bell_n4`: `64` vs `96`、`t_factory_bottleneck_n8`: `882` vs `945`、`parallel_t_n8`: `756` vs `760`、`mixed_dense_n16`: `1071` vs `1260`）。",
    ])
    lines.extend([
        "",
        "## 純硬體佔用格數（Physical Tiles）與旋轉次數（Rotations）摘要",
        "- **物理面積緊湊度（Physical Grid Footprint）**：`Ours-Compact (exp0)` 在嚴格雙體架構下將硬體面積大幅壓低，於多數電路貼近多體 `MiniFlash`（例如 `bell_n4`: `16 = 16`、`mixed_dense_n16`: `63 = 63`），在最高規模 `random_clifford_t_n32` 甚至以 **`117 tiles`（`13×9`）勝過 `MiniFlash` 的 `120 tiles`（`10×12`）**。",
        f"- **旋轉消除效能**：在相同雙體物理規則下，總旋轉次數由 `Pure2` 的 `{p2_rot}` 次降至 `Ours-Compact (exp0)` 的 `{e0_rot}` 次（**-{(1 - e0_rot / max(1, p2_rot)) * 100:.1f}%**），並於 `Ours-Throughput (exp6)` 進一步降至 **`{e6_rot}` 次**（**-{(1 - e6_rot / max(1, p2_rot)) * 100:.1f}%**，13/14 電路 `Rot = 0`）。",
    ])
    (OUT_DIR / "FINAL_4WAY_COMPARISON.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def make_charts(rows: list[dict]) -> None:
    plt.rcParams["font.sans-serif"] = ["Microsoft JhengHei", "DejaVu Sans", "Arial"]
    plt.rcParams["axes.unicode_minus"] = False

    names = [SHORT.get(r["name"], r["name"]) for r in rows]
    x = np.arange(len(names))
    w = 0.20

    series_meta = [
        ("Pure2 (2-Body Baseline)", "pure2", "#94A3B8", "#475569"),
        ("MiniFlash (PBC Upper Bound)", "miniflash", "#F59E0B", "#92400E"),
        ("Ours-Compact (exp0, H=9)", "ours_compact", "#2563EB", "#1E3A8A"),
        ("Ours-Throughput (exp6, w=3)", "ours_throughput", "#10B981", "#065F46"),
    ]

    # 1. Ticks Comparison
    fig, ax = plt.subplots(figsize=(15.5, 6.2), constrained_layout=True)
    for idx, (label, key, col, edge) in enumerate(series_meta):
        vals = [r[key]["ticks"] for r in rows]
        bars = ax.bar(x + (idx - 1.5) * w, vals, w, label=label, color=col, edgecolor=edge, linewidth=0.7)
        if key in ("ours_compact", "ours_throughput"):
            for b, v in zip(bars, vals):
                ax.text(b.get_x() + b.get_width() / 2, v + 1.0, str(v), ha="center", va="bottom", fontsize=7.5, fontweight="bold", color=edge)
    ax.set_xticks(x)
    ax.set_xticklabels(names, rotation=28, ha="right", fontsize=10)
    ax.set_ylabel("Execution Steps / Ticks", fontsize=11, fontweight="bold")
    ax.set_title("Final 4-Way Comparison: Execution Ticks Across 14 Benchmarks", fontsize=13.5, fontweight="bold", pad=12)
    ax.set_ylim(0, max(max(r[k]["ticks"] for r in rows) for _, k, _, _ in series_meta) * 1.15)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    ax.legend(frameon=True, fontsize=9.5, ncol=2, loc="upper left")
    fig.savefig(OUT_DIR / "fig_final_1_ticks.png", dpi=220)
    plt.close(fig)

    # 2. Space-Time Volume Comparison (dual-panel linear scale with value labels)
    low_rows = [r for r in rows if r["name"] not in {"qft_n16", "adder_n28_clifford_t", "random_clifford_t_n32"}]
    high_rows = [r for r in rows if r["name"] in {"qft_n16", "adder_n28_clifford_t", "random_clifford_t_n32"}]

    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(16.5, 6.2), gridspec_kw={"width_ratios": [3.2, 1.3]}, constrained_layout=True
    )
    for ax, sub_rows, sub_title in [
        (ax1, low_rows, "Small & Medium Circuits (3q–24q)"),
        (ax2, high_rows, "High-Volume Circuits (qft_n16, 28q, 32q)"),
    ]:
        snames = [SHORT.get(r["name"], r["name"]) for r in sub_rows]
        sx = np.arange(len(snames))
        ymax = max(max(r[k]["volume"] for r in sub_rows) for _, k, _, _ in series_meta)
        for idx, (label, key, col, edge) in enumerate(series_meta):
            vals = [r[key]["volume"] for r in sub_rows]
            bars = ax.bar(sx + (idx - 1.5) * w, vals, w, label=label, color=col, edgecolor=edge, linewidth=0.7)
            for b, v in zip(bars, vals):
                ax.text(
                    b.get_x() + b.get_width() / 2,
                    v + ymax * 0.015,
                    str(v),
                    ha="center",
                    va="bottom",
                    fontsize=7.2 if ax is ax1 else 8.0,
                    fontweight="bold" if key in ("ours_compact", "ours_throughput") else "normal",
                    color=edge,
                    rotation=90,
                )
        ax.set_xticks(sx)
        ax.set_xticklabels(snames, rotation=26, ha="right", fontsize=9.8)
        ax.set_title(sub_title, fontsize=11.5, fontweight="bold")
        ax.set_ylim(0, ymax * 1.24)
        ax.grid(axis="y", linestyle="--", alpha=0.4)

    ax1.set_ylabel("Space-Time Volume (Ticks × Tiles)", fontsize=11, fontweight="bold")
    ax1.legend(frameon=True, fontsize=9, ncol=2, loc="upper left")
    fig.suptitle("Final 4-Way Comparison: Space-Time Volume Across 14 Benchmarks", fontsize=13.5, fontweight="bold")
    fig.savefig(OUT_DIR / "fig_final_2_volume.png", dpi=220)
    plt.close(fig)

    # 3. Routing Time Comparison
    ordered = sorted(rows, key=lambda r: (r["qubits"], r["routable_ops"]))
    onames = [f"{SHORT.get(r['name'], r['name'])}\n({r['qubits']}q)" for r in ordered]
    ox = np.arange(len(onames))
    fig, ax = plt.subplots(figsize=(15.5, 6.0), constrained_layout=True)
    markers = ["s", "^", "o", "D"]
    for (_, key, col, _), mk, lbl in zip(series_meta, markers, [m[0] for m in series_meta]):
        vals = [r[key]["routing_time_ms"] for r in ordered]
        ax.plot(ox, vals, marker=mk, linewidth=2.0, markersize=6, label=lbl, color=col)
    ax.set_xticks(ox)
    ax.set_xticklabels(onames, rotation=28, ha="right", fontsize=9.5)
    ax.set_ylabel("Compilation / Routing Time (ms)", fontsize=11, fontweight="bold")
    ax.set_title("Final 4-Way Comparison: Compiler Routing Time Scaling Across 14 Benchmarks", fontsize=13.5, fontweight="bold", pad=12)
    ax.grid(True, linestyle="--", alpha=0.4)
    ax.legend(frameon=True, fontsize=9.5, ncol=2, loc="upper left")
    fig.savefig(OUT_DIR / "fig_final_3_routing_time.png", dpi=220)
    plt.close(fig)

    # 4. Physical Grid Footprint (Tiles) Comparison
    fig, ax = plt.subplots(figsize=(15.5, 6.2), constrained_layout=True)
    ymax_t = max(max(r[k]["tiles"] for r in rows) for _, k, _, _ in series_meta)
    for idx, (label, key, col, edge) in enumerate(series_meta):
        vals = [r[key]["tiles"] for r in rows]
        bars = ax.bar(x + (idx - 1.5) * w, vals, w, label=label, color=col, edgecolor=edge, linewidth=0.7)
        for b, v in zip(bars, vals):
            ax.text(
                b.get_x() + b.get_width() / 2,
                v + ymax_t * 0.015,
                str(v),
                ha="center",
                va="bottom",
                fontsize=7.2,
                fontweight="bold" if key in ("ours_compact", "ours_throughput") else "normal",
                color=edge,
                rotation=90,
            )
    ax.set_xticks(x)
    ax.set_xticklabels(names, rotation=28, ha="right", fontsize=10)
    ax.set_ylabel("Physical Grid Area (Tiles = W × H)", fontsize=11, fontweight="bold")
    ax.set_title("Final 4-Way Comparison: Physical Grid Footprint (Tiles) Across 14 Benchmarks", fontsize=13.5, fontweight="bold", pad=12)
    ax.set_ylim(0, ymax_t * 1.24)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    ax.legend(frameon=True, fontsize=9.5, ncol=2, loc="upper left")
    fig.savefig(OUT_DIR / "fig_final_4_tiles.png", dpi=220)
    plt.close(fig)


def main() -> None:
    rows = load_data()
    write_reports(rows)
    make_charts(rows)
    print("Generated FINAL_4WAY_COMPARISON.md, final_4way_summary.json, and fig_final_1/2/3/4.png")


if __name__ == "__main__":
    main()
