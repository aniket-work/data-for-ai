"""Generate 3 high-craft dark-theme benchmark charts for Lesson 90."""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DATA = json.loads((ROOT / "data" / "benchmark_results.json").read_text())
CHARTS = ROOT / "charts"
CHARTS.mkdir(parents=True, exist_ok=True)

BG = "#0B1120"
PANEL = "#111827"
GRID = "#1F2937"
TEXT = "#F8FAFC"
MUTED = "#94A3B8"
CYAN = "#06B6D4"
EMERALD = "#10B981"
AMBER = "#F59E0B"
ROSE = "#F43F5E"
INDIGO = "#818CF8"

plt.rcParams.update({
    "figure.facecolor": BG,
    "axes.facecolor": PANEL,
    "axes.edgecolor": "#334155",
    "axes.labelcolor": TEXT,
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "text.color": TEXT,
    "font.family": "DejaVu Sans",
    "font.size": 12,
})


def make_chart1() -> None:
    e1 = DATA["experiment_1"]
    hr = e1["hand_rolled"]
    dl = e1["dlt_duckdb"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6.2), gridspec_kw={"width_ratios": [1.05, 1.25]})
    fig.patch.set_facecolor(BG)

    metrics = [
        "Lines of Code\n(lower is better)",
        "Crash-Retry\nDuplicate Rate (%)",
        "Auto-Normalized\nDuckDB Tables",
    ]
    hr_vals = [hr["loc"], hr["crash_retry_duplicate_rate_pct"], hr["tables_created"]]
    dl_vals = [dl["loc_minimal"], dl["crash_retry_duplicate_rate_pct"], dl["tables_created"]]

    x = np.arange(len(metrics))
    w = 0.34
    b1 = ax1.bar(x - w / 2, hr_vals, w, label="Hand-Rolled Python ETL", color=ROSE, alpha=0.92, edgecolor="#FDA4AF", linewidth=0.8)
    b2 = ax1.bar(x + w / 2, dl_vals, w, label="dlt[duckdb] (v1.34)", color=CYAN, alpha=0.95, edgecolor="#67E8F9", linewidth=0.8)

    for bar, val, idx in zip(b1, hr_vals, range(3)):
        lbl = f"{val:.1f}%" if idx == 1 else f"{int(val)}"
        ax1.text(bar.get_x() + bar.get_width() / 2, val + 2.2, lbl, ha="center", va="bottom", fontweight="bold", color="#FDA4AF", fontsize=12)
    for bar, val, idx in zip(b2, dl_vals, range(3)):
        lbl = f"{val:.1f}%" if idx == 1 else f"{int(val)}"
        ax1.text(bar.get_x() + bar.get_width() / 2, val + 2.2, lbl, ha="center", va="bottom", fontweight="bold", color="#67E8F9", fontsize=12)

    ax1.set_xticks(x)
    ax1.set_xticklabels(metrics, color=TEXT, fontsize=11)
    ax1.set_ylim(0, 112)
    ax1.grid(axis="y", color=GRID, linestyle="--", alpha=0.8)
    ax1.set_axisbelow(True)
    ax1.set_title("Code Footprint, Idempotency & Normalization", fontsize=13.5, fontweight="bold", pad=12, color=TEXT)
    ax1.legend(loc="upper right", frameon=True, facecolor="#0F172A", edgecolor="#334155", fontsize=10.5)

    ax2.set_facecolor(PANEL)
    ax2.set_xlim(0, 10)
    ax2.set_ylim(0, 10)
    ax2.axis("off")
    ax2.set_title("3 Injected Upstream Schema-Drift Events", fontsize=13.5, fontweight="bold", pad=12, color=TEXT)

    rows = [
        ("Drift 1: New Nested Field\n(loyalty_tier, delivery_instr)", "SILENTLY DROPPED", ROSE, "AUTO-EVOLVED\nNew columns added", EMERALD),
        ("Drift 2: New Child Array\n(promo_discounts[])", "SILENTLY DROPPED", ROSE, "AUTO-NORMALIZED\norders__promo_discounts", EMERALD),
        ("Drift 3: Breaking Type\n(order_total_usd -> '19.50 USD')", "CRASHED\nValueError", ROSE, "evolve: __v_text col\nfreeze: Contract Caught", AMBER),
        ("Crash Mid-Batch + Retry\n(200 of 400 rows replayed)", "33.3% DUPLICATES\n(600 rows for 400 orders)", ROSE, "0.0% DUPLICATES\nmerge + incremental cursor", CYAN),
    ]

    ax2.text(0.2, 9.25, "Injected Failure / Drift", fontsize=11, fontweight="bold", color=MUTED)
    ax2.text(4.85, 9.25, "Hand-Rolled ETL", fontsize=11, fontweight="bold", color="#FDA4AF", ha="center")
    ax2.text(8.05, 9.25, "dlt[duckdb]", fontsize=11, fontweight="bold", color="#67E8F9", ha="center")
    ax2.plot([0.1, 9.9], [8.95, 8.95], color="#334155", lw=1.2)

    y_positions = [7.4, 5.3, 3.2, 1.1]
    for (label, hr_txt, hr_col, dl_txt, dl_col), y in zip(rows, y_positions):
        ax2.add_patch(mpatches.FancyBboxPatch((0.1, y - 0.72), 9.8, 1.65, boxstyle="round,pad=0.08", facecolor="#0F172A", edgecolor="#1E293B", lw=1.0))
        ax2.text(0.3, y + 0.1, label, fontsize=10.0, color=TEXT, va="center", fontweight="medium")
        ax2.add_patch(mpatches.FancyBboxPatch((3.65, y - 0.45), 2.4, 1.05, boxstyle="round,pad=0.08", facecolor=hr_col + "22", edgecolor=hr_col, lw=1.2))
        ax2.text(4.85, y + 0.08, hr_txt, fontsize=9.3, color="#FECDD3", ha="center", va="center", fontweight="bold")
        ax2.add_patch(mpatches.FancyBboxPatch((6.45, y - 0.45), 3.2, 1.05, boxstyle="round,pad=0.08", facecolor=dl_col + "22", edgecolor=dl_col, lw=1.2))
        ax2.text(8.05, y + 0.08, dl_txt, fontsize=9.3, color=TEXT, ha="center", va="center", fontweight="bold")

    fig.suptitle("Experiment 1: Hand-Rolled Python ETL vs Real dlt[duckdb] — Sunstone Roastery API", fontsize=15.5, fontweight="bold", y=0.98, color=TEXT)
    plt.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(CHARTS / "chart1_drift_and_duplicates.png", dpi=150, facecolor=BG)
    plt.close(fig)


def make_chart2() -> None:
    scales = DATA["experiment_2"]["scales"]
    orders = [s["dataset_orders"] for s in scales]
    norm_rows = [s["total_normalized_rows"] for s in scales]
    full_s = [s["full_refresh_sec"] for s in scales]
    inc_s = [s["incremental_sync_sec"] for s in scales]
    speedups = [s["speedup_x"] for s in scales]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5.8), gridspec_kw={"width_ratios": [1.35, 1.0]})
    fig.patch.set_facecolor(BG)

    x_labels = [f"{o//1000}k orders\n({r//1000}k rows)" for o, r in zip(orders, norm_rows)]
    x = np.arange(len(orders))

    ax1.plot(x, full_s, marker="o", lw=3, markersize=9, color=ROSE, label="Full Refresh (write_disposition='replace')")
    ax1.plot(x, inc_s, marker="s", lw=3, markersize=9, color=CYAN, label="Incremental Delta 5% (merge + cursor)")
    ax1.fill_between(x, inc_s, full_s, color=CYAN, alpha=0.10)

    for i, (fs, ins) in enumerate(zip(full_s, inc_s)):
        ax1.text(i, fs + 0.55, f"{fs:.2f}s", ha="center", color="#FDA4AF", fontweight="bold", fontsize=11)
        ax1.text(i, ins - 0.95 if i > 0 else ins + 0.55, f"{ins:.2f}s", ha="center", color="#67E8F9", fontweight="bold", fontsize=11)

    ax1.set_xticks(x)
    ax1.set_xticklabels(x_labels, color=TEXT, fontsize=10.5)
    ax1.set_ylabel("Sync Wall-Clock Time (seconds)", fontsize=12)
    ax1.set_ylim(0, max(full_s) * 1.18)
    ax1.grid(True, color=GRID, linestyle="--", alpha=0.8)
    ax1.set_title("Wall-Clock Sync Latency (Real dlt[duckdb] on Local CPU)", fontsize=13, fontweight="bold", pad=10)
    ax1.legend(loc="upper left", frameon=True, facecolor="#0F172A", edgecolor="#334155", fontsize=10.5)

    bars = ax2.bar(x, speedups, width=0.52, color=[INDIGO, CYAN, EMERALD, AMBER], edgecolor="#E2E8F0", linewidth=0.8)
    for bar, sp in zip(bars, speedups):
        ax2.text(bar.get_x() + bar.get_width() / 2, sp + 0.3, f"{sp:.2f}x", ha="center", fontweight="bold", fontsize=12.5, color=TEXT)

    ax2.set_xticks(x)
    ax2.set_xticklabels([f"{o//1000}k" for o in orders], color=TEXT, fontsize=11)
    ax2.set_xlabel("Upstream Dataset Size (Orders)", fontsize=11.5)
    ax2.set_ylabel("Incremental Speedup (x faster)", fontsize=12)
    ax2.set_ylim(0, max(speedups) * 1.22)
    ax2.grid(axis="y", color=GRID, linestyle="--", alpha=0.8)
    ax2.set_axisbelow(True)
    ax2.set_title("Incremental Speedup (0 Duplicates at Every Scale)", fontsize=13, fontweight="bold", pad=10)

    fig.suptitle("Experiment 2: Full-Refresh vs Incremental Cursor Sync — dlt[duckdb] Scaling", fontsize=15.5, fontweight="bold", y=0.98)
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    fig.savefig(CHARTS / "chart2_incremental_scaling.png", dpi=150, facecolor=BG)
    plt.close(fig)


def make_chart3() -> None:
    fig, ax = plt.subplots(figsize=(14, 6.2))
    fig.patch.set_facecolor(BG)
    ax.set_facecolor(BG)
    ax.set_xlim(0, 14)
    ax.set_ylim(0, 8.2)
    ax.axis("off")

    ax.text(7.0, 7.85, "Experiment 3: Embedded Library vs ELT Platform — dlt vs Airbyte vs Fivetran", ha="center", va="center", fontsize=15.5, fontweight="bold", color=TEXT)
    ax.text(7.0, 7.38, "Honest engineering trade-offs: pick the architecture that matches your connectors, team & runtime", ha="center", va="center", fontsize=11, color=MUTED)

    cols = [
        ("Dimension", 0.2, 2.7, MUTED),
        ("dlt (Embedded Library)", 3.05, 3.55, CYAN),
        ("Airbyte (OSS / Cloud Platform)", 6.75, 3.55, AMBER),
        ("Fivetran (Managed SaaS)", 10.45, 3.35, INDIGO),
    ]

    for title, x0, w, col in cols:
        ax.add_patch(mpatches.FancyBboxPatch((x0, 6.4), w, 0.65, boxstyle="round,pad=0.06", facecolor=col + "22" if col != MUTED else "#1E293B", edgecolor=col, lw=1.4))
        ax.text(x0 + w / 2, 6.72, title, ha="center", va="center", fontsize=11.5, fontweight="bold", color=TEXT)

    matrix = [
        ("Deployment\nFootprint", "pip install dlt (~60 MB)\n0 MB idle platform RAM\nRuns in Lambda / notebook / agent", "Docker / K8s control plane\n(~4 GB+ idle RAM self-hosted)\nor Airbyte Cloud", "100% vendor-hosted SaaS\n0 infra to operate\nCommercial MAR pricing"),
        ("Prebuilt\nConnectors", "~30 verified sources +\ngeneric REST API & SQL helpers", "700+ prebuilt connectors\n(SaaS, DBs, CDC) +\nConnector Builder UI", "500+ enterprise connectors\nwith vendor-maintained SLAs"),
        ("Custom API &\nNested JSON", "22 lines of Python;\nauto-normalizes child tables\n(_dlt_id / _dlt_parent_id)", "Low-code Connector Builder UI\nor containerized Python CDK", "Connector SDK or cloud\nfunction bridge (less native)"),
        ("Schema Drift &\nContracts", "Auto-evolve (__v_text variants)\n+ declarative schema_contract\n(evolve / freeze / discard)", "UI schema propagation rules\n(auto-propagate or pause sync)", "Automatic warehouse schema\nmigrations & managed alerts"),
        ("LLM / Coding\nAgent Fit", "Native: concise LLM docs,\nplain Python, pytest in CI", "API / Terraform driven;\nheavier local dev loop", "External SaaS control plane;\nnot embedded in agent code"),
    ]

    y_tops = [5.15, 3.9, 2.65, 1.4, 0.15]
    row_h = 1.08
    for (dim, c1, c2, c3), y0 in zip(matrix, y_tops):
        vals = [(dim, 0.2, 2.7, "#111827", "#334155", True),
                (c1, 3.05, 3.55, "#0F172A", CYAN + "66", False),
                (c2, 6.75, 3.55, "#0F172A", AMBER + "66", False),
                (c3, 10.45, 3.35, "#0F172A", INDIGO + "66", False)]
        for txt, x0, w, fc, ec, is_dim in vals:
            ax.add_patch(mpatches.FancyBboxPatch((x0, y0), w, row_h, boxstyle="round,pad=0.05", facecolor=fc, edgecolor=ec, lw=1.0))
            ax.text(x0 + w / 2, y0 + row_h / 2, txt, ha="center", va="center", fontsize=9.8 if not is_dim else 10.3, fontweight="bold" if is_dim else "normal", color=TEXT if not is_dim else "#CBD5E1")

    plt.tight_layout()
    fig.savefig(CHARTS / "chart3_dlt_vs_airbyte_matrix.png", dpi=150, facecolor=BG)
    plt.close(fig)


if __name__ == "__main__":
    make_chart1()
    make_chart2()
    make_chart3()
    print("Generated all 3 charts in", CHARTS)
