"""
Generate 4 dark-slate publication charts for Lesson 101 from data/benchmark_results.json.
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

BG = "#0B1120"
PANEL = "#111C33"
GRID = "#1E293B"
TEXT = "#F8FAFC"
MUTED = "#94A3B8"
CYAN = "#06B6D4"
EMERALD = "#10B981"
AMBER = "#F59E0B"
ROSE = "#F43F5E"


def style_ax(ax):
    ax.set_facecolor(PANEL)
    ax.tick_params(colors=TEXT, labelsize=12)
    for sp in ["top", "right"]:
        ax.spines[sp].set_visible(False)
    for sp in ["bottom", "left"]:
        ax.spines[sp].set_color("#334155")
    ax.grid(axis="y", color=GRID, linestyle="--", linewidth=0.8, alpha=0.8)
    ax.set_axisbelow(True)


def main():
    root = Path(__file__).resolve().parent.parent
    res = json.loads((root / "data" / "benchmark_results.json").read_text(encoding="utf-8"))
    out = root / "charts"
    out.mkdir(parents=True, exist_ok=True)

    # 1. Exp 1: Reproducibility % & Mean Silent Error ($M)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.5, 5.6), facecolor=BG)
    fig.suptitle(
        "Experiment 1: 30 Historical Agent Queries (Vespera Maritime, 120k Rows)",
        color=TEXT, fontsize=16, fontweight="bold", y=0.97
    )
    labels = ["Mutable Latest\n(No Filter)", "Naive WHERE\nevent_date <= dt", "True AS OF\nSNAPSHOT"]
    keys = ["mutable_latest", "naive_where_date", "as_of_snapshot"]
    colors = [ROSE, AMBER, EMERALD]

    repro = [res["exp1"][k]["exact_repro_pct"] for k in keys]
    errs_m = [res["exp1"][k]["mean_abs_error_usd"] / 1e6 for k in keys]

    style_ax(ax1)
    bars1 = ax1.bar(labels, repro, color=colors, width=0.55, edgecolor="#0F172A", linewidth=1.2)
    ax1.set_ylim(0, 118)
    ax1.set_ylabel("Exact Reproducibility (%)", color=TEXT, fontsize=12, fontweight="bold")
    ax1.set_title("Exact Historical Match (within $0.01)", color=CYAN, fontsize=13, fontweight="bold", pad=10)
    for b, v in zip(bars1, repro):
        ax1.text(b.get_x() + b.get_width()/2, v + 3, f"{v:.1f}%", ha="center", va="bottom", color=TEXT, fontsize=14, fontweight="bold")

    style_ax(ax2)
    bars2 = ax2.bar(labels, errs_m, color=colors, width=0.55, edgecolor="#0F172A", linewidth=1.2)
    ax2.set_ylim(0, max(errs_m) * 1.22)
    ax2.set_ylabel("Mean Silent Error ($ Millions)", color=TEXT, fontsize=12, fontweight="bold")
    ax2.set_title("Mean Dollar Drift vs Historical Truth", color=AMBER, fontsize=13, fontweight="bold", pad=10)
    for b, v in zip(bars2, errs_m):
        lbl = "$0.00M" if v == 0 else f"${v:,.1f}M"
        ax2.text(b.get_x() + b.get_width()/2, v + max(errs_m)*0.03, lbl, ha="center", va="bottom", color=TEXT, fontsize=13, fontweight="bold")

    plt.tight_layout(rect=[0, 0, 1, 0.92])
    fig.savefig(out / "exp1_reproducibility.png", dpi=150, facecolor=BG)
    plt.close(fig)

    # 2. Exp 2: Multi-Step Agent Consistency
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.5, 5.4), facecolor=BG)
    fig.suptitle(
        "Experiment 2: 3-Step Agent Investigations Under Concurrent ETL Writes (n = 20)",
        color=TEXT, fontsize=16, fontweight="bold", y=0.97
    )
    e2 = res["exp2"]
    lbls2 = ["Unpinned Agent\n(Reads Latest per Step)", "Snapshot-Pinned\nTime-Travel Session"]
    cons = [e2["unpinned"]["consistency_pct"], e2["snapshot_pinned"]["consistency_pct"]]
    drifts_m = [e2["unpinned"]["mean_step_drift_usd"] / 1e6, e2["snapshot_pinned"]["mean_step_drift_usd"] / 1e6]
    cols2 = [ROSE, EMERALD]

    style_ax(ax1)
    b1 = ax1.bar(lbls2, cons, color=cols2, width=0.48)
    ax1.set_ylim(0, 118)
    ax1.set_ylabel("Cross-Step Consistency (%)", color=TEXT, fontsize=12, fontweight="bold")
    ax1.set_title("Step 1 == Step 2 == Step 3 Exact Match", color=CYAN, fontsize=13, fontweight="bold", pad=10)
    for b, v in zip(b1, cons):
        ax1.text(b.get_x() + b.get_width()/2, v + 3, f"{v:.1f}%", ha="center", va="bottom", color=TEXT, fontsize=15, fontweight="bold")

    style_ax(ax2)
    b2 = ax2.bar(lbls2, drifts_m, color=cols2, width=0.48)
    ax2.set_ylim(0, max(drifts_m) * 1.25)
    ax2.set_ylabel("Mean Cross-Step Drift ($ Millions)", color=TEXT, fontsize=12, fontweight="bold")
    ax2.set_title("Reconciliation Drift Between Agent Steps", color=AMBER, fontsize=13, fontweight="bold", pad=10)
    for b, v in zip(b2, drifts_m):
        lbl = "$0.00M" if v == 0 else f"${v:,.1f}M"
        ax2.text(b.get_x() + b.get_width()/2, v + max(drifts_m)*0.03, lbl, ha="center", va="bottom", color=TEXT, fontsize=14, fontweight="bold")

    plt.tight_layout(rect=[0, 0, 1, 0.92])
    fig.savefig(out / "exp2_agent_consistency.png", dpi=150, facecolor=BG)
    plt.close(fig)

    # 3. Exp 3: Snapshot Timeline & Bad ETL Rollback
    fig, ax = plt.subplots(figsize=(13.5, 5.6), facecolor=BG)
    style_ax(ax)
    snaps = res["snapshots"]
    vers = [f"v{s['version']}" for s in snaps]
    revs_m = [s["total_net_revenue_usd"] / 1e6 for s in snaps]
    x = np.arange(len(vers))

    ax.plot(x, revs_m, color=CYAN, linewidth=2.8, marker="o", markersize=8, zorder=3)
    ax.fill_between(x, revs_m, min(revs_m)*0.9, color=CYAN, alpha=0.08)

    # Highlight v3 (Q1), v8 (clean), v9 (bad ETL), v10 (rollback)
    ax.scatter([2], [revs_m[2]], color=AMBER, s=140, zorder=5, label="v3: Q1 Board Close")
    ax.scatter([7], [revs_m[7]], color=CYAN, s=140, zorder=5, label="v8: Clean Baseline")
    ax.scatter([8], [revs_m[8]], color=ROSE, s=190, zorder=6, marker="X", label="v9: Bad ETL Push (+4,100 rows)")
    ax.scatter([9], [revs_m[9]], color=EMERALD, s=170, zorder=6, marker="D", label="v10: Zero-Copy Rollback == v8")

    inf_m = res["exp3"]["v9_inflation_usd"] / 1e6
    ax.annotate(
        f"Bad ETL Spike\n+${inf_m:.1f}M (4,100 rows)",
        xy=(8, revs_m[8]), xytext=(5.5, revs_m[8] * 1.03),
        color=ROSE, fontsize=11.5, fontweight="bold",
        arrowprops=dict(arrowstyle="->", color=ROSE, lw=1.8),
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#2A0F18", edgecolor=ROSE, lw=1.2),
    )
    ax.annotate(
        "Zero-Copy Rollback\n100% Checksum Match",
        xy=(9, revs_m[9]), xytext=(8.6, revs_m[9] * 0.72),
        color=EMERALD, fontsize=11.5, fontweight="bold",
        arrowprops=dict(arrowstyle="->", color=EMERALD, lw=1.8),
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#082820", edgecolor=EMERALD, lw=1.2),
    )

    ax.set_xticks(x)
    ax.set_xticklabels(vers, color=TEXT, fontsize=12, fontweight="bold")
    ax.set_ylabel("Total Net Revenue ($ Millions)", color=TEXT, fontsize=12, fontweight="bold")
    ax.set_title(
        "Experiment 3: 12-Snapshot Lakehouse Timeline, Bad ETL Detection & Zero-Copy Rollback",
        color=TEXT, fontsize=15, fontweight="bold", pad=12
    )
    ax.set_ylim(min(revs_m) * 0.85, max(revs_m) * 1.14)
    ax.legend(facecolor=PANEL, edgecolor="#334155", labelcolor=TEXT, fontsize=11, loc="upper left")
    plt.tight_layout()
    fig.savefig(out / "exp3_snapshot_diff_rollback.png", dpi=150, facecolor=BG)
    plt.close(fig)

    # 4. DuckDB Latency Breakdown
    fig, ax = plt.subplots(figsize=(12.5, 5.0), facecolor=BG)
    style_ax(ax)
    ops = [
        "AS OF Snapshot\nSingle Query (p50)",
        "AS OF Snapshot\nSingle Query (p95)",
        "3-Step Pinned\nInvestigation (p95)",
        "Full 120k-Row\nDIFF(v8, v9) (p95)",
    ]
    vals = [
        res["exp1"]["as_of_snapshot"]["p50_latency_ms"],
        res["exp1"]["as_of_snapshot"]["p95_latency_ms"],
        res["exp2"]["snapshot_pinned"]["p95_3step_total_ms"],
        res["exp3"]["diff_p95_ms"],
    ]
    cols = [CYAN, EMERALD, AMBER, "#A855F7"]
    bars = ax.barh(ops[::-1], vals[::-1], color=cols[::-1], height=0.52)
    ax.set_xlim(0, max(vals) * 1.25)
    ax.set_xlabel("Local CPU Latency (milliseconds, DuckDB + Parquet)", color=TEXT, fontsize=12, fontweight="bold")
    ax.set_title("Local CPU Performance: DuckDB Time-Travel & Snapshot Diff Latency", color=TEXT, fontsize=15, fontweight="bold", pad=12)
    ax.grid(axis="x", color=GRID, linestyle="--", linewidth=0.8)
    ax.grid(axis="y", visible=False)
    for b, v in zip(bars, vals[::-1]):
        ax.text(v + max(vals)*0.02, b.get_y() + b.get_height()/2, f"{v:.1f} ms", va="center", color=TEXT, fontsize=13, fontweight="bold")

    plt.tight_layout()
    fig.savefig(out / "latency_breakdown.png", dpi=150, facecolor=BG)
    plt.close(fig)
    print("Generated 4 charts in", out)


if __name__ == "__main__":
    main()
