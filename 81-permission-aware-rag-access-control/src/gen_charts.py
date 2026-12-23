"""Generate publication-grade dark-navy charts and architecture diagram for Lesson 81."""
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np

BASE = Path(__file__).resolve().parent.parent
OUT = BASE / "outputs"
DATA = json.loads((OUT / "benchmark_results.json").read_text(encoding="utf-8"))

BG = "#0B1120"
PANEL = "#111A2E"
BORDER = "#1E293B"
WHITE = "#F8FAFC"
MUTED = "#94A3B8"
MINT = "#34D399"      # Authorized / Pre-filter
CRIMSON = "#F43F5E"   # Leak / Unauthorized
AMBER = "#FBBF24"     # Post-filter warning / starvation
SKY = "#38BDF8"       # Secondary metric

plt.rcParams.update({
    "figure.facecolor": BG,
    "axes.facecolor": PANEL,
    "axes.edgecolor": BORDER,
    "axes.labelcolor": WHITE,
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "text.color": WHITE,
    "font.family": "DejaVu Sans",
    "grid.color": "#1E293B",
    "grid.linestyle": "--",
    "grid.alpha": 0.6,
})


def chart1_overall():
    ov = DATA["overall"]
    modes = ["Naive RAG\n(No ACL)", "Post-Filter\n(Top-K -> Drop)", "Pre-Filter\n(wardowl Pushdown)"]
    keys = ["naive_no_acl", "post_filter_k5", "pre_filter_wardowl"]

    q_leak = [ov[k]["query_leak_rate_pct"] for k in keys]
    c_leak = [ov[k]["chunk_leak_rate_pct"] for k in keys]
    r5 = [ov[k]["recall_at_5"] * 100 for k in keys]
    mrr = [ov[k]["mrr_at_10"] * 100 for k in keys]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 6.2), dpi=180)
    fig.patch.set_facecolor(BG)

    x = np.arange(len(modes))
    w = 0.34

    b1 = ax1.bar(x - w/2, q_leak, w, label="Query Leak Rate (%)", color=CRIMSON, edgecolor=BG, linewidth=1.2)
    b2 = ax1.bar(x + w/2, c_leak, w, label="Chunk Leak Rate (%)", color="#FB7185", edgecolor=BG, linewidth=1.2, alpha=0.85)
    ax1.set_title("Unauthorized Data Leakage (Lower is Better)", fontsize=15, fontweight="bold", pad=14, color=WHITE)
    ax1.set_xticks(x)
    ax1.set_xticklabels(modes, fontsize=11, fontweight="bold", color=WHITE)
    ax1.set_ylabel("Leakage Rate (%)", fontsize=12)
    ax1.set_ylim(0, 88)
    ax1.grid(axis="y")
    ax1.legend(frameon=True, facecolor=PANEL, edgecolor=BORDER, fontsize=10, loc="upper right")
    for bars in (b1, b2):
        for bar in bars:
            h = bar.get_height()
            ax1.text(bar.get_x() + bar.get_width()/2, h + 1.8, f"{h:.1f}%", ha="center", va="bottom",
                     fontsize=10.5, fontweight="bold", color=CRIMSON if h > 0 else MINT)

    b3 = ax2.bar(x - w/2, r5, w, label="Authorized Recall@5 (%)", color=MINT, edgecolor=BG, linewidth=1.2)
    b4 = ax2.bar(x + w/2, mrr, w, label="Authorized MRR@10 (%)", color=SKY, edgecolor=BG, linewidth=1.2)
    ax2.set_title("Authorized Retrieval Quality (Higher is Better)", fontsize=15, fontweight="bold", pad=14, color=WHITE)
    ax2.set_xticks(x)
    ax2.set_xticklabels(modes, fontsize=11, fontweight="bold", color=WHITE)
    ax2.set_ylabel("Score (%)", fontsize=12)
    ax2.set_ylim(60, 108)
    ax2.grid(axis="y")
    ax2.legend(frameon=True, facecolor=PANEL, edgecolor=BORDER, fontsize=10, loc="lower right")
    for bars in (b3, b4):
        for bar in bars:
            h = bar.get_height()
            ax2.text(bar.get_x() + bar.get_width()/2, h + 1.0, f"{h:.1f}%", ha="center", va="bottom",
                     fontsize=10.5, fontweight="bold", color=WHITE)

    fig.suptitle("Helios Orbital Logistics Benchmark: 39 Steady-State Queries (K=5, BGE-small + Qdrant + wardowl)",
                 fontsize=16, fontweight="bold", color=WHITE, y=0.98)
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    fig.savefig(OUT / "chart1_leak_vs_recall.png", dpi=180, facecolor=BG)
    plt.close(fig)


def chart2_starvation():
    buckets = ["cross_tier_public", "regional_abac", "rebac_project", "privileged_legal_hr"]
    labels = ["Cross-Tier\n(Contractor/Jr Eng)", "Regional ABAC\n(NA Sales)", "ReBAC Project\n(Aurora/Vulcan)", "Privileged\n(Legal/VP Fin)"]

    post_avg = [DATA["by_bucket"][b]["post_filter_k5"]["avg_authorized_chunks"] for b in buckets]
    pre_avg = [DATA["by_bucket"][b]["pre_filter_wardowl"]["avg_authorized_chunks"] for b in buckets]
    post_r5 = [DATA["by_bucket"][b]["post_filter_k5"]["recall_at_5"] * 100 for b in buckets]
    pre_r5 = [DATA["by_bucket"][b]["pre_filter_wardowl"]["recall_at_5"] * 100 for b in buckets]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 6.2), dpi=180)
    fig.patch.set_facecolor(BG)

    x = np.arange(len(buckets))
    w = 0.35

    b1 = ax1.bar(x - w/2, post_avg, w, label="Post-Filter (Top-K -> Drop)", color=AMBER, edgecolor=BG)
    b2 = ax1.bar(x + w/2, pre_avg, w, label="Pre-Filter (wardowl Pushdown)", color=MINT, edgecolor=BG)
    ax1.axhline(5.0, color=MUTED, linestyle=":", linewidth=1.2, label="Target K=5 Context")
    ax1.set_title("Context Starvation: Avg Authorized Chunks Returned", fontsize=14.5, fontweight="bold", pad=14, color=WHITE)
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=10, fontweight="bold", color=WHITE)
    ax1.set_ylabel("Authorized Chunks (out of 5)", fontsize=12)
    ax1.set_ylim(0, 6.1)
    ax1.grid(axis="y")
    ax1.legend(frameon=True, facecolor=PANEL, edgecolor=BORDER, fontsize=9.5, loc="lower right")
    for bars in (b1, b2):
        for bar in bars:
            h = bar.get_height()
            ax1.text(bar.get_x() + bar.get_width()/2, h + 0.12, f"{h:.2f}", ha="center", va="bottom",
                     fontsize=10.5, fontweight="bold", color=WHITE)

    b3 = ax2.bar(x - w/2, post_r5, w, label="Post-Filter Recall@5", color=CRIMSON, edgecolor=BG)
    b4 = ax2.bar(x + w/2, pre_r5, w, label="Pre-Filter Recall@5", color=MINT, edgecolor=BG)
    ax2.set_title("Authorized Recall@5 by Query Bucket (%)", fontsize=14.5, fontweight="bold", pad=14, color=WHITE)
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels, fontsize=10, fontweight="bold", color=WHITE)
    ax2.set_ylabel("Authorized Recall@5 (%)", fontsize=12)
    ax2.set_ylim(0, 114)
    ax2.grid(axis="y")
    ax2.legend(frameon=True, facecolor=PANEL, edgecolor=BORDER, fontsize=9.5, loc="lower right")
    for bars in (b3, b4):
        for bar in bars:
            h = bar.get_height()
            ax2.text(bar.get_x() + bar.get_width()/2, h + 1.8, f"{h:.1f}%", ha="center", va="bottom",
                     fontsize=10.5, fontweight="bold", color=WHITE)

    fig.suptitle("Why Post-Filtering Fails: 25% Empty Context Collapse & 52.8% Recall on Cross-Tier Queries",
                 fontsize=16, fontweight="bold", color=WHITE, y=0.98)
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    fig.savefig(OUT / "chart2_starvation_collapse.png", dpi=180, facecolor=BG)
    plt.close(fig)


def chart3_revocation_latency():
    rev = DATA["revocation_test"]
    ov = DATA["overall"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 6.2), dpi=180)
    fig.patch.set_facecolor(BG)

    cats = ["Static Doc-Tag ACL\n(Stale Metadata)", "Dynamic ReBAC Pushdown\n(wardowl + Live Tuples)"]
    q_leaks = [rev["static_doc_tag_acl"]["query_leak_rate_pct"], rev["dynamic_rebac_pushdown"]["query_leak_rate_pct"]]
    c_leaks = [rev["static_doc_tag_acl"]["chunk_leak_rate_pct"], rev["dynamic_rebac_pushdown"]["chunk_leak_rate_pct"]]

    x = np.arange(len(cats))
    w = 0.34
    b1 = ax1.bar(x - w/2, q_leaks, w, label="Query Leak Rate (%)", color=CRIMSON, edgecolor=BG)
    b2 = ax1.bar(x + w/2, c_leaks, w, label="Chunk Leak Rate (%)", color="#FB7185", edgecolor=BG, alpha=0.85)
    ax1.set_title("Test 4: Permission Revocation (maya_eng removed from proj:aurora)", fontsize=13.5, fontweight="bold", pad=14, color=WHITE)
    ax1.set_xticks(x)
    ax1.set_xticklabels(cats, fontsize=11, fontweight="bold", color=WHITE)
    ax1.set_ylabel("Stale-ACL Leakage Rate (%)", fontsize=12)
    ax1.set_ylim(0, 82)
    ax1.grid(axis="y")
    ax1.legend(frameon=True, facecolor=PANEL, edgecolor=BORDER, fontsize=10, loc="upper right")
    for bars in (b1, b2):
        for bar in bars:
            h = bar.get_height()
            ax1.text(bar.get_x() + bar.get_width()/2, h + 1.8, f"{h:.1f}%", ha="center", va="bottom",
                     fontsize=11, fontweight="bold", color=CRIMSON if h > 0 else MINT)

    l_modes = ["Naive RAG\n(No ACL)", "Post-Filter\n(Top-K -> Drop)", "Pre-Filter\n(wardowl + Recheck)"]
    l_keys = ["naive_no_acl", "post_filter_k5", "pre_filter_wardowl"]
    p50 = [ov[k]["p50_ms"] for k in l_keys]
    p95 = [ov[k]["p95_ms"] for k in l_keys]

    x2 = np.arange(len(l_modes))
    b3 = ax2.bar(x2 - w/2, p50, w, label="p50 Latency (ms)", color=MINT, edgecolor=BG)
    b4 = ax2.bar(x2 + w/2, p95, w, label="p95 Latency (ms)", color=SKY, edgecolor=BG)
    ax2.set_title("Query Latency Overhead on Local CPU (ms)", fontsize=13.5, fontweight="bold", pad=14, color=WHITE)
    ax2.set_xticks(x2)
    ax2.set_xticklabels(l_modes, fontsize=11, fontweight="bold", color=WHITE)
    ax2.set_ylabel("Retrieval Latency (ms)", fontsize=12)
    ax2.set_ylim(0, 8.8)
    ax2.grid(axis="y")
    ax2.legend(frameon=True, facecolor=PANEL, edgecolor=BORDER, fontsize=10, loc="upper left")
    for bars in (b3, b4):
        for bar in bars:
            h = bar.get_height()
            ax2.text(bar.get_x() + bar.get_width()/2, h + 0.18, f"{h:.2f} ms", ha="center", va="bottom",
                     fontsize=10.5, fontweight="bold", color=WHITE)

    fig.suptitle("Instant Revocation Without Re-Indexing & Sub-10ms Local Filter Pushdown Overhead",
                 fontsize=16, fontweight="bold", color=WHITE, y=0.98)
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    fig.savefig(OUT / "chart3_revocation_stale_acl.png", dpi=180, facecolor=BG)
    plt.close(fig)


def draw_architecture():
    fig, ax = plt.subplots(figsize=(16, 8.6), dpi=180)
    fig.patch.set_facecolor(BG)
    ax.set_facecolor(BG)
    ax.set_xlim(0, 16)
    ax.set_ylim(0, 8.6)
    ax.axis("off")

    def box(x, y, w, h, title, body, edge=MINT, fill=PANEL, title_col=MINT):
        rect = patches.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.12,rounding_size=0.18",
                                      facecolor=fill, edgecolor=edge, linewidth=2.2)
        ax.add_patch(rect)
        ax.text(x + w/2, y + h - 0.36, title, ha="center", va="top", fontsize=12.5, fontweight="bold", color=title_col)
        ax.text(x + w/2, y + h/2 - 0.22, body, ha="center", va="center", fontsize=10, color="#E2E8F0", linespacing=1.35)

    def arrow(x1, y1, x2, y2, col=MINT, label=""):
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                    arrowprops=dict(arrowstyle="-|>,head_width=0.35,head_length=0.55", color=col, lw=2.3))
        if label:
            ax.text((x1+x2)/2, (y1+y2)/2 + 0.2, label, ha="center", va="bottom", fontsize=9.5, fontweight="bold", color=col)

    ax.text(8.0, 8.2, "Permission-Aware RAG Architecture: ReBAC + ABAC Filter Pushdown", ha="center", va="center",
            fontsize=18, fontweight="bold", color=WHITE)
    ax.text(8.0, 7.75, "Helios Orbital Logistics · Zero-Leakage Retrieval with Qdrant + wardowl + Live Policy Engines",
            ha="center", va="center", fontsize=11.5, color=MUTED)

    box(0.5, 5.2, 3.2, 1.9, "1. Caller Identity", "Subject(id, groups, attrs)\nRole · Region · Clearance\n+ Natural Language Query", edge=SKY, title_col=SKY)
    box(4.6, 5.6, 3.6, 1.5, "2a. ReBAC Tuple Graph", "OpenFGA / SpiceDB Model\nuser -> team -> project\nInstant Grant & Revoke", edge=MINT, title_col=MINT)
    box(4.6, 3.7, 3.6, 1.5, "2b. ABAC / PBAC Rules", "OPA / Cerbos Policy Model\nregion == doc.region\nclearance >= min_clearance", edge=MINT, title_col=MINT)

    box(9.1, 4.4, 3.2, 2.3, "3. Filter Compiler", "wardowl FunctionAuthorizer\nOr(tier=public,\n  And(regional, region=NA),\n  And(project, proj in live))", edge=MINT, fill="#132238", title_col=MINT)
    box(9.1, 1.3, 3.2, 2.2, "4. Vector Search", "Qdrant HNSW + Payload Index\nPre-Filter Pushdown\nSkips Unauthorized Vectors\nFills Full Top-K=5", edge=MINT, title_col=MINT)

    box(13.0, 4.4, 2.6, 2.3, "5. Recheck + Audit", "Defense-in-Depth\nrecheck=True\nJsonLinesAudit Log\n0.0% Leak Verified", edge=SKY, title_col=SKY)
    box(13.0, 1.3, 2.6, 2.2, "6. Safe LLM Context", "Only Authorized Chunks\n0.962 Recall@5\n0% Empty Collapse\nGrounded Answer", edge=MINT, fill="#0F2924", title_col=MINT)

    box(0.5, 1.3, 7.7, 1.9, "Anti-Patterns Eliminated by Pre-Filter Pushdown",
        "X  Naive Vector RAG: 71.8% query leak (39.0% of chunks unauthorized — leaks M&A & HR salaries)\n"
        "X  Post-Filtering (Top-K -> Drop): 25% Empty Context Collapse & 52.8% cross-tier Recall@5\n"
        "X  Static Doc-Tag ACLs: 66.7% stale-ACL leak after revocation until full vector re-index",
        edge=CRIMSON, fill="#24121D", title_col=CRIMSON)

    arrow(3.7, 6.25, 4.6, 6.35, SKY)
    arrow(3.7, 5.7, 4.6, 4.55, SKY)
    arrow(8.2, 6.35, 9.1, 5.85, MINT)
    arrow(8.2, 4.45, 9.1, 5.15, MINT)
    arrow(10.7, 4.4, 10.7, 3.5, MINT, "query_filter")
    arrow(12.3, 2.4, 13.0, 5.1, SKY, "top-K")
    arrow(14.3, 4.4, 14.3, 3.5, MINT, "verified")

    plt.tight_layout()
    fig.savefig(OUT / "architecture.png", dpi=180, facecolor=BG)
    plt.close(fig)


if __name__ == "__main__":
    chart1_overall()
    chart2_starvation()
    chart3_revocation_latency()
    draw_architecture()
    print("Generated all 3 charts + architecture.png in", OUT)
