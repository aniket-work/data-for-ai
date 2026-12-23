"""Generate dark-theme benchmark charts and architecture diagram for Lesson 94."""
from __future__ import annotations

import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np

BASE = Path(__file__).resolve().parent.parent
DATA = json.loads((BASE / "data" / "benchmark_results.json").read_text(encoding="utf-8"))
CHARTS = BASE / "charts"
DIAGS = BASE / "diagrams"
CHARTS.mkdir(parents=True, exist_ok=True)
DIAGS.mkdir(parents=True, exist_ok=True)

BG = "#090E1A"
PANEL = "#111A2E"
BORDER = "#1E2D4A"
TEXT = "#F8FAFC"
MUTED = "#94A3B8"
EMERALD = "#10B981"
AMBER = "#F59E0B"
SKY = "#38BDF8"
VIOLET = "#A78BFA"
CORAL = "#FB7185"

plt.rcParams.update({
    "figure.facecolor": BG,
    "axes.facecolor": PANEL,
    "axes.edgecolor": BORDER,
    "axes.labelcolor": TEXT,
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "text.color": TEXT,
    "font.family": "DejaVu Sans",
})


def chart_exp1():
    methods = DATA["exp1_methods"]
    names = ["Exact\nNormalized", "Fuzzy\n(RapidFuzz)", "3-Agent\nSplink EM", "Pairwise\nLLM", "In-Context\nClustering"]
    pw_f1 = [m["pairwise_f1"] for m in methods]
    cl_f1 = [m["cluster_f1"] for m in methods]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(16, 8.2), dpi=120, gridspec_kw={"width_ratios": [1.35, 1.0]})
    fig.patch.set_facecolor(BG)

    x = np.arange(len(names))
    w = 0.36
    b1 = ax1.bar(x - w/2, pw_f1, w, label="Pairwise F1 (%)", color=SKY, edgecolor="none", zorder=3)
    b2 = ax1.bar(x + w/2, cl_f1, w, label="Cluster F1 (%)", color=EMERALD, edgecolor="none", zorder=3)
    ax1.set_xticks(x)
    ax1.set_xticklabels(names, fontsize=11, color=TEXT)
    ax1.set_ylim(0, 114)
    ax1.set_ylabel("F1 Score (%)", fontsize=12, fontweight="bold")
    ax1.set_title("Accuracy: Pairwise F1 vs Exact Cluster F1", fontsize=14, fontweight="bold", pad=14, color=TEXT)
    ax1.grid(axis="y", color=BORDER, linestyle="--", alpha=0.6, zorder=0)
    ax1.legend(loc="upper left", frameon=True, facecolor=BG, edgecolor=BORDER, fontsize=11)

    for bar in b1:
        h = bar.get_height()
        ax1.text(bar.get_x() + bar.get_width()/2, h + 1.8, f"{h:.1f}%", ha="center", va="bottom", fontsize=10, fontweight="bold", color=SKY)
    for bar in b2:
        h = bar.get_height()
        ax1.text(bar.get_x() + bar.get_width()/2, h + 1.8, f"{h:.1f}%", ha="center", va="bottom", fontsize=10, fontweight="bold", color=EMERALD)

    llm_names = ["Pairwise LLM\n(All Pairs)", "In-Context\nClustering LLM", "Hybrid Pipeline\n(Splink + Gray Zone)"]
    llm_calls = [
        methods[3]["api_calls"],
        methods[4]["api_calls"],
        DATA["exp3_hybrid_pipeline"]["hybrid_api_calls"],
    ]
    cols = [CORAL, AMBER, EMERALD]
    bars = ax2.bar(llm_names, llm_calls, width=0.52, color=cols, zorder=3)
    ax2.set_ylim(0, 440)
    ax2.set_ylabel("LLM API Calls (per 240-record batch)", fontsize=12, fontweight="bold")
    ax2.set_title("LLM API Call Explosion vs Clustering & Hybrid", fontsize=14, fontweight="bold", pad=14, color=TEXT)
    ax2.grid(axis="y", color=BORDER, linestyle="--", alpha=0.6, zorder=0)
    ax2.tick_params(axis="x", labelsize=10.5, colors=TEXT)

    tags = ["Baseline\nUSD 0.0123 · 19.3s", "5.49x fewer\nUSD 0.0045 · 4.9s", "21.65x fewer\nUSD 0.0015 · 2.6s"]
    for bar, val, tag, col in zip(bars, llm_calls, tags, cols):
        ax2.text(bar.get_x() + bar.get_width()/2, val + 12, f"{val} calls\n({tag})", ha="center", va="bottom", fontsize=10.5, fontweight="bold", color=col)

    fig.suptitle("Exp 1 · HarborForge Industrial Supply (240 Dirty Records -> 90 Canonical Entities)", fontsize=17, fontweight="bold", y=0.97, color=TEXT)
    fig.tight_layout(rect=[0, 0.02, 1, 0.93])
    fig.savefig(CHARTS / "exp1_methods_f1_calls.png", facecolor=BG)
    plt.close(fig)


def chart_exp2():
    naive = DATA["exp2_splink_comparison"]["naive_default_splink"]
    three = DATA["exp2_splink_comparison"]["three_agent_splink"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(16, 8.2), dpi=120)
    fig.patch.set_facecolor(BG)

    cats = ["Candidate Pairs\nEvaluated", "Uncertain Gray-Zone\nPairs (0.15 < p < 0.85)"]
    nv = [naive["candidate_pairs"], naive["gray_zone_pairs"]]
    tv = [three["candidate_pairs"], three["gray_zone_pairs"]]
    x = np.arange(len(cats))
    w = 0.34
    b1 = ax1.bar(x - w/2, nv, w, label="Naive Default Splink", color=CORAL, zorder=3)
    b2 = ax1.bar(x + w/2, tv, w, label="3-Agent Auto-Configured Splink", color=EMERALD, zorder=3)
    ax1.set_yscale("log")
    ax1.set_ylim(10, 9000)
    ax1.set_xticks(x)
    ax1.set_xticklabels(cats, fontsize=11.5, color=TEXT)
    ax1.set_ylabel("Pair Count (log scale)", fontsize=12, fontweight="bold")
    ax1.set_title("Blocking Efficiency & Uncertainty Reduction", fontsize=14, fontweight="bold", pad=14)
    ax1.grid(axis="y", color=BORDER, linestyle="--", alpha=0.6, zorder=0)
    ax1.legend(loc="upper right", frameon=True, facecolor=BG, edgecolor=BORDER, fontsize=11)

    for bar in b1:
        h = bar.get_height()
        ax1.text(bar.get_x() + bar.get_width()/2, h * 1.15, f"{int(h):,}", ha="center", va="bottom", fontsize=11, fontweight="bold", color=CORAL)
    for bar in b2:
        h = bar.get_height()
        ax1.text(bar.get_x() + bar.get_width()/2, h * 1.15, f"{int(h):,}", ha="center", va="bottom", fontsize=11, fontweight="bold", color=EMERALD)

    ax1.text(0, 1450, "8.89x fewer pairs\n(98.72% vs 88.60% cut)", ha="center", fontsize=10.5, fontweight="bold", color=AMBER,
             bbox=dict(boxstyle="round,pad=0.4", facecolor=BG, edgecolor=AMBER, lw=1.5))

    m_cats = ["Recall (%)", "Pairwise F1 (%)", "Cluster F1 (%)", "Weight Sep.\n(Bayes Units)"]
    m_naive = [naive["recall"], naive["pairwise_f1"], naive["cluster_f1"], naive["weight_separation"]]
    m_three = [three["recall"], three["pairwise_f1"], three["cluster_f1"], three["weight_separation"]]
    x2 = np.arange(len(m_cats))
    b3 = ax2.bar(x2 - w/2, m_naive, w, label="Naive Default Splink", color=CORAL, zorder=3)
    b4 = ax2.bar(x2 + w/2, m_three, w, label="3-Agent Auto-Configured Splink", color=SKY, zorder=3)
    ax2.set_ylim(0, 114)
    ax2.set_xticks(x2)
    ax2.set_xticklabels(m_cats, fontsize=11, color=TEXT)
    ax2.set_title("Real Splink 5.0.0 on DuckDB 2.0.1: Quality Lift", fontsize=14, fontweight="bold", pad=14)
    ax2.grid(axis="y", color=BORDER, linestyle="--", alpha=0.6, zorder=0)
    ax2.legend(loc="upper right", frameon=True, facecolor=BG, edgecolor=BORDER, fontsize=11)

    for bar in b3:
        h = bar.get_height()
        ax2.text(bar.get_x() + bar.get_width()/2, h + 1.8, f"{h:.1f}", ha="center", va="bottom", fontsize=10, fontweight="bold", color=CORAL)
    for bar in b4:
        h = bar.get_height()
        ax2.text(bar.get_x() + bar.get_width()/2, h + 1.8, f"{h:.1f}", ha="center", va="bottom", fontsize=10, fontweight="bold", color=SKY)

    fig.suptitle("Exp 2 · 3-Agent Auto-Configured Splink vs Naive Default Splink (DuckDB Local CPU)", fontsize=17, fontweight="bold", y=0.97)
    fig.tight_layout(rect=[0, 0.02, 1, 0.93])
    fig.savefig(CHARTS / "exp2_splink_3agent.png", facecolor=BG)
    plt.close(fig)


def chart_exp3():
    hyb = DATA["exp3_hybrid_pipeline"]
    surv = hyb["survivorship"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(16, 8.2), dpi=120)
    fig.patch.set_facecolor(BG)

    zero_pct = hyb["pairs_resolved_at_zero_api_cost_pct"]
    llm_pct = round(100.0 - zero_pct, 1)
    wedges, texts, autotexts = ax1.pie(
        [zero_pct, llm_pct],
        labels=["Resolved by Splink EM\n($0 API Cost)", "Gray-Zone Escalated to\nIn-Context Clustering LLM"],
        autopct="%1.1f%%",
        startangle=135,
        colors=[EMERALD, AMBER],
        wedgeprops=dict(width=0.42, edgecolor=BG, linewidth=3),
        textprops=dict(color=TEXT, fontsize=11.5, fontweight="bold"),
        pctdistance=0.78,
    )
    for at in autotexts:
        at.set_color(BG)
        at.set_fontsize(13)
        at.set_fontweight("bold")
    ax1.text(0, 0.06, "80.4%", ha="center", va="center", fontsize=28, fontweight="bold", color=EMERALD)
    ax1.text(0, -0.18, "Pairs at $0 Cost", ha="center", va="center", fontsize=12, color=MUTED)
    ax1.set_title("Production Traffic Split (368 Blocked Pairs)", fontsize=14, fontweight="bold", pad=12)

    labels = ["Pairwise F1\n(Splink Only)", "Pairwise F1\n(Hybrid)", "Cluster F1\n(Splink Only)", "Cluster F1\n(Hybrid)", "Key-Field Comp.\n(Dirty Raw)", "Key-Field Comp.\n(Golden Table)"]
    vals = [
        DATA["exp2_splink_comparison"]["three_agent_splink"]["pairwise_f1"],
        hyb["pairwise_f1"],
        DATA["exp2_splink_comparison"]["three_agent_splink"]["cluster_f1"],
        hyb["cluster_f1"],
        surv["raw_field_completeness_pct"],
        surv["golden_field_completeness_pct"],
    ]
    cols = [SKY, EMERALD, SKY, EMERALD, CORAL, AMBER]
    y = np.arange(len(labels))
    bars = ax2.barh(y, vals, height=0.58, color=cols, zorder=3)
    ax2.set_yticks(y)
    ax2.set_yticklabels(labels, fontsize=11, color=TEXT)
    ax2.invert_yaxis()
    ax2.set_xlim(0, 114)
    ax2.set_xlabel("Percentage (%)", fontsize=12, fontweight="bold")
    ax2.set_title("Hybrid Accuracy Lift & Golden-Record Completeness", fontsize=14, fontweight="bold", pad=12)
    ax2.grid(axis="x", color=BORDER, linestyle="--", alpha=0.6, zorder=0)

    for bar, v, c in zip(bars, vals, cols):
        ax2.text(v + 1.5, bar.get_y() + bar.get_height()/2, f"{v:.1f}%", va="center", fontsize=11, fontweight="bold", color=c)

    fig.suptitle("Exp 3 · Production Hybrid Pipeline (Splink EM + Gray-Zone Clustering + Golden Survivorship)", fontsize=17, fontweight="bold", y=0.97)
    fig.tight_layout(rect=[0, 0.02, 1, 0.93])
    fig.savefig(CHARTS / "exp3_hybrid_pipeline.png", facecolor=BG)
    plt.close(fig)


def draw_architecture():
    fig, ax = plt.subplots(figsize=(16, 9), dpi=120)
    fig.patch.set_facecolor(BG)
    ax.set_facecolor(BG)
    ax.set_xlim(0, 16)
    ax.set_ylim(0, 9)
    ax.axis("off")

    ax.text(0.6, 8.35, "PRODUCTION HYBRID ENTITY RESOLUTION ARCHITECTURE", fontsize=20, fontweight="bold", color=TEXT)
    ax.text(0.6, 7.90, "HarborForge Industrial Supply · 3-Agent Auto-Configured Splink (DuckDB) + Gray-Zone In-Context Clustering LLM", fontsize=12.5, color=MUTED)

    def box(x, y, w, h, title, body, col, fill=PANEL):
        rect = patches.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.14,rounding_size=0.18",
                                      linewidth=2.2, edgecolor=col, facecolor=fill)
        ax.add_patch(rect)
        ax.text(x + 0.18, y + h - 0.38, title, fontsize=12.5, fontweight="bold", color=col, va="top")
        ax.text(x + 0.18, y + h - 0.80, body, fontsize=10.5, color=TEXT, va="top", linespacing=1.42)

    def arrow(x1, y1, x2, y2, label="", col=MUTED):
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                    arrowprops=dict(arrowstyle="-|>,head_width=0.35,head_length=0.5", color=col, lw=2.3))
        if label:
            ax.text((x1 + x2) / 2, (y1 + y2) / 2 + 0.22, label, fontsize=9.8, fontweight="bold", color=col, ha="center")

    box(0.5, 4.3, 3.0, 2.9, "1. MESSY SOURCES",
        "4 Upstream Systems:\n• ERP (SAP)\n• Procurement Portal\n• AP Invoices\n• Field Spreadsheets\n\n240 dirty records\n75.5% completeness", CORAL)

    box(4.2, 4.3, 3.8, 2.9, "2. 3-AGENT SPLINK (DUCKDB)",
        "Agent 1: Schema Profiler\nAgent 2: 5-Rule Blocking +\n  Jaro-Winkler & Exact Comps\nAgent 3: EM Calibration & QA\n\n28,680 -> 368 pairs (-98.7%)\n$0 API cost · 1.39 s CPU", SKY)

    box(8.8, 5.7, 3.1, 1.7, "3A. HIGH-CONFIDENCE",
        "80.4% of pairs resolved\nat $0 API cost\n(p >= 0.998 or ID match\n or p <= 0.12 reject)", EMERALD)

    box(8.8, 3.1, 3.1, 2.1, "3B. GRAY-ZONE LLM",
        "Only 17 uncertain blocks\nIn-Context Clustering:\n• 1 call per block\n• Sees DBA & lookalikes\n• $0.0015 (21.65x fewer)", AMBER)

    box(12.6, 4.3, 2.9, 2.9, "4. GOLDEN TABLE",
        "Survivorship Merge:\n• ERP > Portal > AP > CSV\n• Most recent non-null\n\n88 golden suppliers\n97.67% Pairwise F1\n100.0% completeness", VIOLET)

    box(0.5, 0.75, 15.0, 1.75, "WHY THIS HYBRID BEATS BOTH PURE SPLINK AND PURE PAIRWISE LLM",
        "• Pure Pairwise LLM: 368 API calls ($0.0123, 19.3s) and loses sibling context on same-park lookalikes (86.05% Cluster F1).\n"
        "• Pure Splink EM: $0 cost and 97.1% recall, but struggles on DBA acronyms & missing secondary IDs (72.62% Cluster F1).\n"
        "• Hybrid Splink + Gray-Zone In-Context Clustering: 17 API calls (21.65x fewer), $0.0015 (-87.8%), 97.67% Pairwise F1, 96.63% Cluster F1.", EMERALD, fill="#0D1729")

    arrow(3.65, 5.75, 4.08, 5.75, "", CORAL)
    arrow(8.15, 6.2, 8.68, 6.45, "80.4%", EMERALD)
    arrow(8.15, 5.1, 8.68, 4.3, "19.6%", AMBER)
    arrow(12.05, 6.45, 12.48, 6.0, "", EMERALD)
    arrow(12.05, 4.3, 12.48, 5.2, "", AMBER)

    fig.tight_layout(pad=0.3)
    fig.savefig(DIAGS / "architecture.png", facecolor=BG)
    plt.close(fig)


if __name__ == "__main__":
    chart_exp1()
    chart_exp2()
    chart_exp3()
    draw_architecture()
    print("Generated all 3 charts + architecture diagram.")
