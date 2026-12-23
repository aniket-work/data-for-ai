"""Generate 4 crisp dark-theme publication-grade charts & architecture diagram for Lesson 89."""
from __future__ import annotations

import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches

BASE = Path(__file__).resolve().parent.parent
DATA = json.loads((BASE / "data/benchmark_results.json").read_text(encoding="utf-8"))
CHARTS = BASE / "charts"
CHARTS.mkdir(parents=True, exist_ok=True)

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
    "xtick.color": WHITE,
    "ytick.color": MUTED,
    "text.color": WHITE,
    "font.family": "DejaVu Sans",
})


def make_exp1():
    s = DATA["exp1_chaos_recovery"]
    engines = ["Plain Job Queue", "Manual Checkpoints", "Durable Execution\n+ Idempotency Keys"]
    keys = ["plain_job_queue", "manual_checkpoints", "durable_execution"]
    colors = [ROSE, AMBER, EMERALD]

    dup_payouts = [s[k]["duplicate_payouts"] for k in keys]
    dup_usd = [s[k]["duplicate_payout_usd"] for k in keys]
    dup_emails = [s[k]["duplicate_emails"] for k in keys]
    dup_llms = [s[k]["duplicate_llm_calls"] for k in keys]

    fig, axes = plt.subplots(1, 3, figsize=(16, 5.8), dpi=160)
    fig.patch.set_facecolor(BG)
    fig.suptitle(
        "Experiment 1: 60 Chaos Workflows (180 Runs) — Side-Effect Damage by Engine",
        fontsize=17, fontweight="bold", color=WHITE, y=0.97
    )

    panels = [
        (axes[0], dup_payouts, "Duplicate Card Payouts", [f"{c}\n(${u:,.0f} leaked)" for c, u in zip(dup_payouts, dup_usd)], 36),
        (axes[1], dup_emails, "Duplicate Customer Emails", [f"{c} emails" for c in dup_emails], 16),
        (axes[2], dup_llms, "Duplicate LLM API Calls", [f"{c} calls" for c in dup_llms], 135),
    ]

    for ax, vals, title, labels, ymax in panels:
        ax.set_facecolor(PANEL)
        bars = ax.bar(engines, vals, color=colors, width=0.56, edgecolor="#0F172A", linewidth=1.5)
        ax.set_title(title, fontsize=13.5, fontweight="bold", color=WHITE, pad=14)
        ax.set_ylim(0, ymax)
        ax.grid(axis="y", color=BORDER, linestyle="--", alpha=0.6)
        ax.set_axisbelow(True)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.tick_params(axis="x", labelsize=10)
        for bar, lbl, val in zip(bars, labels, vals):
            y_pos = val + ymax * 0.03
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                y_pos,
                lbl,
                ha="center", va="bottom", fontsize=10.5, fontweight="bold",
                color=EMERALD if val == 0 else WHITE,
            )

    fig.text(
        0.5, 0.02,
        "Kestrel Claims & Disbursements (Local CPU) · Includes 12 payout dual-write crashes & 8 email dual-write crashes",
        ha="center", fontsize=10, color=MUTED,
    )
    plt.tight_layout(rect=[0.01, 0.05, 0.99, 0.91])
    fig.savefig(CHARTS / "exp1_chaos_damage.png", facecolor=BG)
    plt.close(fig)


def make_exp2():
    st = DATA["exp2_long_horizon_wait"]["strategies"]
    labels = ["In-Memory\nawait / sleep", "Ad-hoc DB +\n30s Polling Cron", "Durable Signal Wait\n(SQLite Journal)"]
    keys = ["in_memory_await", "adhoc_db_polling", "durable_signal_wait"]
    colors = [ROSE, AMBER, EMERALD]

    surv = [st[k]["survival_rate_pct"] for k in keys]
    slots = [st[k]["worker_slots_occupied"] for k in keys]
    polls_k = [st[k]["db_poll_queries_72h"] / 1000.0 for k in keys]

    fig, axes = plt.subplots(1, 3, figsize=(16, 5.6), dpi=160)
    fig.patch.set_facecolor(BG)
    fig.suptitle(
        "Experiment 2: 72-Hour Human Approval Wait (100 Workflows, 4 Rolling Deploys)",
        fontsize=17, fontweight="bold", color=WHITE, y=0.97
    )

    specs = [
        (axes[0], surv, "Crash Survival Across 4 Deploys (%)", [f"{v:.0f}%" for v in surv], 122),
        (axes[1], slots, "Active Worker Slots Held While Paused", [f"{v} slots" for v in slots], 122),
        (axes[2], polls_k, "Wasted DB Poll Queries over 72h (Thousands)", [f"{v:,.0f}k" if v > 0 else "0 queries" for v in polls_k], 1050),
    ]

    for ax, vals, title, lbls, ymax in specs:
        ax.set_facecolor(PANEL)
        bars = ax.bar(labels, vals, color=colors, width=0.56, edgecolor="#0F172A", linewidth=1.5)
        ax.set_title(title, fontsize=13, fontweight="bold", color=WHITE, pad=14)
        ax.set_ylim(0, ymax)
        ax.grid(axis="y", color=BORDER, linestyle="--", alpha=0.6)
        ax.set_axisbelow(True)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.tick_params(axis="x", labelsize=10)
        for bar, lbl, val in zip(bars, lbls, vals):
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                val + ymax * 0.03,
                lbl,
                ha="center", va="bottom", fontsize=11, fontweight="bold", color=WHITE,
            )

    fig.text(
        0.5, 0.02,
        "Durable Signal Wait holds 100 suspended workflows in 32.0 KB SQLite WAL on disk with 0.0 MB active worker RAM",
        ha="center", fontsize=10, color=MUTED,
    )
    plt.tight_layout(rect=[0.01, 0.05, 0.99, 0.91])
    fig.savefig(CHARTS / "exp2_long_horizon_wait.png", facecolor=BG)
    plt.close(fig)


def make_exp3():
    e3 = DATA["exp3_replay_latency"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(16, 5.6), dpi=160)
    fig.patch.set_facecolor(BG)
    fig.suptitle(
        "Experiment 3: Deterministic Journal Replay vs Full Step-1 Re-Execution",
        fontsize=17, fontweight="bold", color=WHITE, y=0.97
    )

    cats = ["SQLite Journal\nReplay (p50)", "SQLite Journal\nReplay (p99)", "Full Step-1\nRe-Execution"]
    vals = [e3["durable_replay_p50_ms"], e3["durable_replay_p99_ms"], e3["full_reexec_latency_ms"]]
    cols = [EMERALD, CYAN, ROSE]
    ax1.set_facecolor(PANEL)
    bars = ax1.bar(cats, vals, color=cols, width=0.52)
    ax1.set_yscale("log")
    ax1.set_ylim(0.005, 15000)
    ax1.set_ylabel("Recovery Latency (ms, log scale)", fontsize=11.5, color=WHITE)
    ax1.set_title("Crash Recovery Latency (Log Scale)", fontsize=13.5, fontweight="bold", pad=12)
    ax1.grid(axis="y", color=BORDER, linestyle="--", alpha=0.6)
    ax1.set_axisbelow(True)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    for bar, v in zip(bars, vals):
        lbl = f"{v:.3f} ms" if v < 1 else f"{v:,.0f} ms"
        ax1.text(bar.get_x() + bar.get_width() / 2, v * 1.45, lbl, ha="center", va="bottom", fontsize=11.5, fontweight="bold", color=WHITE)

    ax2.set_facecolor(PANEL)
    ax2.axis("off")
    ax2.set_title("Measured Recovery Economics (200 Local CPU Replays)", fontsize=13.5, fontweight="bold", pad=12)
    metrics = [
        ("p50 Deterministic Replay", f"{e3['durable_replay_p50_ms']:.3f} ms", EMERALD),
        ("Full Step-1 Re-Execution", f"{e3['full_reexec_latency_ms']:,.0f} ms", ROSE),
        ("Recovery Speedup", f"{e3['recovery_speedup_x']:,}x faster", CYAN),
        ("Extra LLM Cost on Replay", "$0.000 / crash", EMERALD),
        ("Extra LLM Cost on Full Restart", f"${e3['extra_llm_cost_on_reexec_usd']:.3f} / crash", AMBER),
    ]
    y = 0.84
    for name, val, col in metrics:
        rect = mpatches.FancyBboxPatch((0.04, y - 0.11), 0.92, 0.14, boxstyle="round,pad=0.02,rounding_size=0.03", facecolor="#0B1120", edgecolor=col, linewidth=1.8)
        ax2.add_patch(rect)
        ax2.text(0.08, y - 0.04, name, fontsize=12, color=MUTED, va="center")
        ax2.text(0.92, y - 0.04, val, fontsize=13.5, fontweight="bold", color=col, va="center", ha="right")
        y -= 0.185

    plt.tight_layout(rect=[0.01, 0.03, 0.99, 0.91])
    fig.savefig(CHARTS / "exp3_replay_latency.png", facecolor=BG)
    plt.close(fig)


def make_arch():
    fig, ax = plt.subplots(figsize=(16, 6.2), dpi=160)
    fig.patch.set_facecolor(BG)
    ax.set_facecolor(BG)
    ax.set_xlim(0, 16)
    ax.set_ylim(0, 6.2)
    ax.axis("off")

    ax.text(8.0, 5.82, "Kestrel Claims 6-Step Agent: Plain Queue Crash vs Durable Event-Journal Replay",
            ha="center", va="center", fontsize=16, fontweight="bold", color=WHITE)

    steps = [
        ("1. LLM\nIntake", "$0.018", CYAN),
        ("2. LLM\nRisk Check", "$0.024", CYAN),
        ("3. 72h Human\nApproval", "Signal Wait", AMBER),
        ("4. Card\nPayout", "$450 avg", ROSE),
        ("5. Customer\nEmail", "Side Effect", ROSE),
        ("6. Finalize\nLedger", "Settlement", EMERALD),
    ]
    xs = [1.3, 3.9, 6.5, 9.1, 11.7, 14.3]
    for i, ((title, sub, col), x) in enumerate(zip(steps, xs)):
        box = mpatches.FancyBboxPatch((x - 1.05, 3.65), 2.1, 1.35, boxstyle="round,pad=0.08,rounding_size=0.18",
                                      facecolor=PANEL, edgecolor=col, linewidth=2.2)
        ax.add_patch(box)
        ax.text(x, 4.48, title, ha="center", va="center", fontsize=11.5, fontweight="bold", color=WHITE)
        ax.text(x, 3.92, sub, ha="center", va="center", fontsize=9.8, color=col, fontweight="bold")
        if i < len(xs) - 1:
            ax.annotate("", xy=(xs[i + 1] - 1.12, 4.32), xytext=(x + 1.12, 4.32),
                        arrowprops=dict(arrowstyle="->", color=MUTED, lw=2.0))

    ax.text(10.4, 5.25, "CRASH AFTER PAYOUT\nBEFORE DB COMMIT!", ha="center", va="center",
            fontsize=10, fontweight="bold", color=ROSE,
            bbox=dict(boxstyle="round,pad=0.35", facecolor="#2A0F18", edgecolor=ROSE, lw=1.8))

    b1 = mpatches.FancyBboxPatch((0.4, 0.45), 7.3, 2.55, boxstyle="round,pad=0.1,rounding_size=0.2",
                                 facecolor="#1A1020", edgecolor=ROSE, linewidth=2.0)
    ax.add_patch(b1)
    ax.text(0.75, 2.65, "Plain Job Queue / Ad-hoc Checkpoints", fontsize=13, fontweight="bold", color=ROSE)
    ax.text(0.75, 2.15, "• Restarts from Step 1 (re-runs 2 LLM calls = wasted tokens)", fontsize=10.5, color=WHITE)
    ax.text(0.75, 1.65, "• Dual-write gap: payment gateway already charged, DB has no record", fontsize=10.5, color=WHITE)
    ax.text(0.75, 1.15, "• Retry sends second payout -> $16,454 leaked & duplicate emails", fontsize=10.5, color=AMBER, fontweight="bold")

    b2 = mpatches.FancyBboxPatch((8.3, 0.45), 7.3, 2.55, boxstyle="round,pad=0.1,rounding_size=0.2",
                                 facecolor="#0D2129", edgecolor=EMERALD, linewidth=2.0)
    ax.add_patch(b2)
    ax.text(8.65, 2.65, "Durable Execution + Pre-Registered Idempotency Keys", fontsize=13, fontweight="bold", color=EMERALD)
    ax.text(8.65, 2.15, "• Replays Steps 1–3 from SQLite WAL journal in 0.018 ms ($0 LLM)", fontsize=10.5, color=WHITE)
    ax.text(8.65, 1.65, "• Re-sends deterministic key wf-CLM:payout_card_transfer:v1", fontsize=10.5, color=CYAN)
    ax.text(8.65, 1.15, "• Gateway deduplicates -> 0 duplicate payouts, 0 duplicate emails", fontsize=10.5, color=EMERALD, fontweight="bold")

    plt.tight_layout()
    fig.savefig(CHARTS / "durable_architecture.png", facecolor=BG)
    plt.close(fig)


if __name__ == "__main__":
    make_exp1()
    make_exp2()
    make_exp3()
    make_arch()
    print("Generated all 4 charts in", CHARTS)
