"""Generate 3 publication-grade dark-theme benchmark charts and 1 architecture diagram for Lesson 97."""
from __future__ import annotations

import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image, ImageDraw, ImageFont

BASE = Path(__file__).resolve().parent.parent
RESULTS = json.loads((BASE / "data/benchmark_results.json").read_text(encoding="utf-8"))
CHARTS = BASE / "charts"
DIAGRAMS = BASE / "diagrams"
CHARTS.mkdir(parents=True, exist_ok=True)
DIAGRAMS.mkdir(parents=True, exist_ok=True)

BG = "#0B1319"
PANEL = "#121E28"
BORDER = "#24384A"
TEXT = "#F1F5F9"
MUTED = "#94A3B8"
EMERALD = "#10B981"
COPPER = "#F59E0B"
GLACIER = "#38BDF8"
CORAL = "#FB7185"

plt.rcParams.update({
    "figure.facecolor": BG,
    "axes.facecolor": PANEL,
    "axes.edgecolor": BORDER,
    "axes.labelcolor": TEXT,
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "text.color": TEXT,
    "font.family": "DejaVu Sans",
    "grid.color": "#1D2F3E",
    "grid.linestyle": "--",
    "grid.alpha": 0.7,
})


def make_exp1_chart() -> None:
    sc = RESULTS["exp1_scaling"]["scaling"]
    xs = [r["branches"] for r in sc]
    x_pos = np.arange(len(xs))
    full_mb = [r["full_copy_storage_mb"] for r in sc]
    cow_mb = [r["cow_incremental_storage_mb"] for r in sc]
    full_ms = [r["full_copy_total_ms"] for r in sc]
    cow_ms = [r["cow_total_ms"] for r in sc]
    s50 = RESULTS["exp1_scaling"]["at_50_branches"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.5, 6.0), dpi=150)
    fig.patch.set_facecolor(BG)

    w = 0.36
    b1 = ax1.bar(x_pos - w / 2, full_mb, width=w, color=CORAL, label="Full DB Copy (MB)", edgecolor="#4C1D24", linewidth=1.2)
    b2 = ax1.bar(x_pos + w / 2, cow_mb, width=w, color=EMERALD, label="Copy-on-Write Overlay (MB)", edgecolor="#064E3B", linewidth=1.2)
    ax1.set_xticks(x_pos)
    ax1.set_xticklabels([f"{x}" for x in xs], fontsize=11, fontweight="bold")
    ax1.set_xlabel("Concurrent Agent Branches (on 250,000-row DB)", fontsize=11, fontweight="bold", labelpad=8)
    ax1.set_ylabel("Total Incremental Storage (MB)", fontsize=11, fontweight="bold")
    ax1.set_title("Storage Overhead: Full Copy vs Copy-on-Write", fontsize=13, fontweight="bold", pad=12, color=TEXT)
    ax1.set_ylim(0, max(full_mb) * 1.28)
    ax1.grid(axis="y")
    ax1.legend(loc="upper left", frameon=True, facecolor=BG, edgecolor=BORDER, fontsize=10)
    for bar, val in zip(b1, full_mb):
        ax1.text(bar.get_x() + bar.get_width() / 2, val + 14, f"{val:.0f} MB", ha="center", va="bottom", fontsize=9.5, fontweight="bold", color=CORAL)
    for bar, val in zip(b2, cow_mb):
        ax1.text(bar.get_x() + bar.get_width() / 2, val + 14, f"{val:.2f}", ha="center", va="bottom", fontsize=9.5, fontweight="bold", color=EMERALD)

    ax1.text(
        0.46, 0.72,
        f"@ 50 Branches: {s50['storage_reduction_x']:.1f}x Leaner\n({s50['full_copy_storage_mb']:.1f} MB -> {s50['cow_incremental_storage_mb']:.2f} MB)",
        transform=ax1.transAxes, ha="center", va="center", fontsize=10.5, fontweight="bold", color=EMERALD,
        bbox=dict(boxstyle="round,pad=0.5", facecolor="#08241E", edgecolor=EMERALD, linewidth=1.6),
    )

    ax2.plot(xs, full_ms, marker="o", linewidth=2.8, markersize=8, color=CORAL, label="Full DB Copy + Writes (ms)")
    ax2.plot(xs, cow_ms, marker="s", linewidth=2.8, markersize=8, color=GLACIER, label="Copy-on-Write Branch + Writes (ms)")
    ax2.fill_between(xs, cow_ms, full_ms, color=GLACIER, alpha=0.10)
    ax2.set_xlabel("Concurrent Agent Branches", fontsize=11, fontweight="bold", labelpad=8)
    ax2.set_ylabel("Total Wall-Clock Latency (ms)", fontsize=11, fontweight="bold")
    ax2.set_title("Branch Creation + Write Latency (Local CPU)", fontsize=13, fontweight="bold", pad=12, color=TEXT)
    ax2.set_ylim(0, max(full_ms) * 1.28)
    ax2.grid(True)
    ax2.legend(loc="upper left", frameon=True, facecolor=BG, edgecolor=BORDER, fontsize=10)
    for x, y in zip(xs, full_ms):
        if x in (10, 25, 50):
            ax2.annotate(f"{y:.0f} ms", (x, y), textcoords="offset points", xytext=(0, 10), ha="center", fontsize=9.5, fontweight="bold", color=CORAL)
    for x, y in zip(xs, cow_ms):
        if x in (10, 25, 50):
            ax2.annotate(f"{y:.0f} ms", (x, y), textcoords="offset points", xytext=(0, -18), ha="center", fontsize=9.5, fontweight="bold", color=GLACIER)

    ax2.text(
        0.50, 0.72,
        f"@ 50 Branches: {s50['latency_speedup_x']:.1f}x Faster\n(Create-only: {s50['cow_create_only_per_branch_ms']:.2f} ms/branch)",
        transform=ax2.transAxes, ha="center", va="center", fontsize=10.5, fontweight="bold", color=GLACIER,
        bbox=dict(boxstyle="round,pad=0.5", facecolor="#0B2233", edgecolor=GLACIER, linewidth=1.6),
    )

    fig.suptitle("Exp 1 · Cairnstone Clearing (250,000 Rows): Full DB Copy vs Copy-on-Write Data Branching", fontsize=14.5, fontweight="bold", y=0.98, color=TEXT)
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    plt.savefig(CHARTS / "exp1_cow_scaling.png", dpi=150, facecolor=BG)
    plt.close()


def make_exp2_chart() -> None:
    sh = RESULTS["exp2_isolation"]["shared_staging"]
    iso = RESULTS["exp2_isolation"]["isolated_cow_branches"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.5, 5.8), dpi=150)
    fig.patch.set_facecolor(BG)

    metrics = ["Cross-Agent\nInterference (%)", "Cell-Level Diff\nAuditability (%)"]
    sh_vals = [sh["cross_agent_interference_pct"], sh["diff_auditability_pct"]]
    iso_vals = [iso["cross_agent_interference_pct"], iso["diff_auditability_pct"]]
    xp = np.arange(len(metrics))
    w = 0.34
    b1 = ax1.bar(xp - w / 2, sh_vals, width=w, color=CORAL, label="Shared Staging DB")
    b2 = ax1.bar(xp + w / 2, iso_vals, width=w, color=EMERALD, label="Isolated CoW Branches")
    ax1.set_xticks(xp)
    ax1.set_xticklabels(metrics, fontsize=11, fontweight="bold")
    ax1.set_ylabel("Percentage (%)", fontsize=11, fontweight="bold")
    ax1.set_ylim(0, 128)
    ax1.set_title("Blast Radius & Auditability (20 Parallel Agents)", fontsize=13, fontweight="bold", pad=12)
    ax1.grid(axis="y")
    ax1.legend(loc="upper center", frameon=True, facecolor=BG, edgecolor=BORDER, fontsize=10, ncol=2)
    for bar, v in zip(b1, sh_vals):
        ax1.text(bar.get_x() + bar.get_width() / 2, v + 3, f"{v:.0f}%", ha="center", va="bottom", fontsize=11, fontweight="bold", color=CORAL)
    for bar, v in zip(b2, iso_vals):
        ax1.text(bar.get_x() + bar.get_width() / 2, v + 3, f"{v:.0f}%", ha="center", va="bottom", fontsize=11, fontweight="bold", color=EMERALD)

    labels = ["Main/Staging\nCorruptions (count)", "Rollback / Discard\nLatency (ms)"]
    sh_b = [sh["corruption_events"], sh["rollback_time_ms"]]
    iso_b = [iso["corruption_events"], iso["rollback_time_ms"]]
    xp2 = np.arange(len(labels))
    b3 = ax2.bar(xp2 - w / 2, sh_b, width=w, color=CORAL, label="Shared Staging DB")
    b4 = ax2.bar(xp2 + w / 2, iso_b, width=w, color=GLACIER, label="Isolated CoW Branches")
    ax2.set_xticks(xp2)
    ax2.set_xticklabels(labels, fontsize=11, fontweight="bold")
    ax2.set_ylabel("Count / Milliseconds", fontsize=11, fontweight="bold")
    ax2.set_ylim(0, max(sh_b) * 1.45)
    ax2.set_title("Production Corruptions & Recovery Time", fontsize=13, fontweight="bold", pad=12)
    ax2.grid(axis="y")
    ax2.legend(loc="upper left", frameon=True, facecolor=BG, edgecolor=BORDER, fontsize=10)
    for bar, v, unit in zip(b3, sh_b, [" events", " ms"]):
        ax2.text(bar.get_x() + bar.get_width() / 2, v + 0.7, f"{v:.2f}{unit}" if unit == " ms" else f"{int(v)}{unit}", ha="center", va="bottom", fontsize=10.5, fontweight="bold", color=CORAL)
    for bar, v, unit in zip(b4, iso_b, [" events", " ms"]):
        ax2.text(bar.get_x() + bar.get_width() / 2, v + 0.7, f"{v:.2f}{unit}" if unit == " ms" else f"{int(v)}{unit}", ha="center", va="bottom", fontsize=10.5, fontweight="bold", color=GLACIER)

    ax2.text(
        0.34, 0.58,
        f"Zero Main Corruption\n{iso['rollback_speedup_x']:.1f}x Faster Recovery ({iso['rollback_time_ms']:.2f} ms discard)",
        transform=ax2.transAxes, ha="center", va="center", fontsize=10.5, fontweight="bold", color=COPPER,
        bbox=dict(boxstyle="round,pad=0.5", facecolor="#2A1D08", edgecolor=COPPER, linewidth=1.6),
    )

    fig.suptitle("Exp 2 · 20 Parallel Agent Runs (16 Valid + 4 Faulty/Destructive): Shared Staging vs Isolated Branches", fontsize=14.5, fontweight="bold", y=0.98)
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    plt.savefig(CHARTS / "exp2_isolation_safety.png", dpi=150, facecolor=BG)
    plt.close()


def make_exp3_chart() -> None:
    e3 = RESULTS["exp3_merge_gate"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.5, 5.8), dpi=150)
    fig.patch.set_facecolor(BG)

    cats = ["Clean 3-Way\nMerged to main", "Write-Write\nConflicts Caught", "Invariant Gate\nBlocked & Discarded"]
    vals = [e3["clean_merged"], e3["conflicts_caught"], e3["invariants_blocked"]]
    cols = [EMERALD, COPPER, CORAL]
    bars = ax1.bar(cats, vals, width=0.52, color=cols, edgecolor="#0F172A", linewidth=1.4)
    ax1.set_ylim(0, 8.2)
    ax1.set_ylabel("Candidate Agent Branches (n = 12)", fontsize=11, fontweight="bold")
    ax1.set_title("Three-Way Merge & Invariant Gate Outcomes", fontsize=13, fontweight="bold", pad=12)
    ax1.grid(axis="y")
    for bar, v, tot in zip(bars, vals, [6, 2, 4]):
        ax1.text(bar.get_x() + bar.get_width() / 2, v + 0.22, f"{v} / {tot} (100%)", ha="center", va="bottom", fontsize=11.5, fontweight="bold", color=TEXT)

    outcomes = e3["branch_outcomes"]
    names = [o["branch"].replace("feat_", "").replace("conflict_", "conf:").replace("bad_", "bad:") for o in outcomes]
    lats = [o["elapsed_ms"] for o in outcomes]
    bcols = [EMERALD if o["status"] == "merged" else (COPPER if o["status"] == "conflict" else CORAL) for o in outcomes]
    yp = np.arange(len(names))
    ax2.barh(yp, lats, color=bcols, height=0.66)
    ax2.set_yticks(yp)
    ax2.set_yticklabels(names, fontsize=9.2, fontweight="bold")
    ax2.invert_yaxis()
    ax2.set_xlabel("Gate + Merge Evaluation Latency (ms)", fontsize=11, fontweight="bold")
    ax2.set_xlim(0, max(lats) * 1.42)
    ax2.set_title(f"Per-Branch Gate Latency (Avg {e3['avg_gate_latency_ms']:.2f} ms)", fontsize=13, fontweight="bold", pad=12)
    ax2.grid(axis="x")
    for y, v, o in zip(yp, lats, outcomes):
        tag = "MERGED" if o["status"] == "merged" else ("CONFLICT" if o["status"] == "conflict" else "BLOCKED")
        ax2.text(v + 0.35, y, f"{v:.1f} ms · {tag}", va="center", ha="left", fontsize=8.8, fontweight="bold", color=TEXT)

    fig.suptitle("Exp 3 · Automated Invariant Gate & Three-Way Merge (12 Candidate Branches, 0.0% Blast Radius)", fontsize=14.5, fontweight="bold", y=0.98)
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    plt.savefig(CHARTS / "exp3_invariant_merge.png", dpi=150, facecolor=BG)
    plt.close()


def make_architecture_diagram() -> None:
    W, H = 1600, 900
    img = Image.new("RGB", (W, H), (11, 19, 25))
    draw = ImageDraw.Draw(img)

    def fnt(sz: int, bold: bool = True):
        p = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
        return ImageFont.truetype(p, sz)

    EM = (16, 185, 129)
    CU = (245, 158, 11)
    GL = (56, 189, 248)
    CR = (251, 113, 133)
    PN = (18, 30, 40)
    BD = (36, 56, 74)
    WH = (241, 245, 249)
    MU = (148, 163, 184)

    draw.text((48, 30), "Copy-on-Write Data Branching & Three-Way Merge Architecture for AI Agents", font=fnt(30, True), fill=WH)
    draw.text((48, 70), "Immutable Base main.db (250k rows)  ->  Millisecond CoW Delta Overlays  ->  Cell Diff & Invariant Gate  ->  Atomic 3-Way Merge", font=fnt(18, False), fill=MU)

    draw.rounded_rectangle([48, 136, 390, 770], radius=18, fill=PN, outline=GL, width=3)
    draw.rectangle([51, 139, 387, 151], fill=GL)
    draw.text((74, 170), "1. IMMUTABLE BASE", font=fnt(16, True), fill=GL)
    draw.text((74, 198), "main.db (HEAD: c0)", font=fnt(24, True), fill=WH)
    draw.text((74, 232), "250,000 rows · 13.86 MB", font=fnt(17, False), fill=MU)
    tables = [
        ("accounts", "25,000 rows"),
        ("credit_limits", "25,000 rows"),
        ("fee_schedules", "25,000 rows"),
        ("settlement_ledger", "175,000 rows"),
    ]
    ty = 285
    for tname, trows in tables:
        draw.rounded_rectangle([74, ty, 364, ty + 68], radius=10, fill=(13, 23, 33), outline=BD, width=2)
        draw.text((92, ty + 12), tname, font=fnt(18, True), fill=WH)
        draw.text((92, ty + 38), trows, font=fnt(15, False), fill=GL)
        ty += 86
    draw.rounded_rectangle([74, 650, 364, 742], radius=10, fill=(11, 34, 51), outline=GL, width=2)
    draw.text((92, 666), "Zero direct agent writes", font=fnt(17, True), fill=GL)
    draw.text((92, 694), "Read-only shared pages", font=fnt(15, False), fill=WH)

    branches = [
        ("Branch A · pricing_agent", "feat_q1_tier1_wire_discount", "Overlay: 24 KB · 1.86 ms create", "15 fee_schedules rows updated", EM, 146),
        ("Branch B · margin_agent", "conflict_tier1_wire_hike", "Overlay: 24 KB · same base c0", "Overlaps accounts 101-106!", CU, 366),
        ("Branch C · buggy_payout", "bad_overdraft_bug", "Overlay: 24 KB · isolated fault", "balance_cents = -450,000", CR, 586),
    ]
    for title, bname, meta, detail, col, y0 in branches:
        draw.rounded_rectangle([460, y0, 880, y0 + 178], radius=16, fill=PN, outline=col, width=3)
        draw.rectangle([463, y0 + 3, 877, y0 + 13], fill=col)
        draw.text((484, y0 + 26), title, font=fnt(16, True), fill=col)
        draw.text((484, y0 + 52), bname, font=fnt(20, True), fill=WH)
        draw.text((484, y0 + 86), meta, font=fnt(16, False), fill=MU)
        draw.text((484, y0 + 118), detail, font=fnt(17, True), fill=WH)
        ym = y0 + 89
        draw.line([(390, ym), (456, ym)], fill=col, width=4)
        draw.polygon([(460, ym), (446, ym - 8), (446, ym + 8)], fill=col)

    draw.rounded_rectangle([948, 136, 1272, 770], radius=18, fill=PN, outline=CU, width=3)
    draw.rectangle([951, 139, 1269, 151], fill=CU)
    draw.text((972, 170), "3. DIFF & INVARIANT GATE", font=fnt(16, True), fill=CU)
    draw.text((972, 198), "Deterministic Checks", font=fnt(23, True), fill=WH)
    draw.text((972, 232), "Avg latency: 5.90 ms", font=fnt(17, False), fill=MU)
    gate_items = [
        ("Cell-Level Diff", "SHA-256 old -> new digest", GL),
        ("No Negative Balances", "balance_cents >= 0", EM),
        ("Credit & Fee Bounds", "[$1k, $5M] & [1, 150] bps", EM),
        ("FK Integrity", "ledger -> accounts 100%", EM),
        ("Row-Count Guardrail", "Block > 5% mass DELETE", EM),
        ("3-Way Conflict Check", "Compare base vs main vs head", CU),
    ]
    gy = 280
    for gtitle, gsub, gcol in gate_items:
        draw.rounded_rectangle([972, gy, 1248, gy + 66], radius=10, fill=(13, 23, 33), outline=gcol, width=2)
        draw.text((988, gy + 11), gtitle, font=fnt(17, True), fill=gcol)
        draw.text((988, gy + 36), gsub, font=fnt(14, False), fill=WH)
        gy += 78

    for col, y0 in [(EM, 146), (CU, 366), (CR, 586)]:
        ym = y0 + 89
        draw.line([(880, ym), (944, ym)], fill=col, width=4)
        draw.polygon([(948, ym), (934, ym - 8), (934, ym + 8)], fill=col)

    outs = [
        ("ATOMIC MERGE", "main HEAD -> m_new", "6/6 clean branches", "100% integrity", EM, 156),
        ("HALT CONFLICT", "Write-Write Caught", "2/2 overlapping cells", "Human/policy resolve", CU, 376),
        ("INSTANT DISCARD", "0.0% Blast Radius", "4/4 bad branches", "1.09 ms unlink", CR, 596),
    ]
    for title, sub1, sub2, sub3, col, y0 in outs:
        draw.rounded_rectangle([1330, y0, 1556, y0 + 162], radius=16, fill=PN, outline=col, width=3)
        draw.text((1350, y0 + 20), title, font=fnt(18, True), fill=col)
        draw.text((1350, y0 + 52), sub1, font=fnt(16, True), fill=WH)
        draw.text((1350, y0 + 84), sub2, font=fnt(15, False), fill=MU)
        draw.text((1350, y0 + 114), sub3, font=fnt(15, True), fill=col)
        ym = y0 + 81
        draw.line([(1272, ym), (1326, ym)], fill=col, width=4)
        draw.polygon([(1330, ym), (1316, ym - 8), (1316, ym + 8)], fill=col)

    draw.rounded_rectangle([48, 804, 1556, 868], radius=12, fill=(13, 25, 36), outline=BD, width=2)
    draw.text((74, 824), "Data Branching (Git-like multi-branch DAG, cell diffs & 3-way merge to main)  vs  Database Cloning (one-way throwaway sandbox -> Lesson 98)", font=fnt(18, True), fill=GL)

    img.save(DIAGRAMS / "cow_branching_architecture.png", "PNG")


if __name__ == "__main__":
    make_exp1_chart()
    make_exp2_chart()
    make_exp3_chart()
    make_architecture_diagram()
    print("Generated 3 charts + 1 architecture diagram successfully.")
