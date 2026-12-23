"""Generate Lesson 80 benchmark charts and architecture diagram (clean dark-mode matplotlib/PIL)."""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np

BASE = Path(__file__).resolve().parent.parent
OUT = BASE / "outputs"
RES = json.loads((OUT / "benchmark_results.json").read_text(encoding="utf-8"))

BG = "#0B1120"
PANEL = "#131C31"
BORDER = "#24324D"
TEAL = "#2DD4BF"
VIOLET = "#A78BFA"
WHITE = "#F8FAFC"
MUTED = "#94A3B8"
SLATE = "#64748B"
AMBER = "#FBBF24"
ROSE = "#FB7185"

plt.rcParams.update({
    "figure.facecolor": BG,
    "axes.facecolor": PANEL,
    "axes.edgecolor": BORDER,
    "axes.labelcolor": WHITE,
    "xtick.color": WHITE,
    "ytick.color": WHITE,
    "text.color": WHITE,
    "font.family": "DejaVu Sans",
})

LABELS = {
    "pure_bm25": "Pure BM25\n(Lexical Only)",
    "pure_dense_qdrant": "Pure Dense\n(Qdrant Vector)",
    "sqlite_fts5_hybrid_rrf": "SQLite FTS5\n+ Dense RRF",
    "qdrant_native_hybrid_rrf": "Qdrant Native\nHybrid RRF",
    "typo_tolerant_hybrid_rrf": "Typo-Tolerant\nHybrid RRF",
}
SHORT = {
    "pure_bm25": "Pure BM25",
    "pure_dense_qdrant": "Pure Dense",
    "sqlite_fts5_hybrid_rrf": "SQLite Hybrid",
    "qdrant_native_hybrid_rrf": "Qdrant Hybrid",
    "typo_tolerant_hybrid_rrf": "Typo + Hybrid",
}
BACKENDS = list(LABELS.keys())


def chart_bucket_mrr():
    """Chart 1: MRR@10 across all 4 query buckets for all 5 backends."""
    buckets = [
        ("exact_code", "Exact Code / SKU"),
        ("semantic_paraphrase", "Semantic Paraphrase"),
        ("typo_noisy", "Typo / Noisy Query"),
        ("mixed_multi", "Mixed Multi-Constraint"),
    ]
    fig, ax = plt.subplots(figsize=(13.5, 6.2), dpi=160)
    x = np.arange(len(buckets))
    w = 0.155
    colors = [SLATE, ROSE, TEAL, VIOLET, "#38BDF8"]

    for idx, b in enumerate(BACKENDS):
        vals = [RES["backends"][b]["by_bucket"][bk]["mrr10"] for bk, _ in buckets]
        offset = (idx - 2) * w
        bars = ax.bar(x + offset, vals, width=w * 0.92, label=SHORT[b], color=colors[idx], edgecolor="none", zorder=3)
        for bar, v in zip(bars, vals):
            ax.text(
                bar.get_x() + bar.get_width() / 2, v + 0.015, f"{v:.2f}",
                ha="center", va="bottom", fontsize=8.5, fontweight="bold", color=WHITE
            )

    ax.set_xticks(x)
    ax.set_xticklabels([lbl for _, lbl in buckets], fontsize=11.5, fontweight="bold")
    ax.set_ylim(0, 1.15)
    ax.set_ylabel("MRR@10 (higher is better)", fontsize=11.5, fontweight="bold")
    ax.set_title("MRR@10 by Query Bucket — Kestrel MedTech Diagnostics (320 Docs, 48 Queries)", fontsize=14, fontweight="bold", pad=16)
    ax.grid(axis="y", color=BORDER, linestyle="--", alpha=0.6, zorder=0)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.11), ncol=5, frameon=False, fontsize=10.5)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    plt.tight_layout()
    plt.savefig(OUT / "chart_bucket_mrr.png", dpi=160, bbox_inches="tight", facecolor=BG)
    plt.close(fig)


def chart_overall_metrics():
    """Chart 2: Overall MRR@10, Recall@10, nDCG@10 across all 5 backends."""
    fig, ax = plt.subplots(figsize=(12.5, 5.8), dpi=160)
    x = np.arange(len(BACKENDS))
    w = 0.24

    mrr = [RES["backends"][b]["overall"]["mrr10"] for b in BACKENDS]
    rec = [RES["backends"][b]["overall"]["recall10"] for b in BACKENDS]
    ndcg = [RES["backends"][b]["overall"]["ndcg10"] for b in BACKENDS]

    b1 = ax.bar(x - w, mrr, width=w * 0.92, label="MRR@10", color=TEAL, zorder=3)
    b2 = ax.bar(x, rec, width=w * 0.92, label="Recall@10", color=VIOLET, zorder=3)
    b3 = ax.bar(x + w, ndcg, width=w * 0.92, label="nDCG@10", color="#38BDF8", zorder=3)

    for bars in (b1, b2, b3):
        for bar in bars:
            v = bar.get_height()
            ax.text(bar.get_x() + bar.get_width() / 2, v + 0.012, f"{v:.3f}", ha="center", va="bottom", fontsize=8.5, fontweight="bold", color=WHITE)

    ax.set_xticks(x)
    ax.set_xticklabels([LABELS[b] for b in BACKENDS], fontsize=10.5, fontweight="bold")
    ax.set_ylim(0, 1.12)
    ax.set_ylabel("Score (0.0 – 1.0)", fontsize=11.5, fontweight="bold")
    ax.set_title("Overall Retrieval Quality — Pure Lexical vs Pure Vector vs Hybrid RRF", fontsize=14, fontweight="bold", pad=16)
    ax.grid(axis="y", color=BORDER, linestyle="--", alpha=0.6, zorder=0)
    ax.legend(loc="upper left", frameon=True, facecolor=PANEL, edgecolor=BORDER, fontsize=10.5)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    plt.tight_layout()
    plt.savefig(OUT / "chart_overall_metrics.png", dpi=160, bbox_inches="tight", facecolor=BG)
    plt.close(fig)


def chart_latency_footprint():
    """Chart 3: Two-panel Latency (Index-only vs End-to-End p50) and Footprint comparison."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.2, 5.2), dpi=160)

    # Panel 1: End-to-end p50 vs Retrieval-only p50
    b4 = ["pure_bm25", "pure_dense_qdrant", "sqlite_fts5_hybrid_rrf", "qdrant_native_hybrid_rrf"]
    y = np.arange(len(b4))
    e2e = [RES["backends"][b]["overall"]["p50_ms"] for b in b4]
    idx_only = [RES["backends"][b]["retrieval_only_p50_ms"] for b in b4]

    ax1.barh(y + 0.18, e2e, height=0.34, label="End-to-End p50 (incl. CPU embedding)", color=VIOLET, zorder=3)
    ax1.barh(y - 0.18, idx_only, height=0.34, label="Index Retrieval Only p50", color=TEAL, zorder=3)

    for yi, v1, v2 in zip(y, e2e, idx_only):
        ax1.text(v1 + 0.4, yi + 0.18, f"{v1:.2f} ms", va="center", fontsize=9.5, fontweight="bold", color=WHITE)
        ax1.text(v2 + 0.4, yi - 0.18, f"{v2:.2f} ms", va="center", fontsize=9.5, fontweight="bold", color=TEAL)

    ax1.set_yticks(y)
    ax1.set_yticklabels([SHORT[b] for b in b4], fontsize=10.5, fontweight="bold")
    ax1.set_xlim(0, max(e2e) * 1.28)
    ax1.set_xlabel("Median Latency (ms, lower is faster)", fontsize=10.5, fontweight="bold")
    ax1.set_title("Query Latency Breakdown (Local CPU)", fontsize=12.5, fontweight="bold", pad=12)
    ax1.grid(axis="x", color=BORDER, linestyle="--", alpha=0.6, zorder=0)
    ax1.legend(loc="lower right", frameon=True, facecolor=PANEL, edgecolor=BORDER, fontsize=9)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    # Panel 2: On-disk store size (KB) & index build time
    stores = ["SQLite FTS5 + Dense\n(Single .db File)", "Qdrant Local Store\n(Dense + Sparse BM25)"]
    sizes_kb = [RES["build_stats"]["sqlite_db_kb"], RES["build_stats"]["qdrant_store_kb"]]
    times_ms = [RES["build_stats"]["sqlite_index_s"] * 1000, RES["build_stats"]["qdrant_index_s"] * 1000]
    bars = ax2.bar(stores, sizes_kb, width=0.48, color=[TEAL, VIOLET], zorder=3)
    for bar, kb, tms in zip(bars, sizes_kb, times_ms):
        ax2.text(
            bar.get_x() + bar.get_width() / 2, kb + 45,
            f"{kb:,.0f} KB\n({tms:.1f} ms build)",
            ha="center", va="bottom", fontsize=10, fontweight="bold", color=WHITE
        )
    ax2.set_ylim(0, max(sizes_kb) * 1.32)
    ax2.set_ylabel("Persistent Disk Size (KB)", fontsize=10.5, fontweight="bold")
    ax2.set_title("Zero-Infra SQLite vs Dedicated Qdrant Footprint", fontsize=12.5, fontweight="bold", pad=12)
    ax2.grid(axis="y", color=BORDER, linestyle="--", alpha=0.6, zorder=0)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    plt.tight_layout()
    plt.savefig(OUT / "chart_latency_footprint.png", dpi=160, bbox_inches="tight", facecolor=BG)
    plt.close(fig)


def draw_architecture():
    """Clean architecture diagram for repo README and video slide."""
    fig, ax = plt.subplots(figsize=(14, 7.6), dpi=160)
    ax.set_xlim(0, 14)
    ax.set_ylim(0, 7.6)
    ax.axis("off")

    def box(x, y, w, h, title, body, edge=TEAL, fill=PANEL, title_color=TEAL):
        rect = patches.FancyBboxPatch(
            (x, y), w, h, boxstyle="round,pad=0.08,rounding_size=0.16",
            linewidth=2.0, edgecolor=edge, facecolor=fill
        )
        ax.add_patch(rect)
        ax.text(x + w / 2, y + h - 0.34, title, ha="center", va="top", fontsize=11.5, fontweight="bold", color=title_color)
        ax.text(x + w / 2, y + h - 0.72, body, ha="center", va="top", fontsize=9.2, color=WHITE, linespacing=1.35)

    def arrow(x1, y1, x2, y2, color=MUTED):
        ax.annotate(
            "", xy=(x2, y2), xytext=(x1, y1),
            arrowprops=dict(arrowstyle="-|>,head_width=0.35,head_length=0.5", color=color, lw=2.0)
        )

    ax.text(7.0, 7.25, "Hybrid Search Architecture: Dual-Track BM25 + Dense Vectors with Reciprocal Rank Fusion",
            ha="center", va="center", fontsize=14.5, fontweight="bold", color=WHITE)
    ax.text(7.0, 6.88, "Kestrel MedTech Diagnostics · 320 Docs · 48 Labeled Queries · 100% Local CPU (BAAI/bge-small-en-v1.5)",
            ha="center", va="center", fontsize=10, color=MUTED)

    # Left: User Query + Optional Fuzzy Repair
    box(0.4, 4.1, 2.7, 2.1, "1. Incoming Query",
        "Exact SKU: KMT-4820-B7\nSymptom: white count drift\nTypo: KMT4820B7 seel\n\nOptional RapidFuzz\nToken & Code Repair",
        edge=WHITE, title_color=WHITE)

    # Middle Top: Lexical Track (BM25 / FTS5 / Sparse)
    box(4.0, 4.7, 4.2, 1.75, "2A. Lexical Track (BM25 / FTS5)",
        "Inverted Index + IDF Term Weighting\n• Exact SKUs, Error Codes, ISO Clauses\n• 1.000 MRR@10 on Exact Code Bucket\n• SQLite FTS5 / rank_bm25 / Qdrant Sparse",
        edge=TEAL, title_color=TEAL)

    # Middle Bottom: Dense Vector Track
    box(4.0, 2.45, 4.2, 1.75, "2B. Semantic Track (Dense Vectors)",
        "BAAI/bge-small-en-v1.5 (384-dim Cosine)\n• Paraphrases, Synonyms, Clinical Symptoms\n• 0.944 MRR@10 on Semantic Paraphrases\n• Qdrant HNSW / SQLite BLOB Matrix",
        edge=VIOLET, title_color=VIOLET)

    # Right: RRF Fusion
    box(9.1, 3.35, 4.5, 2.35, "3. Reciprocal Rank Fusion (RRF)",
        "score(d) = 1/(k + r_bm25) + 1/(k + r_vec)\nDefault k = 60 (scale-free, zero tuning)\n\n• SQLite Hybrid: 0.885 MRR@10 (1.1 MB)\n• Qdrant Hybrid: 0.868 MRR@10 (Native)\n• Typo + Hybrid: 0.973 MRR@10 (100% Rec@10)",
        edge=TEAL, fill="#162238", title_color=TEAL)

    # Bottom Decision Bar: Production Engine Matrix
    box(0.4, 0.35, 13.2, 1.55, "Production Engine Decision Matrix (Choose by Existing Stack, Not Vendor Hype)",
        "Zero-Infra (<50k docs): SQLite FTS5 + Vectors   |   Existing Keyword Stack: Elasticsearch / OpenSearch (add HNSW, zero migration)\n"
        "Vector-First AI Stack: Qdrant / Weaviate (add BM25/Sparse + Native RRF)   |   Fast Setup + Heavy Typos: Typesense (fuzzy + vector)",
        edge=BORDER, fill="#10182A", title_color=VIOLET)

    arrow(3.15, 5.4, 3.95, 5.55, TEAL)
    arrow(3.15, 4.6, 3.95, 3.45, VIOLET)
    arrow(8.25, 5.5, 9.05, 4.85, TEAL)
    arrow(8.25, 3.35, 9.05, 4.15, VIOLET)

    plt.tight_layout()
    plt.savefig(OUT / "architecture.png", dpi=160, bbox_inches="tight", facecolor=BG)
    plt.close(fig)


if __name__ == "__main__":
    chart_bucket_mrr()
    chart_overall_metrics()
    chart_latency_footprint()
    draw_architecture()
    print("Generated all 3 charts + architecture.png in", OUT)
