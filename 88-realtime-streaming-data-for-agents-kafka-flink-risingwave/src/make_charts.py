"""Generate 4 crisp dark-theme (#0B1120) charts & architecture diagram for Lesson 88."""
from __future__ import annotations

import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np

BASE = Path(__file__).resolve().parent.parent
DATA = json.loads((BASE / "data/benchmark_results.json").read_text(encoding="utf-8"))
OUT = BASE / "charts"
OUT.mkdir(parents=True, exist_ok=True)

BG = "#0B1120"
PANEL = "#111A2E"
BORDER = "#1E293B"
WHITE = "#F8FAFC"
MUTED = "#94A3B8"
CYAN = "#06B6D4"
EMERALD = "#10B981"
AMBER = "#F59E0B"
ROSE = "#F43F5E"

plt.rcParams.update({
    "figure.facecolor": BG,
    "axes.facecolor": PANEL,
    "axes.edgecolor": BORDER,
    "axes.labelcolor": WHITE,
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "text.color": WHITE,
    "font.family": "DejaVu Sans",
})


def make_arch_diagram():
    fig, ax = plt.subplots(figsize=(16, 8.2), dpi=120)
    fig.patch.set_facecolor(BG)
    ax.set_facecolor(BG)
    ax.set_xlim(0, 16)
    ax.set_ylim(0, 8.2)
    ax.axis("off")

    ax.text(0.4, 7.65, "2026 Real-Time Streaming Data Stack for Operational AI Agents", fontsize=22, fontweight="bold", color=WHITE)
    ax.text(0.4, 7.22, "VeloGrid Freight & Fleet  |  Replacing 24h Batch ETL with Sub-Second Stateful Context & Live Vector RAG", fontsize=12.5, color=MUTED)

    def box(x, y, w, h, title, subtitle, lines, edge_col, tag):
        r = patches.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.06,rounding_size=0.18", facecolor=PANEL, edgecolor=edge_col, linewidth=2.4)
        ax.add_patch(r)
        ax.add_patch(patches.Rectangle((x + 0.05, y + h - 0.14), w - 0.1, 0.12, facecolor=edge_col, edgecolor="none"))
        ax.text(x + 0.22, y + h - 0.44, tag, fontsize=9.5, fontweight="bold", color=edge_col)
        ax.text(x + 0.22, y + h - 0.82, title, fontsize=14, fontweight="bold", color=WHITE)
        ax.text(x + 0.22, y + h - 1.14, subtitle, fontsize=10, color=MUTED)
        cy = y + h - 1.56
        for ln in lines:
            ax.text(x + 0.22, cy, "• " + ln, fontsize=10.2, color="#E2E8F0")
            cy -= 0.36

    # Column 1: Live Event Producers
    box(0.4, 1.3, 3.1, 5.4, "Event Producers", "Live operational signals", [
        "EV van & dock telemetry",
        "Inverter voltage & queue",
        "Hub bay status flips",
        "Dispatcher incident notes",
        "Account override bursts",
        "Sub-second emission",
    ], AMBER, "1. LIVE SOURCES")

    # Column 2: Kafka / Redpanda
    box(4.1, 1.3, 3.1, 5.4, "Kafka / Redpanda", "Durable event backbone", [
        "Topic: fleet.telemetry",
        "Topic: hub.inventory_state",
        "Topic: ops.incident_notes",
        "Partitioned by hub_id",
        "Ordered replayable log",
        "Zero polling overhead",
    ], CYAN, "2. EVENT BACKBONE")

    # Column 3 Top: Flink Agents
    box(7.8, 4.15, 3.8, 2.55, "Apache Flink Agents", "Stateful event-driven engine", [
        "5-min sliding windows",
        "Exactly-once checkpoints",
        "Multi-signal cascade rules",
    ], ROSE, "3A. STATEFUL STREAM AGENTS")

    # Column 3 Bottom: RisingWave v2.6
    box(7.8, 1.3, 3.8, 2.55, "RisingWave v2.6+", "Streaming DB + Vector RAG", [
        "Incremental MVs in SQL",
        "Native HNSW vector index",
        "5.6 ms incremental upsert",
    ], EMERALD, "3B. STREAMING VECTOR DB")

    # Column 4: Operational AI Agent
    box(12.2, 1.3, 3.4, 5.4, "Operational Agent", "Sub-second dispatch & guard", [
        "Live hub health MV",
        "Time-aware vector RAG",
        "0.18s p99 context lag",
        "100% Exp 1 accuracy",
        "0% stale-action errors",
        "Safe reroute / freeze",
    ], CYAN, "4. LIVE AI AGENT")

    # Arrows
    arrow_kw = dict(arrowstyle="-|>,head_width=0.35,head_length=0.55", lw=2.4)
    ax.annotate("", xy=(4.05, 4.0), xytext=(3.55, 4.0), arrowprops=dict(color=AMBER, **arrow_kw))
    ax.annotate("", xy=(7.75, 5.4), xytext=(7.25, 4.5), arrowprops=dict(color=CYAN, **arrow_kw))
    ax.annotate("", xy=(7.75, 2.6), xytext=(7.25, 3.5), arrowprops=dict(color=CYAN, **arrow_kw))
    ax.annotate("", xy=(12.15, 4.7), xytext=(11.65, 5.4), arrowprops=dict(color=ROSE, **arrow_kw))
    ax.annotate("", xy=(12.15, 3.3), xytext=(11.65, 2.6), arrowprops=dict(color=EMERALD, **arrow_kw))

    # Bottom contrast bar
    ax.add_patch(patches.FancyBboxPatch((0.4, 0.25), 15.2, 0.72, boxstyle="round,pad=0.04,rounding_size=0.14", facecolor="#131F36", edgecolor=BORDER, linewidth=1.6))
    ax.text(0.7, 0.54, "VS LEGACY BATCH ETL:", fontsize=11, fontweight="bold", color=ROSE)
    ax.text(2.85, 0.54, "Daily Batch (24h): 70.0% stale errors (41,550s lag)  |  Hourly Micro-Batch (60m): 35.0% stale errors (1,770s lag)  |  Streaming: 0.0% stale errors (0.18s lag)", fontsize=9.8, color="#E2E8F0")

    fig.tight_layout(pad=0.4)
    fig.savefig(OUT / "arch_streaming_stack.png", dpi=120, facecolor=BG)
    plt.close(fig)


def make_exp1_chart():
    s = DATA["exp1"]["summary"]
    labels = ["Daily Batch\nETL (24h)", "Hourly\nMicro-Batch (60m)", "Real-Time\nStreaming + RAG"]
    keys = ["daily_batch", "hourly_microbatch", "realtime_streaming"]
    acc = [s[k]["accuracy_pct"] for k in keys]
    stale = [s[k]["stale_error_rate_pct"] for k in keys]
    p50 = [s[k]["lag_p50_sec"] for k in keys]
    p99 = [s[k]["lag_p99_sec"] for k in keys]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15.5, 6.8), dpi=120)
    fig.patch.set_facecolor(BG)

    x = np.arange(len(labels))
    w = 0.34
    b1 = ax1.bar(x - w/2, acc, w, label="Decision Accuracy (%)", color=EMERALD, edgecolor=WHITE, linewidth=0.6)
    b2 = ax1.bar(x + w/2, stale, w, label="Stale-Action Error Rate (%)", color=ROSE, edgecolor=WHITE, linewidth=0.6)
    ax1.set_title("Exp 1A: Decision Accuracy vs Stale-Action Errors (60 Tasks)", fontsize=14, fontweight="bold", pad=14)
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=11.5, color=WHITE)
    ax1.set_ylim(0, 118)
    ax1.set_ylabel("Percentage (%)", fontsize=11.5)
    ax1.grid(axis="y", color=BORDER, linestyle="--", alpha=0.7)
    ax1.legend(facecolor=BG, edgecolor=BORDER, fontsize=10.5, loc="upper left")
    for bar in b1:
        h = bar.get_height()
        ax1.text(bar.get_x() + bar.get_width()/2, h + 2.2, f"{h:.1f}%", ha="center", va="bottom", fontsize=11.5, fontweight="bold", color=EMERALD)
    for bar in b2:
        h = bar.get_height()
        ax1.text(bar.get_x() + bar.get_width()/2, h + 2.2, f"{h:.1f}%", ha="center", va="bottom", fontsize=11.5, fontweight="bold", color=ROSE)

    b3 = ax2.bar(x - w/2, p50, w, label="p50 Context Lag (sec)", color=CYAN, edgecolor=WHITE, linewidth=0.6)
    b4 = ax2.bar(x + w/2, p99, w, label="p99 Context Lag (sec)", color=AMBER, edgecolor=WHITE, linewidth=0.6)
    ax2.set_yscale("log")
    ax2.set_ylim(0.05, 300000)
    ax2.set_title("Exp 1B: Context Freshness Lag (Log Scale, Seconds)", fontsize=14, fontweight="bold", pad=14)
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels, fontsize=11.5, color=WHITE)
    ax2.set_ylabel("Freshness Lag (seconds, log scale)", fontsize=11.5)
    ax2.grid(axis="y", color=BORDER, linestyle="--", alpha=0.7)
    ax2.legend(facecolor=BG, edgecolor=BORDER, fontsize=10.5, loc="upper right")
    for bar in b3:
        h = bar.get_height()
        lbl = f"{h:.2f}s" if h < 10 else f"{int(round(h)):,}s"
        ax2.text(bar.get_x() + bar.get_width()/2, h * 1.28, lbl, ha="center", va="bottom", fontsize=10.5, fontweight="bold", color=CYAN)
    for bar in b4:
        h = bar.get_height()
        lbl = f"{h:.2f}s" if h < 10 else f"{int(round(h)):,}s"
        ax2.text(bar.get_x() + bar.get_width()/2, h * 1.28, lbl, ha="center", va="bottom", fontsize=10.5, fontweight="bold", color=AMBER)

    fig.suptitle("VeloGrid Freight & Fleet — Batch ETL vs Micro-Batch vs Real-Time Streaming Context", fontsize=17, fontweight="bold", color=WHITE, y=0.98)
    fig.tight_layout(rect=[0, 0, 1, 0.93])
    fig.savefig(OUT / "exp1_freshness_accuracy.png", dpi=120, facecolor=BG)
    plt.close(fig)


def make_exp2_chart():
    e2 = DATA["exp2"]
    keys = ["batch_snapshot", "stateless_point", "stateful_window"]
    labels = ["Hourly Batch\nSnapshot", "Stateless Point\nLookup", "5-Min Stateful Window\n+ Live Vector RAG"]
    prec = [e2[k]["precision_pct"] for k in keys]
    rec = [e2[k]["recall_pct"] for k in keys]
    f1 = [e2[k]["f1_pct"] for k in keys]

    fig, ax = plt.subplots(figsize=(15.0, 6.8), dpi=120)
    fig.patch.set_facecolor(BG)
    x = np.arange(len(labels))
    w = 0.24

    b1 = ax.bar(x - w, prec, w, label="Precision (%)", color=CYAN, edgecolor=WHITE, linewidth=0.6)
    b2 = ax.bar(x, rec, w, label="Recall (%)", color=AMBER, edgecolor=WHITE, linewidth=0.6)
    b3 = ax.bar(x + w, f1, w, label="F1 Score (%)", color=EMERALD, edgecolor=WHITE, linewidth=0.6)

    ax.set_title("Exp 2: Cascading Multi-Signal Anomaly & Fraud-Burst Detection (30 Scenarios)", fontsize=16, fontweight="bold", pad=16)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=12.5, color=WHITE)
    ax.set_ylim(0, 118)
    ax.set_ylabel("Score (%)", fontsize=12)
    ax.grid(axis="y", color=BORDER, linestyle="--", alpha=0.7)
    ax.legend(facecolor=BG, edgecolor=BORDER, fontsize=11.5, loc="upper left")

    for bars, col in [(b1, CYAN), (b2, AMBER), (b3, EMERALD)]:
        for bar in bars:
            h = bar.get_height()
            ax.text(bar.get_x() + bar.get_width()/2, h + 2.2, f"{h:.1f}%", ha="center", va="bottom", fontsize=11.5, fontweight="bold", color=col)

    # Confusion callout box
    note_txt = (
        "Scenario Breakdown (15 True Cascades + 15 Benign Noise):\n"
        "• Batch Snapshot:   TP=0,  FP=0, FN=15  (misses every live 5-min cascade)\n"
        "• Stateless Lookup: TP=5,  FP=8, FN=10  (false alarms on noise; misses multi-event sequences)\n"
        "• Stateful Window:  TP=15, FP=0, FN=0   (correlates 3+ signals across 5-min window + live notes)"
    )
    ax.text(0.02, 0.72, note_txt, transform=ax.transAxes, fontsize=10.8, color="#E2E8F0",
            bbox=dict(boxstyle="round,pad=0.55", facecolor="#0D1628", edgecolor=CYAN, linewidth=1.4))

    fig.tight_layout()
    fig.savefig(OUT / "exp2_stateful_window.png", dpi=120, facecolor=BG)
    plt.close(fig)


def make_exp3_chart():
    rows = DATA["exp3"]["scaling"]
    sizes = [r["corpus_size"] for r in rows]
    inc_ms = [r["incremental_burst_ms"] for r in rows]
    batch_ms = [r["batch_reindex_ms"] for r in rows]
    speedups = [r["speedup_x"] for r in rows]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15.5, 6.8), dpi=120)
    fig.patch.set_facecolor(BG)

    ax1.plot(sizes, batch_ms, marker="o", markersize=9, linewidth=3, color=ROSE, label="Full Batch Re-Index (all docs)")
    ax1.plot(sizes, inc_ms, marker="s", markersize=9, linewidth=3, color=EMERALD, label="Incremental Streaming Upsert (5-event burst)")
    ax1.fill_between(sizes, inc_ms, batch_ms, color=ROSE, alpha=0.10)
    ax1.set_title("Exp 3A: Real CPU Update Latency (ms) — BAAI/bge-small-en-v1.5", fontsize=13.5, fontweight="bold", pad=14)
    ax1.set_xlabel("Active Incident Corpus Size (documents)", fontsize=11.5)
    ax1.set_ylabel("Wall-Clock CPU Latency (ms)", fontsize=11.5)
    ax1.set_xticks(sizes)
    ax1.grid(color=BORDER, linestyle="--", alpha=0.7)
    ax1.legend(facecolor=BG, edgecolor=BORDER, fontsize=10.5, loc="upper left")

    for s, bm, im in zip(sizes, batch_ms, inc_ms):
        ax1.text(s, bm + 180, f"{bm:,.0f} ms", ha="center", va="bottom", fontsize=10.5, fontweight="bold", color=ROSE)
        ax1.text(s, im + 140, f"{im:.1f} ms", ha="center", va="bottom", fontsize=10.5, fontweight="bold", color=EMERALD)

    bars = ax2.bar([str(s) for s in sizes], speedups, width=0.52, color=CYAN, edgecolor=WHITE, linewidth=0.7)
    ax2.set_title("Exp 3B: Incremental Streaming Speedup Factor (x Faster)", fontsize=13.5, fontweight="bold", pad=14)
    ax2.set_xlabel("Active Incident Corpus Size (documents)", fontsize=11.5)
    ax2.set_ylabel("Speedup Over Periodic Batch Re-Index (x)", fontsize=11.5)
    ax2.set_ylim(0, max(speedups) * 1.22)
    ax2.grid(axis="y", color=BORDER, linestyle="--", alpha=0.7)
    for bar, r in zip(bars, rows):
        h = bar.get_height()
        ax2.text(bar.get_x() + bar.get_width()/2, h + 4, f"{h:.1f}x\n({r['compute_reduction_pct']:.1f}% saved)", ha="center", va="bottom", fontsize=10.8, fontweight="bold", color=AMBER)

    fig.suptitle("Incremental Streaming Vector Upsert vs Periodic Full Batch Re-Index (100% Local CPU)", fontsize=16.5, fontweight="bold", color=WHITE, y=0.98)
    fig.tight_layout(rect=[0, 0, 1, 0.93])
    fig.savefig(OUT / "exp3_incremental_vs_batch.png", dpi=120, facecolor=BG)
    plt.close(fig)


if __name__ == "__main__":
    make_arch_diagram()
    make_exp1_chart()
    make_exp2_chart()
    make_exp3_chart()
    print(f"Generated all 4 charts in {OUT}")
