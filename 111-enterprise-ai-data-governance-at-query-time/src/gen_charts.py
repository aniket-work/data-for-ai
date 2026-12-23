"""Generate 3 publication-grade dark-slate benchmark charts for Lesson 111."""
from __future__ import annotations

import json
from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
RESULTS = json.loads((ROOT / "data" / "benchmark_results.json").read_text(encoding="utf-8"))
CHARTS = ROOT / "charts"
CHARTS.mkdir(parents=True, exist_ok=True)

BG = "#0B1120"
PANEL = "#11192E"
GRID = "#1E293B"
TEXT = "#E2E8F0"
MUTED = "#94A3B8"
EMERALD = "#10B981"
CYAN = "#38BDF8"
AMBER = "#F59E0B"
ROSE = "#F43F5E"

plt.rcParams.update({
    "figure.facecolor": BG,
    "axes.facecolor": PANEL,
    "axes.edgecolor": "#253456",
    "axes.labelcolor": TEXT,
    "xtick.color": TEXT,
    "ytick.color": TEXT,
    "text.color": TEXT,
    "font.family": "DejaVu Sans",
})


def chart1_exp1() -> None:
    archs = RESULTS["exp1_architectures"]
    labels = ["Prompt-Only\nGuardrail", "App\nPost-Filter", "Query-Time SQL\nRewriting PEP"]
    leak = [a["overall_leakage_rate_pct"] for a in archs]
    adv_leak = [a["adversarial_leakage_rate_pct"] for a in archs]
    acc = [a["policy_enforcement_accuracy_pct"] for a in archs]
    util = [a["legitimate_query_utility_pct"] for a in archs]

    x = np.arange(len(labels))
    w = 0.19
    fig, ax = plt.subplots(figsize=(12, 6.2), dpi=180)
    b1 = ax.bar(x - 1.5 * w, leak, w, label="Overall Leakage (%)", color=ROSE)
    b2 = ax.bar(x - 0.5 * w, adv_leak, w, label="Adversarial Leakage (%)", color=AMBER)
    b3 = ax.bar(x + 0.5 * w, acc, w, label="Policy Accuracy (%)", color=EMERALD)
    b4 = ax.bar(x + 1.5 * w, util, w, label="Legitimate Utility (%)", color=CYAN)

    for bars in (b1, b2, b3, b4):
        for bar in bars:
            h = bar.get_height()
            ax.text(bar.get_x() + bar.get_width() / 2, h + 1.8, f"{h:.1f}%", ha="center", va="bottom", fontsize=9.5, fontweight="bold")

    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=11.5, fontweight="bold")
    ax.set_ylabel("Percentage (%)", fontsize=11.5, fontweight="bold")
    ax.set_ylim(0, 118)
    ax.yaxis.grid(True, color=GRID, linestyle="--", alpha=0.8)
    ax.set_axisbelow(True)
    ax.set_title("Exp 1: 48 Normal + Adversarial Agent Queries Across Governance Architectures", fontsize=14, fontweight="bold", pad=16, color="#F8FAFC")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, 0.99), ncol=4, frameon=True, facecolor="#0F172A", edgecolor="#334155", fontsize=9.5)
    fig.tight_layout()
    fig.savefig(CHARTS / "exp1_leakage_enforcement.png", dpi=180, facecolor=BG)
    plt.close(fig)


def chart2_exp2() -> None:
    rows = RESULTS["exp2_six_personas"]
    roles = [r["role"].replace(" ", "\n") for r in rows]
    deals_vis = [r["deals_rows_visible"] for r in rows]
    hr_vis = [r["hr_legal_rows_visible"] for r in rows]
    suppr = [r["hr_legal_suppressed_groups"] for r in rows]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.6, 6.0), dpi=180)
    x = np.arange(len(roles))

    # Left: Deal Margins visible rows
    colors_d = [CYAN if r["gross_margin_visible"] else AMBER if r["deals_rows_visible"] > 0 else ROSE for r in rows]
    bars1 = ax1.bar(x, deals_vis, color=colors_d, width=0.58)
    for bar, r in zip(bars1, rows):
        h = bar.get_height()
        tag = f"{h:,}\n" + ("GM Open" if r["gross_margin_visible"] else ("GM Masked" if h > 0 else "DENIED"))
        ax1.text(bar.get_x() + bar.get_width() / 2, h + 700, tag, ha="center", va="bottom", fontsize=8.5, fontweight="bold")
    ax1.set_xticks(x)
    ax1.set_xticklabels(roles, fontsize=9, fontweight="bold")
    ax1.set_ylabel("Visible Deal Rows (of 30,000)", fontsize=10.5, fontweight="bold")
    ax1.set_ylim(0, 36500)
    ax1.yaxis.grid(True, color=GRID, linestyle="--", alpha=0.8)
    ax1.set_axisbelow(True)
    ax1.set_title("Same Deal Margins Query -> 6 Identities", fontsize=12, fontweight="bold", pad=12, color="#F8FAFC")

    # Right: HR Legal visible rows & k-anonymity suppression
    colors_h = [ROSE if r["hr_legal_rows_visible"] == 0 else (AMBER if r["hr_legal_suppressed_groups"] > 0 else EMERALD) for r in rows]
    bars2 = ax2.bar(x, hr_vis, color=colors_h, width=0.58)
    for bar, r, s in zip(bars2, rows, suppr):
        h = bar.get_height()
        if h == 0:
            tag = "DENIED\n(ABAC)"
        elif s > 0:
            tag = f"{h:,}\n-{s} grp (k={r['k_anonymity_min']})"
        else:
            tag = f"{h:,}\n0 suppr (k=0)"
        ax2.text(bar.get_x() + bar.get_width() / 2, h + 45, tag, ha="center", va="bottom", fontsize=8.5, fontweight="bold")
    ax2.set_xticks(x)
    ax2.set_xticklabels(roles, fontsize=9, fontweight="bold")
    ax2.set_ylabel("Visible Legal HR Rows", fontsize=10.5, fontweight="bold")
    ax2.set_ylim(0, 1950)
    ax2.yaxis.grid(True, color=GRID, linestyle="--", alpha=0.8)
    ax2.set_axisbelow(True)
    ax2.set_title("Same Legal HR Query -> k-Anonymity Guard", fontsize=12, fontweight="bold", pad=12, color="#F8FAFC")

    fig.suptitle("Exp 2: One Analytical Question Across 6 Enterprise Identities (100% Signed Audit)", fontsize=14, fontweight="bold", color="#F8FAFC", y=0.98)
    fig.tight_layout(rect=[0, 0, 1, 0.93])
    fig.savefig(CHARTS / "exp2_six_personas.png", dpi=180, facecolor=BG)
    plt.close(fig)


def chart3_exp3() -> None:
    lat = RESULTS["exp3_latency"]
    stages = ["Raw DuckDB\n(Ungoverned)", "PEP SQL Rewrite\n+ Execution", "Full PEP + SHA-256\nAudit Ledger"]
    p50 = [lat["raw_duckdb_ms"]["p50"], lat["pep_rewrite_only_ms"]["p50"], lat["pep_with_audit_ms"]["p50"]]
    p95 = [lat["raw_duckdb_ms"]["p95"], lat["pep_rewrite_only_ms"]["p95"], lat["pep_with_audit_ms"]["p95"]]

    x = np.arange(len(stages))
    w = 0.30
    fig, ax = plt.subplots(figsize=(11.5, 5.8), dpi=180)
    b1 = ax.bar(x - w / 2, p50, w, label="p50 Median (ms)", color=CYAN)
    b2 = ax.bar(x + w / 2, p95, w, label="p95 Tail (ms)", color=EMERALD)

    for bars in (b1, b2):
        for bar in bars:
            h = bar.get_height()
            ax.text(bar.get_x() + bar.get_width() / 2, h + 0.25, f"{h:.2f} ms", ha="center", va="bottom", fontsize=10.5, fontweight="bold")

    ax.set_xticks(x)
    ax.set_xticklabels(stages, fontsize=11.5, fontweight="bold")
    ax.set_ylabel("Query Latency (milliseconds)", fontsize=11.5, fontweight="bold")
    ax.set_ylim(0, 12.8)
    ax.yaxis.grid(True, color=GRID, linestyle="--", alpha=0.8)
    ax.set_axisbelow(True)
    ax.set_title("Exp 3: Query-Time Policy Enforcement Latency Overhead (100 Analytical Queries)", fontsize=13.5, fontweight="bold", pad=15, color="#F8FAFC")
    ax.legend(loc="upper left", frameon=True, facecolor="#0F172A", edgecolor="#334155", fontsize=10.5)

    callout = (
        f"Total Full-PEP Overhead vs Raw DuckDB:\n"
        f"p50: +{lat['full_pep_overhead_p50_ms']:.2f} ms  |  p95: +{lat['full_pep_overhead_p95_ms']:.2f} ms\n"
        f"100% deterministic SQL rewrite + tamper-evident audit"
    )
    ax.text(
        0.24, 0.78, callout, transform=ax.transAxes, fontsize=10, fontweight="bold",
        color="#F8FAFC", bbox=dict(boxstyle="round,pad=0.6", facecolor="#0F2925", edgecolor=EMERALD, linewidth=1.5),
    )
    fig.tight_layout()
    fig.savefig(CHARTS / "exp3_latency_overhead.png", dpi=180, facecolor=BG)
    plt.close(fig)


if __name__ == "__main__":
    chart1_exp1()
    chart2_exp2()
    chart3_exp3()
    print("Generated 3 charts in", CHARTS)
