"""Generate 3 crisp dark-theme benchmark charts and 1 architecture diagram for Lesson 116."""
from __future__ import annotations

import json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
DATA = json.loads((ROOT / "data" / "benchmark_results.json").read_text(encoding="utf-8"))
CHARTS = ROOT / "charts"
DIAGS = ROOT / "diagrams"
CHARTS.mkdir(parents=True, exist_ok=True)
DIAGS.mkdir(parents=True, exist_ok=True)

BG = "#0B1120"
PANEL = "#111A2E"
BORDER = "#24334D"
WHITE = "#F8FAFC"
MUTED = "#94A3B8"
CYAN = "#38BDF8"
EMERALD = "#10B981"
AMBER = "#F59E0B"
ROSE = "#F43F5E"

plt.rcParams.update({
    "figure.facecolor": BG,
    "axes.facecolor": PANEL,
    "axes.edgecolor": BORDER,
    "axes.labelcolor": WHITE,
    "xtick.color": WHITE,
    "ytick.color": WHITE,
    "text.color": WHITE,
    "font.family": "DejaVu Sans",
    "axes.grid": True,
    "grid.color": "#1E293B",
    "grid.linestyle": "--",
    "grid.alpha": 0.6,
})

# ---- Chart 1: Exp 1 — MTTD (log scale) & Alert-Storm Triggers ----
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.5, 6.2), dpi=160)
fig.patch.set_facecolor(BG)

labels = ["Hourly Batch\nPolling", "Naive Firehose\nAgent", "Stateful Windowed\nEvent-Driven"]
e1 = DATA["exp1"]
mttd_vals = [e1["batch_hourly"]["mean_mttd_sec"], e1["naive_firehose"]["mean_mttd_sec"], e1["stateful_windowed"]["mean_mttd_sec"]]
trig_vals = [e1["batch_hourly"]["agent_triggers"], e1["naive_firehose"]["agent_triggers"], e1["stateful_windowed"]["agent_triggers"]]
colors = [AMBER, ROSE, EMERALD]

bars1 = ax1.bar(labels, mttd_vals, color=colors, width=0.52, edgecolor="#0F172A", linewidth=1.2)
ax1.set_yscale("log")
ax1.set_ylim(0.5, 12000)
ax1.set_ylabel("Mean Time to Detect (seconds, log scale)", fontsize=11, fontweight="bold")
ax1.set_title("Detection Latency (MTTD) — 483x Faster than Batch", fontsize=13, fontweight="bold", pad=12, color=CYAN)
for bar, val in zip(bars1, mttd_vals):
    lbl = f"{val:,.0f}s\n({val/60:.1f} min)" if val >= 60 else f"{val:.1f}s"
    ax1.text(bar.get_x() + bar.get_width() / 2, val * 1.22, lbl, ha="center", va="bottom", fontsize=10.5, fontweight="bold", color=WHITE)

bars2 = ax2.bar(labels, trig_vals, color=colors, width=0.52, edgecolor="#0F172A", linewidth=1.2)
ax2.axhline(18, color=CYAN, linestyle=":", linewidth=2.0, label="Ground Truth: 18 Real Incidents")
ax2.set_ylim(0, 1020)
ax2.set_ylabel("Total Agent Investigations Triggered", fontsize=11, fontweight="bold")
ax2.set_title("Alert-Storm Suppression across 12,000 Events", fontsize=13, fontweight="bold", pad=12, color=CYAN)
ax2.legend(loc="upper right", facecolor=PANEL, edgecolor=BORDER, fontsize=9.5)
for bar, val, key in zip(bars2, trig_vals, ["batch_hourly", "naive_firehose", "stateful_windowed"]):
    wasted = e1[key]["false_or_duplicate_triggers"]
    note = f"{val} runs\n({wasted} wasted)" if wasted > 0 else f"{val} runs\n(0 wasted!)"
    ax2.text(bar.get_x() + bar.get_width() / 2, val + 22, note, ha="center", va="bottom", fontsize=10.5, fontweight="bold", color=WHITE)

fig.suptitle("Experiment 1 — Detection Speed vs. Alert-Storm Suppression (Anchorpoint Commerce, 12,000 Events)", fontsize=14.5, fontweight="bold", y=0.98)
fig.tight_layout(rect=[0, 0, 1, 0.93])
fig.savefig(CHARTS / "exp1_mttd_and_alert_storm.png", facecolor=BG, dpi=160)
plt.close(fig)

# ---- Chart 2: Exp 2 — Crash Recovery Replay & DLQ Isolation ----
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.5, 6.2), dpi=160)
fig.patch.set_facecolor(BG)

e2 = DATA["exp2_crash_recovery"]
cats = ["Events\nProcessed", "Real Incidents\nRecovered", "Duplicate\nTriggers", "Poison Pills\nIsolated (DLQ)"]
stateful_pct = [100.0, 100.0, 0.0, e2["dlq_isolation_pct"]]
naive_pct = [100.0, 100.0, 100.0, 0.0]  # Naive has 439 dup triggers (capped visual), 0% DLQ isolation

x = np.arange(2)
w = 0.34
b1 = ax1.bar(x - w/2, [e2["naive_restart_duplicate_triggers"], e2["naive_poison_crashes"]], w, color=ROSE, label="Naive Firehose (No Offsets / No DLQ)")
b2 = ax1.bar(x + w/2, [e2["duplicate_triggers_after_restart"], 0], w, color=EMERALD, label="Stateful Windowed (Committed Offsets + DLQ)")
ax1.set_xticks(x)
ax1.set_xticklabels(["Duplicate Triggers\nAfter Mid-Stream Crash", "Unhandled Poison-Pill\nConsumer Crashes"], fontsize=11)
ax1.set_ylim(0, 520)
ax1.set_ylabel("Failure Count (Lower is Better)", fontsize=11, fontweight="bold")
ax1.set_title("Mid-Stream Crash @ Event #6,000 & Poison Pills", fontsize=13, fontweight="bold", pad=12, color=CYAN)
ax1.legend(loc="upper right", facecolor=PANEL, edgecolor=BORDER, fontsize=9.5)
for bar in b1:
    h = bar.get_height()
    ax1.text(bar.get_x() + bar.get_width()/2, h + 10, f"{int(h)}", ha="center", va="bottom", fontsize=11, fontweight="bold", color=ROSE)
for bar in b2:
    h = bar.get_height()
    ax1.text(bar.get_x() + bar.get_width()/2, h + 10, f"{int(h)}", ha="center", va="bottom", fontsize=11, fontweight="bold", color=EMERALD)

# Right panel: Phase 1 + Phase 2 exact recovery breakdown
phases = ["Phase 1\n(Events 1-6,000)", "Phase 2 Resume\n(Events 6,001-12,000)", "Combined\nTotal"]
inc_counts = [e2["phase1_incidents"], e2["phase2_incidents"], e2["unique_incidents_recovered"]]
dlq_counts = [20, 20, e2["dlq_poison_pills_isolated"]]
px = np.arange(len(phases))
p1 = ax2.bar(px - 0.18, inc_counts, 0.34, color=EMERALD, label="Clean Incidents Triggered")
p2 = ax2.bar(px + 0.18, dlq_counts, 0.34, color=AMBER, label="Poison Pills Quarantined to events.dlq")
ax2.set_xticks(px)
ax2.set_xticklabels(phases, fontsize=10.5)
ax2.set_ylim(0, 48)
ax2.set_ylabel("Count", fontsize=11, fontweight="bold")
ax2.set_title("Committed-Offset Resume: 0 Lost, 0 Dups, 40/40 DLQ", fontsize=13, fontweight="bold", pad=12, color=CYAN)
ax2.legend(loc="upper left", facecolor=PANEL, edgecolor=BORDER, fontsize=9.5)
for bars in (p1, p2):
    for bar in bars:
        h = bar.get_height()
        ax2.text(bar.get_x() + bar.get_width()/2, h + 1.0, f"{int(h)}", ha="center", va="bottom", fontsize=10.5, fontweight="bold", color=WHITE)

fig.suptitle("Experiment 2 — Crash-Recovery Replay from Committed Offsets & Dead-Letter Queue Isolation", fontsize=14.5, fontweight="bold", y=0.98)
fig.tight_layout(rect=[0, 0, 1, 0.93])
fig.savefig(CHARTS / "exp2_crash_recovery_and_dlq.png", facecolor=BG, dpi=160)
plt.close(fig)

# ---- Chart 3: Exp 3 — Token Spend & Local CPU Performance ----
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.5, 6.2), dpi=160)
fig.patch.set_facecolor(BG)

e3 = DATA["exp3_performance"]
tok_labels = ["Naive Firehose\nAgent", "Hourly Batch\nPolling", "Stateful Windowed\nEvent-Driven"]
tok_vals = [e1["naive_firehose"]["estimated_tokens"] / 1000.0, e1["batch_hourly"]["estimated_tokens"] / 1000.0, e1["stateful_windowed"]["estimated_tokens"] / 1000.0]
tok_cols = [ROSE, AMBER, EMERALD]
tb = ax1.bar(tok_labels, tok_vals, color=tok_cols, width=0.52, edgecolor="#0F172A", linewidth=1.2)
ax1.set_ylim(0, 1900)
ax1.set_ylabel("Estimated Investigation Tokens (Thousands)", fontsize=11, fontweight="bold")
ax1.set_title(f"LLM Token Spend — {e3['token_savings_pct']:.1f}% Reduction vs. Firehose", fontsize=13, fontweight="bold", pad=12, color=CYAN)
for bar, val in zip(tb, tok_vals):
    ax1.text(bar.get_x() + bar.get_width()/2, val + 35, f"{val:,.1f}K\ntokens", ha="center", va="bottom", fontsize=10.5, fontweight="bold", color=WHITE)

# Right panel: Local CPU Partition Balance & Latency Summary
parts = [p for p in DATA["partitions"] if p["topic"] != "events.dlq"]
topic_totals = {}
for p in parts:
    topic_totals[p["topic"]] = topic_totals.get(p["topic"], 0) + p["messages"]
t_names = list(topic_totals.keys())
t_vals = [topic_totals[k] for k in t_names]
pb = ax2.barh(t_names, t_vals, color=[CYAN, EMERALD, AMBER], height=0.48)
ax2.set_xlim(0, 5200)
ax2.set_xlabel("Partitioned Events Committed (4 Partitions per Topic)", fontsize=11, fontweight="bold")
ax2.set_title(f"Local CPU: {e3['sustained_throughput_eps']:,.0f} ev/s · p95 Memo {e3['p95_trigger_to_memo_ms']:.2f} ms", fontsize=13, fontweight="bold", pad=12, color=CYAN)
for bar, val in zip(pb, t_vals):
    ax2.text(val + 80, bar.get_y() + bar.get_height()/2, f"{val:,} events (0 lag)", va="center", fontsize=10.5, fontweight="bold", color=WHITE)

fig.suptitle("Experiment 3 — Token Efficiency, Sustained Local CPU Throughput & Sub-2ms Memo Latency", fontsize=14.5, fontweight="bold", y=0.98)
fig.tight_layout(rect=[0, 0, 1, 0.93])
fig.savefig(CHARTS / "exp3_throughput_and_tokens.png", facecolor=BG, dpi=160)
plt.close(fig)

# ---- Architecture Diagram (clean Pillow PNG, zero external metadata) ----
W, H = 1920, 1080
img = Image.new("RGB", (W, H), (11, 17, 32))
d = ImageDraw.Draw(img)
FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_R = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_M = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"

f_h1 = ImageFont.truetype(FONT_B, 42)
f_h2 = ImageFont.truetype(FONT_B, 22)
f_body = ImageFont.truetype(FONT_R, 21)
f_mono = ImageFont.truetype(FONT_M, 19)

d.rectangle([0, 0, W, 8], fill=(56, 189, 248))
d.text((70, 38), "Production Event-Driven AI Agent Architecture (Anchorpoint Commerce)", fill=(248, 250, 252), font=f_h1)
d.text((70, 94), "Partitioned Kafka-Style Event Log  ->  Schema Guard & DLQ  ->  Stateful Sliding-Window Gate  ->  Autonomous Investigator", fill=(148, 163, 184), font=f_body)

def box(x1, y1, x2, y2, title, lines, accent):
    d.rounded_rectangle([x1, y1, x2, y2], radius=16, fill=(17, 26, 46), outline=accent, width=3)
    d.rounded_rectangle([x1, y1, x2, y1 + 52], radius=16, fill=(22, 36, 64))
    d.rectangle([x1, y1 + 36, x2, y1 + 52], fill=(22, 36, 64))
    d.text((x1 + 20, y1 + 12), title, fill=accent, font=f_h2)
    yy = y1 + 68
    for ln in lines:
        d.text((x1 + 20, yy), ln, fill=(226, 232, 240), font=f_body)
        yy += 32

def arrow(x1, y1, x2, y2, color):
    d.line([(x1, y1), (x2, y2)], fill=color, width=5)
    if x2 > x1:
        d.polygon([(x2, y2), (x2 - 16, y2 - 10), (x2 - 16, y2 + 10)], fill=color)
    elif y2 > y1:
        d.polygon([(x2, y2), (x2 - 10, y2 - 16), (x2 + 10, y2 - 16)], fill=color)

# Column 1: 3 Partitioned Topics
box(60, 175, 450, 355, "payments.events (4 Parts)", ["Key: region:service", "Decline rates, latency,", "settlement & retry streams"], (56, 189, 248))
box(60, 385, 450, 565, "gateway.telemetry (4 Parts)", ["Key: region:service", "HTTP 5xx bursts, TLS,", "edge CPU & tail latency"], (16, 185, 129))
box(60, 595, 450, 775, "fulfillment.sla (4 Parts)", ["Key: region:service", "Carrier webhook stalls,", "queue depth & SLA delay"], (245, 158, 11))

# Column 2: Schema Guard + Consumer Offsets
box(530, 220, 930, 540, "Schema Guard & Offsets", [
    "1. Validate JSON & fields",
    "2. Reject corrupt / negative",
    "   values to events.dlq",
    "3. Dedup event_id via",
    "   idempotency_ledger",
    "4. Commit SQLite offsets",
    "   for zero-loss replay",
], (56, 189, 248))

# DLQ Box below Column 2
box(530, 620, 930, 815, "events.dlq (Dead-Letter Queue)", [
    "40/40 poison pills isolated",
    "Source topic, partition & offset",
    "Partitions never stall on bad JSON",
], (244, 63, 94))

# Column 3: Stateful Sliding-Window Gate
box(1010, 220, 1415, 620, "Stateful Window Gate", [
    "60s event-time sliding window",
    "per (region:service) key",
    "",
    "Trigger ONLY when:",
    " - >= 2 distinct topics",
    " - >= 3 anomalous signals",
    " - outside 300s cooldown",
    "",
    "Suppresses 456 noise + 404 dups",
], (16, 185, 129))

# Column 4: Autonomous Investigator
box(1495, 220, 1860, 620, "AI Incident Investigator", [
    "Wakes in 1.41 ms (p95)",
    "Receives full cross-topic",
    "window context (all 3 streams)",
    "",
    "Outputs structured Memo:",
    " - Root cause hypothesis",
    " - Severity (P1 / P2)",
    " - Evidence event IDs",
    " - Runbook mitigation",
], (245, 158, 11))

# Bottom summary bar
d.rounded_rectangle([60, 875, 1860, 1005], radius=16, fill=(14, 24, 44), outline=(36, 51, 77), width=2)
d.text((95, 900), "Measured Local CPU Result (12,000 Events):", fill=(56, 189, 248), font=f_h2)
d.text((95, 945), "18/18 (100%) Recall  |  0 False/Dup Triggers  |  6.8s MTTD (483x vs Batch)  |  97.9% Token Savings  |  40/40 DLQ  |  157K ev/s", fill=(248, 250, 252), font=f_mono)

# Arrows
arrow(450, 265, 530, 320, (56, 189, 248))
arrow(450, 475, 530, 400, (16, 185, 129))
arrow(450, 685, 530, 480, (245, 158, 11))
arrow(730, 540, 730, 620, (244, 63, 94))
arrow(930, 380, 1010, 380, (56, 189, 248))
arrow(1415, 420, 1495, 420, (16, 185, 129))

img.save(DIAGS / "event_driven_kafka_architecture.png", format="PNG")
print("CHARTS & DIAGRAM GENERATED OK")
