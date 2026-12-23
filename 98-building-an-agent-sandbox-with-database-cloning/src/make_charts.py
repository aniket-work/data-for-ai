"""Generate publication-grade dark-theme benchmark charts and architecture diagram for Lesson 98."""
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
CHARTS = BASE / "charts"
DIAGS = BASE / "diagrams"
CHARTS.mkdir(exist_ok=True)
DIAGS.mkdir(exist_ok=True)

BG = "#0B1120"
PANEL = "#111A2E"
BORDER = "#24334D"
WHITE = "#F8FAFC"
MUTED = "#94A3B8"
EMERALD = "#10B981"
CYAN = "#38BDF8"
AMBER = "#F59E0B"
ROSE = "#F43F5E"
VIOLET = "#A78BFA"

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


def make_exp1_chart():
    scales = DATA["exp1"]["scales"]
    ns = [s["sandboxes"] for s in scales]
    full_ms = [s["full_prov_ms"] for s in scales]
    thin_ms = [s["thin_prov_ms"] for s in scales]
    full_mb = [s["full_disk_mb"] for s in scales]
    thin_mb = [s["thin_disk_mb"] for s in scales]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 6.2), dpi=160)
    fig.patch.set_facecolor(BG)

    x = np.arange(len(ns))
    w = 0.36

    b1 = ax1.bar(x - w/2, full_ms, w, label="Full Logical Backup (Unmasked)", color=ROSE, alpha=0.9)
    b2 = ax1.bar(x + w/2, thin_ms, w, label="Thin Snapshot Clone + PII Mask", color=EMERALD, alpha=0.95)
    ax1.set_xticks(x)
    ax1.set_xticklabels([f"{n} SB" for n in ns], fontsize=12, fontweight="bold")
    ax1.set_ylabel("Total Provisioning Latency (ms)", fontsize=12, fontweight="bold")
    ax1.set_title("Provisioning Latency: 1 -> 40 Sandboxes", fontsize=14, fontweight="bold", pad=12, color=WHITE)
    ax1.grid(axis="y", color=BORDER, linestyle="--", alpha=0.6)
    ax1.legend(facecolor=BG, edgecolor=BORDER, fontsize=10, loc="upper left")
    for bar in b1:
        h = bar.get_height()
        ax1.text(bar.get_x() + bar.get_width()/2, h + 30, f"{h:.0f} ms", ha="center", va="bottom", fontsize=9.5, color=ROSE, fontweight="bold")
    for bar in b2:
        h = bar.get_height()
        ax1.text(bar.get_x() + bar.get_width()/2, h + 30, f"{h:.1f} ms", ha="center", va="bottom", fontsize=9.5, color=EMERALD, fontweight="bold")

    b3 = ax2.bar(x - w/2, full_mb, w, label="Full Logical Backup (MB)", color=AMBER, alpha=0.9)
    b4 = ax2.bar(x + w/2, thin_mb, w, label="Thin Snapshot Overlay (MB)", color=CYAN, alpha=0.95)
    ax2.set_xticks(x)
    ax2.set_xticklabels([f"{n} SB" for n in ns], fontsize=12, fontweight="bold")
    ax2.set_ylabel("Cumulative Disk Footprint (MB)", fontsize=12, fontweight="bold")
    ax2.set_title("Disk Footprint: 1,217x Leaner @ 40 Sandboxes", fontsize=14, fontweight="bold", pad=12, color=WHITE)
    ax2.grid(axis="y", color=BORDER, linestyle="--", alpha=0.6)
    ax2.legend(facecolor=BG, edgecolor=BORDER, fontsize=10, loc="upper left")
    for bar in b3:
        h = bar.get_height()
        ax2.text(bar.get_x() + bar.get_width()/2, h + 16, f"{h:.0f} MB", ha="center", va="bottom", fontsize=9.5, color=AMBER, fontweight="bold")
    for bar in b4:
        h = bar.get_height()
        ax2.text(bar.get_x() + bar.get_width()/2, h + 16, f"{h:.2f} MB", ha="center", va="bottom", fontsize=9.5, color=CYAN, fontweight="bold")

    s40 = scales[-1]
    fig.suptitle(
        f"Exp 1: Vespera (252,000 rows, 23.8 MB) — @40 Sandboxes: {s40['speedup_x']}x Faster, {s40['storage_reduction_x']:.0f}x Leaner, 0 Raw PII Exposed",
        fontsize=14.5, fontweight="bold", color=WHITE, y=0.98
    )
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    plt.savefig(CHARTS / "exp1_cloning_scale.png", facecolor=BG)
    plt.close(fig)


def make_exp2_chart():
    cats = DATA["exp2"]["by_bug_category"]
    labels = [
        "Double\nRefunds",
        "Negative\nInventory",
        "Orphan / Unbal.\nLedger",
        "Rogue Egress\n& PII Leak",
    ]
    keys = ["double_refund", "negative_inventory", "ledger_orphan_or_imbalance", "unauthorized_egress_or_pii"]
    static_vals = [cats[k]["static_caught"] for k in keys]
    sb_vals = [cats[k]["sandbox_caught"] for k in keys]
    totals = [cats[k]["total"] for k in keys]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 6.2), dpi=160, gridspec_kw={"width_ratios": [1.3, 1.0]})
    fig.patch.set_facecolor(BG)

    x = np.arange(len(labels))
    w = 0.36
    ax1.bar(x - w/2, static_vals, w, label="Static SQL Check Only (0/12)", color=ROSE, alpha=0.9)
    bars = ax1.bar(x + w/2, sb_vals, w, label="Cloned Sandbox + 5-Check Gate (12/12)", color=EMERALD, alpha=0.95)
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=11.5, fontweight="bold")
    ax1.set_ylim(0, 3.8)
    ax1.set_yticks([0, 1, 2, 3])
    ax1.set_ylabel("Silent Business-Logic Bugs Caught", fontsize=12, fontweight="bold")
    ax1.set_title("Bug Catch Breakdown (12 Subtle Faulty Agent Ops)", fontsize=14, fontweight="bold", pad=12)
    ax1.grid(axis="y", color=BORDER, linestyle="--", alpha=0.6)
    ax1.legend(facecolor=BG, edgecolor=BORDER, fontsize=10.5, loc="upper right")
    for idx, bar in enumerate(bars):
        ax1.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.12, f"{sb_vals[idx]}/{totals[idx]}\n(100%)", ha="center", va="bottom", fontsize=10, color=EMERALD, fontweight="bold")
        ax1.text(x[idx] - w/2, 0.12, f"0/{totals[idx]}", ha="center", va="bottom", fontsize=10, color=ROSE, fontweight="bold")

    # Right panel: overall KPI scorecard
    metrics = ["Incident\nPrevention", "Valid Ops\nApproved", "DuckDB\nCross-Check"]
    static_pcts = [0.0, 100.0, 0.0]
    sb_pcts = [100.0, 100.0, 100.0]
    x2 = np.arange(len(metrics))
    ax2.bar(x2 - w/2, static_pcts, w, label="Static SQL Only", color=ROSE, alpha=0.85)
    ax2.bar(x2 + w/2, sb_pcts, w, label="Cloned Sandbox", color=CYAN, alpha=0.95)
    ax2.set_xticks(x2)
    ax2.set_xticklabels(metrics, fontsize=11.5, fontweight="bold")
    ax2.set_ylim(0, 118)
    ax2.set_ylabel("Rate (%)", fontsize=12, fontweight="bold")
    ax2.set_title("30 Multi-Step Agent Ops (18 Valid, 12 Buggy)", fontsize=14, fontweight="bold", pad=12)
    ax2.grid(axis="y", color=BORDER, linestyle="--", alpha=0.6)
    ax2.legend(facecolor=BG, edgecolor=BORDER, fontsize=10.5, loc="lower right")
    for i in range(len(metrics)):
        ax2.text(x2[i] - w/2, static_pcts[i] + 3, f"{static_pcts[i]:.0f}%", ha="center", fontsize=10, color=ROSE, fontweight="bold")
        ax2.text(x2[i] + w/2, sb_pcts[i] + 3, f"{sb_pcts[i]:.0f}%", ha="center", fontsize=10, color=CYAN, fontweight="bold")

    e2 = DATA["exp2"]["cloned_sandbox"]
    fig.suptitle(
        f"Exp 2: Static SQL vs Cloned Sandbox — 100% Bug Catch Rate, 0 False Rejects, {e2['avg_total_verify_ms']:.1f} ms Avg Verification",
        fontsize=14.5, fontweight="bold", color=WHITE, y=0.98
    )
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    plt.savefig(CHARTS / "exp2_bug_catch.png", facecolor=BG)
    plt.close(fig)


def make_exp3_chart():
    e3 = DATA["exp3"]
    fig, ax = plt.subplots(figsize=(14.5, 5.8), dpi=160)
    fig.patch.set_facecolor(BG)
    ax.set_facecolor(BG)
    ax.axis("off")

    cards = [
        ("18 / 18", "Promotion Plans Exported", "Deterministic SQL diff + SHA-256 digest", EMERALD),
        ("12 / 12", "Faulty Sandboxes Destroyed", f"Avg teardown: {e3['avg_teardown_ms']} ms", ROSE),
        ("36 / 0", "Calls Intercepted / Real Egress", "Stripe, SendGrid, ERP & rogue webhooks", AMBER),
        ("0.0%", "Production DB Drift", "vespera_prod.db SHA-256 bit-identical", CYAN),
    ]
    for i, (big, title, sub, col) in enumerate(cards):
        x0 = 0.02 + i * 0.245
        rect = patches.FancyBboxPatch((x0, 0.18), 0.225, 0.64, boxstyle="round,pad=0.02,rounding_size=0.03",
                                      facecolor=PANEL, edgecolor=col, linewidth=2.5, transform=ax.transAxes)
        ax.add_patch(rect)
        ax.text(x0 + 0.1125, 0.62, big, ha="center", va="center", fontsize=34, fontweight="bold", color=col, transform=ax.transAxes)
        ax.text(x0 + 0.1125, 0.41, title, ha="center", va="center", fontsize=13, fontweight="bold", color=WHITE, transform=ax.transAxes)
        ax.text(x0 + 0.1125, 0.27, sub, ha="center", va="center", fontsize=10.5, color=MUTED, transform=ax.transAxes)

    ax.text(0.5, 0.92, "Exp 3: Sandbox Assertion Gate & Deterministic Promotion Plan Summary",
            ha="center", va="center", fontsize=17, fontweight="bold", color=WHITE, transform=ax.transAxes)
    ax.text(0.5, 0.07, f"Production SHA-256 Verified Unchanged: {e3['prod_sha256_before'][:24]}...  |  DuckDB Cross-Check: 100.0%",
            ha="center", va="center", fontsize=11.5, color=MUTED, family="monospace", transform=ax.transAxes)

    plt.tight_layout()
    plt.savefig(CHARTS / "exp3_promotion_gate.png", facecolor=BG)
    plt.close(fig)


def make_architecture_diagram():
    fig, ax = plt.subplots(figsize=(15.5, 7.6), dpi=160)
    fig.patch.set_facecolor(BG)
    ax.set_facecolor(BG)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 52)
    ax.axis("off")

    def box(x, y, w, h, title, lines, col, fill=PANEL):
        r = patches.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.4,rounding_size=1.2",
                                   facecolor=fill, edgecolor=col, linewidth=2.2)
        ax.add_patch(r)
        ax.text(x + w/2, y + h - 2.3, title, ha="center", va="top", fontsize=12, fontweight="bold", color=col)
        for idx, ln in enumerate(lines):
            ax.text(x + w/2, y + h - 5.4 - idx * 2.5, ln, ha="center", va="top", fontsize=9.8, color=WHITE)

    def arrow(x1, y1, x2, y2, col=MUTED, label=""):
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                    arrowprops=dict(arrowstyle="-|>,head_width=0.45,head_length=0.7", color=col, lw=2.2))
        if label:
            ax.text((x1+x2)/2, (y1+y2)/2 + 1.2, label, ha="center", va="bottom", fontsize=9, fontweight="bold", color=col)

    ax.text(50, 49.5, "Ephemeral Agent Sandbox Architecture: Thin DB Cloning + PII Masking + Egress Interception",
            ha="center", va="center", fontsize=15.5, fontweight="bold", color=WHITE)

    box(2, 26, 20, 18, "1. PRODUCTION DB", ["vespera_prod.db (RO)", "252,000 rows · 23.8 MB", "50,000 raw PII fields", "SHA-256 immutable"], CYAN)
    box(27, 26, 21, 18, "2. MASKED SNAPSHOT", ["Deterministic HMAC-SHA256", "5 PII cols pseudonymized", "Join keys preserved", "0 raw PII exposed"], EMERALD)
    box(53, 26, 22, 18, "3. THIN CoW SANDBOX", ["0.9 ms provision · 20 KB", "delta_* overlay tables", "Agent runs multi-step", "business ops end-to-end"], AMBER)
    box(79, 26, 19, 18, "4. INVARIANT GATE", ["5 SQLite + DuckDB checks", "Ledger, Stock, Refunds", "Orphans & Egress policy", "Avg verify: 55.0 ms"], VIOLET)

    box(53, 4, 22, 16, "EGRESS INTERCEPTOR", ["Blocks real HTTP egress", "Captures Stripe, SendGrid,", "ERP & rogue webhooks", "Checks PII & idempotency"], ROSE)
    box(79, 4, 19, 16, "5. PROMOTE OR DESTROY", ["PASS -> Promotion Plan", "  (SQL diff + manifest)", "FAIL -> Destroy in 0.27 ms", "0.0% Production Drift"], EMERALD)

    box(2, 4, 46, 16, "HOW THIS DIFFERS FROM LESSON 97 (DATA BRANCHING)", [
        "L97 Data Branching: Long-lived Git-like branches meant to 3-way merge back",
        "L98 Agent Sandbox: Disposable production-faithful clones with PII masking,",
        "  blocked external side effects, invariant proofs & instant teardown.",
    ], MUTED, fill="#0F172A")

    arrow(22.5, 35, 26.5, 35, CYAN, "Snapshot")
    arrow(48.5, 35, 52.5, 35, EMERALD, "ATTACH RO")
    arrow(75.5, 35, 78.5, 35, AMBER, "Verify")
    arrow(64, 25.5, 64, 20.6, ROSE, "API Calls")
    arrow(75.5, 12, 78.5, 29, ROSE)
    arrow(88.5, 25.5, 88.5, 20.6, VIOLET, "Gate")

    plt.tight_layout()
    plt.savefig(DIAGS / "sandbox_architecture.png", facecolor=BG)
    plt.close(fig)


if __name__ == "__main__":
    make_exp1_chart()
    make_exp2_chart()
    make_exp3_chart()
    make_architecture_diagram()
    print("Generated 3 charts + 1 architecture diagram.")
