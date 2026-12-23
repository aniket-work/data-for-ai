"""Generate 3 crisp dark-theme 1600x820 benchmark charts for Lesson 92."""
from __future__ import annotations

import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DATA = json.loads((ROOT / "data" / "benchmark_results.json").read_text(encoding="utf-8"))
CHARTS = ROOT / "charts"
CHARTS.mkdir(parents=True, exist_ok=True)

BG = "#0B1120"
PANEL = "#111A2E"
TEXT = "#F8FAFC"
MUTED = "#94A3B8"
TEAL = "#14B8A6"
GOLD = "#F59E0B"
CORAL = "#F43F5E"
SKY = "#38BDF8"
PURPLE = "#A78BFA"
GRID = "#1E293B"

plt.rcParams.update({
    "figure.facecolor": BG,
    "axes.facecolor": PANEL,
    "axes.edgecolor": GRID,
    "axes.labelcolor": TEXT,
    "xtick.color": TEXT,
    "ytick.color": TEXT,
    "text.color": TEXT,
    "font.family": "DejaVu Sans",
})


def chart_exp1() -> None:
    e1 = DATA["experiment_1_hub_vs_auditor"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(16, 7.6), dpi=120, gridspec_kw={"width_ratios": [1.05, 1.25]})
    fig.patch.set_facecolor(BG)

    # Left: Approved mix breakdown (Clean vs License-Laundered Traps)
    methods = ["Naive Hub-Tag\nFilter Only", "Automated SPDX +\nProvenance Auditor"]
    clean_vals = [e1["true_compliant_count"], e1["automated_auditor"]["approved_count"]]
    trap_vals = [e1["naive_hub_tag"]["false_passes_slipped_through"], 0]

    x = np.arange(len(methods))
    w = 0.50
    b1 = ax1.bar(x, clean_vals, w, label="Truly Compliant (PD + Permissive)", color=TEAL, edgecolor="none")
    b2 = ax1.bar(x, trap_vals, w, bottom=clean_vals, label="License-Laundered Traps Slipped Through", color=CORAL, edgecolor="none")

    ax1.set_title("Exp 1A: Commercial Training Mix (60 Candidates)", fontsize=16, fontweight="bold", pad=16, color=TEXT)
    ax1.set_ylabel("Datasets Approved for Commercial Training", fontsize=13)
    ax1.set_xticks(x)
    ax1.set_xticklabels(methods, fontsize=13, fontweight="bold")
    ax1.set_ylim(0, 44)
    ax1.grid(axis="y", color=GRID, linestyle="--", alpha=0.8)
    ax1.set_axisbelow(True)
    ax1.legend(loc="upper right", frameon=True, facecolor=BG, edgecolor=GRID, fontsize=11)

    ax1.text(0, 10, "20 Clean", ha="center", va="center", fontsize=13, fontweight="bold", color=BG)
    ax1.text(0, 28, "16 TRAPS!\n(44.4% contaminated)", ha="center", va="center", fontsize=12, fontweight="bold", color=TEXT)
    ax1.text(1, 10, "20 Clean\n0 Traps\n(100% Catch)", ha="center", va="center", fontsize=12, fontweight="bold", color=BG)
    ax1.text(1, 23, f"Full 60-card scan:\n{e1['automated_auditor']['avg_full_catalog_scan_ms']:.2f} ms on CPU", ha="center", va="bottom", fontsize=12, fontweight="bold", color=GOLD)

    # Right: Breakdown of the 16 License-Laundered Traps
    brk = e1["laundering_breakdown"]
    labels = [
        "Hidden CC-BY-NC /\nResearch-Only Upstream",
        "Hidden ShareAlike /\nCopyleft Upstream",
        "Proprietary API ToS\nSynthetic Output Trap",
        "Unfiltered Web Crawl /\nTDM Opt-Out Trap",
    ]
    keys = [
        "Hidden CC-BY-NC / Research-Only Upstream",
        "Hidden ShareAlike / Copyleft Upstream",
        "Proprietary API Synthetic Output ToS Trap",
        "Unfiltered Web Crawl / TDM Opt-Out Trap",
    ]
    vals = [brk.get(k, 0) for k in keys]
    colors = [CORAL, GOLD, PURPLE, SKY]

    y = np.arange(len(labels))
    bars = ax2.barh(y, vals, height=0.55, color=colors)
    ax2.invert_yaxis()
    ax2.set_title("Exp 1B: 16 License-Laundered Traps Caught (All Tagged MIT/Apache/CC-BY)", fontsize=15, fontweight="bold", pad=16, color=TEXT)
    ax2.set_xlabel("Traps Caught by Provenance + Snippet Audit (0 Caught by Hub Tag)", fontsize=12)
    ax2.set_yticks(y)
    ax2.set_yticklabels(labels, fontsize=12, fontweight="bold")
    ax2.set_xlim(0, 7.6)
    ax2.grid(axis="x", color=GRID, linestyle="--", alpha=0.8)
    ax2.set_axisbelow(True)
    for bar, v in zip(bars, vals):
        ax2.text(v + 0.18, bar.get_y() + bar.get_height() / 2, f"{v} traps (100% caught)", va="center", fontsize=12, fontweight="bold", color=TEXT)

    fig.suptitle("CopperFolio Labs · Hub Tags Are Not Legal Clearance", fontsize=19, fontweight="bold", color=TEAL, y=0.98)
    plt.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(CHARTS / "exp1_hub_vs_auditor.png", facecolor=BG)
    plt.close(fig)


def chart_exp2() -> None:
    m = DATA["experiment_2_policy_matrix"]
    fig, ax = plt.subplots(figsize=(16, 7.4), dpi=120)
    fig.patch.set_facecolor(BG)

    policies = [
        ("commercial_pretraining", "Commercial Pretraining\n& Fine-Tuning"),
        ("commercial_rag", "Commercial RAG /\nRetrieval Index"),
        ("non_commercial_research", "Non-Commercial Research\n& Portfolio"),
    ]
    labels = [lbl for _, lbl in policies]
    p_vals = np.array([m[k]["pass"] for k, _ in policies])
    r_vals = np.array([m[k]["review"] for k, _ in policies])
    b_vals = np.array([m[k]["block"] for k, _ in policies])

    y = np.arange(len(policies))
    h = 0.50
    ax.barh(y, p_vals, height=h, label="PASS (Cleared with Data-BOM)", color=TEAL)
    ax.barh(y, r_vals, left=p_vals, height=h, label="REVIEW (Legal / Attribution / Opt-Out Check)", color=GOLD)
    ax.barh(y, b_vals, left=p_vals + r_vals, height=h, label="BLOCK (Non-Compliant / Unknown License)", color=CORAL)

    ax.invert_yaxis()
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=14, fontweight="bold")
    ax.set_xlabel("Candidate Datasets Out of 60 Audited", fontsize=13)
    ax.set_xlim(0, 64)
    ax.grid(axis="x", color=GRID, linestyle="--", alpha=0.8)
    ax.set_axisbelow(True)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=3, frameon=True, facecolor=PANEL, edgecolor=GRID, fontsize=12)

    for i, (p, r, b) in enumerate(zip(p_vals, r_vals, b_vals)):
        if p > 0:
            ax.text(p / 2, i, f"PASS: {p}", ha="center", va="center", fontsize=13, fontweight="bold", color=BG)
        if r > 0:
            ax.text(p + r / 2, i, f"REVIEW: {r}", ha="center", va="center", fontsize=12, fontweight="bold", color=BG)
        if b > 0:
            ax.text(p + r + b / 2, i, f"BLOCK: {b}", ha="center", va="center", fontsize=13, fontweight="bold", color=TEXT)

    ax.set_title("Exp 2: Same 60 Datasets, Different Verdicts by Target Use Case", fontsize=18, fontweight="bold", pad=18, color=TEAL)
    plt.tight_layout()
    fig.savefig(CHARTS / "exp2_policy_matrix.png", facecolor=BG)
    plt.close(fig)


def chart_exp3() -> None:
    osi = DATA["osi_tier_distribution"]
    ci = DATA["experiment_3_ci_gate"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(16, 7.4), dpi=120, gridspec_kw={"width_ratios": [1.3, 1.0]})
    fig.patch.set_facecolor(BG)

    tiers = [
        ("Public Domain (OSI)", TEAL),
        ("Open — Permissive (OSI)", SKY),
        ("Open — ShareAlike / Copyleft", GOLD),
        ("Restricted — Non-Commercial", "#FB923C"),
        ("Restricted — Proprietary API ToS", PURPLE),
        ("Restricted — Unfiltered Web Crawl", "#EC4899"),
        ("Unknown / All Rights Reserved", CORAL),
    ]
    t_labels = [t[0] for t in tiers]
    t_vals = [osi.get(t[0], 0) for t in tiers]
    t_cols = [t[1] for t in tiers]

    y = np.arange(len(t_labels))
    bars = ax1.barh(y, t_vals, height=0.60, color=t_cols)
    ax1.invert_yaxis()
    ax1.set_yticks(y)
    ax1.set_yticklabels(t_labels, fontsize=11.5, fontweight="bold")
    ax1.set_xlim(0, 17.5)
    ax1.set_xlabel("Datasets After True Provenance Resolution (Total = 60)", fontsize=12)
    ax1.set_title("OSI Tier Distribution (Post-Provenance Audit)", fontsize=15, fontweight="bold", pad=14, color=TEXT)
    ax1.grid(axis="x", color=GRID, linestyle="--", alpha=0.8)
    ax1.set_axisbelow(True)
    for bar, v in zip(bars, t_vals):
        ax1.text(v + 0.3, bar.get_y() + bar.get_height() / 2, f"{v}", va="center", fontsize=12, fontweight="bold", color=TEXT)

    # Right: CI Gate PR comparison
    prs = ["Clean PR\n(PD + Permissive)", "Contaminated PR\n(PR #412)"]
    pass_c = [ci["clean_pr"]["passed"], ci["contaminated_pr"]["passed"]]
    blk_c = [ci["clean_pr"]["blocked"], ci["contaminated_pr"]["blocked"]]

    x = np.arange(len(prs))
    w = 0.45
    ax2.bar(x, pass_c, w, label="PASS", color=TEAL)
    ax2.bar(x, blk_c, w, bottom=pass_c, label="BLOCK", color=CORAL)
    ax2.set_xticks(x)
    ax2.set_xticklabels(prs, fontsize=13, fontweight="bold")
    ax2.set_ylim(0, 10.5)
    ax2.set_ylabel("Datasets in Pipeline Manifest (8 Each)", fontsize=12)
    ax2.set_title("Exp 3: Automated Data-BOM CI Gate", fontsize=15, fontweight="bold", pad=14, color=TEXT)
    ax2.grid(axis="y", color=GRID, linestyle="--", alpha=0.8)
    ax2.set_axisbelow(True)
    ax2.legend(loc="upper right", frameon=True, facecolor=BG, edgecolor=GRID, fontsize=11)

    ax2.text(0, 4, "8 / 8 PASS\nPASS_BUILD", ha="center", va="center", fontsize=13, fontweight="bold", color=BG)
    ax2.text(1, 2, "4 PASS", ha="center", va="center", fontsize=12, fontweight="bold", color=BG)
    ax2.text(1, 6, "4 BLOCKED\nBLOCK_BUILD", ha="center", va="center", fontsize=12, fontweight="bold", color=TEXT)

    fig.suptitle("CopperFolio Labs · OSI Classification & Automated CI Data-BOM Gate", fontsize=18, fontweight="bold", color=TEAL, y=0.98)
    plt.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(CHARTS / "exp3_osi_tiers_and_ci.png", facecolor=BG)
    plt.close(fig)


if __name__ == "__main__":
    chart_exp1()
    chart_exp2()
    chart_exp3()
    print("Saved 3 charts to", CHARTS)
