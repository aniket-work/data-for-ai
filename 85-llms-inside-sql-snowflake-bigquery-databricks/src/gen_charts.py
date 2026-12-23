"""Generate 4 dark-theme publication-grade charts for Lesson 85."""
from __future__ import annotations

import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

BASE = Path(__file__).resolve().parent.parent
DATA = json.loads((BASE / "data" / "benchmark_results.json").read_text(encoding="utf-8"))
OUT = BASE / "charts"
OUT.mkdir(parents=True, exist_ok=True)

BG = "#0B1120"
PANEL = "#111A2E"
GRID = "#1E293B"
WHITE = "#F8FAFC"
MUTED = "#94A3B8"
EMERALD = "#10B981"
AMBER = "#F59E0B"
ROSE = "#F43F5E"
SKY = "#38BDF8"
PURPLE = "#A78BFA"

plt.rcParams.update({
    "figure.facecolor": BG,
    "axes.facecolor": PANEL,
    "axes.edgecolor": GRID,
    "axes.labelcolor": WHITE,
    "xtick.color": WHITE,
    "ytick.color": MUTED,
    "text.color": WHITE,
    "font.family": "DejaVu Sans",
    "grid.color": GRID,
    "grid.linestyle": "--",
    "grid.alpha": 0.6,
})


def chart1_pushdown_and_join():
    e1 = DATA["exp1_predicate_pushdown"]
    e2 = DATA["exp2_ai_join_blocking"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 7.2), dpi=150)
    fig.suptitle(
        "SQL Query Shape Controls Your LLM Bill: Pushdown (-97.0%) & Blocking (-96.0%)",
        fontsize=19, fontweight="bold", color=WHITE, y=0.96,
    )

    labels1 = ["Naive Staging\n(AI_FILTER first)", "Optimized CTE\n(WHERE first)"]
    calls1 = [e1["naive"]["total_llm_calls"], e1["optimized"]["total_llm_calls"]]
    bars1 = ax1.bar(labels1, calls1, color=[ROSE, EMERALD], width=0.5, edgecolor=WHITE, linewidth=1.2)
    ax1.set_title("Exp 1: Predicate Pushdown (2,000 Tickets)", fontsize=14, fontweight="bold", pad=14, color=SKY)
    ax1.set_ylabel("LLM Calls Executed", fontsize=12, fontweight="bold")
    ax1.set_ylim(0, 2400)
    ax1.grid(axis="y")
    for b, c, cost in zip(bars1, calls1, [e1["naive"]["estimated_usd"], e1["optimized"]["estimated_usd"]]):
        ax1.text(
            b.get_x() + b.get_width() / 2, c + 65,
            f"{c:,} calls\n(${cost:.3f})",
            ha="center", va="bottom", fontsize=12, fontweight="bold", color=WHITE,
        )
    ax1.annotate(
        "-96.95% LLM calls\n100% Exact Parity (F1 = 1.00)",
        xy=(1, calls1[1] + 280), xytext=(0.42, 1450),
        arrowprops=dict(arrowstyle="->", color=EMERALD, lw=2.2),
        fontsize=11.5, fontweight="bold", color=EMERALD,
        bbox=dict(boxstyle="round,pad=0.5", facecolor=BG, edgecolor=EMERALD, lw=1.6),
    )

    labels2 = ["Naive Cartesian\nAI_JOIN (200x50)", "Vector Top-2 Block\n+ AI_JOIN"]
    calls2 = [e2["naive_cartesian"]["total_llm_calls"], e2["vector_blocked_top2"]["total_llm_calls"]]
    bars2 = ax2.bar(labels2, calls2, color=[ROSE, EMERALD], width=0.5, edgecolor=WHITE, linewidth=1.2)
    ax2.set_title("Exp 2: Cartesian AI_JOIN Trap (200 Tickets x 50 Parts)", fontsize=14, fontweight="bold", pad=14, color=AMBER)
    ax2.set_ylabel("LLM Pairwise Evaluations", fontsize=12, fontweight="bold")
    ax2.set_ylim(0, 12000)
    ax2.grid(axis="y")
    for b, c, cost, f1 in zip(
        bars2, calls2,
        [e2["naive_cartesian"]["estimated_usd"], e2["vector_blocked_top2"]["estimated_usd"]],
        [e2["naive_cartesian"]["f1"], e2["vector_blocked_top2"]["f1"]],
    ):
        ax2.text(
            b.get_x() + b.get_width() / 2, c + 300,
            f"{c:,} calls\n(${cost:.2f} | F1={f1:.3f})",
            ha="center", va="bottom", fontsize=11.5, fontweight="bold", color=WHITE,
        )
    ax2.annotate(
        "-96.0% LLM calls (-95.7% cost)\nHigher F1 (0.800 vs 0.794)",
        xy=(1, calls2[1] + 1300), xytext=(0.32, 7200),
        arrowprops=dict(arrowstyle="->", color=EMERALD, lw=2.2),
        fontsize=11.5, fontweight="bold", color=EMERALD,
        bbox=dict(boxstyle="round,pad=0.5", facecolor=BG, edgecolor=EMERALD, lw=1.6),
    )

    fig.text(0.5, 0.02, "CinderPeak Field Services · DuckDB 2.0.1 + Local CPU FastEmbed (BAAI/bge-small-en-v1.5)", ha="center", fontsize=10.5, color=MUTED)
    plt.tight_layout(rect=[0, 0.04, 1, 0.91])
    fig.savefig(OUT / "chart1_pushdown_and_join.png", facecolor=BG)
    plt.close(fig)


def chart2_model_cascade():
    e3 = DATA["exp3_model_cascade"]
    strategies = [
        ("Pure SQL\nLIKE Rules", e3["pure_sql_like"]["accuracy_pct"], e3["pure_sql_like"]["estimated_usd"], MUTED),
        ("Small Model\n(100% rows)", e3["small_model_only"]["accuracy_pct"], e3["small_model_only"]["estimated_usd"], SKY),
        ("Confidence Cascade\n(19.4% to Large)", e3["cascade"]["accuracy_pct"], e3["cascade"]["estimated_usd"], EMERALD),
        ("Large LLM\n(100% rows)", e3["large_llm_only"]["accuracy_pct"], e3["large_llm_only"]["estimated_usd"], ROSE),
    ]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 7.2), dpi=150)
    fig.suptitle(
        "Exp 3: Model Cascade Ties Large LLM Accuracy (99.6%) at 75.2% Lower Cost",
        fontsize=19, fontweight="bold", color=WHITE, y=0.96,
    )

    names = [s[0] for s in strategies]
    accs = [s[1] for s in strategies]
    costs = [s[2] for s in strategies]
    cols = [s[3] for s in strategies]

    b1 = ax1.bar(names, accs, color=cols, width=0.55, edgecolor=WHITE, linewidth=1.1)
    ax1.set_title("Classification Accuracy on 500 Tickets (%)", fontsize=14, fontweight="bold", pad=14, color=SKY)
    ax1.set_ylim(60, 106)
    ax1.set_ylabel("Accuracy (%)", fontsize=12, fontweight="bold")
    ax1.grid(axis="y")
    for bar, v in zip(b1, accs):
        ax1.text(bar.get_x() + bar.get_width() / 2, v + 0.9, f"{v:.1f}%", ha="center", va="bottom", fontsize=12.5, fontweight="bold", color=WHITE)

    b2 = ax2.bar(names, costs, color=cols, width=0.55, edgecolor=WHITE, linewidth=1.1)
    ax2.set_title("Estimated Cloud Inference Cost (500 Rows, USD)", fontsize=14, fontweight="bold", pad=14, color=AMBER)
    ax2.set_ylim(0, 0.285)
    ax2.set_ylabel("Cost (USD)", fontsize=12, fontweight="bold")
    ax2.grid(axis="y")
    for bar, v in zip(b2, costs):
        ax2.text(bar.get_x() + bar.get_width() / 2, v + 0.008, f"${v:.4f}", ha="center", va="bottom", fontsize=12, fontweight="bold", color=WHITE)

    ax2.annotate(
        "-75.2% Cost vs Large LLM\nOnly 97 / 500 rows escalated",
        xy=(2, costs[2] + 0.025), xytext=(0.55, 0.20),
        arrowprops=dict(arrowstyle="->", color=EMERALD, lw=2.2),
        fontsize=11.5, fontweight="bold", color=EMERALD,
        bbox=dict(boxstyle="round,pad=0.5", facecolor=BG, edgecolor=EMERALD, lw=1.6),
    )

    fig.text(0.5, 0.02, "5-class incident classification · Margin threshold tau = 0.045 · Local CPU DuckDB AISQL", ha="center", fontsize=10.5, color=MUTED)
    plt.tight_layout(rect=[0, 0.04, 1, 0.91])
    fig.savefig(OUT / "chart2_model_cascade.png", facecolor=BG)
    plt.close(fig)


def chart3_cost_scaling():
    sc = DATA["cost_scaling"]
    xs = [0, 1, 2]
    xlabels = ["1,000 rows\n(Dev / Demo)", "100,000 rows\n(Mid-Size Table)", "1,000,000 rows\n(Warehouse Scale)"]

    series = [
        ("Naive Cartesian AI_JOIN (50 parts)", [r["naive_cartesian_ai_join_usd"] for r in sc], ROSE, "o", 3.2),
        ("Blocked AI_JOIN (Top-2)", [r["blocked_ai_join_usd"] for r in sc], AMBER, "s", 2.6),
        ("Naive AI_FILTER (No Pushdown)", [r["naive_ai_filter_usd"] for r in sc], PURPLE, "^", 2.6),
        ("Cascade AI_CLASSIFY (Small->Large)", [r["cascade_classify_usd"] for r in sc], SKY, "D", 2.6),
        ("Optimized WHERE + AI_FILTER", [r["optimized_pushdown_usd"] for r in sc], EMERALD, "P", 3.0),
        ("Pure SQL Baseline", [r["pure_sql_usd"] for r in sc], MUTED, "x", 2.2),
    ]

    fig, ax = plt.subplots(figsize=(15, 7.6), dpi=150)
    for label, ys, col, mk, lw in series:
        ax.plot(xs, ys, marker=mk, markersize=9, linewidth=lw, color=col, label=label)
        for xi, yi in zip(xs, ys):
            txt = f"${yi:,.2f}" if yi >= 1 else f"${yi:.3f}"
            offset = 1.28 if col in (ROSE, PURPLE, EMERALD) else 0.72
            ax.text(xi + 0.04, yi * offset, txt, fontsize=10.5, fontweight="bold", color=col)

    ax.set_yscale("log")
    ax.set_xticks(xs)
    ax.set_xticklabels(xlabels, fontsize=12, fontweight="bold")
    ax.set_xlim(-0.15, 2.38)
    ax.set_ylim(0.001, 100000)
    ax.set_ylabel("Estimated Query Cost (USD, Log Scale)", fontsize=13, fontweight="bold")
    ax.set_title(
        "The AI-in-SQL Cost Explosion: 1,000 -> 100,000 -> 1,000,000 Warehouse Rows",
        fontsize=18, fontweight="bold", pad=16, color=WHITE,
    )
    ax.grid(True, which="both", alpha=0.45)
    ax.legend(loc="upper left", frameon=True, facecolor=BG, edgecolor=GRID, fontsize=11)

    fig.text(0.5, 0.02, "Based on measured CinderPeak token counts · Large: $3/$15 per 1M tok · Small: $0.15/$0.60 · Embed: $0.02", ha="center", fontsize=10.5, color=MUTED)
    plt.tight_layout(rect=[0, 0.04, 1, 0.96])
    fig.savefig(OUT / "chart3_cost_scaling.png", facecolor=BG)
    plt.close(fig)


def chart4_redact_pii():
    e4 = DATA["exp4_ai_redact"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 7.0), dpi=150)
    fig.suptitle(
        "Exp 4: AI_REDACT Scrubs 100% of Synthetic PII Before AI_COMPLETE",
        fontsize=19, fontweight="bold", color=WHITE, y=0.96,
    )

    labels = ["Unredacted\nAI_COMPLETE(text)", "Redacted First\nAI_COMPLETE(AI_REDACT(text))"]
    leaks = [e4["unredacted_pii_sent_to_llm"], e4["redacted_pii_sent_to_llm"]]
    b1 = ax1.bar(labels, leaks, color=[ROSE, EMERALD], width=0.5, edgecolor=WHITE, linewidth=1.2)
    ax1.set_title("PII-Bearing Rows Sent to LLM (out of 300 Rows)", fontsize=14, fontweight="bold", pad=14, color=ROSE)
    ax1.set_ylabel("Rows Containing PII", fontsize=12, fontweight="bold")
    ax1.set_ylim(0, 145)
    ax1.grid(axis="y")
    for b, v in zip(b1, leaks):
        ax1.text(b.get_x() + b.get_width() / 2, v + 4, f"{v} rows\n({'100% leaked' if v else '0% leaked'})", ha="center", va="bottom", fontsize=12, fontweight="bold", color=WHITE)

    toks = [e4["unredacted_input_tokens"], e4["redacted_input_tokens"]]
    b2 = ax2.bar(labels, toks, color=[AMBER, SKY], width=0.5, edgecolor=WHITE, linewidth=1.2)
    ax2.set_title("Input Token Footprint (300 Tickets)", fontsize=14, fontweight="bold", pad=14, color=SKY)
    ax2.set_ylabel("Total Input Tokens", fontsize=12, fontweight="bold")
    ax2.set_ylim(0, 30000)
    ax2.grid(axis="y")
    for b, v in zip(b2, toks):
        ax2.text(b.get_x() + b.get_width() / 2, v + 700, f"{v:,} tokens", ha="center", va="bottom", fontsize=12, fontweight="bold", color=WHITE)
    ax2.annotate(
        f"{e4['token_delta_pct']:+.2f}% tokens\nPlaceholders are shorter than raw PII",
        xy=(1, toks[1]), xytext=(0.15, 25500),
        arrowprops=dict(arrowstyle="->", color=EMERALD, lw=2.0),
        fontsize=11.5, fontweight="bold", color=EMERALD,
        bbox=dict(boxstyle="round,pad=0.5", facecolor=BG, edgecolor=EMERALD, lw=1.6),
    )

    fig.text(0.5, 0.02, "Synthetic PII entities tested: [EMAIL], [PHONE], [ACCOUNT_ID], [TECH_ID] · 100.0% removal verified", ha="center", fontsize=10.5, color=MUTED)
    plt.tight_layout(rect=[0, 0.04, 1, 0.91])
    fig.savefig(OUT / "chart4_redact_pii.png", facecolor=BG)
    plt.close(fig)


if __name__ == "__main__":
    chart1_pushdown_and_join()
    chart2_model_cascade()
    chart3_cost_scaling()
    chart4_redact_pii()
    print("Generated all 4 charts in", OUT)
