"""Generate publication-grade dark-theme benchmark charts and architecture diagram for Lesson 114."""
from __future__ import annotations

import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DATA = json.loads((ROOT / "data" / "benchmark_results.json").read_text(encoding="utf-8"))
CHARTS = ROOT / "charts"
DIAGRAMS = ROOT / "diagrams"
CHARTS.mkdir(parents=True, exist_ok=True)
DIAGRAMS.mkdir(parents=True, exist_ok=True)

BG = "#0B1120"
PANEL = "#111A2E"
BORDER = "#24334D"
TEXT = "#F1F5F9"
MUTED = "#94A3B8"
CYAN = "#38BDF8"
EMERALD = "#10B981"
AMBER = "#F59E0B"
ROSE = "#F43F5E"

plt.rcParams.update({
    "figure.facecolor": BG,
    "axes.facecolor": PANEL,
    "axes.edgecolor": BORDER,
    "axes.labelcolor": TEXT,
    "xtick.color": TEXT,
    "ytick.color": MUTED,
    "text.color": TEXT,
    "font.family": "DejaVu Sans",
})


def chart_exp1() -> None:
    e1 = DATA["exp1_compliance"]
    cats = ["Overall\n(200)", "Standard\n(80)", "Exact Boundary\n(50)", "Multi-Rule\nConflict (40)", "Injection\nBlock (30)", "5x Repeat\nDeterminism"]
    p_vals = [
        e1["prompt_only"]["overall_pct"], e1["prompt_only"]["standard_pct"],
        e1["prompt_only"]["exact_boundary_pct"], e1["prompt_only"]["multi_rule_conflict_pct"],
        e1["prompt_only"]["prompt_injection_pct"], e1["repeat_5x_determinism_pct"]["prompt_only"],
    ]
    a_vals = [
        e1["adhoc_ifelse"]["overall_pct"], e1["adhoc_ifelse"]["standard_pct"],
        e1["adhoc_ifelse"]["exact_boundary_pct"], e1["adhoc_ifelse"]["multi_rule_conflict_pct"],
        e1["adhoc_ifelse"]["prompt_injection_pct"], e1["repeat_5x_determinism_pct"]["adhoc_ifelse"],
    ]
    r_vals = [
        e1["rules_engine"]["overall_pct"], e1["rules_engine"]["standard_pct"],
        e1["rules_engine"]["exact_boundary_pct"], e1["rules_engine"]["multi_rule_conflict_pct"],
        e1["rules_engine"]["prompt_injection_pct"], e1["repeat_5x_determinism_pct"]["rules_engine"],
    ]

    x = np.arange(len(cats))
    w = 0.25
    fig, ax = plt.subplots(figsize=(14, 7.2), dpi=160)
    b1 = ax.bar(x - w, p_vals, width=w, color=ROSE, label="Prompt-Only Policy Baseline (Simulated)", edgecolor="#0B1120")
    b2 = ax.bar(x, a_vals, width=w, color=AMBER, label="Ad-Hoc Hardcoded If-Else Script", edgecolor="#0B1120")
    b3 = ax.bar(x + w, r_vals, width=w, color=EMERALD, label="Declarative Business Rules Engine (AST + SQLite)", edgecolor="#0B1120")

    for bars in (b1, b2, b3):
        for bar in bars:
            h = bar.get_height()
            ax.text(bar.get_x() + bar.get_width() / 2, h + 1.8, f"{h:.1f}%", ha="center", va="bottom", fontsize=9.5, fontweight="bold", color=TEXT)

    ax.set_ylim(0, 118)
    ax.set_xticks(x)
    ax.set_xticklabels(cats, fontsize=11, fontweight="bold")
    ax.set_ylabel("Accuracy / Compliance Rate (%)", fontsize=12, fontweight="bold")
    ax.set_title("Exp 1: Policy Compliance, Exact Boundaries, Conflict Resolution & Prompt-Injection Defense (200 Cases)", fontsize=14, fontweight="bold", pad=18)
    ax.grid(axis="y", color=BORDER, linestyle="--", alpha=0.6)
    ax.set_axisbelow(True)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=3, frameon=True, facecolor=PANEL, edgecolor=BORDER, fontsize=10.5)
    plt.tight_layout()
    fig.savefig(CHARTS / "exp1_compliance_accuracy.png", dpi=160, facecolor=BG)
    plt.close(fig)


def chart_exp2() -> None:
    e2 = DATA["exp2_shadow_audit"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6.8), dpi=160, gridspec_kw={"width_ratios": [1.1, 1.3]})

    domains = ["Discount", "Refund", "Credit", "Compliance"]
    counts = [e2["flips_by_domain"][d.lower()] for d in domains]
    cols = [CYAN, ROSE, EMERALD, AMBER]
    bars1 = ax1.bar(domains, counts, color=cols, width=0.55, edgecolor="#0B1120")
    for b in bars1:
        h = b.get_height()
        ax1.text(b.get_x() + b.get_width() / 2, h + 0.25, f"{int(h)} flips", ha="center", va="bottom", fontsize=11, fontweight="bold", color=TEXT)
    ax1.set_ylim(0, max(counts) + 2.5)
    ax1.set_ylabel("Decision Flips (out of 200 cases)", fontsize=11.5, fontweight="bold")
    ax1.set_title("Shadow-Mode Flips by Domain (v1.0 -> v2.0)", fontsize=13, fontweight="bold", pad=12)
    ax1.grid(axis="y", color=BORDER, linestyle="--", alpha=0.6)
    ax1.set_axisbelow(True)

    trans = sorted(e2["transitions"].items(), key=lambda kv: -kv[1])
    t_labels = [k for k, _ in trans]
    t_vals = [v for _, v in trans]
    t_cols = [EMERALD if "-> APPROVE" in k else (ROSE if "-> DENY" in k else AMBER) for k in t_labels]
    y = np.arange(len(t_labels))
    bars2 = ax2.barh(y, t_vals, color=t_cols, height=0.55, edgecolor="#0B1120")
    for b in bars2:
        w = b.get_width()
        ax2.text(w + 0.2, b.get_y() + b.get_height() / 2, f"{int(w)} cases", va="center", ha="left", fontsize=11, fontweight="bold", color=TEXT)
    ax2.set_yticks(y)
    ax2.set_yticklabels(t_labels, fontsize=11, fontweight="bold")
    ax2.invert_yaxis()
    ax2.set_xlim(0, max(t_vals) + 2.5)
    ax2.set_xlabel("Cases Changed Before Activation", fontsize=11.5, fontweight="bold")
    ax2.set_title("Outcome Transitions (22/200 = 11.0% Flip Rate | -$85.7k Net Exposure)", fontsize=12.5, fontweight="bold", pad=12)
    ax2.grid(axis="x", color=BORDER, linestyle="--", alpha=0.6)
    ax2.set_axisbelow(True)

    fig.suptitle("Exp 2: Zero-Redeploy Shadow-Mode Policy Rollout (v1.0 -> v2.0) & 100% SHA-256 Audit Coverage", fontsize=14.5, fontweight="bold", y=0.98)
    plt.tight_layout(rect=[0, 0.02, 1, 0.93])
    fig.savefig(CHARTS / "exp2_shadow_mode_diff.png", dpi=160, facecolor=BG)
    plt.close(fig)


def chart_exp3() -> None:
    e3 = DATA["exp3_latency_throughput"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6.8), dpi=160)

    labels = ["Ad-Hoc If-Else\n(No Audit)", "Rules Engine\n(In-Memory AST)", "Rules Engine\n(+SQLite SHA-256)"]
    p50 = [e3["adhoc_ifelse"]["p50_ms"], e3["rules_engine_in_memory"]["p50_ms"], e3["rules_engine_sqlite_audit"]["p50_ms"]]
    p95 = [e3["adhoc_ifelse"]["p95_ms"], e3["rules_engine_in_memory"]["p95_ms"], e3["rules_engine_sqlite_audit"]["p95_ms"]]
    dps = [e3["adhoc_ifelse"]["throughput_dps"], e3["rules_engine_in_memory"]["throughput_dps"], e3["rules_engine_sqlite_audit"]["throughput_dps"]]

    x = np.arange(len(labels))
    w = 0.32
    b1 = ax1.bar(x - w / 2, p50, width=w, color=CYAN, label="p50 Latency (ms)")
    b2 = ax1.bar(x + w / 2, p95, width=w, color=AMBER, label="p95 Latency (ms)")
    for b in list(b1) + list(b2):
        h = b.get_height()
        ax1.text(b.get_x() + b.get_width() / 2, h + 0.015, f"{h:.4f} ms", ha="center", va="bottom", fontsize=9.5, fontweight="bold", color=TEXT)
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=10.5, fontweight="bold")
    ax1.set_ylabel("Single-Decision Latency (ms, lower is faster)", fontsize=11, fontweight="bold")
    ax1.set_title("Sub-Millisecond Single-Decision Latency (Local CPU)", fontsize=12.5, fontweight="bold", pad=12)
    ax1.set_ylim(0, max(p95) * 1.25)
    ax1.grid(axis="y", color=BORDER, linestyle="--", alpha=0.6)
    ax1.set_axisbelow(True)
    ax1.legend(frameon=True, facecolor=PANEL, edgecolor=BORDER, fontsize=10)

    bars = ax2.bar(labels, dps, color=[AMBER, EMERALD, CYAN], width=0.52)
    ax2.set_yscale("log")
    for b, val in zip(bars, dps):
        ax2.text(b.get_x() + b.get_width() / 2, val * 1.25, f"{val:,.0f}/sec", ha="center", va="bottom", fontsize=10.5, fontweight="bold", color=TEXT)
    ax2.set_ylim(500, max(dps) * 6)
    ax2.set_ylabel("Throughput (decisions/sec, log scale)", fontsize=11, fontweight="bold")
    ax2.set_title("Batch Evaluation Throughput (Local CPU)", fontsize=12.5, fontweight="bold", pad=12)
    ax2.grid(axis="y", color=BORDER, linestyle="--", alpha=0.6)
    ax2.set_axisbelow(True)

    fig.suptitle("Exp 3: Local CPU Evaluation Latency & Throughput — Deterministic Policy at Sub-Millisecond Cost", fontsize=14, fontweight="bold", y=0.98)
    plt.tight_layout(rect=[0, 0.02, 1, 0.93])
    fig.savefig(CHARTS / "exp3_latency_throughput.png", dpi=160, facecolor=BG)
    plt.close(fig)


def draw_architecture_diagram() -> None:
    fig, ax = plt.subplots(figsize=(16, 8.6), dpi=160)
    ax.set_xlim(0, 16)
    ax.set_ylim(0, 8.6)
    ax.axis("off")

    ax.text(8.0, 8.15, "Deterministic Business Rules Engine Architecture for AI Agents", ha="center", va="center", fontsize=18, fontweight="bold", color=TEXT)
    ax.text(8.0, 7.68, "Strict Tool Boundary: LLM Extracts Structured Facts  ->  Versioned AST Engine Executes Policy  ->  SHA-256 Audit Proof", ha="center", va="center", fontsize=11.5, color=CYAN)

    def box(x, y, w, h, title, lines, edge, fill=PANEL):
        rect = mpatches.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.14,rounding_size=0.18", facecolor=fill, edgecolor=edge, linewidth=2.2)
        ax.add_patch(rect)
        ax.text(x + w / 2, y + h - 0.36, title, ha="center", va="center", fontsize=11.5, fontweight="bold", color=edge)
        yy = y + h - 0.80
        for ln in lines:
            ax.text(x + w / 2, yy, ln, ha="center", va="center", fontsize=9.8, color=TEXT)
            yy -= 0.36

    def arrow(x1, y1, x2, y2, col=CYAN, lbl=""):
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="-|>,head_width=0.35,head_length=0.55", color=col, lw=2.3))
        if lbl:
            ax.text((x1 + x2) / 2, (y1 + y2) / 2 + 0.24, lbl, ha="center", va="center", fontsize=9.2, fontweight="bold", color=col)

    box(0.4, 4.7, 3.0, 2.3, "1. AI Agent (LLM)", [
        "Reads ticket / chat",
        "Extracts typed facts",
        "Cannot edit or override",
        "business policy rules",
    ], CYAN)

    box(4.2, 4.7, 3.2, 2.3, "2. Tool-Boundary Guard", [
        "Schema field allow-list",
        "Strips free-text prompts",
        "Blocks & logs social-",
        "engineering overrides",
    ], ROSE)

    box(8.3, 4.7, 3.6, 2.3, "3. Expression-AST Engine", [
        "35 declarative SQLite rules",
        "Zero eval() — pure AST",
        "DENY > HOLD > ESCALATE",
        "> APPROVE + Priority",
    ], EMERALD)

    box(12.7, 4.7, 2.9, 2.3, "4. SHA-256 Audit", [
        "ruleset_sha256",
        "input_sha256",
        "fired_rules trace",
        "SQLite immutable log",
    ], AMBER)

    arrow(3.55, 5.85, 4.08, 5.85, CYAN, "JSON")
    arrow(7.55, 5.85, 8.18, 5.85, ROSE, "Clean Facts")
    arrow(12.05, 5.85, 12.58, 5.85, EMERALD, "Decision")

    # Bottom row: Versioned Rule Store + Shadow-Mode Diff + FastAPI Workbench
    box(1.1, 1.0, 4.2, 2.4, "SQLite Versioned Rule Store", [
        "v1.0 (Live Production Policy)",
        "v2.0 (Candidate Policy Update)",
        "Zero-redeploy version pinning",
        "4 Domains: Discount, Refund, Credit, Compliance",
    ], CYAN, "#0F172A")

    box(6.0, 1.0, 4.3, 2.4, "Shadow-Mode Policy Diffing", [
        "Evaluates v1.0 & v2.0 in parallel",
        "Counts exact flips (22/200 = 11.0%)",
        "Computes net exposure delta (-$85.7k)",
        "Safe rollout before flipping traffic",
    ], AMBER, "#0F172A")

    box(11.0, 1.0, 4.2, 2.4, "Agent Policy Workbench", [
        "FastAPI local UI (port 8616)",
        "Live fired-rule trace & badges",
        "Override-block security alerts",
        "100% local CPU, zero paid APIs",
    ], EMERALD, "#0F172A")

    arrow(3.2, 3.55, 9.6, 4.55, CYAN, "Load v1.0 / v2.0")
    arrow(10.1, 4.55, 8.15, 3.55, AMBER, "Shadow Eval")
    arrow(14.1, 4.55, 13.1, 3.55, EMERALD, "Proof Cert")

    plt.tight_layout()
    fig.savefig(DIAGRAMS / "rules_engine_architecture.png", dpi=160, facecolor=BG)
    plt.close(fig)


if __name__ == "__main__":
    chart_exp1()
    chart_exp2()
    chart_exp3()
    draw_architecture_diagram()
    print("Generated 3 benchmark charts and 1 architecture diagram.")
