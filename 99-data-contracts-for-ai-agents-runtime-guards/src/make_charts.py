"""Generate 3 crisp, high-contrast dark-theme benchmark charts for Lesson 99."""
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

BG = "#090E1A"
PANEL = "#111A2E"
BORDER = "#243552"
TEXT = "#F8FAFC"
MUTED = "#94A3B8"
CYAN = "#38BDF8"
EMERALD = "#10B981"
AMBER = "#F59E0B"
ROSE = "#F43F5E"


def style_ax(ax):
    ax.set_facecolor(PANEL)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_color(BORDER)
    ax.tick_params(colors=TEXT, labelsize=11)
    ax.yaxis.grid(True, color=BORDER, linestyle="--", alpha=0.55)
    ax.set_axisbelow(True)


# --- Chart 1: Exp 1 (40 Live Agent Queries) ---
e1 = DATA["exp1"]
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.5, 5.6), dpi=160, gridspec_kw={"width_ratios": [1.55, 1.0]})
fig.patch.set_facecolor(BG)

labels = ["Unprotected\nAgent Queries", "Schema-Only\nCheck", "Full Runtime\nContract Gateway"]
bad_rates = [e1["unprotected"]["bad_decision_rate_pct"], e1["schema_only"]["bad_decision_rate_pct"], e1["full_gateway"]["bad_decision_rate_pct"]]
sem_catch = [e1["unprotected"]["semantic_drift_catch_rate_pct"], e1["schema_only"]["semantic_drift_catch_rate_pct"], e1["full_gateway"]["semantic_drift_catch_rate_pct"]]

x = np.arange(len(labels))
w = 0.35
style_ax(ax1)
b1 = ax1.bar(x - w/2, bad_rates, width=w, color=ROSE, label="Bad-Decision / Poisoned-Prompt Rate (%) ↓")
b2 = ax1.bar(x + w/2, sem_catch, width=w, color=EMERALD, label="Silent Semantic-Drift Catch Rate (%) ↑")
ax1.set_xticks(x)
ax1.set_xticklabels(labels, fontsize=11, fontweight="bold", color=TEXT)
ax1.set_ylim(0, 128)
ax1.set_ylabel("Percentage (%)", color=TEXT, fontsize=11, fontweight="bold")
ax1.set_title("Exp 1: 40 Live Agent Queries (20 Healthy · 20 Faulted)", color=TEXT, fontsize=13, fontweight="bold", pad=12)
ax1.legend(loc="upper left", frameon=True, facecolor=BG, edgecolor=BORDER, labelcolor=TEXT, fontsize=9.8)
for bar in b1:
    h = bar.get_height()
    ax1.text(bar.get_x() + bar.get_width()/2, h + 2.2, f"{h:.1f}%", ha="center", va="bottom", color=ROSE if h > 0 else EMERALD, fontweight="bold", fontsize=11)
for bar in b2:
    h = bar.get_height()
    ax1.text(bar.get_x() + bar.get_width()/2, h + 2.2, f"{h:.1f}%", ha="center", va="bottom", color=EMERALD if h > 0 else MUTED, fontweight="bold", fontsize=11)

style_ax(ax2)
lats = [e1["unprotected"]["p95_overhead_ms"], e1["schema_only"]["p95_overhead_ms"], e1["full_gateway"]["p95_overhead_ms"]]
b3 = ax2.bar(labels, lats, width=0.50, color=[MUTED, AMBER, CYAN])
ax2.set_ylim(0, max(lats) * 1.48)
ax2.set_ylabel("p95 Latency Overhead (ms)", color=TEXT, fontsize=11, fontweight="bold")
ax2.set_title("Runtime Gate p95 Overhead (Local DuckDB)", color=TEXT, fontsize=13, fontweight="bold", pad=12)
ax2.set_xticklabels(labels, fontsize=10.5, fontweight="bold", color=TEXT)
for bar in b3:
    h = bar.get_height()
    ax2.text(bar.get_x() + bar.get_width()/2, h + 0.25, f"{h:.2f} ms", ha="center", va="bottom", color=TEXT, fontweight="bold", fontsize=11)
ax2.text(0.45, 0.85, "Sub-10 ms local CPU gate\nZero paid API calls", transform=ax2.transAxes,
         ha="center", va="center", color=CYAN, fontsize=10.5, fontweight="bold",
         bbox=dict(boxstyle="round,pad=0.45", facecolor=BG, edgecolor=CYAN, lw=1.4))

plt.tight_layout(pad=2.0)
fig.savefig(OUT / "exp1_gateway_comparison.png", facecolor=BG)
plt.close(fig)

# --- Chart 2: Exp 2 (Severity-Tiered Circuit Breaker) ---
e2 = DATA["exp2"]
fig, ax = plt.subplots(figsize=(12.2, 5.4), dpi=160)
fig.patch.set_facecolor(BG)
style_ax(ax)

p_labels = ["No Gate\n(Unprotected)", "Fail-Closed\nHard-Block Only", "Severity-Tiered\nCircuit Breaker"]
safe_up = [e2["no_gate"]["safe_uptime_pct"], e2["hard_block_only"]["safe_uptime_pct"], e2["severity_tiered_circuit_breaker"]["safe_uptime_pct"]]
bad_r = [e2["no_gate"]["bad_decision_rate_pct"], e2["hard_block_only"]["bad_decision_rate_pct"], e2["severity_tiered_circuit_breaker"]["bad_decision_rate_pct"]]

x = np.arange(len(p_labels))
w = 0.34
b1 = ax.bar(x - w/2, safe_up, width=w, color=EMERALD, label="Safe Agent Uptime (% Answered Safely) ↑")
b2 = ax.bar(x + w/2, bad_r, width=w, color=ROSE, label="Bad-Decision / Poisoned-Prompt Rate (%) ↓")
ax.set_xticks(x)
ax.set_xticklabels(p_labels, fontsize=12, fontweight="bold", color=TEXT)
ax.set_ylim(0, 96)
ax.set_ylabel("Percentage of 40 Live Queries (%)", color=TEXT, fontsize=11.5, fontweight="bold")
ax.set_title("Exp 2: Severity-Tiered Circuit Breaker (PASS · DEGRADE_FALLBACK · HARD_BLOCK)", color=TEXT, fontsize=13.5, fontweight="bold", pad=14)
ax.legend(loc="upper right", frameon=True, facecolor=BG, edgecolor=BORDER, labelcolor=TEXT, fontsize=10.5)

for bar in b1:
    h = bar.get_height()
    ax.text(bar.get_x() + bar.get_width()/2, h + 1.8, f"{h:.1f}%", ha="center", va="bottom", color=EMERALD, fontweight="bold", fontsize=12)
for bar in b2:
    h = bar.get_height()
    ax.text(bar.get_x() + bar.get_width()/2, h + 1.8, f"{h:.1f}%", ha="center", va="bottom", color=ROSE if h > 0 else EMERALD, fontweight="bold", fontsize=12)

ax.text(0.36, 0.85, "+12.5 pp safe uptime (+25% more safe answers)\n5/5 minor freshness lags routed to certified LKG · 0% bad decisions",
        transform=ax.transAxes, ha="center", va="center", color=AMBER, fontsize=10.8, fontweight="bold",
        bbox=dict(boxstyle="round,pad=0.5", facecolor=BG, edgecolor=AMBER, lw=1.5))

plt.tight_layout(pad=1.8)
fig.savefig(OUT / "exp2_circuit_breaker.png", facecolor=BG)
plt.close(fig)

# --- Chart 3: Exp 3 (Structured JSON Diagnostics & Automated Rerouting) ---
e3 = DATA["exp3"]
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.2, 5.4), dpi=160, gridspec_kw={"width_ratios": [1.35, 1.0]})
fig.patch.set_facecolor(BG)

d_labels = ["Unstructured\nError String", "Structured JSON\nContract Diagnostics"]
rec_rates = [e3["unstructured_error_string"]["deterministic_recovery_rate_pct"], e3["structured_json_diagnostics"]["deterministic_recovery_rate_pct"]]
hal_rates = [e3["unstructured_error_string"]["hallucinated_rate_pct"], e3["structured_json_diagnostics"]["hallucinated_rate_pct"]]

x = np.arange(len(d_labels))
w = 0.34
style_ax(ax1)
b1 = ax1.bar(x - w/2, rec_rates, width=w, color=CYAN, label="Deterministic Recovery Rate (%) ↑")
b2 = ax1.bar(x + w/2, hal_rates, width=w, color=ROSE, label="Hallucinated-Answer Rate (%) ↓")
ax1.set_xticks(x)
ax1.set_xticklabels(d_labels, fontsize=11.5, fontweight="bold", color=TEXT)
ax1.set_ylim(0, 128)
ax1.set_ylabel("Percentage of 20 Faulted Queries (%)", color=TEXT, fontsize=11, fontweight="bold")
ax1.set_title("Exp 3: Machine-Readable Violation Diagnostics", color=TEXT, fontsize=13, fontweight="bold", pad=12)
ax1.legend(loc="upper left", frameon=True, facecolor=BG, edgecolor=BORDER, labelcolor=TEXT, fontsize=10)
for bar in b1:
    h = bar.get_height()
    ax1.text(bar.get_x() + bar.get_width()/2, h + 2.2, f"{h:.1f}%", ha="center", va="bottom", color=CYAN if h > 0 else MUTED, fontweight="bold", fontsize=12)
for bar in b2:
    h = bar.get_height()
    ax1.text(bar.get_x() + bar.get_width()/2, h + 2.2, f"{h:.1f}%", ha="center", va="bottom", color=ROSE if h > 0 else EMERALD, fontweight="bold", fontsize=12)

style_ax(ax2)
retries = [e3["unstructured_error_string"]["wasted_retries"], e3["structured_json_diagnostics"]["wasted_retries"]]
b3 = ax2.bar(d_labels, retries, width=0.48, color=[AMBER, EMERALD])
ax2.set_ylim(0, 82)
ax2.set_ylabel("Total Wasted Agent Retries", color=TEXT, fontsize=11, fontweight="bold")
ax2.set_title("Wasted Retries Across 20 Faults ↓", color=TEXT, fontsize=13, fontweight="bold", pad=12)
ax2.set_xticklabels(d_labels, fontsize=11, fontweight="bold", color=TEXT)
for bar in b3:
    h = bar.get_height()
    ax2.text(bar.get_x() + bar.get_width()/2, h + 1.8, f"{int(h)} retries", ha="center", va="bottom", color=AMBER if h > 0 else EMERALD, fontweight="bold", fontsize=12)
ax2.text(0.68, 0.62, "Exact failing invariant +\ncertified_fallback_table\n= 1-hop deterministic reroute",
         transform=ax2.transAxes, ha="center", va="center", color=EMERALD, fontsize=10.2, fontweight="bold",
         bbox=dict(boxstyle="round,pad=0.45", facecolor=BG, edgecolor=EMERALD, lw=1.4))

plt.tight_layout(pad=2.0)
fig.savefig(OUT / "exp3_diagnostics_rerouting.png", facecolor=BG)
plt.close(fig)
print("Generated all 3 charts cleanly in", OUT)
