"""Generate 3 publication-quality dark-theme charts for Lesson 84 (Semantic & Prompt Caching)."""
from __future__ import annotations

import json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

RES_PATH = Path(__file__).resolve().parent.parent / "outputs" / "benchmark_results.json"
OUT_DIR = Path(__file__).resolve().parent.parent / "outputs"

BG = "#0B1120"
PANEL = "#111A2E"
GRID = "#1E293B"
TEXT = "#F8FAFC"
MUTED = "#94A3B8"
CYAN = "#06B6D4"
AMBER = "#F59E0B"
ROSE = "#F43F5E"
EMERALD = "#10B981"
SLATE = "#64748B"

plt.rcParams.update({
    "figure.facecolor": BG,
    "axes.facecolor": PANEL,
    "axes.edgecolor": GRID,
    "axes.labelcolor": TEXT,
    "xtick.color": TEXT,
    "ytick.color": TEXT,
    "text.color": TEXT,
    "font.family": "DejaVu Sans",
    "grid.color": GRID,
    "grid.linestyle": "--",
    "grid.alpha": 0.6,
})

data = json.loads(RES_PATH.read_text(encoding="utf-8"))

# Print tau sweep & poison examples for verification
print("=== TAU SWEEP (mixed_copilot) ===")
for row in data["tau_sweep"]["mixed_copilot"]:
    print(
        f"tau={row['tau']:.2f} | Unguarded: hit={row['unguarded_hit_rate_pct']:5.1f}% "
        f"fp={row['unguarded_fp_rate_pct']:5.1f}% ({row['unguarded_fp_count']:3d}) sav={row['unguarded_savings_pct']:5.1f}% | "
        f"Hybrid: sem={row['hybrid_sem_hit_rate_pct']:5.1f}% prm={row['hybrid_prompt_hit_rate_pct']:5.1f}% "
        f"fp={row['hybrid_fp_rate_pct']:4.1f}% ({row['hybrid_fp_count']:2d}) sav={row['hybrid_savings_pct']:5.1f}%"
    )

# ------------------------------------------------------------------
# Chart 1: Net Cost Savings Across 3 Traffic Profiles (vs 90% Claim)
# ------------------------------------------------------------------
profiles = ["support_faq", "mixed_copilot", "long_tail_analytics"]
profile_labels = [
    "High-Repetition\nSupport / FAQ\n(300 queries)",
    "Mixed Enterprise\nCopilot + 60 Traps\n(300 queries)",
    "Long-Tail Ad-Hoc\nAnalytics (92% Unique)\n(300 queries)",
]
strat_keys = [
    ("bad_order_prompt", "Bad-Order Prompt Cache\n(dynamic before static)", ROSE),
    ("good_order_prompt", "Good-Order Prompt Cache\n(static prefix first, 0% FP)", AMBER),
    ("unguarded_semantic", "Unguarded Semantic (tau=0.86)\n(poisoned by FP hits!)", "#A855F7"),
    ("layered_hybrid", "Layered Hybrid (Guarded tau=0.88\n+ Good-Order Prompt)", CYAN),
]

fig, ax = plt.subplots(figsize=(13.5, 6.8), dpi=160)
x = np.arange(len(profiles))
width = 0.19

for idx, (sk, slabel, col) in enumerate(strat_keys):
    vals = [data["profiles"][p][sk]["savings_vs_baseline_pct"] for p in profiles]
    fps = [data["profiles"][p][sk]["false_positive_rate_pct"] for p in profiles]
    offset = (idx - 1.5) * width
    bars = ax.bar(x + offset, vals, width=width * 0.92, label=slabel, color=col, edgecolor="#0B1120", linewidth=0.8, zorder=3)
    for b, v, fp in zip(bars, vals, fps):
        y_pos = v + 2.2 if v >= 0 else v - 5.5
        txt = f"{v:+.1f}%"
        if sk == "unguarded_semantic" and fp > 0:
            txt += f"\n({fp:.0f}% FP!)"
        ax.text(
            b.get_x() + b.get_width() / 2,
            y_pos,
            txt,
            ha="center",
            va="bottom" if v >= 0 else "top",
            fontsize=9.0,
            fontweight="bold",
            color=ROSE if (sk == "unguarded_semantic" and fp >= 10) or v < 0 else TEXT,
        )

ax.axhline(0, color=MUTED, linewidth=1.2, zorder=2)
ax.axhline(90, color=EMERALD, linestyle=":", linewidth=2.0, zorder=2)
ax.text(2.43, 91.5, 'Vendor Claim: "Up to 90% Savings"', color=EMERALD, fontsize=10.5, fontweight="bold", ha="right")

ax.set_xticks(x)
ax.set_xticklabels(profile_labels, fontsize=11, fontweight="bold")
ax.set_ylabel("Net Cost Savings vs No-Cache Baseline (%)", fontsize=11.5, fontweight="bold")
ax.set_ylim(-28, 108)
ax.set_title("Meridian Parcel Systems (900 Queries): Net LLM Cost Savings Across 3 Traffic Profiles", fontsize=14, fontweight="bold", pad=16)
ax.grid(axis="y", zorder=0)
ax.legend(loc="lower center", bbox_to_anchor=(0.5, -0.23), ncol=4, frameon=True, facecolor=PANEL, edgecolor=GRID, fontsize=9.2)

plt.tight_layout()
fig.savefig(OUT_DIR / "chart_profile_savings.png", bbox_inches="tight", facecolor=BG)
plt.close(fig)

# ------------------------------------------------------------------
# Chart 2: Tau Sweep (0.75..0.95) Hit Rate vs False-Positive Rate
# ------------------------------------------------------------------
sweep = data["tau_sweep"]["mixed_copilot"]
taus = [r["tau"] for r in sweep]
ung_hit = [r["unguarded_hit_rate_pct"] for r in sweep]
ung_fp = [r["unguarded_fp_rate_pct"] for r in sweep]
hyb_sem = [r["hybrid_sem_hit_rate_pct"] for r in sweep]
hyb_fp = [r["hybrid_fp_rate_pct"] for r in sweep]
hyb_sav = [r["hybrid_savings_pct"] for r in sweep]

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.8, 5.8), dpi=160)

ax1.plot(taus, ung_hit, marker="o", linewidth=2.6, color="#A855F7", label="Unguarded: Total Semantic Hit %")
ax1.plot(taus, ung_fp, marker="s", linewidth=2.6, color=ROSE, label="Unguarded: False-Positive Poison %")
ax1.fill_between(taus, 0, ung_fp, color=ROSE, alpha=0.18)
ax1.axvline(0.88, color=AMBER, linestyle="--", linewidth=1.6, label="Selected tau = 0.88")
ax1.set_title("Unguarded Semantic Cache (Mixed Copilot)\nRaising tau Alone Cannot Kill Traps", fontsize=12, fontweight="bold", pad=10)
ax1.set_xlabel("Cosine Similarity Threshold (tau)", fontsize=11, fontweight="bold")
ax1.set_ylabel("Share of 300 Queries (%)", fontsize=11, fontweight="bold")
ax1.set_ylim(-2, 102)
ax1.grid(True)
ax1.legend(loc="upper right", fontsize=9.2, facecolor=PANEL, edgecolor=GRID)

ax2.plot(taus, hyb_sav, marker="o", linewidth=2.8, color=CYAN, label="Layered Hybrid: Net Cost Savings %")
ax2.plot(taus, hyb_sem, marker="^", linewidth=2.2, color=AMBER, linestyle="-.", label="Layered Hybrid: Semantic Hit %")
ax2.plot(taus, hyb_fp, marker="s", linewidth=2.6, color=EMERALD, label="Layered Hybrid: False-Positive %")
ax2.axvline(0.88, color=AMBER, linestyle="--", linewidth=1.6)
ax2.annotate(
    "tau=0.88: 68.0% savings\n1.0% FP (vs 34.0% unguarded)",
    xy=(0.93, 66.0), xytext=(0.765, 81.0),
    arrowprops=dict(arrowstyle="->", color=CYAN, lw=1.6),
    fontsize=9.5, fontweight="bold", color=CYAN,
    bbox=dict(boxstyle="round,pad=0.35", facecolor=BG, edgecolor=CYAN, lw=1.2)
)
ax2.set_title("Layered Hybrid (Partition-Key Guard + Prompt Cache)\nSafe Savings Across Thresholds", fontsize=12, fontweight="bold", pad=10)
ax2.set_xlabel("Cosine Similarity Threshold (tau)", fontsize=11, fontweight="bold")
ax2.set_ylabel("Percentage (%)", fontsize=11, fontweight="bold")
ax2.set_ylim(-2, 102)
ax2.grid(True)
ax2.legend(loc="center left", fontsize=9.2, facecolor=PANEL, edgecolor=GRID)

plt.tight_layout()
fig.savefig(OUT_DIR / "chart_tau_sweep.png", bbox_inches="tight", facecolor=BG)
plt.close(fig)

# ------------------------------------------------------------------
# Chart 3: Real BGE Cosine Similarities on Trap Pairs + p50 Latency
# ------------------------------------------------------------------
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.8, 5.6), dpi=160, gridspec_kw={"width_ratios": [1.35, 1.0]})

tps = data["trap_pair_scores"]
labels = [
    "Mutating Action\n(MP-88412 vs MP-88419)",
    "Fiscal Period\n(Q2 2025 vs Q2 2026)",
    "Plan Tier\n(Starter vs Enterprise)",
    "Multi-Tenant Leak\n(acme_mfg vs helios_med)",
    "Safe Paraphrase\n(True FAQ Hit)",
]
scores = [t["cosine_similarity"] for t in tps]
colors = [ROSE, ROSE, ROSE, ROSE, EMERALD]

y = np.arange(len(labels))
bars = ax1.barh(y, scores, color=colors, height=0.58, edgecolor="#0B1120", zorder=3)
ax1.invert_yaxis()
ax1.axvline(0.86, color=AMBER, linestyle="--", linewidth=1.8, zorder=4)
ax1.text(0.863, 4.38, "tau=0.86", color=AMBER, fontsize=9.5, fontweight="bold")
for b, s in zip(bars, scores):
    ax1.text(s + 0.008, b.get_y() + b.get_height() / 2, f"{s:.4f}", va="center", fontsize=10, fontweight="bold", color=TEXT)
ax1.set_xlim(0.70, 1.06)
ax1.set_yticks(y)
ax1.set_yticklabels(labels, fontsize=9.8, fontweight="bold")
ax1.set_xlabel("BAAI/bge-small-en-v1.5 Cosine Similarity", fontsize=10.5, fontweight="bold")
ax1.set_title("Why Global Thresholds Fail:\nTraps Score HIGHER Than Safe Paraphrases", fontsize=12, fontweight="bold", pad=10)
ax1.grid(axis="x", zorder=0)

# Right subplot: p50 Latency on Support/FAQ
lat_labels = ["No Cache\n(Uncached LLM)", "Good-Order\nPrompt Cache", "Layered Hybrid\n(Semantic Hit)"]
lat_vals = [
    data["profiles"]["support_faq"]["no_cache"]["p50_latency_ms"],
    data["profiles"]["support_faq"]["good_order_prompt"]["p50_latency_ms"],
    data["profiles"]["support_faq"]["layered_hybrid"]["p50_latency_ms"],
]
lat_cols = [SLATE, AMBER, CYAN]
lbars = ax2.bar(lat_labels, lat_vals, color=lat_cols, width=0.52, edgecolor="#0B1120", zorder=3)
for b, v in zip(lbars, lat_vals):
    ax2.text(b.get_x() + b.get_width() / 2, v + 35, f"{v:.1f} ms", ha="center", fontsize=10.5, fontweight="bold", color=TEXT)
ax2.set_ylim(0, 1720)
ax2.set_ylabel("p50 End-to-End Latency (ms)", fontsize=10.5, fontweight="bold")
ax2.set_title("Support/FAQ p50 Latency:\n49x Faster on Semantic Cache Hits", fontsize=12, fontweight="bold", pad=10)
ax2.grid(axis="y", zorder=0)

plt.tight_layout()
fig.savefig(OUT_DIR / "chart_trap_cosines.png", bbox_inches="tight", facecolor=BG)
plt.close(fig)

print("Charts saved successfully -> chart_profile_savings.png, chart_tau_sweep.png, chart_trap_cosines.png")
