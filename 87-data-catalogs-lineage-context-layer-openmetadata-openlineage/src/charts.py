"""Generate 3 publication-grade dark-theme 1080p charts for Lesson 87."""
from __future__ import annotations

import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np

BASE_DIR = Path(__file__).resolve().parent.parent
RES_PATH = BASE_DIR / "data" / "benchmark_results.json"
OUT_DIR = BASE_DIR / "charts"
OUT_DIR.mkdir(parents=True, exist_ok=True)

BG = "#0B1120"
PANEL = "#111A2E"
BORDER = "#1E293B"
WHITE = "#F8FAFC"
MUTED = "#94A3B8"
CYAN = "#06B6D4"
EMERALD = "#10B981"
AMBER = "#F59E0B"
ROSE = "#F43F5E"


def style_ax(ax):
    ax.set_facecolor(PANEL)
    for sp in ax.spines.values():
        sp.set_color(BORDER)
        sp.set_linewidth(1.5)
    ax.tick_params(colors=MUTED, labelsize=13)
    ax.grid(axis="y", color=BORDER, linestyle="--", alpha=0.6)
    ax.set_axisbelow(True)


def make_chart1(res: dict):
    fig, ax = plt.subplots(figsize=(14, 7.6), dpi=140)
    fig.patch.set_facecolor(BG)
    style_ax(ax)

    labels = [
        "Exp 1: Table Discovery\n& Trust Selection (16)",
        "Exp 2: Metric SQL &\nPII Governance (12)",
        "Exp 3: Exact Column\nLineage & Impact (12)",
        "Overall 40-Task\nExact Pass Rate",
    ]
    bare_vals = [
        res["exp1"]["bare_accuracy_pct"],
        res["exp2"]["bare_accuracy_pct"],
        round(100.0 * res["exp3"]["bare_exact"] / res["exp3"]["total_tasks"], 1),
        res["overall"]["bare_pct"],
    ]
    mcp_vals = [
        res["exp1"]["mcp_accuracy_pct"],
        res["exp2"]["mcp_accuracy_pct"],
        round(100.0 * res["exp3"]["mcp_exact"] / res["exp3"]["total_tasks"], 1),
        res["overall"]["mcp_pct"],
    ]

    x = np.arange(len(labels))
    w = 0.34
    b1 = ax.bar(x - w / 2, bare_vals, w, label="Bare INFORMATION_SCHEMA Agent", color=ROSE, edgecolor=BG, linewidth=1.5)
    b2 = ax.bar(x + w / 2, mcp_vals, w, label="Context-Layer MCP Agent (OpenLineage + Catalog)", color=EMERALD, edgecolor=BG, linewidth=1.5)

    for bars, col in [(b1, ROSE), (b2, EMERALD)]:
        for bar in bars:
            h = bar.get_height()
            ax.text(bar.get_x() + bar.get_width() / 2, h + 2.2, f"{h:.1f}%", ha="center", va="bottom",
                    fontsize=15, fontweight="bold", color=col)

    ax.set_ylim(0, 128)
    ax.set_ylabel("Exact Task Accuracy (%)", color=WHITE, fontsize=14, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(labels, color=WHITE, fontsize=13, fontweight="bold")
    ax.set_title("Helios ColdChain 40-Task Benchmark: Bare Schema vs Context-Layer MCP Agent",
                 color=WHITE, fontsize=19, fontweight="bold", pad=22)
    ax.legend(loc="upper center", ncol=2, frameon=True, facecolor=BG, edgecolor=BORDER, labelcolor=WHITE, fontsize=12.5)

    note = (
        f"Exp 2 PII Leaks: Bare = {res['exp2']['bare_pii_leaks']}/4 leaked  |  Context-Layer MCP = {res['exp2']['mcp_pii_leaks']}/4 (Zero Leaks)"
    )
    fig.text(0.5, 0.02, note, ha="center", color=AMBER, fontsize=13, fontweight="bold")
    plt.tight_layout(rect=[0.02, 0.06, 0.98, 0.96])
    fig.savefig(OUT_DIR / "chart1_benchmark_accuracy.png", facecolor=BG)
    plt.close(fig)


def make_chart2(res: dict):
    e3 = res["exp3"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 7.2), dpi=140, gridspec_kw={"width_ratios": [1.5, 1.0]})
    fig.patch.set_facecolor(BG)
    style_ax(ax1)
    style_ax(ax2)

    methods = ["Bare Name\nMatch Scan", "Table-Only\nLineage", "OpenLineage\nColumn Graph"]
    prec = [e3["bare_precision_pct"], e3["table_only_precision_pct"], e3["mcp_precision_pct"]]
    rec = [e3["bare_recall_pct"], e3["table_only_recall_pct"], e3["mcp_recall_pct"]]
    f1 = [e3["bare_f1_pct"], e3["table_only_f1_pct"], e3["mcp_f1_pct"]]

    x = np.arange(len(methods))
    w = 0.25
    b1 = ax1.bar(x - w, prec, w, label="Precision (%)", color=CYAN)
    b2 = ax1.bar(x, rec, w, label="Recall (%)", color=AMBER)
    b3 = ax1.bar(x + w, f1, w, label="F1 Score (%)", color=EMERALD)

    for bars in (b1, b2, b3):
        for bar in bars:
            h = bar.get_height()
            ax1.text(bar.get_x() + bar.get_width() / 2, h + 1.8, f"{h:.0f}%", ha="center", va="bottom",
                     fontsize=11, fontweight="bold", color=WHITE)

    ax1.set_ylim(0, 118)
    ax1.set_xticks(x)
    ax1.set_xticklabels(methods, color=WHITE, fontsize=12, fontweight="bold")
    ax1.set_ylabel("Score (%)", color=WHITE, fontsize=13, fontweight="bold")
    ax1.set_title("Exp 3: Column Blast-Radius & Root-Cause (12 Tasks)", color=WHITE, fontsize=15, fontweight="bold", pad=14)
    ax1.legend(loc="upper left", frameon=True, facecolor=BG, edgecolor=BORDER, labelcolor=WHITE, fontsize=11)

    # Right panel: impacted columns per injected upstream column break
    blast_items = [d for d in e3["details"] if d["kind"] == "blast_radius"]
    srcs = [d["source"].split(".")[1] for d in blast_items]
    counts = [d["truth_col_count"] for d in blast_items]
    y = np.arange(len(srcs))
    bars = ax2.barh(y, counts, color=CYAN, height=0.58)
    for bar, d in zip(bars, blast_items):
        w_val = bar.get_width()
        ax2.text(w_val + 0.5, bar.get_y() + bar.get_height() / 2,
                 f"{int(w_val)} cols ({len(d['impacted_bi_ml'])} BI/ML)", va="center", color=WHITE, fontsize=11, fontweight="bold")

    ax2.set_yticks(y)
    ax2.set_yticklabels(srcs, color=WHITE, fontsize=12, fontweight="bold")
    ax2.invert_yaxis()
    ax2.set_xlim(0, max(counts) + 12)
    ax2.set_xlabel("Exact Downstream Columns Impacted", color=WHITE, fontsize=12, fontweight="bold")
    ax2.set_title(f"Exact Blast Radius (Avg {e3['mcp_avg_latency_ms']:.2f} ms)", color=EMERALD, fontsize=15, fontweight="bold", pad=14)
    ax2.grid(axis="x", color=BORDER, linestyle="--", alpha=0.6)
    ax2.grid(axis="y", visible=False)

    plt.tight_layout(rect=[0.02, 0.03, 0.98, 0.96])
    fig.savefig(OUT_DIR / "chart2_column_lineage_blast_radius.png", facecolor=BG)
    plt.close(fig)


def make_chart3_architecture():
    fig, ax = plt.subplots(figsize=(14, 7.6), dpi=140)
    fig.patch.set_facecolor(BG)
    ax.set_facecolor(BG)
    ax.set_xlim(0, 14)
    ax.set_ylim(0, 7.6)
    ax.axis("off")

    ax.text(7.0, 7.15, "OpenLineage (Wire Format) + Catalog Backend (OpenMetadata / DataHub) + MCP Context Layer",
            ha="center", va="center", color=WHITE, fontsize=17, fontweight="bold")
    ax.text(7.0, 6.72, "How Pipelines Emit Standardized Events That Ground Enterprise AI Data Agents",
            ha="center", va="center", color=MUTED, fontsize=12)

    boxes = [
        (0.4, 2.0, 2.7, 3.8, CYAN, "1. DATA PIPELINES",
         "Airflow · dbt · Spark\nDuckDB · Python\n\nMulti-Layer Warehouse:\n• Raw (PII + Logs)\n• Staging (Clean)\n• Gold (Certified)\n• BI & ML Marts"),
        (3.7, 2.0, 2.8, 3.8, AMBER, "2. OPENLINEAGE v2",
         "Open Wire Protocol\n(JSON RunEvents)\n\nStandard Facets:\n• schema\n• columnLineage\n• dataQualityAssertions\n• START / COMPLETE / FAIL"),
        (7.1, 2.0, 3.0, 3.8, EMERALD, "3. CATALOG BACKEND",
         "OpenMetadata / DataHub\n(Local SQLite + NetworkX)\n\nStores & Governs:\n• 107 Col-Lineage Edges\n• Tier1 Certifications\n• PII Tags & Owners\n• Glossary KPI Formulas"),
        (10.7, 2.0, 2.9, 3.8, CYAN, "4. MCP + AI AGENTS",
         "Built-in MCP Server\n(OpenMetadata 2.0 Style)\n\n5 Context Tools:\n• search_catalog\n• get_table_context\n• check_data_trust\n• trace_column_lineage\n• blast_radius_impact"),
    ]

    for x, y, w, h, col, title, body in boxes:
        rect = patches.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.12,rounding_size=0.18",
                                      facecolor=PANEL, edgecolor=col, linewidth=2.5)
        ax.add_patch(rect)
        ax.add_patch(patches.Rectangle((x, y + h - 0.58), w, 0.58, facecolor=col, alpha=0.18, linewidth=0))
        ax.text(x + w / 2, y + h - 0.28, title, ha="center", va="center", color=col, fontsize=12.5, fontweight="bold")
        ax.text(x + 0.18, y + h - 0.85, body, ha="left", va="top", color=WHITE, fontsize=10.8, linespacing=1.45)

    for x0, x1 in [(3.22, 3.58), (6.62, 6.98), (10.22, 10.58)]:
        ax.annotate("", xy=(x1, 3.9), xytext=(x0, 3.9),
                    arrowprops=dict(arrowstyle="-|>,head_width=0.35,head_length=0.45", color=AMBER, lw=3.0))

    # Bottom callout bar
    foot = patches.FancyBboxPatch((0.4, 0.45), 13.2, 1.05, boxstyle="round,pad=0.1,rounding_size=0.15",
                                  facecolor="#132238", edgecolor=EMERALD, linewidth=1.8)
    ax.add_patch(foot)
    ax.text(7.0, 0.98,
            "KEY DISTINCTION:  OpenLineage = Standard JSON Event Wire Format\nOpenMetadata / DataHub = Catalog, Governance & Built-in MCP Context Backend",
            ha="center", va="center", color=EMERALD, fontsize=11.5, fontweight="bold", linespacing=1.45)

    plt.tight_layout(pad=0.2)
    fig.savefig(OUT_DIR / "chart3_context_architecture.png", facecolor=BG)
    plt.close(fig)


def main():
    res = json.loads(RES_PATH.read_text(encoding="utf-8"))
    make_chart1(res)
    make_chart2(res)
    make_chart3_architecture()
    print("Generated 3 charts in charts/")


if __name__ == "__main__":
    main()
