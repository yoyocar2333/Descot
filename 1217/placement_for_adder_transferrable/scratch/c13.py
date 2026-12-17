from pathlib import Path
from google.colab import files
import matplotlib.pyplot as plt

fig, axes = plt.subplots(1, 3, figsize=(18, 5.5), dpi=150)
fig.suptitle("DeSCoT (13x11 Adder-n28) Parallel Portfolio Comparison (All 8-Rule Audited, 0 Violations)", fontsize=13.5, fontweight="bold")

palette = {
    "Baseline (Opening Yield Static)": ("#333333", "o--", 2.2),
    "M1: CX-First (Least-Flex)": ("#1f77b4", "s-", 1.8),
    "M2: Footprint Heat-Aware": ("#2ca02c", "^-", 2.6),
    "M3: Slack-Window Parking": ("#d62728", "D-", 1.8),
    "M4: Closed-Loop Layout Opt": ("#9467bd", "P:", 2.0),
}

for idx, p in enumerate((5, 2, 1)):
    ax = axes[idx]
    for m_name, (col, style, lw) in palette.items():
        rows = results_matrix[m_name][f"pipes_{p}"]
        xs = prep_list
        ys = [r["total_ticks"] for r in rows]
        ax.plot(xs, ys, style, color=col, lw=lw, label=m_name)
    ax.set_title(f"pipes = {p} per port", fontsize=11, fontweight="bold")
    ax.set_xlabel("prep_ticks (Cooldown)")
    ax.set_ylabel("Total Ticks")
    ax.grid(True, alpha=0.3)
    if idx == 0:
        ax.legend(fontsize=8.5, loc="upper left")

plt.tight_layout(rect=[0, 0, 1, 0.93])
out_png = Path("/content/baseline_vs_4_contrast_methods.png")
plt.savefig(out_png, dpi=180)
plt.show()
files.download(str(out_png))
