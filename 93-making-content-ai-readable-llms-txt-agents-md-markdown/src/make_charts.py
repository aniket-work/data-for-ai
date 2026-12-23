"""Generate 3 publication-grade dark-theme matplotlib charts for Lesson 93."""
from __future__ import annotations

import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

BASE = Path(__file__).resolve().parent.parent
DATA = BASE / "data" / "benchmark_results.json"
CHARTS = BASE / "charts"
CHARTS.mkdir(parents=True, exist_ok=True)

BG = "#0A0F1E"
CARD = "#111A2E"
BORDER = "#1E2D4A"
TEXT = "#F1F5F9"
MUTED = "#94A3B8"
SKY = "#38BDF8"
VIOLET = "#A78BFA"
MINT = "#34D399"
CORAL = "#FB7185"
AMBER = "#FBBF24"

plt.rcParams.update({
    "figure.facecolor": BG,
    "axes.facecolor": CARD,
    "axes.edgecolor": BORDER,
    "axes.labelcolor": TEXT,
    "xtick.color": TEXT,
    "ytick.color": TEXT,
    "text.color": TEXT,
    "font.family": "DejaVu Sans",
    "grid.color": "#1E293B",
    "grid.alpha": 0.6,
})


def chart_exp1(res: dict):
    e1 = res["exp1_token_efficiency"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.5, 6.2), dpi=150)
    fig.patch.set_facecolor(BG)

    labels = ["Raw HTML\n(25 Pages)", "Heuristic Scraper\n(BeautifulSoup)", "Direct .md +\nllms.txt v2"]
    tokens = [
        e1["raw_html"]["total_tokens"],
        e1["heuristic_scraper"]["total_tokens"],
        e1["markdown_llms_v2"]["total_tokens"],
    ]
    colors = [CORAL, AMBER, SKY]

    bars = ax1.bar(labels, tokens, color=colors, width=0.55, edgecolor="none", zorder=3)
    ax1.set_yscale("log")
    ax1.set_ylim(2000, 500000)
    ax1.set_ylabel("Total Tokens Across 25 Docs Pages (Log Scale)", fontsize=11, fontweight="bold")
    ax1.set_title("Total Token Footprint (94.9% Reduction vs Raw HTML)", fontsize=13, fontweight="bold", pad=12, color=TEXT)
    ax1.grid(axis="y", linestyle="--", zorder=0)
    for b, val in zip(bars, tokens):
        ax1.text(b.get_x() + b.get_width() / 2, val * 1.18, f"{val:,} tok", ha="center", va="bottom", fontsize=11, fontweight="bold", color=TEXT)

    # Panel 2: Structure Fidelity vs Boilerplate Waste
    x = np.arange(len(labels))
    w = 0.34
    waste = [
        e1["raw_html"]["boilerplate_waste_pct"],
        e1["heuristic_scraper"]["boilerplate_waste_pct"],
        e1["markdown_llms_v2"]["boilerplate_waste_pct"],
    ]
    fidelity = [
        e1["raw_html"]["structure_fidelity_pct"],
        e1["heuristic_scraper"]["structure_fidelity_pct"],
        e1["markdown_llms_v2"]["structure_fidelity_pct"],
    ]
    b1 = ax2.bar(x - w / 2, waste, width=w, color=CORAL, label="Boilerplate Waste % (lower = better)", zorder=3)
    b2 = ax2.bar(x + w / 2, fidelity, width=w, color=MINT, label="Code & Table Fidelity % (higher = better)", zorder=3)
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels, fontsize=10)
    ax2.set_ylim(0, 130)
    ax2.set_ylabel("Percentage (%)", fontsize=11, fontweight="bold")
    ax2.set_title("Signal-to-Noise: Waste vs Structure Fidelity", fontsize=13, fontweight="bold", pad=12, color=TEXT)
    ax2.grid(axis="y", linestyle="--", zorder=0)
    ax2.legend(loc="upper right", facecolor=BG, edgecolor=BORDER, fontsize=9.5)
    for b, val in zip(b1, waste):
        ax2.text(b.get_x() + b.get_width() / 2, val + 2.5, f"{val:.1f}%", ha="center", va="bottom", fontsize=9.5, fontweight="bold", color=CORAL)
    for b, val in zip(b2, fidelity):
        ax2.text(b.get_x() + b.get_width() / 2, val + 2.5, f"{val:.0f}%", ha="center", va="bottom", fontsize=9.5, fontweight="bold", color=MINT)

    fig.suptitle("Exp 1 — Token Efficiency & Structure Fidelity (QuillGrid Cloud, 25 Docs Pages)", fontsize=15, fontweight="bold", y=0.98, color=SKY)
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    plt.savefig(CHARTS / "exp1_token_efficiency.png", dpi=150, facecolor=BG)
    plt.close()


def chart_exp2(res: dict):
    e2 = res["exp2_retrieval_grounding"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.5, 6.2), dpi=150)
    fig.patch.set_facecolor(BG)

    labels = ["Sitemap +\nHTML Crawl", "llms-full.txt\nContext Stuffing", "llms.txt v2 +\nDirect .md"]
    ctx_tok = [
        e2["sitemap_html_crawl"]["avg_context_tokens_per_query"],
        e2["llms_full_stuffing"]["avg_context_tokens_per_query"],
        e2["llms_txt_v2_md"]["avg_context_tokens_per_query"],
    ]
    colors = [CORAL, VIOLET, SKY]

    bars = ax1.bar(labels, ctx_tok, color=colors, width=0.52, zorder=3)
    ax1.set_ylim(0, max(ctx_tok) * 1.2)
    ax1.set_ylabel("Avg Context Tokens per Query", fontsize=11, fontweight="bold")
    ax1.set_title("Context Tokens per Query (4.1x Less vs HTML, 25x vs Full)", fontsize=12.5, fontweight="bold", pad=12, color=TEXT)
    ax1.grid(axis="y", linestyle="--", zorder=0)
    for b, val in zip(bars, ctx_tok):
        ax1.text(b.get_x() + b.get_width() / 2, val + 250, f"{val:,.0f} tok", ha="center", va="bottom", fontsize=11, fontweight="bold", color=TEXT)

    # Panel 2: Latency & Grounding Precision
    lat = [
        e2["sitemap_html_crawl"]["avg_latency_ms"],
        e2["llms_full_stuffing"]["avg_latency_ms"],
        e2["llms_txt_v2_md"]["avg_latency_ms"],
    ]
    prec = [
        e2["sitemap_html_crawl"]["grounded_answer_pct"],
        e2["llms_full_stuffing"]["grounded_answer_pct"],
        e2["llms_txt_v2_md"]["grounded_answer_pct"],
    ]
    bars2 = ax2.bar(labels, lat, color=[CORAL, VIOLET, MINT], width=0.52, zorder=3)
    ax2.set_ylim(0, max(lat) * 1.32)
    ax2.set_ylabel("Avg Retrieval Latency (ms, Local CPU)", fontsize=11, fontweight="bold")
    ax2.set_title("Retrieval Latency & Grounded Answer Rate (30 Questions)", fontsize=12.5, fontweight="bold", pad=12, color=TEXT)
    ax2.grid(axis="y", linestyle="--", zorder=0)
    for b, lv, pv in zip(bars2, lat, prec):
        ax2.text(b.get_x() + b.get_width() / 2, lv + 0.12, f"{lv:.2f} ms\n({pv:.1f}% grounded)", ha="center", va="bottom", fontsize=10, fontweight="bold", color=TEXT)

    fig.suptitle("Exp 2 — Agent Retrieval & Grounding Across 30 Developer Questions", fontsize=15, fontweight="bold", y=0.98, color=SKY)
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    plt.savefig(CHARTS / "exp2_retrieval_grounding.png", dpi=150, facecolor=BG)
    plt.close()


def chart_exp3(res: dict):
    e3 = res["exp3_ci_gate"]
    clean = e3["clean_pr"]
    broken = e3["broken_pr"]

    rules = [c["rule_id"] + ": " + c["name"] for c in clean["checks"]]
    clean_vals = [1 if c["passed"] else 0 for c in clean["checks"]]
    broken_vals = [1 if c["passed"] else 0 for c in broken["checks"]]

    fig, ax = plt.subplots(figsize=(14.5, 6.2), dpi=150)
    fig.patch.set_facecolor(BG)

    y = np.arange(len(rules))
    ax.barh(y - 0.18, [1] * len(rules), height=0.34, color=[MINT if v else CORAL for v in clean_vals], alpha=0.92, label=f"Clean PR #204 ({clean['passed']}/{clean['total']} {clean['verdict']})")
    ax.barh(y + 0.18, [1] * len(rules), height=0.34, color=[MINT if v else CORAL for v in broken_vals], alpha=0.78, hatch="//", edgecolor=BG, label=f"Broken PR #205 ({broken['passed']}/{broken['total']} {broken['verdict']})")

    for i, (cv, bv) in enumerate(zip(clean_vals, broken_vals)):
        ax.text(0.03, i - 0.18, "PR #204: PASS" if cv else "PR #204: FAIL", va="center", ha="left", fontsize=9.5, fontweight="bold", color=BG)
        ax.text(0.52, i + 0.18, "PR #205: PASS" if bv else "PR #205: BLOCKED (Caught Regression)", va="center", ha="left", fontsize=9.5, fontweight="bold", color=BG if bv else TEXT)

    ax.set_yticks(y)
    ax.set_yticklabels(rules, fontsize=10, fontweight="bold")
    ax.invert_yaxis()
    ax.set_xlim(0, 1.05)
    ax.set_xticks([])
    ax.set_title(
        f"Exp 3 — Automated Publisher CI Gate (Clean PR #204: {clean['passed']}/{clean['total']} PASS in {clean['elapsed_ms']} ms vs Broken PR #205: {broken['passed']}/{broken['total']} BLOCK in {broken['elapsed_ms']} ms)",
        fontsize=13, fontweight="bold", pad=14, color=SKY
    )
    plt.tight_layout()
    plt.savefig(CHARTS / "exp3_ci_gate.png", dpi=150, facecolor=BG)
    plt.close()


def main():
    res = json.loads(DATA.read_text(encoding="utf-8"))
    chart_exp1(res)
    chart_exp2(res)
    chart_exp3(res)
    print("Generated 3 charts in", CHARTS)


if __name__ == "__main__":
    main()
