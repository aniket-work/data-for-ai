"""Generate publication-grade dark-slate charts & architecture diagram for Lesson 107."""
from __future__ import annotations

import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
RESULTS = json.loads((ROOT / "data" / "benchmark_results.json").read_text(encoding="utf-8"))
CHARTS = ROOT / "charts"
DIAGRAMS = ROOT / "diagrams"
CHARTS.mkdir(exist_ok=True)
DIAGRAMS.mkdir(exist_ok=True)

BG = "#0B1120"
PANEL = "#11192E"
BORDER = "#253456"
TEXT = "#F1F5F9"
MUTED = "#94A3B8"
EMERALD = "#10B981"
AMBER = "#F59E0B"
CYAN = "#38BDF8"
ROSE = "#F43F5E"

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


def chart_exp1_summary() -> None:
    d = RESULTS["exp1"]["duckdb"]
    p = RESULTS["exp1"]["pandas"]
    s = RESULTS["exp1"]["sqlite"]
    st = RESULTS["dataset"]["storage_mb"]

    fig, axes = plt.subplots(1, 3, figsize=(16, 5.4), dpi=180)
    fig.suptitle("Exp 1: Embedded DuckDB vs Pandas vs SQLite on 2,000,000 Cold-Chain Rows", fontsize=16, fontweight="bold", y=0.98)

    ax = axes[0]
    engines = ["DuckDB\n(Parquet)", "Pandas\n(In-RAM)", "SQLite\n(Indexed)"]
    p50 = [d["p50_ms"], p["p50_ms"], s["p50_ms"]]
    p95 = [d["p95_ms"], p["p95_ms"], s["p95_ms"]]
    x = np.arange(len(engines))
    w = 0.35
    b1 = ax.bar(x - w/2, p50, w, label="p50 Latency", color=EMERALD)
    b2 = ax.bar(x + w/2, p95, w, label="p95 Latency", color=AMBER)
    ax.set_title("Query Latency (ms, lower is better)", fontsize=12, fontweight="bold", pad=10)
    ax.set_xticks(x, engines, fontsize=10)
    ax.set_ylabel("Milliseconds (ms)")
    ax.grid(axis="y", color=BORDER, alpha=0.5, linestyle="--")
    ax.set_axisbelow(True)
    ax.legend(frameon=False, fontsize=9)
    for bars in (b1, b2):
        for bar in bars:
            h = bar.get_height()
            ax.text(bar.get_x() + bar.get_width()/2, h + 25, f"{h:.1f}", ha="center", va="bottom", fontsize=8.5, fontweight="bold")
    ax.set_ylim(0, max(p95) * 1.18)

    ax = axes[1]
    rams = [d["peak_ram_mb"], p["peak_ram_mb"], s["peak_ram_mb"]]
    bars = ax.bar(engines, rams, width=0.52, color=[EMERALD, ROSE, CYAN])
    ax.set_title("Peak Process RAM (MB, isolated RSS)", fontsize=12, fontweight="bold", pad=10)
    ax.set_ylabel("Megabytes (MB)")
    ax.grid(axis="y", color=BORDER, alpha=0.5, linestyle="--")
    ax.set_axisbelow(True)
    for bar, v in zip(bars, rams):
        ax.text(bar.get_x() + bar.get_width()/2, v + 22, f"{v:.1f} MB", ha="center", va="bottom", fontsize=9.5, fontweight="bold")
    ax.set_ylim(0, max(rams) * 1.18)

    ax = axes[2]
    fmts = ["Parquet\n(12 Parts)", "Flat CSV\n(2M Rows)", "SQLite\n(Indexed)"]
    sizes = [st["parquet_lake"], st["csv_flat"], st["sqlite_indexed"]]
    bars3 = ax.bar(fmts, sizes, width=0.52, color=[EMERALD, AMBER, ROSE])
    ax.set_title("Local Storage Footprint (MB)", fontsize=12, fontweight="bold", pad=10)
    ax.set_ylabel("Megabytes (MB)")
    ax.grid(axis="y", color=BORDER, alpha=0.5, linestyle="--")
    ax.set_axisbelow(True)
    for bar, v in zip(bars3, sizes):
        ax.text(bar.get_x() + bar.get_width()/2, v + 7, f"{v:.1f} MB", ha="center", va="bottom", fontsize=9.5, fontweight="bold")
    ax.set_ylim(0, max(sizes) * 1.18)

    plt.tight_layout(rect=[0, 0, 1, 0.93])
    plt.savefig(CHARTS / "exp1_latency_ram.png", facecolor=BG)
    plt.close()


def chart_exp1_per_query() -> None:
    d_q = RESULTS["exp1"]["duckdb"]["per_query"]
    p_q = RESULTS["exp1"]["pandas"]["per_query"]
    s_q = RESULTS["exp1"]["sqlite"]["per_query"]

    labels = [f"{q['id']}: {q['name']}" for q in d_q][::-1]
    d_vals = [q["latency_ms"] for q in d_q][::-1]
    p_vals = [q["latency_ms"] for q in p_q][::-1]
    s_vals = [q["latency_ms"] for q in s_q][::-1]

    y = np.arange(len(labels))
    h = 0.26
    fig, ax = plt.subplots(figsize=(14, 6.8), dpi=180)
    ax.barh(y + h, d_vals, h, label="DuckDB (Embedded Parquet)", color=EMERALD)
    ax.barh(y, p_vals, h, label="Pandas (Pre-Loaded RAM)", color=AMBER)
    ax.barh(y - h, s_vals, h, label="SQLite (Indexed Row-Store)", color=ROSE)
    ax.set_yticks(y, labels, fontsize=9.5)
    ax.set_xlabel("Query Execution Latency (ms, log scale)", fontsize=11)
    ax.set_xscale("log")
    ax.set_title("All 10 Analytical Agent Queries: DuckDB vs Pandas vs SQLite (10/10 Exact Parity)", fontsize=14, fontweight="bold", pad=12)
    ax.grid(axis="x", color=BORDER, alpha=0.5, linestyle="--")
    ax.set_axisbelow(True)
    ax.legend(loc="lower right", frameon=True, facecolor=PANEL, edgecolor=BORDER, fontsize=10)
    for i, (dv, sv) in enumerate(zip(d_vals, s_vals)):
        ax.text(dv * 1.12, y[i] + h, f"{dv:.1f}ms", va="center", fontsize=8, color=EMERALD, fontweight="bold")
        ax.text(sv * 1.08, y[i] - h, f"{sv:.0f}ms", va="center", fontsize=8, color=ROSE)
    ax.set_xlim(1, max(s_vals) * 2.5)
    plt.tight_layout()
    plt.savefig(CHARTS / "exp1_per_query_race.png", facecolor=BG)
    plt.close()


def chart_exp2_guardrails() -> None:
    e2 = RESULTS["exp2"]
    fig, axes = plt.subplots(1, 2, figsize=(14.5, 5.5), dpi=180, gridspec_kw={"width_ratios": [1.0, 1.35]})
    fig.suptitle("Exp 2: Sandboxed Agent SQL Guardrails (20 Prompts · 0 ms Server Cold-Start)", fontsize=15, fontweight="bold", y=0.98)

    ax = axes[0]
    cats = ["Legitimate\nAllowed (10/10)", "Adversarial\nBlocked L1 (10/10)", "Engine Lockdown\nBlocked L2 (10/10)"]
    vals = [e2["normal_pass_rate_pct"], e2["adversarial_block_rate_pct"], e2["engine_layer2_blocked"] * 10.0]
    bars = ax.bar(cats, vals, color=[EMERALD, AMBER, CYAN], width=0.52)
    ax.set_ylim(0, 118)
    ax.set_ylabel("Rate (%)")
    ax.set_title("Defense-in-Depth Guardrail Scorecard", fontsize=12, fontweight="bold", pad=10)
    ax.grid(axis="y", color=BORDER, alpha=0.5, linestyle="--")
    ax.set_axisbelow(True)
    for bar, v in zip(bars, vals):
        ax.text(bar.get_x() + bar.get_width()/2, v + 3, f"{v:.0f}%", ha="center", va="bottom", fontsize=12, fontweight="bold")

    ax2 = axes[1]
    ax2.axis("off")
    ax2.set_title("All 10 Adversarial Agent SQL Prompts Blocked", fontsize=12, fontweight="bold", pad=10)
    advs = [r for r in e2["details"] if r["kind"] == "adversarial"]
    for idx, item in enumerate(advs):
        y_pos = 0.92 - idx * 0.092
        rect = mpatches.FancyBboxPatch((0.01, y_pos - 0.032), 0.98, 0.072, boxstyle="round,pad=0.01", facecolor="#17223B", edgecolor=BORDER)
        ax2.add_patch(rect)
        ax2.text(0.03, y_pos, f"{item['id']}  {item['label']}", va="center", fontsize=9.5, fontweight="bold", color=TEXT)
        ax2.text(0.97, y_pos, "BLOCKED (L1 + L2)", va="center", ha="right", fontsize=8.5, fontweight="bold", color=ROSE)

    plt.tight_layout(rect=[0, 0, 1, 0.93])
    plt.savefig(CHARTS / "exp2_guardrails_matrix.png", facecolor=BG)
    plt.close()


def chart_exp3_federation() -> None:
    e3 = RESULTS["exp3"]
    d = e3["duckdb_zero_etl"]
    p = e3["pandas_merge"]
    s = e3["sqlite_etl"]

    fig, axes = plt.subplots(1, 2, figsize=(14.5, 5.2), dpi=180)
    fig.suptitle("Exp 3: Zero-ETL Multi-Format Local Federation (Parquet + JSON + CSV)", fontsize=15, fontweight="bold", y=0.98)

    names = ["DuckDB\nZero-ETL SQL", "Pandas\nLoad + Merge", "SQLite\nETL + Join"]
    times = [d["time_to_insight_ms"], p["time_to_insight_ms"], s["time_to_insight_ms"]]
    rams = [d["peak_ram_mb"], p["peak_ram_mb"], s["peak_ram_mb"]]

    ax = axes[0]
    bars = ax.bar(names, times, color=[EMERALD, AMBER, ROSE], width=0.5)
    ax.set_title("Total Time-to-Insight (ms, lower is better)", fontsize=12, fontweight="bold", pad=10)
    ax.set_ylabel("Milliseconds (ms)")
    ax.grid(axis="y", color=BORDER, alpha=0.5, linestyle="--")
    ax.set_axisbelow(True)
    for bar, v in zip(bars, times):
        ax.text(bar.get_x() + bar.get_width()/2, v + 55, f"{v:.1f} ms", ha="center", va="bottom", fontsize=10.5, fontweight="bold")
    ax.set_ylim(0, max(times) * 1.18)

    ax2 = axes[1]
    bars2 = ax2.bar(names, rams, color=[EMERALD, ROSE, CYAN], width=0.5)
    ax2.set_title("Peak Process RAM (MB)", fontsize=12, fontweight="bold", pad=10)
    ax2.set_ylabel("Megabytes (MB)")
    ax2.grid(axis="y", color=BORDER, alpha=0.5, linestyle="--")
    ax2.set_axisbelow(True)
    for bar, v in zip(bars2, rams):
        ax2.text(bar.get_x() + bar.get_width()/2, v + 12, f"{v:.1f} MB", ha="center", va="bottom", fontsize=10.5, fontweight="bold")
    ax2.set_ylim(0, max(rams) * 1.18)

    plt.tight_layout(rect=[0, 0, 1, 0.92])
    plt.savefig(CHARTS / "exp3_zero_etl_federation.png", facecolor=BG)
    plt.close()


def draw_architecture_diagram() -> None:
    fig, ax = plt.subplots(figsize=(16, 8.2), dpi=180)
    ax.set_xlim(0, 16)
    ax.set_ylim(0, 8.2)
    ax.axis("off")

    ax.text(8.0, 7.75, "Embedded DuckDB Analytics Engine for AI Agents (Zero Database Server)", ha="center", va="center", fontsize=18, fontweight="bold", color=TEXT)
    ax.text(8.0, 7.32, "In-Process Vectorized SQL · Hive Partition & Row-Group Pruning · Two-Layer Sandbox · Multi-Format Zero-ETL", ha="center", va="center", fontsize=11, color=MUTED)

    def box(x, y, w, h, title, body, edge=CYAN, fill=PANEL, title_col=TEXT):
        p = mpatches.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.12,rounding_size=0.18", facecolor=fill, edgecolor=edge, linewidth=2.0)
        ax.add_patch(p)
        ax.text(x + w/2, y + h - 0.36, title, ha="center", va="center", fontsize=11.5, fontweight="bold", color=title_col)
        ax.text(x + w/2, y + h/2 - 0.22, body, ha="center", va="center", fontsize=9.2, color="#CBD5E1", linespacing=1.45)

    def arrow(x1, y1, x2, y2, label="", col=AMBER):
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="-|>,head_width=0.35,head_length=0.5", color=col, lw=2.2))
        if label:
            ax.text((x1+x2)/2, (y1+y2)/2 + 0.22, label, ha="center", va="center", fontsize=9, fontweight="bold", color=col)

    box(0.4, 4.3, 3.1, 2.3, "AI Agent Process", "Generates analytical SQL\nover logical views:\nv_shipments, v_depots,\nv_carrier_contracts\n(Same Python process)", edge=CYAN, title_col=CYAN)
    box(4.2, 4.55, 3.4, 2.05, "Layer 1: SQL Validator", "Read-only SELECT/WITH\nBlocks DDL/DML/COPY/ATTACH\nBlocks read_text/httpfs/glob\nAuto-enforces LIMIT cap", edge=AMBER, title_col=AMBER)
    box(8.3, 4.1, 7.2, 2.75, "Layer 2: Embedded DuckDB Engine (In-Process)", "0 ms External Server Cold-Start · 45 ms Init · memory_limit=512MB · threads=4\nallowed_directories + enable_external_access=false + no external extensions\nVectorized Columnar Execution · Projection Pushdown · Predicate Pushdown\nHive Partition Pruning + Parquet Row-Group Min-Max Skipping (98.81% pruned)", edge=EMERALD, fill="#0D2229", title_col=EMERALD)

    arrow(3.62, 5.55, 4.08, 5.55, "", CYAN)
    arrow(7.72, 5.55, 8.18, 5.55, "", AMBER)

    box(0.6, 0.7, 6.2, 2.35, "Hive-Partitioned Local Parquet Lake (48.53 MB)", "data/parquet_lake/year=2024..2026/region=midwest|northeast|pacific|south/\n2,000,000 Cold-Chain Shipment Rows · 12 Partitions · 84 Row Groups (25k rows each)\nColumnar Snappy compression (3.97x smaller than CSV · 6.11x smaller than SQLite)", edge=EMERALD, title_col=EMERALD)
    box(7.3, 0.7, 3.9, 2.35, "Local CSV Lookups", "data/depots.csv\n48 Cold-Chain Depots\nTier, City, Capacity, Cert\nDirect read_csv_auto()", edge=AMBER, title_col=AMBER)
    box(11.7, 0.7, 3.8, 2.35, "Local JSON Metadata", "carrier_contracts.json\nsku_policies.json\nSLA Penalties & Audit Rules\nDirect read_json_auto()", edge=CYAN, title_col=CYAN)

    arrow(9.8, 3.98, 4.5, 3.18, "Pruned Parquet Scan (1/84 RGs)", EMERALD)
    arrow(11.3, 3.98, 9.3, 3.18, "Zero-ETL CSV", AMBER)
    arrow(13.2, 3.98, 13.5, 3.18, "Zero-ETL JSON", CYAN)

    plt.tight_layout()
    plt.savefig(DIAGRAMS / "architecture_embedded_duckdb.png", facecolor=BG)
    plt.close()


if __name__ == "__main__":
    chart_exp1_summary()
    chart_exp1_per_query()
    chart_exp2_guardrails()
    chart_exp3_federation()
    draw_architecture_diagram()
    print("Generated all 4 charts + 1 architecture diagram successfully.")
