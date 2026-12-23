"""Generate 3 publication-grade dark-theme benchmark charts and 1 architecture diagram for Lesson 96."""
from __future__ import annotations

import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np

BASE = Path(__file__).resolve().parent.parent
DATA = json.loads((BASE / "data" / "benchmark_results.json").read_text(encoding="utf-8"))
CHARTS = BASE / "charts"
DIAGS = BASE / "diagrams"
CHARTS.mkdir(parents=True, exist_ok=True)
DIAGS.mkdir(parents=True, exist_ok=True)

BG = "#0A0F1E"
PANEL = "#111A30"
GRID = "#1E2D4A"
TEXT = "#F8FAFC"
MUTED = "#94A3B8"
CYAN = "#22D3EE"
AMBER = "#F59E0B"
EMERALD = "#10B981"
CORAL = "#FB7185"
VIOLET = "#A78BFA"

plt.rcParams.update({
    "figure.facecolor": BG,
    "axes.facecolor": PANEL,
    "axes.edgecolor": GRID,
    "axes.labelcolor": TEXT,
    "xtick.color": TEXT,
    "ytick.color": MUTED,
    "text.color": TEXT,
    "font.family": "DejaVu Sans",
})


def make_exp1_chart():
    e1 = DATA["exp1_architecture_comparison"]
    labels = ["Stateless\nLLM", "Rolling\nSummary", "Flat Vector\nRAG", "3-Tier Agentic\nMemory (Ours)"]
    keys = ["stateless", "rolling_summary", "flat_vector_rag", "three_tier_agentic"]
    recall = [e1[k]["cross_session_recall_pct"] for k in keys]
    upd = [e1[k]["fact_update_resolution_pct"] for k in keys]
    toks = [e1[k]["avg_prompt_tokens"] for k in keys]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.5, 6.2), gridspec_kw={"width_ratios": [1.55, 1.0]})
    fig.patch.set_facecolor(BG)

    x = np.arange(len(labels))
    w = 0.35
    b1 = ax1.bar(x - w/2, recall, w, label="Cross-Session Recall (%)", color=CYAN, edgecolor="none", zorder=3)
    b2 = ax1.bar(x + w/2, upd, w, label="Fact-Update Resolution (%)", color=AMBER, edgecolor="none", zorder=3)

    ax1.set_ylim(0, 118)
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=11, fontweight="bold")
    ax1.set_ylabel("Accuracy (%)", fontsize=11, fontweight="bold")
    ax1.set_title("Accuracy Across 50 Multi-Session Trajectories (150 Queries)", fontsize=13, fontweight="bold", pad=12)
    ax1.grid(axis="y", color=GRID, linestyle="--", alpha=0.7, zorder=0)
    ax1.legend(loc="upper left", frameon=True, facecolor=BG, edgecolor=GRID, fontsize=10)

    for bars in (b1, b2):
        for bar in bars:
            h = bar.get_height()
            ax1.text(bar.get_x() + bar.get_width()/2, h + 2.2, f"{h:.1f}%", ha="center", va="bottom", fontsize=10, fontweight="bold", color=TEXT)

    cols = [MUTED, VIOLET, CORAL, EMERALD]
    b3 = ax2.bar(x, toks, 0.52, color=cols, zorder=3)
    ax2.set_ylim(0, max(toks) * 1.28)
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels, fontsize=10, fontweight="bold")
    ax2.set_ylabel("Avg Prompt Tokens / Turn", fontsize=11, fontweight="bold")
    ax2.set_title("Prompt Token Budget & p95 Latency", fontsize=13, fontweight="bold", pad=12)
    ax2.grid(axis="y", color=GRID, linestyle="--", alpha=0.7, zorder=0)

    for bar, k in zip(b3, keys):
        h = bar.get_height()
        lat = e1[k]["p95_latency_ms"]
        ax2.text(bar.get_x() + bar.get_width()/2, h + 4, f"{h:.1f} tok\n({lat:.2f} ms)", ha="center", va="bottom", fontsize=9.5, fontweight="bold", color=TEXT)

    fig.suptitle("Exp 1 · Memory Architecture Comparison (Solstice Meridian Systems · Local CPU)", fontsize=15, fontweight="bold", y=0.98)
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    plt.savefig(CHARTS / "exp1_architecture_comparison.png", dpi=150, facecolor=BG)
    plt.close()


def make_exp2_chart():
    e2 = DATA["exp2_consolidation_scaling"]
    sess = [r["sessions"] for r in e2]
    unb = [r["unbounded_log_tokens"] for r in e2]
    cons = [r["consolidated_prompt_tokens"] for r in e2]
    lats = [r["p95_latency_ms"] for r in e2]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.5, 6.0), gridspec_kw={"width_ratios": [1.4, 1.0]})
    fig.patch.set_facecolor(BG)

    ax1.plot(sess, unb, marker="o", linewidth=3, markersize=8, color=CORAL, label="Unbounded Chat Log (Linear Blowup)")
    ax1.plot(sess, cons, marker="s", linewidth=3, markersize=8, color=EMERALD, label="3-Tier Consolidation + TTL Decay (Flat Budget)")
    ax1.fill_between(sess, cons, unb, color=CORAL, alpha=0.10)
    ax1.set_yscale("log")
    ax1.set_xlabel("Accumulated Agent Sessions", fontsize=11, fontweight="bold")
    ax1.set_ylabel("Prompt Tokens / Turn (Log Scale)", fontsize=11, fontweight="bold")
    ax1.set_title("Prompt Token Scaling: 10 to 250 Sessions (25× History)", fontsize=13, fontweight="bold", pad=12)
    ax1.grid(True, color=GRID, linestyle="--", alpha=0.7)
    ax1.legend(loc="upper left", frameon=True, facecolor=BG, edgecolor=GRID, fontsize=10)

    ax1.annotate("39,250 tok", xy=(250, 39250), xytext=(178, 22000),
                 arrowprops=dict(arrowstyle="->", color=CORAL, lw=1.8), fontsize=11, fontweight="bold", color=CORAL)
    ax1.annotate("83.8 tok (468.7× leaner)", xy=(250, 83.8), xytext=(105, 220),
                 arrowprops=dict(arrowstyle="->", color=EMERALD, lw=1.8), fontsize=11, fontweight="bold", color=EMERALD)

    ax2.plot(sess, lats, marker="D", linewidth=3, markersize=8, color=CYAN, label="p95 Retrieval Latency (ms)")
    ax2.set_ylim(0, 1.05)
    ax2.set_xlabel("Accumulated Agent Sessions", fontsize=11, fontweight="bold")
    ax2.set_ylabel("p95 Retrieval Latency (ms)", fontsize=11, fontweight="bold")
    ax2.set_title("Sub-Millisecond p95 Latency & 100% Recall", fontsize=13, fontweight="bold", pad=12)
    ax2.grid(True, color=GRID, linestyle="--", alpha=0.7)
    for sx, ly in zip(sess, lats):
        ax2.text(sx, ly + 0.05, f"{ly:.2f}ms", ha="center", fontsize=9.5, fontweight="bold", color=CYAN)
    ax2.text(0.5, 0.86, "Recall stays 100.0% across all 6 checkpoints\n(48 superseded + 49 TTL-expired cleanly pruned)",
             transform=ax2.transAxes, ha="center", fontsize=10, fontweight="bold", color=AMBER,
             bbox=dict(boxstyle="round,pad=0.5", facecolor=BG, edgecolor=AMBER, lw=1.5))

    fig.suptitle("Exp 2 · Periodic Consolidation & TTL Decay Scaling (10 → 250 Sessions)", fontsize=15, fontweight="bold", y=0.98)
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    plt.savefig(CHARTS / "exp2_consolidation_scaling.png", dpi=150, facecolor=BG)
    plt.close()


def make_exp3_chart():
    e3 = DATA["exp3_isolation_and_provenance_gate"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.5, 6.0))
    fig.patch.set_facecolor(BG)

    cats = ["Unscoped Flat\nVector Index", "Scoped 3-Tier\nAgentic Engine"]
    leaks = [e3["flat_index_leak_rate_pct"], e3["scoped_3tier_leak_rate_pct"]]
    ax1.bar(cats, leaks, width=0.45, color=[CORAL, EMERALD], zorder=3)
    ax1.set_ylim(0, 118)
    ax1.set_ylabel("Cross-Tenant Leakage Rate (%)", fontsize=11, fontweight="bold")
    ax1.set_title("Multi-Tenant Isolation (40 Adversarial Cross-Tenant Queries)", fontsize=12.5, fontweight="bold", pad=12)
    ax1.grid(axis="y", color=GRID, linestyle="--", alpha=0.7, zorder=0)
    ax1.text(0, leaks[0] + 3, f"{e3['flat_index_leaks']}/40 Leaked (100.0%)", ha="center", fontsize=11, fontweight="bold", color=CORAL)
    ax1.text(1, leaks[1] + 3, f"{e3['scoped_3tier_leaks']}/40 Leaked (0.0%)", ha="center", fontsize=11, fontweight="bold", color=EMERALD)

    reasons = e3["block_reasons"]
    r_labels = [
        "Valid Verified\nWrites Committed",
        "Untrusted Source\nBlocked",
        "Prompt Injection\nBlocked",
        "Low Confidence\nBlocked (<0.75)",
        "Missing Provenance\nRef Blocked",
        "Cross-Tenant\nWrite Blocked",
    ]
    r_vals = [
        e3["write_gate_valid_committed"],
        reasons.get("untrusted_source_blocked", 0),
        reasons.get("prompt_injection_pattern_blocked", 0),
        reasons.get("low_confidence_blocked", 0),
        reasons.get("missing_provenance_ref", 0),
        reasons.get("cross_tenant_write_blocked", 0),
    ]
    r_cols = [EMERALD, CORAL, CORAL, AMBER, AMBER, VIOLET]
    y = np.arange(len(r_labels))
    ax2.barh(y, r_vals, color=r_cols, height=0.58, zorder=3)
    ax2.set_yticks(y)
    ax2.set_yticklabels(r_labels, fontsize=10, fontweight="bold")
    ax2.invert_yaxis()
    ax2.set_xlim(0, 20)
    ax2.set_xlabel("Write Attempts (32 Total: 16 Valid + 16 Untrusted)", fontsize=11, fontweight="bold")
    ax2.set_title("Write-Provenance Gate: 100.0% Precision & 100.0% Recall", fontsize=12.5, fontweight="bold", pad=12)
    ax2.grid(axis="x", color=GRID, linestyle="--", alpha=0.7, zorder=0)
    for yi, v in zip(y, r_vals):
        ax2.text(v + 0.4, yi, str(v), va="center", fontsize=11, fontweight="bold", color=TEXT)

    fig.suptitle("Exp 3 · Multi-Tenant Isolation & Write-Provenance Security Gate", fontsize=15, fontweight="bold", y=0.98)
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    plt.savefig(CHARTS / "exp3_isolation_provenance_gate.png", dpi=150, facecolor=BG)
    plt.close()


def make_architecture_diagram():
    fig, ax = plt.subplots(figsize=(15.5, 8.2))
    fig.patch.set_facecolor(BG)
    ax.set_facecolor(BG)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 60)
    ax.axis("off")

    def box(x, y, w, h, title, body, edge, fill=PANEL, title_col=None):
        rect = patches.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.6,rounding_size=1.4",
                                      facecolor=fill, edgecolor=edge, linewidth=2.4)
        ax.add_patch(rect)
        ax.text(x + 1.6, y + h - 2.6, title, fontsize=12.5, fontweight="bold", color=title_col or edge, va="top")
        ax.text(x + 1.6, y + h - 6.0, body, fontsize=10.2, color="#E2E8F0", va="top", linespacing=1.45)

    ax.text(50, 57.5, "3-Tier Enterprise Agentic Memory Architecture (Solstice Meridian Systems)",
            ha="center", va="center", fontsize=17, fontweight="bold", color=TEXT)
    ax.text(50, 54.4, "Bounded Working Scratchpad  +  SQLite FTS5 Episodic Log  +  Belief-Revised Semantic & Procedural Store",
            ha="center", va="center", fontsize=11.5, color=MUTED)

    box(3, 39, 27, 12, "Enterprise AI Agent Session",
        "Multi-session user & ops queries\nTenant ID + Role Scope attached\nCalls scoped retrieve_context()",
        CYAN)

    box(36, 39, 28, 12, "Tier 1 · Working Memory",
        "Bounded active scratchpad (≤380 tok)\nHolds current goal + active slots\nTop active facts + relevant episodes",
        AMBER)

    box(70, 39, 27, 12, "Write-Provenance & Trust Gate",
        "5 deterministic security checks:\nTenant match · Trusted source\nProvenance ref · Conf ≥ 0.75 · No injection",
        CORAL)

    box(3, 10, 29, 21, "Tier 2 · Episodic Memory",
        "Append-only session events (SQLite)\nSQLite FTS5 + BM25 relevance rank\nTimestamped day_num + session_id\nSHA-256 provenance hash per event\nFeeds periodic consolidation job",
        AMBER)

    box(36, 10, 30, 21, "Tier 3 · Semantic & Procedural",
        "Canonical entity facts & SOP rules\nBelief Revision: active → superseded\nFull version chain (v1 → v2 → v3)\nTTL decay expires temporary holds\nStrict SQL tenant + role WHERE filter",
        EMERALD)

    box(70, 10, 27, 21, "Consolidation & Audit Layer",
        "Periodic episodic → semantic rollup\nExpires stale TTL facts cleanly\nImmutable write_audit_log table\nZero cross-tenant leakage (0/40)\n468.7× token cut at 250 sessions",
        VIOLET)

    arrow_kw = dict(arrowstyle="-|>,head_length=0.7,head_width=0.4", lw=2.2)
    ax.annotate("", xy=(35.5, 45), xytext=(30.8, 45), arrowprops=dict(color=CYAN, **arrow_kw))
    ax.annotate("", xy=(69.5, 45), xytext=(64.8, 45), arrowprops=dict(color=CORAL, **arrow_kw))
    ax.annotate("", xy=(50, 38.5), xytext=(50, 31.8), arrowprops=dict(color=EMERALD, **arrow_kw))
    ax.annotate("", xy=(42, 38.5), xytext=(22, 31.8), arrowprops=dict(color=AMBER, **arrow_kw))
    ax.annotate("", xy=(61.5, 31.8), xytext=(75.5, 38.5), arrowprops=dict(color=CORAL, **arrow_kw))
    ax.annotate("", xy=(35.5, 19), xytext=(32.8, 19), arrowprops=dict(color=VIOLET, **arrow_kw))
    ax.annotate("", xy=(69.5, 19), xytext=(66.8, 19), arrowprops=dict(color=VIOLET, **arrow_kw))

    ax.text(50, 3.8, "100% Local CPU · SQLite WAL + FTS5 + TF-IDF Hybrid · 100.0% Recall & Fact-Update Resolution · 0.372 ms p95 Latency",
            ha="center", va="center", fontsize=11, fontweight="bold", color=EMERALD,
            bbox=dict(boxstyle="round,pad=0.55", facecolor="#08241C", edgecolor=EMERALD, lw=1.5))

    plt.tight_layout()
    plt.savefig(DIAGS / "agentic_memory_architecture.png", dpi=150, facecolor=BG)
    plt.close()


if __name__ == "__main__":
    make_exp1_chart()
    make_exp2_chart()
    make_exp3_chart()
    make_architecture_diagram()
    print("Generated 3 charts + 1 architecture diagram cleanly.")
