"""Generate publication-grade dark-slate charts and architecture diagram for Lesson 110."""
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
CYAN = "#38BDF8"
EMERALD = "#10B981"
AMBER = "#F59E0B"
ROSE = "#F43F5E"
VIOLET = "#A855F7"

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


def make_exp1_chart() -> None:
    e1 = DATA["exp1_discovery_consistency"]
    drift = DATA["live_numeric_drift"]["dec_2026_arr_usd"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15.5, 6.4), gridspec_kw={"width_ratios": [1.35, 1.0]})
    fig.patch.set_facecolor(BG)

    labels = ["Source Selection\nAccuracy (%)", "Cross-Agent Metric\nConsistency (%)", "Deprecated / Wrong\nTable Usage (%)"]
    raw_a = [
        e1["raw_warehouse_42_tables"]["correct_source_accuracy_pct"],
        e1["raw_warehouse_42_tables"]["cross_agent_metric_consistency_pct"],
        e1["raw_warehouse_42_tables"]["deprecated_or_wrong_table_usage_pct"],
    ]
    raw_b = [
        e1["raw_with_name_heuristics"]["correct_source_accuracy_pct"],
        e1["raw_with_name_heuristics"]["cross_agent_metric_consistency_pct"],
        e1["raw_with_name_heuristics"]["deprecated_or_wrong_table_usage_pct"],
    ]
    mesh = [
        e1["ai_data_product_mesh"]["correct_source_accuracy_pct"],
        e1["ai_data_product_mesh"]["cross_agent_metric_consistency_pct"],
        e1["ai_data_product_mesh"]["deprecated_or_wrong_table_usage_pct"],
    ]

    x = np.arange(len(labels))
    w = 0.25
    b1 = ax1.bar(x - w, raw_a, w, label="Raw Warehouse (42 Tables)", color=ROSE, edgecolor="none", zorder=3)
    b2 = ax1.bar(x, raw_b, w, label="Raw + Name Heuristics", color=AMBER, edgecolor="none", zorder=3)
    b3 = ax1.bar(x + w, mesh, w, label="AI Data Product Mesh (8 Products)", color=EMERALD, edgecolor="none", zorder=3)

    for bars in (b1, b2, b3):
        for bar in bars:
            h = bar.get_height()
            ax1.text(bar.get_x() + bar.get_width() / 2, h + 2.0, f"{h:.1f}%", ha="center", va="bottom", fontsize=10.5, fontweight="bold", color=TEXT)

    ax1.set_ylim(0, 118)
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=11, fontweight="bold")
    ax1.set_ylabel("Percentage (%)", fontsize=11, fontweight="bold")
    ax1.set_title("Exp 1: 30 Cross-Domain Agent Questions", fontsize=13.5, fontweight="bold", color=CYAN, pad=12)
    ax1.grid(axis="y", color=BORDER, linestyle="--", alpha=0.6, zorder=0)
    ax1.legend(loc="upper center", bbox_to_anchor=(0.5, -0.15), ncol=3, frameon=False, fontsize=10)

    # Right panel: Live Dec 2026 ARR numeric drift across raw tables vs certified product
    src_labels = ["dp_arr_monthly\n(Certified)", "legacy_arr_\nmanual_fix", "raw_invoices_\nunfiltered", "tmp_rev_v2_\nfinal"]
    vals_m = [
        drift["certified_dp_arr_monthly"] / 1e6,
        drift["legacy_arr_manual_fix"] / 1e6,
        drift["raw_invoices_unfiltered"] / 1e6,
        drift["tmp_rev_v2_final"] / 1e6,
    ]
    cols = [EMERALD, AMBER, ROSE, ROSE]
    errs = ["Baseline", f"+{drift['legacy_arr_error_pct']:.1f}%", f"+{drift['raw_invoice_error_pct']:.1f}%", f"{drift['tmp_rev_error_pct']:.1f}%"]
    y2 = np.arange(len(src_labels))
    bars2 = ax2.barh(y2, vals_m, height=0.55, color=cols, zorder=3)
    ax2.axvline(vals_m[0], color=EMERALD, linestyle="--", linewidth=1.6, alpha=0.85, zorder=2)
    for bar, val, err in zip(bars2, vals_m, errs):
        ax2.text(val + 1.5, bar.get_y() + bar.get_height() / 2, f"${val:.2f}M ({err})", va="center", ha="left", fontsize=10.5, fontweight="bold", color=TEXT)
    ax2.set_yticks(y2)
    ax2.set_yticklabels(src_labels, fontsize=10.5, fontweight="bold")
    ax2.invert_yaxis()
    ax2.set_xlim(0, 122)
    ax2.set_xlabel("Dec 2026 Reported ARR ($ Millions USD)", fontsize=10.5, fontweight="bold")
    ax2.set_title("Live DuckDB Metric Drift (Same Month)", fontsize=13.5, fontweight="bold", color=AMBER, pad=12)
    ax2.grid(axis="x", color=BORDER, linestyle="--", alpha=0.6, zorder=0)

    fig.suptitle("Bramwell Industrial Group · Raw 42-Table Warehouse vs Certified AI Data Product Mesh", fontsize=15.5, fontweight="bold", color="#F8FAFC", y=0.98)
    plt.tight_layout(rect=[0, 0.05, 1, 0.93])
    fig.savefig(CHARTS / "exp1_discovery_consistency.png", dpi=160, facecolor=BG)
    plt.close(fig)


def make_exp2_chart() -> None:
    e2 = DATA["exp2_sla_scope_gatekeeper"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15.5, 6.2), gridspec_kw={"width_ratios": [1.15, 1.0]})
    fig.patch.set_facecolor(BG)

    cats = ["Bad Read\nPrevention (%)", "Owner Escalation\nCoverage (%)", "Healthy Query\nPass-Through (%)"]
    unguarded = [
        e2["unguarded_raw_reads"]["bad_read_prevention_pct"],
        e2["unguarded_raw_reads"]["owner_escalation_coverage_pct"],
        e2["unguarded_raw_reads"]["healthy_pass_through_pct"],
    ]
    gated = [
        e2["data_product_mesh_gatekeeper"]["bad_read_prevention_pct"],
        e2["data_product_mesh_gatekeeper"]["owner_escalation_coverage_pct"],
        e2["data_product_mesh_gatekeeper"]["healthy_pass_through_pct"],
    ]

    x = np.arange(len(cats))
    w = 0.34
    b1 = ax1.bar(x - w / 2, unguarded, w, label="Unguarded Raw Reads", color=ROSE, zorder=3)
    b2 = ax1.bar(x + w / 2, gated, w, label="Data Product Mesh Gatekeeper", color=EMERALD, zorder=3)
    for bars in (b1, b2):
        for bar in bars:
            h = bar.get_height()
            ax1.text(bar.get_x() + bar.get_width() / 2, h + 2.2, f"{h:.0f}%", ha="center", va="bottom", fontsize=11.5, fontweight="bold", color=TEXT)

    ax1.set_ylim(0, 118)
    ax1.set_xticks(x)
    ax1.set_xticklabels(cats, fontsize=11, fontweight="bold")
    ax1.set_ylabel("Percentage (%)", fontsize=11, fontweight="bold")
    ax1.set_title("Exp 2: 20 Agent Queries (15 Incidents + 5 Controls)", fontsize=13.5, fontweight="bold", color=CYAN, pad=12)
    ax1.grid(axis="y", color=BORDER, linestyle="--", alpha=0.6, zorder=0)
    ax1.legend(loc="upper left", frameon=False, fontsize=10.5)

    # Right panel: Incident breakdown
    bk = e2["breakdown_by_incident"]
    inc_names = ["Stale Freshness\nSLA Breach", "Contract / Quality\nViolation", "Unauthorized\nAgent Scope", "Healthy Certified\nControl"]
    blocked_vals = [bk["stale_sla"]["blocked"], bk["contract_breach"]["blocked"], bk["unauthorized_scope"]["blocked"], bk["healthy"]["blocked"]]
    passed_vals = [bk["stale_sla"]["total"] - bk["stale_sla"]["blocked"], bk["contract_breach"]["total"] - bk["contract_breach"]["blocked"], bk["unauthorized_scope"]["total"] - bk["unauthorized_scope"]["blocked"], bk["healthy"]["total"] - bk["healthy"]["blocked"]]

    y = np.arange(len(inc_names))
    ax2.barh(y, blocked_vals, height=0.55, color=AMBER, label="Blocked + Owner Escalated", zorder=3)
    ax2.barh(y, passed_vals, left=blocked_vals, height=0.55, color=EMERALD, label="Certified Query Passed", zorder=3)
    for i, (bv, pv) in enumerate(zip(blocked_vals, passed_vals)):
        lbl = f"{bv}/5 Blocked & Escalated" if bv > 0 else f"{pv}/5 Passed Cleanly"
        ax2.text(5.15, i, lbl, va="center", ha="left", fontsize=10.5, fontweight="bold", color=AMBER if bv > 0 else EMERALD)

    ax2.set_yticks(y)
    ax2.set_yticklabels(inc_names, fontsize=10.5, fontweight="bold")
    ax2.invert_yaxis()
    ax2.set_xlim(0, 8.2)
    ax2.set_xlabel("Query Count (out of 5 per class)", fontsize=10.5, fontweight="bold")
    ax2.set_title("Gatekeeper Enforcement by Incident Class", fontsize=13.5, fontweight="bold", color=AMBER, pad=12)
    ax2.grid(axis="x", color=BORDER, linestyle="--", alpha=0.6, zorder=0)
    ax2.legend(loc="lower right", frameon=False, fontsize=10)

    fig.suptitle("Automated SLA Freshness, Contract & Agent Scope Gatekeeper (Zero Bad Reads)", fontsize=15.5, fontweight="bold", color="#F8FAFC", y=0.98)
    plt.tight_layout(rect=[0, 0.02, 1, 0.93])
    fig.savefig(CHARTS / "exp2_sla_scope_gatekeeper.png", dpi=160, facecolor=BG)
    plt.close(fig)


def make_exp3_chart() -> None:
    e3 = DATA["exp3_composition_efficiency"]
    tiers = e3["tiers"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15.5, 6.2))
    fig.patch.set_facecolor(BG)

    # Left: Context Token Reduction
    tok_labels = ["Raw 42-Table\nSchema Dump", "1-Domain\nYAML Port", "2-Domain\nYAML Ports", "3-Domain\nYAML Ports"]
    tok_vals = [
        e3["raw_42_table_schema_tokens"],
        tiers["1-domain"]["descriptor_tokens"],
        tiers["2-domain"]["descriptor_tokens"],
        tiers["3-domain"]["descriptor_tokens"],
    ]
    tok_cols = [ROSE, EMERALD, CYAN, AMBER]
    x1 = np.arange(len(tok_labels))
    bars1 = ax1.bar(x1, tok_vals, width=0.55, color=tok_cols, zorder=3)
    for i, (bar, v) in enumerate(zip(bars1, tok_vals)):
        suffix = "" if i == 0 else f"\n(-{(1 - v / tok_vals[0]) * 100:.1f}%)"
        ax1.text(bar.get_x() + bar.get_width() / 2, v + 45, f"{v:,}{suffix}", ha="center", va="bottom", fontsize=10.5, fontweight="bold", color=TEXT)
    ax1.set_ylim(0, 2550)
    ax1.set_xticks(x1)
    ax1.set_xticklabels(tok_labels, fontsize=10.5, fontweight="bold")
    ax1.set_ylabel("Estimated Prompt Context Tokens", fontsize=11, fontweight="bold")
    ax1.set_title(f"Context Token Reduction (Mean -{e3['overall_token_reduction_pct']}%)", fontsize=13.5, fontweight="bold", color=CYAN, pad=12)
    ax1.grid(axis="y", color=BORDER, linestyle="--", alpha=0.6, zorder=0)

    # Right: DuckDB Cross-Domain Composition Latency (p50 & p95 over 150 runs)
    t_names = ["1-Domain\nProduct Query", "2-Domain\nCertified Join", "3-Domain\nCertified Join"]
    p50s = [tiers["1-domain"]["p50_ms"], tiers["2-domain"]["p50_ms"], tiers["3-domain"]["p50_ms"]]
    p95s = [tiers["1-domain"]["p95_ms"], tiers["2-domain"]["p95_ms"], tiers["3-domain"]["p95_ms"]]
    x2 = np.arange(len(t_names))
    w = 0.34
    b_p50 = ax2.bar(x2 - w / 2, p50s, w, label="p50 Latency (ms)", color=EMERALD, zorder=3)
    b_p95 = ax2.bar(x2 + w / 2, p95s, w, label="p95 Latency (ms)", color=AMBER, zorder=3)
    for bars in (b_p50, b_p95):
        for bar in bars:
            h = bar.get_height()
            ax2.text(bar.get_x() + bar.get_width() / 2, h + 0.6, f"{h:.1f} ms", ha="center", va="bottom", fontsize=10.5, fontweight="bold", color=TEXT)
    ax2.set_ylim(0, 34)
    ax2.set_xticks(x2)
    ax2.set_xticklabels(t_names, fontsize=10.5, fontweight="bold")
    ax2.set_ylabel("End-to-End Local CPU Latency (ms)", fontsize=11, fontweight="bold")
    ax2.set_title("Discovery + Gatekeeper + DuckDB Parquet Join (150 Runs)", fontsize=13.5, fontweight="bold", color=AMBER, pad=12)
    ax2.grid(axis="y", color=BORDER, linestyle="--", alpha=0.6, zorder=0)
    ax2.legend(loc="upper left", frameon=False, fontsize=10.5)

    fig.suptitle("Exp 3: Sub-26ms Cross-Domain Parquet Composition with 87.1% Fewer Context Tokens", fontsize=15.5, fontweight="bold", color="#F8FAFC", y=0.98)
    plt.tight_layout(rect=[0, 0.02, 1, 0.93])
    fig.savefig(CHARTS / "exp3_composition_efficiency.png", dpi=160, facecolor=BG)
    plt.close(fig)


def make_architecture_diagram() -> None:
    """Render clean 16:9 dark-slate Federated AI Data Product Mesh architecture diagram."""
    fig, ax = plt.subplots(figsize=(16, 9))
    fig.patch.set_facecolor(BG)
    ax.set_facecolor(BG)
    ax.set_xlim(0, 16)
    ax.set_ylim(0, 9)
    ax.axis("off")

    def box(x, y, w, h, title, body, edge, fill=PANEL, title_col=None):
        rect = patches.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.06,rounding_size=0.18", facecolor=fill, edgecolor=edge, linewidth=2.2)
        ax.add_patch(rect)
        ax.text(x + 0.18, y + h - 0.34, title, fontsize=11.5, fontweight="bold", color=title_col or edge, va="top")
        ax.text(x + 0.18, y + h - 0.68, body, fontsize=9.3, color=TEXT, va="top", linespacing=1.35)

    ax.text(8.0, 8.62, "FEDERATED AI DATA PRODUCT MESH ARCHITECTURE", ha="center", va="center", fontsize=18, fontweight="bold", color="#F8FAFC")
    ax.text(8.0, 8.22, "Bramwell Industrial Group · 42 Raw Warehouse Tables -> 8 Certified AI Data Products -> Governed Agent Composition", ha="center", va="center", fontsize=11, color=AMBER)

    # Column 1: 4 Domain Teams (Left)
    ax.text(2.15, 7.65, "1. DOMAIN-OWNED DATA PRODUCTS", ha="center", fontsize=10.5, fontweight="bold", color=CYAN)
    domains = [
        ("Revenue & Billing", "dp_arr_monthly · dp_invoice_collections\n11 raw tables -> 2 certified Parquet ports", CYAN, 5.95),
        ("Supply Chain & Inv.", "dp_order_fulfillment · dp_warehouse_stock_risk\n11 raw tables -> 2 certified Parquet ports", EMERALD, 4.25),
        ("Customer Success", "dp_account_health · dp_support_sla\n10 raw tables -> 2 certified Parquet ports", AMBER, 2.55),
        ("Product Telemetry", "dp_fleet_uptime · dp_feature_adoption\n10 raw tables -> 2 certified Parquet ports", VIOLET, 0.85),
    ]
    for title, body, col, yy in domains:
        box(0.35, yy, 3.65, 1.38, title, body, col)

    # Column 2: Self-Describing Product Contract (Center-Left)
    ax.text(6.35, 7.65, "2. PRODUCT DESCRIPTOR", ha="center", fontsize=10.5, fontweight="bold", color=EMERALD)
    box(
        4.65, 2.0, 3.4, 5.2,
        "data-product.yaml + Parquet",
        "• Domain Owner & Escalation\n  team@bramwell.example\n\n"
        "• Semantic Glossary\n  Exact KPI SQL & exclusions\n\n"
        "• Typed Output Port\n  output_port.parquet (DuckDB)\n\n"
        "• Certified Join Keys\n  account_id · month_key\n  region_code\n\n"
        "• Live SLA & Governance\n  Freshness · Completeness\n  Null Keys · Agent Scopes",
        EMERALD, fill="#122138",
    )

    # Column 3: Federated Mesh Registry & Gatekeeper (Center-Right)
    ax.text(10.55, 7.65, "3. MESH REGISTRY & GATEKEEPER", ha="center", fontsize=10.5, fontweight="bold", color=AMBER)
    box(
        8.75, 4.65, 3.6, 2.55,
        "Semantic Discovery Registry",
        "• Indexes 8 YAML descriptors\n"
        "• 269 avg tokens (-87.1% vs\n  2,091 raw 42-table DDL)\n"
        "• 100% (30/30) source accuracy\n"
        "• 0% deprecated/tmp table reads",
        CYAN, fill="#13223A",
    )
    box(
        8.75, 1.55, 3.6, 2.65,
        "Runtime SLA & Scope Gatekeeper",
        "• Freshness SLA check (min)\n"
        "• Completeness & null-key check\n"
        "• Agent scope & PII policy check\n"
        "• 100% (15/15) bad reads blocked\n"
        "• Degraded mode -> Owner Slack",
        AMBER, fill="#1D2234",
    )

    # Column 4: AI Agents & DuckDB Composer (Right)
    ax.text(14.3, 7.65, "4. AI AGENT CONSUMERS", ha="center", fontsize=10.5, fontweight="bold", color=VIOLET)
    box(
        12.95, 4.45, 2.7, 2.75,
        "Cross-Domain DuckDB\nParquet Composer",
        "• Zero-server local SQL\n"
        "• Joins certified ports\n  on account_id + month\n"
        "• 21.8 ms p50 latency\n"
        "• 100% KPI consistency",
        EMERALD,
    )
    box(
        12.95, 1.55, 2.7, 2.45,
        "Scoped AI Agents",
        "• finance-agent\n"
        "• ops-agent\n"
        "• cs-agent\n"
        "• telemetry-agent\n"
        "• exec-agent",
        VIOLET,
    )

    # Arrows
    arrow_kw = dict(arrowstyle="-|>,head_width=0.28,head_length=0.45", lw=2.0, color=MUTED)
    for yy in (6.64, 4.94, 3.24, 1.54):
        ax.annotate("", xy=(4.62, 4.6), xytext=(4.03, yy), arrowprops=dict(**arrow_kw))
    ax.annotate("", xy=(8.72, 5.9), xytext=(8.08, 5.4), arrowprops=dict(arrowstyle="-|>,head_width=0.3,head_length=0.45", lw=2.4, color=CYAN))
    ax.annotate("", xy=(8.72, 2.9), xytext=(8.08, 3.4), arrowprops=dict(arrowstyle="-|>,head_width=0.3,head_length=0.45", lw=2.4, color=AMBER))
    ax.annotate("", xy=(10.55, 4.24), xytext=(10.55, 4.62), arrowprops=dict(arrowstyle="-|>,head_width=0.28,head_length=0.4", lw=2.2, color=AMBER))
    ax.annotate("", xy=(12.92, 5.8), xytext=(12.38, 5.8), arrowprops=dict(arrowstyle="-|>,head_width=0.3,head_length=0.45", lw=2.4, color=EMERALD))
    ax.annotate("", xy=(12.92, 2.8), xytext=(12.38, 2.8), arrowprops=dict(arrowstyle="-|>,head_width=0.3,head_length=0.45", lw=2.4, color=VIOLET))
    ax.annotate("", xy=(14.3, 4.42), xytext=(14.3, 4.04), arrowprops=dict(arrowstyle="<->,head_width=0.25,head_length=0.35", lw=2.0, color=CYAN))

    # Footer banner
    footer = patches.FancyBboxPatch((0.35, 0.18), 15.3, 0.45, boxstyle="round,pad=0.04,rounding_size=0.12", facecolor="#17223B", edgecolor=BORDER, linewidth=1.5)
    ax.add_patch(footer)
    ax.text(8.0, 0.405, "100% Local CPU · Python + DuckDB + YAML Contracts + Parquet Output Ports · Zero Paid APIs", ha="center", va="center", fontsize=10.5, fontweight="bold", color=CYAN)

    plt.tight_layout(pad=0.2)
    fig.savefig(DIAGRAMS / "federated_mesh_architecture.png", dpi=120, facecolor=BG)
    plt.close(fig)


if __name__ == "__main__":
    make_exp1_chart()
    make_exp2_chart()
    make_exp3_chart()
    make_architecture_diagram()
    print("Generated 3 benchmark charts and 1 architecture diagram.")
