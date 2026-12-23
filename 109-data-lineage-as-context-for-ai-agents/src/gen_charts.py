"""Generate publication-grade dark-slate charts and architecture diagram for Lesson 109."""
from __future__ import annotations

import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "data" / "benchmark_results.json").read_text(encoding="utf-8"))
CHARTS = ROOT / "charts"
DIAGRAMS = ROOT / "diagrams"
CHARTS.mkdir(parents=True, exist_ok=True)
DIAGRAMS.mkdir(parents=True, exist_ok=True)

BG = "#0B1120"
PANEL = "#11192E"
BORDER = "#253456"
TEXT = "#E2E8F0"
MUTED = "#94A3B8"
WHITE = "#F8FAFC"
CYAN = "#38BDF8"
EMERALD = "#10B981"
AMBER = "#F59E0B"
ROSE = "#F43F5E"
INDIGO = "#818CF8"

plt.rcParams.update({
    "figure.facecolor": BG,
    "axes.facecolor": PANEL,
    "axes.edgecolor": BORDER,
    "axes.labelcolor": TEXT,
    "xtick.color": TEXT,
    "ytick.color": TEXT,
    "text.color": TEXT,
    "font.family": "DejaVu Sans",
})


def make_arch_diagram() -> None:
    fig, ax = plt.subplots(figsize=(16, 8.6), dpi=120)
    fig.patch.set_facecolor(BG)
    ax.set_facecolor(BG)
    ax.set_xlim(0, 16)
    ax.set_ylim(0, 8.6)
    ax.axis("off")

    ax.text(0.4, 8.15, "Six-Layer Backward Column-Level Lineage as Runtime Context for AI Agents",
            fontsize=20, fontweight="bold", color=WHITE)
    ax.text(0.4, 7.72, "Brightspan Industrial · 36 Tables · 180 Columns · 12 Executive KPIs · Tracing Broken net_revenue_usd Back to Exact Root-Cause SQL Bug",
            fontsize=11.5, color=CYAN)

    layers = [
        ("L1: SOURCE", "fx_daily_rates\n.spot_usd_rate\n.rate_type", "#1E293B", MUTED),
        ("L2: BRONZE", "bronze_fx_rates\n.spot_usd_rate\n.rate_type", "#1E293B", INDIGO),
        ("L3: SILVER (BUG!)", "stg_fx_rates\n.effective_usd_rate\n[c91a204]", "#3B1222", ROSE),
        ("L4: GOLD MART", "mart_daily_revenue\n.recognized_net_rev\nSUM(net * fx)", "#112240", AMBER),
        ("L5: SEMANTIC", "sem_revenue_metrics\n.sem_net_revenue\nDirect Alias", "#112240", CYAN),
        ("L6: DASHBOARD", "kpi_finance_board\n.net_revenue_usd\n$19.34M (+99.5%)", "#0D2E2C", EMERALD),
    ]

    xs = [0.45, 3.0, 5.55, 8.1, 10.65, 13.2]
    w, h = 2.25, 2.35
    y0 = 4.65

    for i, (x, (hdr, body, fill, edge)) in enumerate(zip(xs, layers)):
        box = patches.FancyBboxPatch((x, y0), w, h, boxstyle="round,pad=0.08,rounding_size=0.18",
                                     facecolor=fill, edgecolor=edge, linewidth=2.6)
        ax.add_patch(box)
        ax.text(x + w/2, y0 + h - 0.34, hdr, ha="center", va="center",
                fontsize=10.5, fontweight="bold", color=edge)
        ax.plot([x + 0.12, x + w - 0.12], [y0 + h - 0.58, y0 + h - 0.58], color=edge, alpha=0.45, lw=1.2)
        ax.text(x + w/2, y0 + 0.88, body, ha="center", va="center",
                fontsize=9.8, color=WHITE, linespacing=1.45)
        if i < len(xs) - 1:
            ax.annotate("", xy=(xs[i+1] - 0.06, y0 + h*0.64), xytext=(x + w + 0.06, y0 + h*0.64),
                        arrowprops=dict(arrowstyle="->", color=MUTED, lw=1.8, alpha=0.6))
            bcol = ROSE if i == 2 else CYAN
            ax.annotate("", xy=(x + w + 0.06, y0 + h*0.32), xytext=(xs[i+1] - 0.06, y0 + h*0.32),
                        arrowprops=dict(arrowstyle="->", color=bcol, lw=2.6))

    ax.text(8.0, 7.22, "Backward Column-Level Lineage Trace (Agent Context Traversal: L6 -> L5 -> L4 -> L3 Root Cause in 0.19 ms)",
            ha="center", fontsize=11, fontweight="bold", color=CYAN)

    cards = [
        (0.45, 0.55, 4.9, 3.35, ROSE, "1. Root-Cause SQL AST + Commit Diff",
         "Target: stg_fx_rates.effective_usd_rate\n"
         "Commit: c91a204 (tf_stg_fx_rates)\n"
         "Diff:\n"
         "  - WHERE rate_type = 'SPOT'\n"
         "  + -- removed filter during FX backfill\n"
         "Telemetry: row_fanout_ratio = 2.00x"),
        (5.6, 0.55, 4.85, 3.35, CYAN, "2. Context Slice Compression (-84.5%)",
         "Full 36-Table SQL Codebase:  4,088 tokens\n"
         "Table-Level Subgraph:        2,943 tokens\n"
         "Backward Column Slice:         636 tokens\n\n"
         "Search Space Pruned: 90.7% (180 -> 16.7 cols)\n"
         "3 Distractor Commits in Same Tables: PRUNED"),
        (10.7, 0.55, 4.85, 3.35, EMERALD, "3. Precision Forward Blast Radius",
         "Changed Column: stg_fx_rates.effective_usd_rate\n\n"
         "Naive Table-Level Alerts:  12 KPIs (6 false)\n"
         "Column-Level Alerts:        6 KPIs (0 false)\n\n"
         "Forward Precision: 100.0% vs 17.9% Table-Level\n"
         "Alert Noise Reduction: -82.1% (256 avoided)"),
    ]
    for cx, cy, cw, ch, col, title, txt in cards:
        p = patches.FancyBboxPatch((cx, cy), cw, ch, boxstyle="round,pad=0.08,rounding_size=0.18",
                                   facecolor=PANEL, edgecolor=col, linewidth=2.2)
        ax.add_patch(p)
        ax.text(cx + 0.22, cy + ch - 0.36, title, fontsize=12, fontweight="bold", color=col)
        ax.text(cx + 0.22, cy + ch - 0.72, txt, fontsize=10, color=TEXT, va="top",
                family="DejaVu Sans Mono", linespacing=1.45)

    plt.tight_layout(pad=0.4)
    fig.savefig(DIAGRAMS / "six_layer_lineage_arch.png", facecolor=BG, dpi=120)
    plt.close(fig)


def make_exp1_chart() -> None:
    e1 = DATA["exp1_root_cause"]
    keys = ["schema_only", "table_lineage", "column_lineage"]
    labels = ["Metric + Schema\nOnly", "Table-Level\nLineage", "Column-Level Lineage\n+ SQL AST Context"]
    acc = [e1[k]["accuracy_pct"] for k in keys]
    fb = [e1[k]["false_blame_pct"] for k in keys]
    pruned = [e1[k]["avg_pruned_pct"] for k in keys]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15.5, 6.8), dpi=120, gridspec_kw={"width_ratios": [1.35, 1]})
    fig.patch.set_facecolor(BG)

    x = np.arange(len(labels))
    w = 0.34
    b1 = ax1.bar(x - w/2, acc, w, label="Exact Root-Cause Accuracy (%)", color=EMERALD, edgecolor=WHITE, linewidth=0.7)
    b2 = ax1.bar(x + w/2, fb, w, label="False-Blame Rate (%)", color=ROSE, edgecolor=WHITE, linewidth=0.7)

    ax1.set_title("Exp 1: Root-Cause Accuracy vs False Blame (30 Incidents)", fontsize=14, fontweight="bold", color=WHITE, pad=14)
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=11, fontweight="bold")
    ax1.set_ylim(0, 118)
    ax1.set_ylabel("Percentage (%)", fontsize=11)
    ax1.grid(axis="y", color=BORDER, linestyle="--", alpha=0.55)
    ax1.legend(loc="upper left", frameon=True, facecolor=BG, edgecolor=BORDER, fontsize=10.5)

    for bar in b1:
        h = bar.get_height()
        ax1.text(bar.get_x() + bar.get_width()/2, h + 2.2, f"{h:.1f}%", ha="center", va="bottom",
                 fontsize=11.5, fontweight="bold", color=EMERALD)
    for bar in b2:
        h = bar.get_height()
        ax1.text(bar.get_x() + bar.get_width()/2, h + 2.2, f"{h:.1f}%", ha="center", va="bottom",
                 fontsize=11.5, fontweight="bold", color=ROSE)

    colors2 = [MUTED, AMBER, CYAN]
    b3 = ax2.bar(x, pruned, 0.52, color=colors2, edgecolor=WHITE, linewidth=0.7)
    ax2.set_title("Candidate Column Search Space Pruned (%)", fontsize=14, fontweight="bold", color=WHITE, pad=14)
    ax2.set_xticks(x)
    ax2.set_xticklabels(["Schema\nOnly", "Table\nLineage", "Column\nLineage"], fontsize=11, fontweight="bold")
    ax2.set_ylim(0, 115)
    ax2.set_ylabel("Columns Pruned from 180 (%)", fontsize=11)
    ax2.grid(axis="y", color=BORDER, linestyle="--", alpha=0.55)
    for bar, k in zip(b3, keys):
        h = bar.get_height()
        cands = e1[k]["avg_candidates"]
        ax2.text(bar.get_x() + bar.get_width()/2, h + 2.5, f"{h:.1f}%\n({cands:.1f} cols)",
                 ha="center", va="bottom", fontsize=10.5, fontweight="bold", color=WHITE)

    fig.suptitle("Brightspan Industrial · 6 Failure Classes x 5 Metric Discrepancies (100% Local CPU)",
                 fontsize=11.5, color=CYAN, y=0.98)
    plt.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(CHARTS / "exp1_root_cause_accuracy.png", facecolor=BG, dpi=120)
    plt.close(fig)


def make_exp2_chart() -> None:
    e2 = DATA["exp2_context_compression"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15.5, 6.6), dpi=120, gridspec_kw={"width_ratios": [1.4, 1]})
    fig.patch.set_facecolor(BG)

    labels = ["Full 36-Table\nSQL Codebase", "Table-Level\nLineage Subgraph", "Backward Column\nLineage Slice"]
    vals = [e2["full_codebase_tokens"], e2["table_lineage_avg_tokens"], e2["column_lineage_avg_tokens"]]
    cols = [ROSE, AMBER, EMERALD]

    bars = ax1.bar(labels, vals, 0.52, color=cols, edgecolor=WHITE, linewidth=0.8)
    ax1.set_title("Exp 2: Agent Context Window Size (Tokens)", fontsize=14, fontweight="bold", color=WHITE, pad=14)
    ax1.set_ylabel("Estimated Prompt Tokens", fontsize=11)
    ax1.set_ylim(0, max(vals) * 1.24)
    ax1.grid(axis="y", color=BORDER, linestyle="--", alpha=0.55)

    notes = ["Baseline (100%)", f"-{e2['table_lineage_reduction_pct']}%", f"-{e2['column_lineage_reduction_pct']}%"]
    for bar, val, note in zip(bars, vals, notes):
        ax1.text(bar.get_x() + bar.get_width()/2, val + 120, f"{val:,.0f} tok\n({note})",
                 ha="center", va="bottom", fontsize=11, fontweight="bold", color=WHITE)

    lat_labels = ["p50 Trace\nLatency", "p95 Trace\nLatency"]
    lat_vals = [e2["p50_trace_latency_ms"], e2["p95_trace_latency_ms"]]
    lbars = ax2.bar(lat_labels, lat_vals, 0.48, color=[CYAN, INDIGO], edgecolor=WHITE, linewidth=0.8)
    ax2.set_title("Backward Column Trace Latency (150 Runs)", fontsize=14, fontweight="bold", color=WHITE, pad=14)
    ax2.set_ylabel("Milliseconds (ms)", fontsize=11)
    ax2.set_ylim(0, max(lat_vals) * 1.55)
    ax2.grid(axis="y", color=BORDER, linestyle="--", alpha=0.55)
    for bar, val in zip(lbars, lat_vals):
        ax2.text(bar.get_x() + bar.get_width()/2, val + 0.008, f"{val:.3f} ms",
                 ha="center", va="bottom", fontsize=12.5, fontweight="bold", color=CYAN)

    ax2.text(0.5, 0.78, "Sub-millisecond\nNetworkX DAG traversal\n(Zero LLM calls needed\nto slice exact context)",
             transform=ax2.transAxes, ha="center", va="center", fontsize=10.5, color=TEXT,
             bbox=dict(boxstyle="round,pad=0.5", facecolor=BG, edgecolor=CYAN, lw=1.5))

    fig.suptitle("Lineage Subgraph Slicing Cuts Prompt Tokens by 84.5% While Running in Under 0.2 ms",
                 fontsize=11.5, color=CYAN, y=0.98)
    plt.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(CHARTS / "exp2_context_compression.png", facecolor=BG, dpi=120)
    plt.close(fig)


def make_exp3_chart() -> None:
    e3 = DATA["exp3_blast_radius"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15.5, 6.6), dpi=120, gridspec_kw={"width_ratios": [1.25, 1]})
    fig.patch.set_facecolor(BG)

    cats = ["Naive Table-Level\nForward Lineage", "Column-Level\nForward Lineage"]
    tps = [e3["table_level"]["true_positives"], e3["column_level"]["true_positives"]]
    fps = [e3["table_level"]["false_positives"], e3["column_level"]["false_positives"]]

    x = np.arange(len(cats))
    ax1.bar(x, tps, 0.48, label="True Impacted KPI Alerts", color=EMERALD, edgecolor=WHITE, lw=0.8)
    ax1.bar(x, fps, 0.48, bottom=tps, label="False-Positive KPI Alerts (Noise)", color=ROSE, edgecolor=WHITE, lw=0.8)

    ax1.set_title("Exp 3: Total Forward Blast-Radius KPI Alerts (30 Changes)", fontsize=14, fontweight="bold", color=WHITE, pad=14)
    ax1.set_xticks(x)
    ax1.set_xticklabels(cats, fontsize=11.5, fontweight="bold")
    ax1.set_ylabel("Total Executive KPI Alerts Triggered", fontsize=11)
    ax1.set_ylim(0, 370)
    ax1.grid(axis="y", color=BORDER, linestyle="--", alpha=0.55)
    ax1.legend(loc="upper right", frameon=True, facecolor=BG, edgecolor=BORDER, fontsize=10.5)

    ax1.text(0, 312 + 8, "312 alerts\n(256 false alarms!)", ha="center", va="bottom", fontsize=11, fontweight="bold", color=ROSE)
    ax1.text(1, 56 + 8, "56 alerts\n(0 false alarms · -82.1% noise)", ha="center", va="bottom", fontsize=11, fontweight="bold", color=EMERALD)

    metrics = ["Impact\nPrecision (%)", "Impact\nRecall (%)"]
    tbl_m = [e3["table_level"]["precision_pct"], e3["table_level"]["recall_pct"]]
    col_m = [e3["column_level"]["precision_pct"], e3["column_level"]["recall_pct"]]

    xm = np.arange(len(metrics))
    w = 0.34
    r1 = ax2.bar(xm - w/2, tbl_m, w, label="Table-Level", color=AMBER, edgecolor=WHITE, lw=0.8)
    r2 = ax2.bar(xm + w/2, col_m, w, label="Column-Level", color=CYAN, edgecolor=WHITE, lw=0.8)
    ax2.set_title("Blast-Radius Precision vs Recall", fontsize=14, fontweight="bold", color=WHITE, pad=14)
    ax2.set_xticks(xm)
    ax2.set_xticklabels(metrics, fontsize=11.5, fontweight="bold")
    ax2.set_ylim(0, 118)
    ax2.set_ylabel("Percentage (%)", fontsize=11)
    ax2.grid(axis="y", color=BORDER, linestyle="--", alpha=0.55)
    ax2.legend(loc="lower right", frameon=True, facecolor=BG, edgecolor=BORDER, fontsize=10.5)

    for bar in r1:
        h = bar.get_height()
        ax2.text(bar.get_x() + bar.get_width()/2, h + 2.2, f"{h:.1f}%", ha="center", va="bottom", fontsize=11.5, fontweight="bold", color=AMBER)
    for bar in r2:
        h = bar.get_height()
        ax2.text(bar.get_x() + bar.get_width()/2, h + 2.2, f"{h:.1f}%", ha="center", va="bottom", fontsize=11.5, fontweight="bold", color=CYAN)

    fig.suptitle("Column-Level Forward Lineage Eliminates 256 False-Positive KPI Alerts (-82.1% Alert Noise)",
                 fontsize=11.5, color=CYAN, y=0.98)
    plt.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(CHARTS / "exp3_blast_radius.png", facecolor=BG, dpi=120)
    plt.close(fig)


if __name__ == "__main__":
    make_arch_diagram()
    make_exp1_chart()
    make_exp2_chart()
    make_exp3_chart()
    print("Generated architecture diagram + 3 benchmark charts successfully.")
