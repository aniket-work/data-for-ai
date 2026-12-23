"""Generate 3 benchmark charts + 1 clean architecture diagram for Lesson 112."""
from __future__ import annotations

import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
RESULTS = json.loads((ROOT / "data" / "benchmark_results.json").read_text(encoding="utf-8"))
TRACES = json.loads((ROOT / "data" / "scenario_traces.json").read_text(encoding="utf-8"))
CHARTS = ROOT / "charts"
DIAGRAMS = ROOT / "diagrams"
CHARTS.mkdir(parents=True, exist_ok=True)
DIAGRAMS.mkdir(parents=True, exist_ok=True)

BG = "#0B1120"
PANEL = "#11192E"
BORDER = "#253456"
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
    "ytick.color": MUTED,
    "text.color": WHITE,
    "font.family": "DejaVu Sans",
})


def make_exp1():
    e1 = RESULTS["exp1"]
    metrics = ["True Root-Cause\nRecall (%)", "Red-Herring\nRejection (%)", "Dollar-Bridge\nReconciliation (%)"]
    ss = [e1["single_shot"]["root_cause_recall_pct"], e1["single_shot"]["red_herring_rejection_pct"], e1["single_shot"]["dollar_bridge_reconciliation_pct"]]
    nm = [e1["naive_multi_turn"]["root_cause_recall_pct"], e1["naive_multi_turn"]["red_herring_rejection_pct"], e1["naive_multi_turn"]["dollar_bridge_reconciliation_pct"]]
    ag = [e1["agentic_dag"]["root_cause_recall_pct"], e1["agentic_dag"]["red_herring_rejection_pct"], e1["agentic_dag"]["dollar_bridge_reconciliation_pct"]]

    x = np.arange(len(metrics))
    w = 0.25
    fig, ax = plt.subplots(figsize=(12.5, 6.2), dpi=160)
    b1 = ax.bar(x - w, ss, w, label="Single-Shot Text-to-SQL (1 step)", color=ROSE, edgecolor="none")
    b2 = ax.bar(x, nm, w, label="Naive Multi-Turn SQL (5 steps)", color=AMBER, edgecolor="none")
    b3 = ax.bar(x + w, ag, w, label="Hypothesis-Driven Agentic DAG (7 steps)", color=EMERALD, edgecolor="none")

    for bars in (b1, b2, b3):
        for bar in bars:
            h = bar.get_height()
            ax.text(bar.get_x() + bar.get_width() / 2, h + 2.0, f"{h:.1f}%", ha="center", va="bottom", fontsize=11, fontweight="bold", color=WHITE)

    ax.set_ylim(0, 128)
    ax.set_xticks(x)
    ax.set_xticklabels(metrics, fontsize=12, fontweight="bold")
    ax.set_ylabel("Accuracy / Rate (%)", fontsize=12, fontweight="bold")
    ax.set_title("Exp 1: Single-Shot vs Naive Multi-Turn vs Hypothesis-Driven Investigation DAG (12 Scenarios)", fontsize=13.5, fontweight="bold", pad=16)
    ax.grid(axis="y", color=BORDER, linestyle="--", alpha=0.5)
    ax.set_axisbelow(True)
    ax.legend(facecolor=PANEL, edgecolor=BORDER, fontsize=10.5, loc="upper center", ncol=3, framealpha=0.95)
    fig.tight_layout()
    fig.savefig(CHARTS / "exp1_agent_comparison.png", facecolor=BG)
    plt.close(fig)


def make_exp2():
    by_d = RESULTS["exp2"]["by_driver"]
    keys = ["billing_contraction", "crm_slippage", "telemetry_outage", "support_sla_churn", "promo_cannibalization"]
    labels = [f"{by_d[k]['domain']}\n(n={by_d[k]['total']})" for k in keys]
    b_vals = [by_d[k]["billing_only_pct"] for k in keys]
    f_vals = [by_d[k]["five_dataset_pct"] for k in keys]

    x = np.arange(len(keys))
    w = 0.34
    fig, ax = plt.subplots(figsize=(12.5, 6.0), dpi=160)
    b1 = ax.bar(x - w / 2, b_vals, w, label=f"Single-Dataset Billing Only ({RESULTS['exp2']['overall_billing_only_pct']}% overall: 6/31)", color=ROSE)
    b2 = ax.bar(x + w / 2, f_vals, w, label=f"5-Dataset Autonomous Investigation ({RESULTS['exp2']['overall_five_dataset_pct']}% overall: 31/31)", color=CYAN)

    for bars in (b1, b2):
        for bar in bars:
            h = bar.get_height()
            ax.text(bar.get_x() + bar.get_width() / 2, h + 2.2, f"{h:.0f}%", ha="center", va="bottom", fontsize=11, fontweight="bold", color=WHITE)

    ax.set_ylim(0, 118)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=11.5, fontweight="bold")
    ax.set_ylabel("Root-Cause Discovery Rate (%)", fontsize=12, fontweight="bold")
    ax.set_title("Exp 2: Cross-Domain Root-Cause Visibility — Single Table vs 5 Linked Enterprise Datasets", fontsize=13.5, fontweight="bold", pad=16)
    ax.grid(axis="y", color=BORDER, linestyle="--", alpha=0.5)
    ax.set_axisbelow(True)
    ax.legend(facecolor=PANEL, edgecolor=BORDER, fontsize=10.5, loc="upper right")
    fig.tight_layout()
    fig.savefig(CHARTS / "exp2_cross_dataset_discovery.png", facecolor=BG)
    plt.close(fig)


def make_exp3():
    sc1 = TRACES["SC-01"]
    e3 = RESULTS["exp3"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.5, 5.8), dpi=160)

    # Left: SC-01 Dollar-Bridge Breakdown (delta bars in $K)
    drivers = [h for h in sc1["hypotheses"] if h["status"] == "CONFIRMED_DRIVER"]
    drivers.sort(key=lambda h: h["linked_impact_usd"])
    d_labels = [h["domain"] + "\n(" + h["segment"].split(" / ")[0] + ")" for h in drivers] + ["Residual\nNoise", "Total\nDelta"]
    d_vals = [h["linked_impact_usd"] / 1000.0 for h in drivers] + [sc1["residual_usd"] / 1000.0, sc1["total_delta_usd"] / 1000.0]
    d_cols = [ROSE, AMBER, CYAN, MUTED, EMERALD][:len(d_vals)]
    if len(d_vals) == 5:
        d_cols = [ROSE, AMBER, CYAN, "#64748B", EMERALD]
    bars = ax1.bar(range(len(d_vals)), d_vals, color=d_cols, width=0.58)
    for bar, v in zip(bars, d_vals):
        y_pos = v - 10 if v < 0 else v + 4
        ax1.text(bar.get_x() + bar.get_width() / 2, y_pos, f"${v:,.1f}K", ha="center", va="top" if v < 0 else "bottom", fontsize=10, fontweight="bold", color=WHITE)
    ax1.axhline(0, color=BORDER, linewidth=1.5)
    ax1.set_xticks(range(len(d_labels)))
    ax1.set_xticklabels(d_labels, fontsize=9.8, fontweight="bold")
    ax1.set_ylabel("Revenue Impact ($ Thousands)", fontsize=11, fontweight="bold")
    ax1.set_ylim(min(d_vals) * 1.25, 25)
    ax1.set_title(f"SC-01 Exact Dollar-Bridge (Recon Err: {sc1['reconciliation_error_pct']}%)", fontsize=12, fontweight="bold", pad=12)
    ax1.grid(axis="y", color=BORDER, linestyle="--", alpha=0.45)
    ax1.set_axisbelow(True)

    # Right: Latency across 12 scenarios (warm vs cold)
    sc_ids = list(e3["per_scenario_latency_ms"].keys())
    lats = [e3["per_scenario_latency_ms"][k] for k in sc_ids]
    bar_cols = [AMBER if i == 0 else CYAN for i in range(len(sc_ids))]
    ax2.bar(range(len(sc_ids)), lats, color=bar_cols, width=0.62)
    ax2.axhline(e3["p50_latency_ms"], color=EMERALD, linestyle="--", linewidth=2, label=f"p50 = {e3['p50_latency_ms']} ms (warm)")
    ax2.set_xticks(range(len(sc_ids)))
    ax2.set_xticklabels(sc_ids, rotation=45, fontsize=9, fontweight="bold")
    ax2.set_ylabel("End-to-End Local CPU Latency (ms)", fontsize=11, fontweight="bold")
    ax2.set_title("Exp 3: Autonomous Investigation Latency (72/72 SQL Verified)", fontsize=12, fontweight="bold", pad=12)
    ax2.grid(axis="y", color=BORDER, linestyle="--", alpha=0.45)
    ax2.set_axisbelow(True)
    ax2.legend(facecolor=PANEL, edgecolor=BORDER, fontsize=10, loc="upper right")

    fig.tight_layout()
    fig.savefig(CHARTS / "exp3_latency_and_bridge.png", facecolor=BG)
    plt.close(fig)


def make_diagram():
    W, H = 1600, 900
    img = Image.new("RGB", (W, H), (11, 17, 32))
    d = ImageDraw.Draw(img)
    fb = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 24)
    fm = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 19)
    fr = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 17)
    ft = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 32)

    d.text((60, 32), "Hypothesis-Driven Agentic Analytics: 4-Stage Investigation DAG", fill=(248, 250, 252), font=ft)
    d.text((60, 78), "Strathmore Cloud Systems  |  128,256 Rows Across 5 Linked DuckDB Datasets  |  100% Local CPU", fill=(148, 163, 184), font=fm)

    # 4 Stage boxes across top-middle
    stages = [
        ("STAGE 1", "Variance Attribution", "Headline delta &\nsegment slicing", (56, 189, 248)),
        ("STAGE 2", "Hypothesis Generation", "5 cross-domain\ncandidate drivers", (245, 158, 11)),
        ("STAGE 3", "Statistical Falsification", "Welch t-test (p<0.01)\n+ dollar linkage", (244, 63, 94)),
        ("STAGE 4", "Dollar-Bridge Recon", "Mutually exclusive\n<= 1% error proof", (16, 185, 129)),
    ]
    sx = 60
    for i, (st, title, desc, col) in enumerate(stages):
        x1, y1, x2, y2 = sx, 145, sx + 340, 335
        d.rounded_rectangle([x1, y1, x2, y2], radius=16, fill=(17, 25, 46), outline=col, width=3)
        d.rectangle([x1 + 16, y1, x2 - 16, y1 + 7], fill=col)
        d.text((x1 + 22, y1 + 22), st, fill=col, font=fm)
        d.text((x1 + 22, y1 + 54), title, fill=(248, 250, 252), font=fb)
        d.text((x1 + 22, y1 + 100), desc, fill=(203, 213, 225), font=fr)
        if i < 3:
            d.line([(x2 + 4, 240), (x2 + 34, 240)], fill=(148, 163, 184), width=4)
            d.polygon([(x2 + 36, 240), (x2 + 24, 232), (x2 + 24, 248)], fill=(148, 163, 184))
        sx += 380

    # 5 Enterprise DuckDB datasets row
    d.text((60, 385), "5 LINKED ENTERPRISE DATASETS IN DUCKDB (JOINED BY account_id + period + segment)", fill=(56, 189, 248), font=fm)
    datasets = [
        ("billing_invoices", "32,256 rows", "Plan/Usage MRR,\nDiscounts, Churn", (56, 189, 248)),
        ("crm_pipeline", "20,736 rows", "Closed ARR,\nSlipped Days", (16, 185, 129)),
        ("product_telemetry", "43,008 rows", "API Errors, p99,\nOutage Minutes", (245, 158, 11)),
        ("support_incidents", "16,128 rows", "Sev-1 SLA Breach,\nCSAT Score", (244, 63, 94)),
        ("marketing_campaigns", "16,128 rows", "Promo Codes,\nCannibalization", (168, 85, 247)),
    ]
    dx = 60
    for name, cnt, desc, col in datasets:
        x1, y1, x2, y2 = dx, 425, dx + 276, 595
        d.rounded_rectangle([x1, y1, x2, y2], radius=14, fill=(17, 25, 46), outline=col, width=2)
        d.text((x1 + 18, y1 + 18), name, fill=col, font=fm)
        d.text((x1 + 18, y1 + 48), cnt, fill=(248, 250, 252), font=fb)
        d.text((x1 + 18, y1 + 92), desc, fill=(203, 213, 225), font=fr)
        # Connector up to Stage 2/3
        cx = (x1 + x2) // 2
        d.line([(cx, y1), (cx, 355)], fill=(51, 65, 85), width=2)
        dx += 300

    # Bottom Outcome Panels: Confirmed Drivers vs Falsified Red Herrings
    d.rounded_rectangle([60, 645, 780, 845], radius=16, fill=(15, 41, 37), outline=(16, 185, 129), width=3)
    d.text((88, 668), "CONFIRMED DRIVERS (p < 0.01 & Direct $ Linkage)", fill=(16, 185, 129), font=fm)
    d.text((88, 712), "100.0% Root-Cause Recall (31/31) across all 5 domains\n100.0% Exact Dollar-Bridge Reconciliation (0.058% mean err)\nEvery driver backed by reproducible DuckDB SQL + t-statistic", fill=(226, 232, 240), font=fr)

    d.rounded_rectangle([820, 645, 1540, 845], radius=16, fill=(46, 20, 28), outline=(244, 63, 94), width=3)
    d.text((848, 668), "FALSIFIED RED HERRINGS (p >= 0.01 or $0 Linkage)", fill=(244, 63, 94), font=fm)
    d.text((848, 712), "100.0% Red-Herring Rejection (24/24) vs 16.7% Naive SQL\nEliminates benign latency blips, FAQ ticket spikes & spend shifts\nPrevents executive wild-goose chases and double-counted bridges", fill=(226, 232, 240), font=fr)

    img.save(DIAGRAMS / "agentic_investigation_dag.png", "PNG")


if __name__ == "__main__":
    make_exp1()
    make_exp2()
    make_exp3()
    make_diagram()
    print("Generated 3 charts and 1 architecture diagram successfully.")