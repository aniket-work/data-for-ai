"""Generate 3 publication-grade dark-theme PNG charts from outputs/benchmark_results.json."""
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

OUT = Path(__file__).resolve().parent.parent / "outputs"
DATA = json.loads((OUT / "benchmark_results.json").read_text(encoding="utf-8"))

BG = "#0B1120"
PANEL = "#111A2E"
GRID = "#1E293B"
TEXT = "#F8FAFC"
ROSE = "#F43F5E"
AMBER = "#F59E0B"
EMERALD = "#10B981"
CYAN = "#06B6D4"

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


def chart_1_buckets():
    buckets = ["exact_agg", "unit_sensitive", "cross_schema", "footnote_policy", "hybrid_why"]
    labels = ["Exact Agg\n(NA Q1)", "Unit-Sensitive\n(USD K/M, MT/kg)", "Cross-Schema\n(EU + NA Q2)", "Footnote &\nPolicy Lookup", "Hybrid 'Why'\n(SQL + Notes)"]

    v1 = [DATA["naive_chunk_rag"]["by_bucket_pct"][b] for b in buckets]
    v2 = [DATA["rigid_sql_view"]["by_bucket_pct"][b] for b in buckets]
    v3 = [DATA["adaptive_hybrid_agent"]["by_bucket_pct"][b] for b in buckets]

    x = np.arange(len(buckets))
    w = 0.25

    fig, ax = plt.subplots(figsize=(13.5, 6.8), dpi=180)
    b1 = ax.bar(x - w, v1, w, label="Naive Chunking + Vector RAG (22.5% overall)", color=ROSE, edgecolor="none", zorder=3)
    b2 = ax.bar(x, v2, w, label="Rigid SQL View — Static Schema (17.5% overall)", color=AMBER, edgecolor="none", zorder=3)
    b3 = ax.bar(x + w, v3, w, label="Adaptive Hybrid Table-RAG Agent (97.5% overall)", color=EMERALD, edgecolor="none", zorder=3)

    for bars in (b1, b2, b3):
        for bar in bars:
            h = bar.get_height()
            ax.text(bar.get_x() + bar.get_width() / 2, h + 1.8, f"{h:.0f}%", ha="center", va="bottom", fontsize=10, fontweight="bold")

    ax.set_ylim(0, 124)
    ax.set_ylabel("Pass Rate (%)", fontsize=12, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=11, fontweight="bold")
    ax.set_title("Boreal Harvest Foods (40 Questions, 5 Messy .xlsx Workbooks) — Pass Rate by Bucket", fontsize=14, fontweight="bold", pad=16)
    ax.grid(axis="y", color=GRID, linestyle="--", alpha=0.8, zorder=0)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, 1.02), ncol=3, frameon=True, facecolor="#0F172A", edgecolor=GRID, fontsize=9.8)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)

    fig.tight_layout()
    fig.savefig(OUT / "chart_bucket_accuracy.png", facecolor=BG)
    plt.close(fig)


def chart_2_failure_modes():
    metrics = ["Exact Numerical\nAccuracy (↑)", "Hybrid Synthesis\nCompleteness (↑)", "Unit-Error\nRate (↓ better)", "Schema-Failure\nRate (↓ better)"]
    s1 = DATA["naive_chunk_rag"]
    s2 = DATA["rigid_sql_view"]
    s3 = DATA["adaptive_hybrid_agent"]

    v1 = [s1["exact_numerical_accuracy_pct"], s1["hybrid_synthesis_pct"], s1["unit_error_rate_pct"], s1["schema_failure_rate_pct"]]
    v2 = [s2["exact_numerical_accuracy_pct"], s2["hybrid_synthesis_pct"], s2["unit_error_rate_pct"], s2["schema_failure_rate_pct"]]
    v3 = [s3["exact_numerical_accuracy_pct"], s3["hybrid_synthesis_pct"], s3["unit_error_rate_pct"], s3["schema_failure_rate_pct"]]

    x = np.arange(len(metrics))
    w = 0.25

    fig, ax = plt.subplots(figsize=(13.5, 6.6), dpi=180)
    b1 = ax.bar(x - w, v1, w, label="Naive Chunking + Vector RAG", color=ROSE, zorder=3)
    b2 = ax.bar(x, v2, w, label="Rigid SQL View", color=AMBER, zorder=3)
    b3 = ax.bar(x + w, v3, w, label="Adaptive Hybrid Table-RAG", color=EMERALD, zorder=3)

    for bars in (b1, b2, b3):
        for bar in bars:
            h = bar.get_height()
            ax.text(bar.get_x() + bar.get_width() / 2, h + 1.8, f"{h:.1f}%", ha="center", va="bottom", fontsize=10, fontweight="bold")

    ax.axvline(1.5, color=CYAN, linestyle=":", linewidth=1.6, alpha=0.8)
    ax.text(0.5, 111, "ACCURACY (HIGHER = BETTER)", ha="center", color=EMERALD, fontsize=10.5, fontweight="bold")
    ax.text(2.5, 111, "FAILURE RATES (LOWER = BETTER)", ha="center", color=ROSE, fontsize=10.5, fontweight="bold")

    ax.set_ylim(0, 120)
    ax.set_ylabel("Percentage (%)", fontsize=12, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(metrics, fontsize=11, fontweight="bold")
    ax.set_title("Accuracy vs Production Failure Modes — Units (USD K/M, MT/kg) & Schema Drift", fontsize=14, fontweight="bold", pad=16)
    ax.grid(axis="y", color=GRID, linestyle="--", alpha=0.8, zorder=0)
    ax.legend(loc="upper right", frameon=True, facecolor="#0F172A", edgecolor=GRID, fontsize=10.5)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)

    fig.tight_layout()
    fig.savefig(OUT / "chart_failure_modes.png", facecolor=BG)
    plt.close(fig)


def chart_3_routing_latency():
    per_q = DATA["per_question"]
    routes = ["SQL", "SEMANTIC", "HYBRID"]
    counts = [sum(1 for q in per_q if q["adaptive_hybrid"]["route"] == r) for r in routes]
    lats = [
        float(np.median([q["adaptive_hybrid"]["latency_ms"] for q in per_q if q["adaptive_hybrid"]["route"] == r]))
        for r in routes
    ]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.5, 5.8), dpi=180)
    colors = [CYAN, AMBER, EMERALD]

    bars1 = ax1.bar(routes, counts, color=colors, width=0.52, zorder=3)
    for b in bars1:
        ax1.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.6, f"{int(b.get_height())} Qs", ha="center", fontsize=11.5, fontweight="bold")
    ax1.set_ylim(0, max(counts) + 5)
    ax1.set_title("Per-Question Router Distribution (40/40 Exact)", fontsize=13, fontweight="bold", pad=12)
    ax1.set_ylabel("Questions Routed", fontsize=11.5, fontweight="bold")
    ax1.grid(axis="y", color=GRID, linestyle="--", alpha=0.8, zorder=0)

    bars2 = ax2.bar(routes, lats, color=colors, width=0.52, zorder=3)
    for b in bars2:
        ax2.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.18, f"{b.get_height():.2f} ms", ha="center", fontsize=11.5, fontweight="bold")
    ax2.set_ylim(0, max(lats) + 1.4)
    ax2.set_title("Local CPU p50 Latency by Route (DuckDB + bge-small)", fontsize=13, fontweight="bold", pad=12)
    ax2.set_ylabel("p50 Latency (ms)", fontsize=11.5, fontweight="bold")
    ax2.grid(axis="y", color=GRID, linestyle="--", alpha=0.8, zorder=0)

    for ax in (ax1, ax2):
        for spine in ("top", "right"):
            ax.spines[spine].set_visible(False)

    fig.suptitle("Adaptive Table-RAG Router — Fast SQL for Math, Vector Search Only When Needed", fontsize=14.5, fontweight="bold", y=0.99)
    fig.tight_layout()
    fig.savefig(OUT / "chart_routing_latency.png", facecolor=BG)
    plt.close(fig)


if __name__ == "__main__":
    chart_1_buckets()
    chart_2_failure_modes()
    chart_3_routing_latency()
    print("Generated 3 charts in", OUT)
