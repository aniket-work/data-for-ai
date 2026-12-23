"""Generate publication-grade 1080p dark-mode charts and clean architecture diagram for Lesson 106."""
from __future__ import annotations

import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
BENCH = json.loads((ROOT / "data" / "benchmark_results.json").read_text(encoding="utf-8"))
CHARTS = ROOT / "charts"
DIAGRAMS = ROOT / "diagrams"
CHARTS.mkdir(parents=True, exist_ok=True)
DIAGRAMS.mkdir(parents=True, exist_ok=True)

BG = "#0A0F1D"
PANEL = "#111A2E"
GRID = "#1E293B"
TEXT = "#F8FAFC"
MUTED = "#94A3B8"
CYAN = "#38BDF8"
EMERALD = "#10B981"
AMBER = "#F59E0B"
CORAL = "#F43F5E"

plt.rcParams.update({
    "figure.facecolor": BG,
    "axes.facecolor": PANEL,
    "axes.edgecolor": GRID,
    "axes.labelcolor": TEXT,
    "text.color": TEXT,
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "grid.color": GRID,
    "font.family": "DejaVu Sans",
})


def make_exp1_chart():
    fig, axes = plt.subplots(1, 3, figsize=(16, 6.2), dpi=120)
    fig.patch.set_facecolor(BG)
    e1 = BENCH["exp1"]
    labels = ["50k", "250k", "500k"]
    x = np.arange(len(labels))
    w = 0.25

    ax = axes[0]
    j_lat = [r["json_rest"]["latency_ms"] for r in e1]
    n_lat = [r["ndjson"]["latency_ms"] for r in e1]
    f_lat = [r["arrow_flight"]["latency_ms"] for r in e1]
    b1 = ax.bar(x - w, j_lat, w, label="JSON REST", color=CORAL)
    b2 = ax.bar(x, n_lat, w, label="Streaming NDJSON", color=AMBER)
    b3 = ax.bar(x + w, f_lat, w, label="Arrow Flight gRPC", color=EMERALD)
    ax.set_yscale("log")
    ax.set_ylim(5, 12000)
    ax.set_xticks(x, labels)
    ax.set_title("End-to-End Latency (ms, log scale)", fontsize=13, fontweight="bold", pad=12, color=TEXT)
    ax.set_ylabel("Milliseconds (lower is better)", fontsize=11)
    ax.grid(axis="y", alpha=0.4)
    for bars in (b1, b2, b3):
        for bar in bars:
            h = bar.get_height()
            txt = f"{h:,.0f}" if h >= 100 else f"{h:.1f}"
            ax.text(bar.get_x() + bar.get_width()/2, h * 1.14, txt, ha="center", va="bottom", fontsize=9, fontweight="bold", color=TEXT)
    ax.legend(facecolor=BG, edgecolor=GRID, fontsize=9.5, loc="upper left")

    ax = axes[1]
    j_wire = [r["json_rest"]["wire_mb"] for r in e1]
    n_wire = [r["ndjson"]["wire_mb"] for r in e1]
    f_wire = [r["arrow_flight"]["wire_mb"] for r in e1]
    b1 = ax.bar(x - w, j_wire, w, label="JSON REST", color=CORAL)
    b2 = ax.bar(x, n_wire, w, label="Streaming NDJSON", color=AMBER)
    b3 = ax.bar(x + w, f_wire, w, label="Arrow Flight IPC", color=CYAN)
    ax.set_ylim(0, 170)
    ax.set_xticks(x, labels)
    ax.set_title("Wire Payload Size (MB)", fontsize=13, fontweight="bold", pad=12, color=TEXT)
    ax.set_ylabel("Megabytes on Wire (lower is better)", fontsize=11)
    ax.grid(axis="y", alpha=0.4)
    for bars in (b1, b2, b3):
        for bar in bars:
            h = bar.get_height()
            ax.text(bar.get_x() + bar.get_width()/2, h + 3, f"{h:.1f}", ha="center", va="bottom", fontsize=9, fontweight="bold", color=TEXT)

    ax = axes[2]
    j_mem = [r["json_rest"]["peak_mem_mb"] for r in e1]
    n_mem = [r["ndjson"]["peak_mem_mb"] for r in e1]
    f_mem = [r["arrow_flight"]["peak_mem_mb"] for r in e1]
    b1 = ax.bar(x - w, j_mem, w, label="JSON REST", color=CORAL)
    b2 = ax.bar(x, n_mem, w, label="Streaming NDJSON", color=AMBER)
    b3 = ax.bar(x + w, f_mem, w, label="Arrow Flight Buffers", color=EMERALD)
    ax.set_ylim(0, 820)
    ax.set_xticks(x, labels)
    ax.set_title("Peak Client Memory (MB)", fontsize=13, fontweight="bold", pad=12, color=TEXT)
    ax.set_ylabel("Peak RAM MB (lower is better)", fontsize=11)
    ax.grid(axis="y", alpha=0.4)
    for bars in (b1, b2, b3):
        for bar in bars:
            h = bar.get_height()
            ax.text(bar.get_x() + bar.get_width()/2, h + 14, f"{h:.0f}", ha="center", va="bottom", fontsize=9, fontweight="bold", color=TEXT)

    fig.suptitle(
        "Experiment 1: The Serialization Tax — JSON REST vs NDJSON vs Apache Arrow Flight (50k–500k Rows)",
        fontsize=16, fontweight="bold", color=TEXT, y=0.98
    )
    plt.tight_layout(rect=[0, 0.02, 1, 0.92])
    fig.savefig(CHARTS / "exp1_serialization_tax.png", facecolor=BG, metadata={})
    plt.close(fig)


def make_exp2_chart():
    fig, axes = plt.subplots(1, 2, figsize=(16, 6.2), dpi=120)
    fig.patch.set_facecolor(BG)
    e2 = BENCH["exp2"]
    modes = ["Full JSON REST\n+ Client Filter", "Single-Stream\nArrow Flight (Full)", "4-Part Parallel Flight\n+ Pushdown"]
    lats = [
        e2["full_json_client_filter"]["latency_ms"],
        e2["single_flight_full"]["latency_ms"],
        e2["parallel_4part_flight_pushdown"]["latency_ms"],
    ]
    wires = [
        e2["full_json_client_filter"]["wire_mb"],
        e2["single_flight_full"]["wire_mb"],
        e2["parallel_4part_flight_pushdown"]["wire_mb"],
    ]
    cols = [CORAL, CYAN, EMERALD]

    ax = axes[0]
    bars = ax.bar(modes, lats, color=cols, width=0.52)
    ax.set_yscale("log")
    ax.set_ylim(5, 9000)
    ax.set_title("Agent Tool-Call Latency (ms, log scale)", fontsize=14, fontweight="bold", pad=12)
    ax.set_ylabel("Milliseconds (lower is better)", fontsize=11)
    ax.grid(axis="y", alpha=0.4)
    for bar, v in zip(bars, lats):
        ax.text(bar.get_x() + bar.get_width()/2, v * 1.18, f"{v:,.2f} ms", ha="center", va="bottom", fontsize=11, fontweight="bold", color=TEXT)
    ax.annotate(
        f"{e2['speedup_vs_json']}x faster\nvs JSON REST",
        xy=(2, lats[2]), xytext=(1.35, 600),
        arrowprops=dict(arrowstyle="->", color=EMERALD, lw=2),
        fontsize=12, fontweight="bold", color=EMERALD, ha="center",
        bbox=dict(boxstyle="round,pad=0.4", facecolor=BG, edgecolor=EMERALD, lw=1.5),
    )

    ax = axes[1]
    bars = ax.bar(modes, wires, color=cols, width=0.52)
    ax.set_ylim(0, 165)
    ax.set_title("Wire Bytes Transferred (MB) · 27,266 SLA Breaches", fontsize=14, fontweight="bold", pad=12)
    ax.set_ylabel("Megabytes on Wire (lower is better)", fontsize=11)
    ax.grid(axis="y", alpha=0.4)
    for bar, v in zip(bars, wires):
        ax.text(bar.get_x() + bar.get_width()/2, v + 3.5, f"{v:.2f} MB", ha="center", va="bottom", fontsize=11, fontweight="bold", color=TEXT)
    ax.annotate(
        f"-{e2['wire_reduction_vs_json_pct']}% wire bytes\n(139.68 MB -> 1.42 MB)",
        xy=(2, wires[2] + 3), xytext=(1.35, 95),
        arrowprops=dict(arrowstyle="->", color=CYAN, lw=2),
        fontsize=12, fontweight="bold", color=CYAN, ha="center",
        bbox=dict(boxstyle="round,pad=0.4", facecolor=BG, edgecolor=CYAN, lw=1.5),
    )

    fig.suptitle(
        "Experiment 2: Parallel 4-Partition GetFlightInfo + Column Projection & Predicate Pushdown",
        fontsize=16, fontweight="bold", color=TEXT, y=0.98
    )
    plt.tight_layout(rect=[0, 0.02, 1, 0.92])
    fig.savefig(CHARTS / "exp2_parallel_pushdown.png", facecolor=BG, metadata={})
    plt.close(fig)


def make_exp3_chart():
    fig, axes = plt.subplots(1, 2, figsize=(16, 6.2), dpi=120)
    fig.patch.set_facecolor(BG)
    e3 = BENCH["exp3"]
    qs = e3["queries"]
    q_labels = [f"{q['id']}: {q['name'].split(' ')[0]} {q['name'].split(' ')[1]}" for q in qs]
    x = np.arange(len(qs))
    w = 0.34

    ax = axes[0]
    j_e2e = [q["json_e2e_ms"] for q in qs]
    f_e2e = [q["flight_duckdb_e2e_ms"] for q in qs]
    b1 = ax.bar(x - w/2, j_e2e, w, label="JSON REST + Dict Materialization + SQL", color=CORAL)
    b2 = ax.bar(x + w/2, f_e2e, w, label="Arrow Flight + Zero-Copy DuckDB SQL", color=EMERALD)
    ax.set_ylim(0, 4600)
    ax.set_xticks(x, q_labels)
    ax.set_title("End-to-End Agent Analytical Query Latency (ms)", fontsize=14, fontweight="bold", pad=12)
    ax.set_ylabel("Milliseconds (lower is better)", fontsize=11)
    ax.grid(axis="y", alpha=0.4)
    for bar, v in zip(b1, j_e2e):
        ax.text(bar.get_x() + bar.get_width()/2, v + 80, f"{v:,.0f} ms", ha="center", va="bottom", fontsize=10, fontweight="bold", color=CORAL)
    for bar, v, q in zip(b2, f_e2e, qs):
        ax.text(bar.get_x() + bar.get_width()/2, v + 80, f"{v:.1f} ms\n({q['e2e_speedup']}x)", ha="center", va="bottom", fontsize=10, fontweight="bold", color=EMERALD)
    ax.legend(facecolor=BG, edgecolor=GRID, fontsize=10, loc="upper right")

    ax = axes[1]
    q1 = qs[0]
    cats = ["JSON REST Path\n(3,753 ms total)", "Arrow Flight + DuckDB\n(69.2 ms total)"]
    fetch_vals = [q1["json_fetch_ms"], q1["flight_fetch_ms"]]
    mat_vals = [q1["json_materialize_ms"], q1["zero_copy_register_ms"]]
    sql_vals = [q1["duckdb_sql_ms"], q1["duckdb_sql_ms"]]
    ax.barh(cats, fetch_vals, color=CORAL, label="Network + Parse/Decode")
    ax.barh(cats, mat_vals, left=fetch_vals, color=AMBER, label="Materialize / Zero-Copy Register")
    ax.barh(cats, sql_vals, left=np.array(fetch_vals) + np.array(mat_vals), color=CYAN, label="DuckDB Vectorized SQL")
    ax.set_xlim(0, 4400)
    ax.set_title("Where Time Goes on Q1 (500k-Row Aggregation)", fontsize=14, fontweight="bold", pad=12)
    ax.set_xlabel("Milliseconds", fontsize=11)
    ax.grid(axis="x", alpha=0.4)
    ax.text(q1["json_e2e_ms"] + 60, 0, f"{q1['json_e2e_ms']:,.0f} ms", va="center", fontsize=11, fontweight="bold", color=CORAL)
    ax.text(q1["flight_duckdb_e2e_ms"] + 60, 1, f"{q1['flight_duckdb_e2e_ms']:.1f} ms (SQL: {q1['duckdb_sql_ms']} ms)", va="center", fontsize=11, fontweight="bold", color=EMERALD)
    ax.legend(facecolor=BG, edgecolor=GRID, fontsize=10, loc="lower right")

    fig.suptitle(
        "Experiment 3: Zero-Copy Arrow -> DuckDB Agent Analytical Queries (100% Exact Parity Across All 3 Queries)",
        fontsize=16, fontweight="bold", color=TEXT, y=0.98
    )
    plt.tight_layout(rect=[0, 0.02, 1, 0.92])
    fig.savefig(CHARTS / "exp3_zerocopy_duckdb.png", facecolor=BG, metadata={})
    plt.close(fig)


def make_architecture_diagram():
    fig, ax = plt.subplots(figsize=(16, 9), dpi=120)
    fig.patch.set_facecolor(BG)
    ax.set_facecolor(BG)
    ax.set_xlim(0, 16)
    ax.set_ylim(0, 9)
    ax.axis("off")

    def box(x, y, w, h, title, body, edge=CYAN, fill=PANEL, title_color=None):
        rect = patches.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.12,rounding_size=0.18",
                                      facecolor=fill, edgecolor=edge, linewidth=2.2)
        ax.add_patch(rect)
        ax.text(x + w/2, y + h - 0.30, title, ha="center", va="top", fontsize=12.5, fontweight="bold", color=title_color or edge)
        ax.text(x + w/2, y + h/2 - 0.16, body, ha="center", va="center", fontsize=10, color="#CBD5E1", linespacing=1.45)

    def arrow(x1, y1, x2, y2, color=CYAN, label=""):
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                    arrowprops=dict(arrowstyle="-|>,head_length=0.7,head_width=0.35", color=color, lw=2.3))
        if label:
            ax.text((x1 + x2)/2, (y1 + y2)/2 + 0.34, label, ha="center", va="bottom",
                    fontsize=9.5, fontweight="bold", color=color,
                    bbox=dict(boxstyle="round,pad=0.2", facecolor=BG, edgecolor="none"))

    ax.text(8, 8.55, "Apache Arrow & Arrow Flight Architecture for High-Speed AI Data Access",
            ha="center", va="center", fontsize=19, fontweight="bold", color=TEXT)
    ax.text(8, 8.12, "Meridian Telemetry & Freight Systems · 500,000 Rows · Zero Serialization Tax · Zero-Copy DuckDB Handoff",
            ha="center", va="center", fontsize=11.5, color=MUTED)

    box(0.5, 5.8, 3.2, 1.75, "1. Parquet Data Lake", "4 Regional Hub Partitions\n500,000 rows x 12 cols\nNA-EAST · NA-WEST\nEU-CENTRAL · APAC-SOUTH", edge=MUTED)
    box(4.6, 5.8, 3.5, 1.75, "Legacy JSON REST Server", "Row-by-row JSON encode\n139.68 MB UTF-8 text\nHigh CPU serialization tax\nFastAPI /api/rest/telemetry", edge=CORAL)
    box(9.0, 5.8, 3.3, 1.75, "Agent JSON Deserializer", "json.loads() -> 500k dicts\n688.5 MB Peak Python RAM\n3,259 ms transfer + parse\n+930 ms dict->table copy", edge=CORAL)
    box(13.0, 5.8, 2.5, 1.75, "Slow Agent Tool", "3,753 ms E2E SQL\nHigh GC pressure\n153k rows/sec\nContext delays", edge=CORAL)

    arrow(3.7, 6.68, 4.6, 6.68, CORAL, "Row Copy")
    arrow(8.1, 6.68, 9.0, 6.68, CORAL, "139.7 MB JSON")
    arrow(12.3, 6.68, 13.0, 6.68, CORAL, "Dicts")

    ax.plot([0.5, 15.5], [5.25, 5.25], color=GRID, lw=1.4, linestyle="--")
    ax.text(8, 5.25, "  ZERO-COPY COLUMNAR FLIGHT PATH (109x FASTER TRANSFER · 99% WIRE REDUCTION WITH PUSHDOWN)  ",
            ha="center", va="center", fontsize=10.5, fontweight="bold", color=EMERALD,
            bbox=dict(boxstyle="round,pad=0.3", facecolor=BG, edgecolor=EMERALD, lw=1.2))

    box(0.5, 2.4, 3.2, 2.2, "1. Columnar Arrow Store", "Pre-aligned Arrow Buffers\n4 Regional Hub Partitions\nPredicate & Column Pushdown\nZero row-object overhead", edge=CYAN)
    box(4.6, 2.4, 3.6, 2.2, "2. Arrow Flight gRPC (:8816)", "GetFlightInfo -> 4 Endpoints\nDoGet RecordBatch Streams\nBinary Arrow IPC over HTTP/2\n48.9 MB full / 1.42 MB pushdown", edge=EMERALD)
    box(9.1, 2.4, 3.2, 2.2, "3. Parallel Flight Client", "4 Concurrent Worker Streams\n29.9 ms full / 17.4 ms pushdown\n48.9 MB off-heap Arrow RAM\n16.72M rows/sec throughput", edge=CYAN)
    box(13.15, 2.4, 2.45, 2.2, "4. Zero-Copy DuckDB", "register('telemetry', tbl)\nZero bytes copied\n5.0 - 8.5 ms SQL agg\n67 - 71 ms E2E Agent", edge=AMBER)

    arrow(3.7, 3.5, 4.6, 3.5, CYAN, "Zero-Copy")
    arrow(8.2, 3.5, 9.1, 3.5, EMERALD, "gRPC IPC")
    arrow(12.3, 3.5, 13.15, 3.5, AMBER, "Pointer")

    metrics = [
        ("109.0x Faster", "500k rows in 29.9 ms vs 3,259 ms", EMERALD),
        ("184.6x Faster", "4-Part Parallel + Pushdown (17.4 ms)", CYAN),
        ("-99.0% Wire Bytes", "1.42 MB vs 139.68 MB JSON REST", AMBER),
        ("-92.9% Client RAM", "48.9 MB Arrow vs 688.5 MB dicts", EMERALD),
    ]
    for idx, (m_val, m_sub, m_col) in enumerate(metrics):
        bx = 0.5 + idx * 3.8
        box(bx, 0.55, 3.55, 1.25, m_val, m_sub, edge=m_col, fill="#0D1628")

    fig.savefig(DIAGRAMS / "architecture.png", facecolor=BG, metadata={})
    plt.close(fig)


if __name__ == "__main__":
    make_exp1_chart()
    make_exp2_chart()
    make_exp3_chart()
    make_architecture_diagram()
    print("Generated 3 charts + architecture.png cleanly.")
