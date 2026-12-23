"""Generate 3 publication-grade dark-theme benchmark charts for Lesson 100."""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

BASE = Path(__file__).resolve().parent.parent
DATA = json.loads((BASE / "data/benchmark_results.json").read_text(encoding="utf-8"))
OUT = BASE / "charts"
OUT.mkdir(parents=True, exist_ok=True)

BG = "#0B1120"
PANEL = "#111A2E"
GRID = "#1E293B"
TEXT = "#F8FAFC"
MUTED = "#94A3B8"
CYAN = "#38BDF8"
EMERALD = "#10B981"
AMBER = "#F59E0B"
ROSE = "#F43F5E"
VIOLET = "#A78BFA"

plt.rcParams.update({
    "figure.facecolor": BG,
    "axes.facecolor": PANEL,
    "axes.edgecolor": GRID,
    "axes.labelcolor": TEXT,
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "text.color": TEXT,
    "font.family": "DejaVu Sans",
    "grid.color": GRID,
    "grid.alpha": 0.6,
})


def chart_exp1() -> None:
    sys_data = DATA["exp1"]["systems"]
    labels = ["Flat Vector RAG", "Static Overwrite KG", "Valid-Time KG", "Bi-Temporal KG"]
    pit = [sys_data[s]["point_in_time_acc"] for s in labels]
    evo = [sys_data[s]["evolution_diff_acc"] for s in labels]
    aud = [sys_data[s]["retroactive_audit_acc"] for s in labels]
    anach = [sys_data[s]["anachronism_error_rate"] for s in labels]

    x = np.arange(len(labels))
    w = 0.20

    fig, ax = plt.subplots(figsize=(14, 7.6), dpi=150)
    b1 = ax.bar(x - 1.5 * w, pit, w, label="Point-in-Time Accuracy (%)", color=CYAN, edgecolor="#0B1120", linewidth=1)
    b2 = ax.bar(x - 0.5 * w, evo, w, label="Evolution / Diff Accuracy (%)", color=VIOLET, edgecolor="#0B1120", linewidth=1)
    b3 = ax.bar(x + 0.5 * w, aud, w, label="Retroactive Audit Accuracy (%)", color=EMERALD, edgecolor="#0B1120", linewidth=1)
    b4 = ax.bar(x + 1.5 * w, anach, w, label="Anachronism Error Rate (%, lower is better)", color=ROSE, edgecolor="#0B1120", linewidth=1, alpha=0.9)

    for bars in (b1, b2, b3, b4):
        for bar in bars:
            h = bar.get_height()
            ax.annotate(
                f"{h:.1f}%",
                xy=(bar.get_x() + bar.get_width() / 2, h),
                xytext=(0, 5),
                textcoords="offset points",
                ha="center", va="bottom", fontsize=10, fontweight="bold", color=TEXT,
            )

    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=12.5, fontweight="bold", color=TEXT)
    ax.set_ylabel("Percentage (%)", fontsize=12, fontweight="bold")
    ax.set_ylim(0, 118)
    ax.yaxis.grid(True, linestyle="--")
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    ax.set_title(
        "Experiment 1: 36 Time-Sensitive Enterprise Queries (Helios Meridian Industrial)",
        fontsize=16, fontweight="bold", pad=22, color=TEXT,
    )
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, 1.03), ncol=2, frameon=True, facecolor=PANEL, edgecolor=GRID, fontsize=10.5)
    fig.text(
        0.5, 0.015,
        "Only Bi-Temporal KG reaches 100.0% across Point-in-Time, Evolution Diff, and Retroactive Audit with 0.0% anachronisms.",
        ha="center", fontsize=11, color=AMBER, fontweight="bold",
    )
    plt.tight_layout(rect=[0, 0.04, 1, 0.96])
    fig.savefig(OUT / "exp1_accuracy_comparison.png", facecolor=BG)
    plt.close(fig)


def chart_exp2() -> None:
    rows = DATA["exp2"]["scaling"]
    edges = [r["edges"] for r in rows]
    idx_ms = [r["indexed_p95_ms"] for r in rows]
    full_ms = [r["fullscan_p95_ms"] for r in rows]
    idx_tok = [r["indexed_avg_tokens"] for r in rows]
    full_tok = [r["fullscan_avg_tokens"] for r in rows]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 7.2), dpi=150)

    ax1.plot(edges, full_ms, marker="o", linewidth=3, markersize=8, color=ROSE, label="Full-History Scan (Unindexed)")
    ax1.plot(edges, idx_ms, marker="s", linewidth=3, markersize=8, color=CYAN, label="Bi-Temporal Indexed 2-Hop")
    ax1.fill_between(edges, idx_ms, full_ms, color=ROSE, alpha=0.10)
    for e, fm, im in zip(edges, full_ms, idx_ms):
        ax1.annotate(f"{fm:.2f} ms", (e, fm), xytext=(0, 9), textcoords="offset points", ha="center", fontsize=9.5, color=ROSE, fontweight="bold")
        ax1.annotate(f"{im:.2f} ms", (e, im), xytext=(0, -16), textcoords="offset points", ha="center", fontsize=9.5, color=CYAN, fontweight="bold")
    ax1.set_title("p95 2-Hop Point-in-Time Latency (ms)", fontsize=13.5, fontweight="bold", pad=12)
    ax1.set_xlabel("Total Bi-Temporal Edges in Graph", fontsize=11.5, fontweight="bold")
    ax1.set_ylabel("p95 Latency (ms)", fontsize=11.5, fontweight="bold")
    ax1.set_ylim(-3, max(full_ms) * 1.18)
    ax1.grid(True, linestyle="--")
    ax1.legend(loc="upper left", frameon=True, facecolor=PANEL, edgecolor=GRID, fontsize=10.5)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    x = np.arange(len(edges))
    w = 0.36
    b1 = ax2.bar(x - w / 2, [t / 1000.0 for t in full_tok], w, color=AMBER, label="Full History Dump (k tokens)")
    b2 = ax2.bar(x + w / 2, [t / 1000.0 for t in idx_tok], w, color=EMERALD, label="Indexed As-Of 2-Hop (k tokens)")
    for bar, raw in zip(b1, full_tok):
        ax2.annotate(f"{raw/1000:.1f}k", (bar.get_x() + bar.get_width() / 2, bar.get_height()), xytext=(0, 5), textcoords="offset points", ha="center", fontsize=9.5, color=AMBER, fontweight="bold")
    for bar, raw in zip(b2, idx_tok):
        ax2.annotate(f"{raw:,}", (bar.get_x() + bar.get_width() / 2, bar.get_height()), xytext=(0, 5), textcoords="offset points", ha="center", fontsize=9.5, color=EMERALD, fontweight="bold")
    ax2.set_xticks(x)
    ax2.set_xticklabels([f"{e:,}" for e in edges], fontsize=10.5, fontweight="bold", color=TEXT)
    ax2.set_title("Agent Context Token Footprint (Avg Tokens)", fontsize=13.5, fontweight="bold", pad=12)
    ax2.set_xlabel("Total Bi-Temporal Edges in Graph", fontsize=11.5, fontweight="bold")
    ax2.set_ylabel("Thousands of Tokens Sent to LLM", fontsize=11.5, fontweight="bold")
    ax2.set_ylim(0, max(full_tok) / 1000.0 * 1.18)
    ax2.yaxis.grid(True, linestyle="--")
    ax2.set_axisbelow(True)
    ax2.legend(loc="upper left", frameon=True, facecolor=PANEL, edgecolor=GRID, fontsize=10.5)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    last = rows[-1]
    fig.suptitle(
        f"Experiment 2: Temporal Index Scaling (500 to 20,000 Edges) — {last['speedup_x']}x Faster & {last['token_reduction_pct']}% Fewer Tokens",
        fontsize=15.5, fontweight="bold", y=0.98, color=TEXT,
    )
    plt.tight_layout(rect=[0, 0.02, 1, 0.93])
    fig.savefig(OUT / "exp2_scaling_latency_tokens.png", facecolor=BG)
    plt.close(fig)


def chart_exp3() -> None:
    s = DATA["exp3"]["strategies"]
    names = ["Naive Append", "Destructive Overwrite", "Bi-Temporal Write Gate"]
    corr = [s[n]["entity_corruption_rate_pct"] for n in names]
    lin = [s[n]["audit_lineage_preserved_pct"] for n in names]

    x = np.arange(len(names))
    w = 0.34

    fig, ax = plt.subplots(figsize=(14, 7.4), dpi=150)
    b1 = ax.bar(x - w / 2, corr, w, color=ROSE, label="Overlapping-Active-Interval Corruption (%, lower is better)")
    b2 = ax.bar(x + w / 2, lin, w, color=EMERALD, label="Audit Lineage Preserved (%, higher is better)")

    for bar in b1:
        h = bar.get_height()
        ax.annotate(f"{h:.1f}%", (bar.get_x() + bar.get_width() / 2, h), xytext=(0, 6), textcoords="offset points", ha="center", fontsize=12, fontweight="bold", color=ROSE)
    for bar in b2:
        h = bar.get_height()
        ax.annotate(f"{h:.1f}%", (bar.get_x() + bar.get_width() / 2, h), xytext=(0, 6), textcoords="offset points", ha="center", fontsize=12, fontweight="bold", color=EMERALD)

    ax.set_xticks(x)
    ax.set_xticklabels(names, fontsize=13, fontweight="bold", color=TEXT)
    ax.set_ylabel("Percentage (%)", fontsize=12, fontweight="bold")
    ax.set_ylim(0, 118)
    ax.yaxis.grid(True, linestyle="--")
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, 1.03), ncol=2, frameon=True, facecolor=PANEL, edgecolor=GRID, fontsize=11)
    ax.set_title("Experiment 3: Non-Destructive Interval-Closing & Contradiction Write Gate (170 Ops)", fontsize=15.5, fontweight="bold", pad=24)

    gate = s["Bi-Temporal Write Gate"]
    fig.text(
        0.5, 0.018,
        f"Bi-Temporal Write Gate: 0 overlapping pairs | 100.0% audit lineage | {gate['contradictions_blocked']}/20 contradictions blocked | {gate['intervals_auto_closed']} intervals auto-closed | {gate['p95_write_ms']} ms p95",
        ha="center", fontsize=11, color=CYAN, fontweight="bold",
    )
    plt.tight_layout(rect=[0, 0.05, 1, 0.95])
    fig.savefig(OUT / "exp3_write_gate_integrity.png", facecolor=BG)
    plt.close(fig)


if __name__ == "__main__":
    chart_exp1()
    chart_exp2()
    chart_exp3()
    print("Generated 3 charts in", OUT)
