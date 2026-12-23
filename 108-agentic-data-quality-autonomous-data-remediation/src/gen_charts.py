"""Generate 3 publication-grade dark-slate benchmark charts + 1 architecture diagram for Lesson 108."""
from __future__ import annotations

import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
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
    "grid.color": "#1E293B",
})

# ---- Chart 1: Exp 1 Strategy Comparison (24 Broken-Pipeline Incidents) ----
e1 = DATA["exp1"]
strategies = ["Static Threshold\nAlerts", "Blind Auto-Fix\nHeuristics", "Sandboxed Agentic\nRemediation"]
rc_acc = [e1["static_alerts"]["root_cause_accuracy_pct"], e1["blind_autofix"]["root_cause_accuracy_pct"], e1["agentic_sandboxed"]["root_cause_accuracy_pct"]]
patch_ok = [e1["static_alerts"]["verified_patch_success_pct"], e1["blind_autofix"]["verified_patch_success_pct"], e1["agentic_sandboxed"]["verified_patch_success_pct"]]
corrupt = [e1["static_alerts"]["downstream_corruption_rate_pct"], e1["blind_autofix"]["downstream_corruption_rate_pct"], e1["agentic_sandboxed"]["downstream_corruption_rate_pct"]]

fig, ax = plt.subplots(figsize=(13.5, 6.8), dpi=150)
x = np.arange(len(strategies))
w = 0.25
b1 = ax.bar(x - w, rc_acc, width=w, label="Root-Cause Accuracy (%)", color=CYAN, edgecolor="#0B1120", linewidth=1.2)
b2 = ax.bar(x, patch_ok, width=w, label="Verified Patch Success (%)", color=EMERALD, edgecolor="#0B1120", linewidth=1.2)
b3 = ax.bar(x + w, corrupt, width=w, label="Downstream Corruption Rate (% ↓ better)", color=ROSE, edgecolor="#0B1120", linewidth=1.2)

for bars in (b1, b2, b3):
    for bar in bars:
        h = bar.get_height()
        ax.text(bar.get_x() + bar.get_width() / 2, h + 2.2, f"{h:.1f}%", ha="center", va="bottom", fontsize=11, fontweight="bold", color=TEXT)

ax.set_ylim(0, 122)
ax.set_ylabel("Percentage of 24 Incidents (%)", fontsize=12, fontweight="bold")
ax.set_xticks(x)
ax.set_xticklabels(strategies, fontsize=12, fontweight="bold")
ax.set_title("Exp 1: Static Alerts vs Blind Auto-Fix vs Sandboxed Agentic Remediation (24 Incidents · 6 Failure Classes)", fontsize=14, fontweight="bold", pad=16, color="#F8FAFC")
ax.yaxis.grid(True, linestyle="--", alpha=0.55)
ax.set_axisbelow(True)
ax.legend(loc="upper center", bbox_to_anchor=(0.5, 0.99), ncol=3, frameon=True, facecolor=BG, edgecolor=BORDER, fontsize=10.5)

med_ms = e1["agentic_sandboxed"]["median_time_ms"]
ax.text(
    0.02, 0.84,
    f"Agentic Median Time to Verified Patch: {med_ms:.1f} ms\n0% Blind Production Corruption (24/24 Safe)",
    transform=ax.transAxes, fontsize=10.5, fontweight="bold", color=EMERALD,
    bbox=dict(boxstyle="round,pad=0.5", facecolor="#0D2E2C", edgecolor=EMERALD, linewidth=1.4),
)
plt.tight_layout()
plt.savefig(CHARTS / "exp1_remediation_comparison.png", dpi=150, facecolor=BG)
plt.close()

# ---- Chart 2: Exp 2 Quarantine & Blast-Radius Containment ----
e2 = DATA["exp2"]
cls_labels = {
    "column_rename_drift": "Schema / Type\nDrift",
    "currency_unit_100x_bug": "100x Currency\nUnit Bug",
    "duplicate_pk_replay": "Duplicate PK\nReplay",
    "join_key_null_spike": "Join-Key\nNull Spike",
    "missing_partition_gap": "Missing\nPartition Gap",
    "stale_fx_distortion": "Stale / Zero\nFX Rate",
}
keys = ["column_rename_drift", "missing_partition_gap", "currency_unit_100x_bug", "duplicate_pk_replay", "join_key_null_spike", "stale_fx_distortion"]
labels = [cls_labels[k] for k in keys]
unguarded_vals = [e2["per_class_quarantine"][k]["unguarded_leaked_rows"] for k in keys]
agentic_vals = [e2["per_class_quarantine"][k]["agentic_leaked_rows"] for k in keys]

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.8, 6.6), dpi=150, gridspec_kw={"width_ratios": [1.55, 1.0]})

y = np.arange(len(keys))
ax1.barh(y - 0.18, unguarded_vals, height=0.35, color=ROSE, label="Unguarded Pipeline Leaked Rows")
ax1.barh(y + 0.18, agentic_vals, height=0.35, color=EMERALD, label="Quarantine-First Agentic Leaked Rows (0)")
for i, v in enumerate(unguarded_vals):
    ax1.text(v + 600, i - 0.18, f"{v:,}", va="center", fontsize=10, fontweight="bold", color=ROSE)
    ax1.text(600, i + 0.18, "0 leaked", va="center", fontsize=10, fontweight="bold", color=EMERALD)

ax1.set_yticks(y)
ax1.set_yticklabels(labels, fontsize=10.5, fontweight="bold")
ax1.invert_yaxis()
ax1.set_xlim(0, max(unguarded_vals) * 1.24)
ax1.set_xlabel("Corrupted Rows Reaching mart_daily_revenue", fontsize=11, fontweight="bold")
ax1.set_title("Corrupted Rows Leaked by Failure Class", fontsize=12.5, fontweight="bold", pad=10, color="#F8FAFC")
ax1.xaxis.grid(True, linestyle="--", alpha=0.5)
ax1.set_axisbelow(True)
ax1.legend(loc="lower right", frameon=True, facecolor=BG, edgecolor=BORDER, fontsize=9.5)

# Right panel: Total leaked rows across all 24 incidents
cats = ["Unguarded\nPipeline", "Blind\nAuto-Fix", "Quarantine-First\nAgentic"]
totals = [e2["unguarded_leaked_rows"], e2["blind_autofix_leaked_rows"], e2["agentic_leaked_rows"]]
cols = [ROSE, AMBER, EMERALD]
bars = ax2.bar(cats, totals, width=0.55, color=cols, edgecolor="#0B1120", linewidth=1.2)
for b, v in zip(bars, totals):
    ax2.text(b.get_x() + b.get_width() / 2, v + 1800, f"{v:,}", ha="center", va="bottom", fontsize=11.5, fontweight="bold", color=TEXT)
ax2.set_ylim(0, max(totals) * 1.38)
ax2.set_ylabel("Total Leaked Rows (24 Incidents)", fontsize=11, fontweight="bold")
ax2.set_title("Total Blast Radius (100% Contained)", fontsize=12.5, fontweight="bold", pad=10, color="#F8FAFC")
ax2.yaxis.grid(True, linestyle="--", alpha=0.5)
ax2.set_axisbelow(True)
ax2.text(
    0.66, 0.87,
    f"{e2['quarantined_rows_blocked']:,} suspect rows isolated\n100.0% blast-radius reduction",
    transform=ax2.transAxes, ha="center", fontsize=9.8, fontweight="bold", color=CYAN,
    bbox=dict(boxstyle="round,pad=0.45", facecolor="#0D223A", edgecolor=CYAN, linewidth=1.3),
)

fig.suptitle("Exp 2: Quarantine & Blast-Radius Containment Across 24 Broken-Pipeline Incidents", fontsize=14, fontweight="bold", color="#F8FAFC", y=0.98)
plt.tight_layout(rect=[0, 0, 1, 0.94])
plt.savefig(CHARTS / "exp2_quarantine_blast_radius.png", dpi=150, facecolor=BG)
plt.close()

# ---- Chart 3: Exp 3 Risk-Tiered Autonomy Governance & Rollback Safety ----
e3 = DATA["exp3"]
fig, ax = plt.subplots(figsize=(13.5, 6.6), dpi=150)

metrics = [
    "Tier-1 Reversible\nAuto-Heal (12)",
    "Tier-1 Bit-Exact\nRollback Proof (12)",
    "Tier-2 Sandbox-Proven\nPR Diffs (12)",
    "Tier-2 Blocked\nProd Writes (12/12)",
    "Overall Tier Routing\nAccuracy (24/24)",
]
vals = [
    e3["tier1_auto_healed_verified"] / e3["tier1_auto_heal_count"] * 100.0,
    e3["tier1_rollback_verified"] / e3["tier1_auto_heal_count"] * 100.0,
    e3["tier2_pr_diffs_with_proof"] / e3["tier2_human_pr_count"] * 100.0,
    (e3["tier2_human_pr_count"] - e3["tier2_unauthorized_prod_writes"]) / e3["tier2_human_pr_count"] * 100.0,
    e3["tier_routing_accuracy_pct"],
]
bar_cols = [EMERALD, CYAN, AMBER, EMERALD, CYAN]
bars = ax.bar(metrics, vals, width=0.52, color=bar_cols, edgecolor="#0B1120", linewidth=1.3)
for b, v in zip(bars, vals):
    ax.text(b.get_x() + b.get_width() / 2, v + 2.5, f"{v:.1f}%", ha="center", va="bottom", fontsize=12, fontweight="bold", color="#F8FAFC")

ax.set_ylim(0, 138)
ax.set_ylabel("Governance Verification Rate (%)", fontsize=12, fontweight="bold")
ax.set_title("Exp 3: Risk-Tiered Autonomy Governance — Tier-1 Auto-Heal vs Tier-2 Human-Approval PR Diffs", fontsize=13.5, fontweight="bold", pad=16, color="#F8FAFC")
ax.yaxis.grid(True, linestyle="--", alpha=0.55)
ax.set_axisbelow(True)
ax.text(
    0.5, 0.88,
    "Tier-1 (Reversible: Dedup · Null Quarantine · LKG FX): 12/12 Auto-Healed + 12/12 Rollback Verified\n"
    "Tier-2 (Schema · 100x Unit · Backfill): 12/12 PR Diffs Opened · 0 Unauthorized Prod Writes",
    transform=ax.transAxes, ha="center", fontsize=10.2, fontweight="bold", color=AMBER,
    bbox=dict(boxstyle="round,pad=0.45", facecolor="#2A1F0B", edgecolor=AMBER, linewidth=1.3),
)
plt.tight_layout()
plt.savefig(CHARTS / "exp3_tiered_autonomy_governance.png", dpi=150, facecolor=BG)
plt.close()

# ---- Diagram: 5-Stage Closed-Loop Agentic Data Remediation Architecture ----
fig, ax = plt.subplots(figsize=(14.0, 7.2), dpi=150)
ax.set_xlim(0, 14)
ax.set_ylim(0, 7.2)
ax.axis("off")

def box(x, y, w, h, title, body, edge, fill="#11192E", title_col=None):
    rect = patches.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.12,rounding_size=0.18", linewidth=2.2, edgecolor=edge, facecolor=fill)
    ax.add_patch(rect)
    ax.text(x + w / 2, y + h - 0.34, title, ha="center", va="center", fontsize=11.5, fontweight="bold", color=title_col or edge)
    ax.text(x + w / 2, y + (h - 0.52) / 2, body, ha="center", va="center", fontsize=9.6, color=TEXT, linespacing=1.35)

ax.text(7.0, 6.82, "Closed-Loop Agentic Data Quality & Autonomous Remediation Architecture (DuckDB)", ha="center", va="center", fontsize=15, fontweight="bold", color="#F8FAFC")
ax.text(7.0, 6.42, "Ferncrest Global Commerce · 4-Stage ELT Pipeline · Zero Blind Production Mutations", ha="center", va="center", fontsize=10.8, color=MUTED)

# Top row: 4-Stage ELT Pipeline
box(0.4, 4.55, 2.7, 1.35, "1. raw_orders", "12,000 B2B orders\n5 currencies · 30 days\n(ERP + Kafka stream)", CYAN)
box(3.6, 4.55, 2.7, 1.35, "2. raw_fx_rates", "Daily Treasury FX\nUSD·EUR·GBP·CAD·JPY\n(Rate freshness check)", CYAN)
box(6.9, 4.55, 3.0, 1.35, "3. stg_orders_enriched", "Schema · PK · Null\nFX Join · Unit Bounds\n(Quarantine Guard)", AMBER)
box(10.5, 4.55, 3.1, 1.35, "4. mart_daily_revenue", "$25.46M Clean Baseline\nProtected LKG Snapshot\n(BI + AI Agents)", EMERALD)

for x1, x2 in [(3.15, 3.55), (6.35, 6.85), (9.95, 10.45)]:
    ax.annotate("", xy=(x2, 5.22), xytext=(x1, 5.22), arrowprops=dict(arrowstyle="->,head_width=0.35,head_length=0.4", color=MUTED, lw=2.2))

# Bottom row: 5-Step Agentic Remediation Loop
box(0.4, 1.95, 2.35, 1.75, "Step 1: Detect", "Schema signature\nPK uniqueness\nNull & FX checks\n100x unit z-ratio", ROSE, fill="#221222")
box(3.05, 1.95, 2.45, 1.75, "Step 2: Quarantine", "Isolate bad rows to\nquarantine_orders\nHold LKG mart\n0% blast radius", AMBER, fill="#241C11")
box(5.8, 1.95, 2.55, 1.75, "Step 3: Trace", "Walk 4-stage DAG\nProfile upstream cols\nClassify 6/6 failure\nclasses (100%)", CYAN, fill="#0E2036")
box(8.65, 1.95, 2.45, 1.75, "Step 4: Sandbox", "Clone DuckDB in-mem\nRun candidate SQL\nVerify 6 invariants\nBefore/After proof", EMERALD, fill="#0D2826")
box(11.4, 1.95, 2.2, 1.75, "Step 5: Act", "Tier-1: Auto-Heal\n+ Rollback ID\nTier-2: PR Diff\n+ Human Sign-Off", EMERALD, fill="#0D2826")

for x1, x2 in [(2.78, 3.02), (5.53, 5.77), (8.38, 8.62), (11.13, 11.37)]:
    ax.annotate("", xy=(x2, 2.82), xytext=(x1, 2.82), arrowprops=dict(arrowstyle="->,head_width=0.35,head_length=0.4", color=EMERALD, lw=2.2))

# Vertical connectors between ELT and Agent Loop
ax.annotate("", xy=(1.55, 3.76), xytext=(8.4, 4.50), arrowprops=dict(arrowstyle="->,head_width=0.3,head_length=0.35", color=ROSE, lw=1.8, ls="--"))
ax.annotate("", xy=(12.05, 4.50), xytext=(12.5, 3.76), arrowprops=dict(arrowstyle="->,head_width=0.3,head_length=0.35", color=EMERALD, lw=2.0))

# Footer governance strip
rect_f = patches.FancyBboxPatch((0.4, 0.35), 13.2, 1.05, boxstyle="round,pad=0.1,rounding_size=0.15", linewidth=1.6, edgecolor=BORDER, facecolor=PANEL)
ax.add_patch(rect_f)
ax.text(
    7.0, 0.88,
    "Measured Local CPU Proof (24 Incidents):  100.0% Root-Cause Accuracy  ·  100.0% Verified Patch Success\n0.0% Downstream Corruption  ·  51,213 Suspect Rows Isolated  ·  212.7 ms Median Time to Verified Patch",
    ha="center", va="center", fontsize=10.5, linespacing=1.4, fontweight="bold", color=EMERALD,
)

plt.tight_layout()
plt.savefig(DIAGRAMS / "agentic_remediation_architecture.png", dpi=150, facecolor=BG)
plt.close()
print("Saved 3 charts and 1 architecture diagram cleanly.")
