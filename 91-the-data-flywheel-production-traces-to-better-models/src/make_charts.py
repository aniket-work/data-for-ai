"""Generate 3 publication-grade dark-theme charts for Lesson 91."""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

BASE = Path(__file__).resolve().parent.parent
DATA = json.loads((BASE / "data" / "benchmark_results.json").read_text(encoding="utf-8"))
CHARTS = BASE / "charts"
CHARTS.mkdir(parents=True, exist_ok=True)

BG = "#0B1120"
PANEL = "#111A2E"
BORDER = "#1E293B"
WHITE = "#F8FAFC"
MUTED = "#94A3B8"
CORAL = "#FF5A36"
MINT = "#10E5B2"
AMBER = "#F59E0B"
CYAN = "#38BDF8"
ROSE = "#F43F5E"
VIOLET = "#A78BFA"

plt.rcParams.update({
    "figure.facecolor": BG,
    "axes.facecolor": PANEL,
    "axes.edgecolor": BORDER,
    "axes.labelcolor": WHITE,
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "text.color": WHITE,
    "font.family": "DejaVu Sans",
    "grid.color": BORDER,
    "grid.linestyle": "--",
    "grid.alpha": 0.6,
})


def chart_exp1():
    rows = DATA["exp1_progression"]
    short_labels = [
        "v0\nHeuristic",
        "v1\nRandom 80",
        "v2\nDiverse 80",
        "v3\nDistilled\n(Local)",
        "v3\nDistilled +\nEscalate",
        "70B\nTeacher\n(Ref)",
    ]
    accs = [r["accuracy_pct"] for r in rows]
    edges = [r["by_difficulty_pct"]["edge_case"] for r in rows]
    costs = [r["cost_per_10k_usd"] for r in rows]
    lats = [r["p50_latency_ms"] for r in rows]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(16, 7.6), dpi=150)
    fig.patch.set_facecolor(BG)

    x = np.arange(len(short_labels))
    w = 0.36
    b1 = ax1.bar(x - w/2, accs, w, label="Overall Held-Out Accuracy (%)", color=MINT, edgecolor="none", zorder=3)
    b2 = ax1.bar(x + w/2, edges, w, label="Hard Cross-Domain Edge Cases (%)", color=CORAL, edgecolor="none", zorder=3)
    ax1.set_ylim(35, 108)
    ax1.set_xticks(x)
    ax1.set_xticklabels(short_labels, fontsize=10.5, color=WHITE)
    ax1.set_ylabel("Accuracy (%)", fontsize=12, fontweight="bold")
    ax1.set_title("Accuracy Progression (400 Held-Out Traces)", fontsize=14, fontweight="bold", pad=14, color=WHITE)
    ax1.grid(axis="y", zorder=0)
    ax1.legend(loc="lower right", facecolor=BG, edgecolor=BORDER, fontsize=10)

    for bar in b1:
        h = bar.get_height()
        ax1.text(bar.get_x() + bar.get_width()/2, h + 1.0, f"{h:.1f}%", ha="center", va="bottom", fontsize=9.5, fontweight="bold", color=MINT)
    for bar in b2:
        h = bar.get_height()
        ax1.text(bar.get_x() + bar.get_width()/2, h + 1.0, f"{h:.1f}%", ha="center", va="bottom", fontsize=9.5, fontweight="bold", color=CORAL)

    # Panel 2: Cost per 10k requests + Latency callouts
    colors2 = [MUTED, CYAN, CYAN, MINT, AMBER, ROSE]
    bars = ax2.bar(x, costs, width=0.55, color=colors2, zorder=3)
    ax2.set_ylim(0, 15.2)
    ax2.set_xticks(x)
    ax2.set_xticklabels(short_labels, fontsize=10.5, color=WHITE)
    ax2.set_ylabel("Cost per 10,000 Requests (USD)", fontsize=12, fontweight="bold")
    ax2.set_title("Inference Cost & p50 Latency (Local CPU vs 70B Teacher)", fontsize=14, fontweight="bold", pad=14, color=WHITE)
    ax2.grid(axis="y", zorder=0)

    for bar, cost, lat in zip(bars, costs, lats):
        h = bar.get_height()
        ax2.text(bar.get_x() + bar.get_width()/2, h + 0.35, f"${cost:.2f}\n({lat:.1f}ms)", ha="center", va="bottom", fontsize=9.8, fontweight="bold", color=WHITE)

    ax2.annotate(
        "v3 Local: 98.3% acc\n115x faster · 97.2% cheaper",
        xy=(3, 0.45), xytext=(1.35, 9.5),
        arrowprops=dict(arrowstyle="->", color=MINT, lw=2.2),
        fontsize=11, fontweight="bold", color=MINT,
        bbox=dict(boxstyle="round,pad=0.5", facecolor=BG, edgecolor=MINT, lw=1.8),
    )

    fig.suptitle("Experiment 1: Data Flywheel Progression (BeaconPort Logistics · Local CPU)", fontsize=16.5, fontweight="bold", y=0.98, color=WHITE)
    plt.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(CHARTS / "exp1_flywheel_progression.png", dpi=150, facecolor=BG)
    plt.close(fig)


def chart_exp2():
    rows = DATA["exp2_curation_curve"]
    budgets = [r["budget"] for r in rows]
    rand_m = [r["random_mean_acc_pct"] for r in rows]
    rand_s = [r["random_std_pct"] for r in rows]
    div_a = [r["diverse_acc_pct"] for r in rows]

    fig, ax = plt.subplots(figsize=(14.5, 7.6), dpi=150)
    fig.patch.set_facecolor(BG)

    ax.axvspan(50, 100, color=MINT, alpha=0.08, zorder=1)
    ax.text(75, 70.5, "50–100 Diverse Expert Examples\nSweet Spot", ha="center", va="center", fontsize=12, fontweight="bold", color=MINT,
            bbox=dict(boxstyle="round,pad=0.45", facecolor=BG, edgecolor=MINT, alpha=0.9))

    ax.errorbar(budgets, rand_m, yerr=rand_s, fmt="o--", color=CORAL, linewidth=2.6, markersize=8, capsize=5, label="Random Sampling (mean ± std, 8 seeds)", zorder=3)
    ax.plot(budgets, div_a, "s-", color=MINT, linewidth=3.2, markersize=9.5, label="Embedding-Cluster Diversity + Failure-Mining", zorder=4)

    for b, rm, da in zip(budgets, rand_m, div_a):
        ax.text(b, da + 1.0, f"{da:.1f}%", ha="center", va="bottom", fontsize=11, fontweight="bold", color=MINT)
        ax.text(b, rm - 2.3, f"{rm:.1f}%", ha="center", va="top", fontsize=10.5, fontweight="bold", color=CORAL)

    ax.annotate(
        "50 diverse labels (96.3%) beat\n200 random labels (95.5%) — 4x less work!",
        xy=(50, 96.25), xytext=(102, 82.5),
        arrowprops=dict(arrowstyle="->", color=AMBER, lw=2.2),
        fontsize=11.5, fontweight="bold", color=AMBER,
        bbox=dict(boxstyle="round,pad=0.5", facecolor=BG, edgecolor=AMBER, lw=1.8),
    )

    ax.set_xticks(budgets)
    ax.set_xticklabels([f"{b} labels" for b in budgets], fontsize=12, color=WHITE)
    ax.set_ylim(66, 103.5)
    ax.set_xlabel("Expert-Labeled Training Set Size (Curated from 800 Production Traces)", fontsize=12.5, fontweight="bold", labelpad=10)
    ax.set_ylabel("Held-Out Test Accuracy (%)", fontsize=12.5, fontweight="bold")
    ax.set_title("Experiment 2: Random vs Embedding-Diversity + Failure-Mining Curation Curve", fontsize=16, fontweight="bold", pad=16, color=WHITE)
    ax.grid(True, zorder=0)
    ax.legend(loc="lower right", facecolor=BG, edgecolor=BORDER, fontsize=11.5)

    plt.tight_layout()
    fig.savefig(CHARTS / "exp2_curation_curve.png", dpi=150, facecolor=BG)
    plt.close(fig)


def chart_exp3():
    rows = DATA["exp3_ci_gate"]
    labels = [
        "v0\nHeuristic",
        "v1\nRandom 80",
        "v2\nDiverse 80",
        "v3\nDistilled",
        "v3 +\nEscalate",
        "v3-BadDeploy\n(Regression)",
    ]
    overall = [r["overall_test_acc_pct"] for r in rows]
    golden = [r["golden_pass_rate_pct"] for r in rows]
    decisions = [r["ci_gate_decision"] for r in rows]

    fig, ax = plt.subplots(figsize=(15, 7.6), dpi=150)
    fig.patch.set_facecolor(BG)

    x = np.arange(len(labels))
    w = 0.36
    b1 = ax.bar(x - w/2, overall, w, label="Overall Held-Out Accuracy (%)", color=CYAN, zorder=3)
    bar_colors = [MINT if d == "PASS_DEPLOY" else CORAL for d in decisions]
    b2 = ax.bar(x + w/2, golden, w, label="50 Golden Regression Suite Pass Rate (%)", color=bar_colors, zorder=3)

    ax.axhline(92.0, color=AMBER, linestyle="--", linewidth=2.4, zorder=4, label="CI Gate Threshold (92% Golden + 90% P0)")

    for i, (bar_o, bar_g, dec) in enumerate(zip(b1, b2, decisions)):
        ho = bar_o.get_height()
        hg = bar_g.get_height()
        ax.text(bar_o.get_x() + bar_o.get_width()/2, ho + 1.2, f"{ho:.1f}%", ha="center", va="bottom", fontsize=10, fontweight="bold", color=CYAN)
        tag = "PASS" if dec == "PASS_DEPLOY" else "BLOCK"
        col = MINT if dec == "PASS_DEPLOY" else CORAL
        ax.text(bar_g.get_x() + bar_g.get_width()/2, hg + 1.2, f"{hg:.0f}%\n{tag}", ha="center", va="bottom", fontsize=10, fontweight="bold", color=col)

    ax.annotate(
        "Silent Regression Caught!\nCI Gate blocks bad deploy\nbefore users see misrouted tickets",
        xy=(5 + w/2, 82.0), xytext=(3.1, 46.0),
        arrowprops=dict(arrowstyle="->", color=CORAL, lw=2.3),
        fontsize=11.5, fontweight="bold", color=CORAL,
        bbox=dict(boxstyle="round,pad=0.5", facecolor=BG, edgecolor=CORAL, lw=1.8),
    )

    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=11.5, color=WHITE)
    ax.set_ylim(0, 114)
    ax.set_ylabel("Pass Rate / Accuracy (%)", fontsize=12.5, fontweight="bold")
    ax.set_title("Experiment 3: Failure-to-Regression-Test CI Gate (50 Production Failure Tests)", fontsize=16, fontweight="bold", pad=16, color=WHITE)
    ax.grid(axis="y", zorder=0)
    ax.legend(loc="lower left", facecolor=BG, edgecolor=BORDER, fontsize=11)

    plt.tight_layout()
    fig.savefig(CHARTS / "exp3_regression_ci_gate.png", dpi=150, facecolor=BG)
    plt.close(fig)


if __name__ == "__main__":
    chart_exp1()
    chart_exp2()
    chart_exp3()
    print("Generated 3 charts in", CHARTS)
