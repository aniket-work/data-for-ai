"""Generate publication-grade benchmark charts for Lesson 79 (dark navy theme)."""
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

BASE = Path(__file__).resolve().parent.parent
DATA = json.loads((BASE / "outputs/benchmark_results.json").read_text(encoding="utf-8"))
OUT = BASE / "outputs"

BG = "#0B1120"
PANEL = "#111A2E"
TEXT = "#F1F5F9"
MUTED = "#94A3B8"
CORAL = "#FF6B4A"
MINT = "#38E8C6"
AMBER = "#FBBF24"
SKY = "#38BDF8"
GRID = "#1E293B"

plt.rcParams.update({
    "figure.facecolor": BG,
    "axes.facecolor": PANEL,
    "axes.edgecolor": GRID,
    "axes.labelcolor": TEXT,
    "xtick.color": TEXT,
    "ytick.color": TEXT,
    "text.color": TEXT,
    "font.family": "DejaVu Sans",
})

# --- Chart 1: Chunking Strategies x Embedding Model Swap (MRR@10 + Indexing Time) ---
labels_map = {
    "fixed_char_256": "Fixed 256\n(0 ov)",
    "fixed_char_512_ov50": "Fixed 512\n(50 ov)",
    "recursive_512_ov64": "Recursive\n512 (64 ov)",
    "semantic_cosine": "Semantic\nCosine",
    "paragraph_group_750": "Paragraph\nGroup",
    "contextual_para_group": "Contextual\nPara-Group",
}
order = [
    "fixed_char_256",
    "fixed_char_512_ov50",
    "recursive_512_ov64",
    "semantic_cosine",
    "paragraph_group_750",
    "contextual_para_group",
]
m_minilm = {r["strategy"]: r for r in DATA["chunking_by_model"]["all-MiniLM-L6-v2"]}
m_bge = {r["strategy"]: r for r in DATA["chunking_by_model"]["bge-small-en-v1.5"]}

x = np.arange(len(order))
w = 0.36

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15.5, 6.4), gridspec_kw={"width_ratios": [1.55, 1.0]})
fig.suptitle("Vespera Geothermal Corpus (36 Queries, Local CPU) — Chunking & Embedding Swap", fontsize=17, fontweight="bold", y=0.97, color=TEXT)

vals_mini = [m_minilm[k]["mrr10"] for k in order]
vals_bge = [m_bge[k]["mrr10"] for k in order]

b1 = ax1.bar(x - w/2, vals_mini, w, label="all-MiniLM-L6-v2 (22M)", color=SKY, edgecolor="none", alpha=0.9)
b2 = ax1.bar(x + w/2, vals_bge, w, label="bge-small-en-v1.5 (33M)", color=MINT, edgecolor="none", alpha=0.95)

for bar in list(b1) + list(b2):
    h = bar.get_height()
    ax1.text(bar.get_x() + bar.get_width()/2, h + 0.018, f"{h:.3f}", ha="center", va="bottom", fontsize=9.5, fontweight="bold", color=TEXT)

ax1.set_xticks(x)
ax1.set_xticklabels([labels_map[k] for k in order], fontsize=10.5)
ax1.set_ylim(0, 1.12)
ax1.set_ylabel("MRR@10 (higher is better)", fontsize=11.5, fontweight="bold")
ax1.set_title("Ranking Quality (MRR@10) by Strategy & Embedder", fontsize=13, fontweight="bold", pad=12)
ax1.grid(axis="y", color=GRID, linestyle="--", alpha=0.8)
ax1.set_axisbelow(True)
ax1.legend(loc="upper left", frameon=True, facecolor=BG, edgecolor=GRID, fontsize=10.5)

# Right subplot: Index Time vs MRR@10 scatter (bge-small-en-v1.5)
idx_times = [m_bge[k]["index_total_sec"] for k in order]
colors = [CORAL, CORAL, AMBER, "#F472B6", MINT, SKY]
for i, k in enumerate(order):
    ax2.scatter(idx_times[i], vals_bge[i], s=230, color=colors[i], edgecolor=TEXT, linewidth=1.4, zorder=4)
    dx = 0.04 if idx_times[i] < 1.35 else -0.05
    ha = "left" if idx_times[i] < 1.35 else "right"
    dy = 0.025 if k != "recursive_512_ov64" else -0.055
    short_lbl = labels_map[k].replace("\n", " ")
    ax2.annotate(short_lbl, (idx_times[i], vals_bge[i]), xytext=(idx_times[i] + dx, vals_bge[i] + dy),
                 fontsize=9.5, fontweight="bold", color=TEXT, ha=ha)

ax2.set_xlim(0.4, 1.82)
ax2.set_ylim(0.25, 1.08)
ax2.set_xlabel("Total Indexing Time on CPU (seconds, lower is faster)", fontsize=11, fontweight="bold")
ax2.set_ylabel("MRR@10 (bge-small-en-v1.5)", fontsize=11, fontweight="bold")
ax2.set_title("Quality vs. Indexing Cost (bge-small-en-v1.5)", fontsize=13, fontweight="bold", pad=12)
ax2.grid(True, color=GRID, linestyle="--", alpha=0.8)
ax2.set_axisbelow(True)

plt.tight_layout(rect=[0, 0, 1, 0.93])
fig.savefig(OUT / "chart_chunking_strategies.png", dpi=150, facecolor=BG)
plt.close(fig)

# --- Chart 2: Pipeline Ablation (Paragraph-Group -> Contextual -> BM25 Hybrid -> Cross-Encoder) ---
stages = DATA["pipeline_ablation"]
stage_names = ["1. Para-Group\nDense", "2. + Contextual\nHeaders", "3. + BM25\nHybrid (RRF)", "4. + Cross-Encoder\nReranker"]
overall_mrr = [s["mrr10"] for s in stages]
ctx_mrr = [s["by_category"]["context_stripped"]["mrr10"] for s in stages]
lats = [s["query_latency_ms"] for s in stages]

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15.5, 6.2), gridspec_kw={"width_ratios": [1.35, 1.0]})
fig.suptitle("Incremental Retrieval Ablation — Quality Gains vs. CPU Query Latency", fontsize=17, fontweight="bold", y=0.97, color=TEXT)

x2 = np.arange(len(stage_names))
w2 = 0.35
b1 = ax1.bar(x2 - w2/2, overall_mrr, w2, label="Overall MRR@10 (36 queries)", color=MINT)
b2 = ax1.bar(x2 + w2/2, ctx_mrr, w2, label="Context-Stripped Queries MRR@10 (12)", color=CORAL)

for bar in list(b1) + list(b2):
    h = bar.get_height()
    ax1.text(bar.get_x() + bar.get_width()/2, h + 0.012, f"{h:.3f}", ha="center", va="bottom", fontsize=10, fontweight="bold", color=TEXT)

ax1.set_xticks(x2)
ax1.set_xticklabels(stage_names, fontsize=10.5)
ax1.set_ylim(0.70, 1.05)
ax1.set_ylabel("MRR@10", fontsize=11.5, fontweight="bold")
ax1.set_title("MRR@10 Lift Across Pipeline Stages", fontsize=13, fontweight="bold", pad=12)
ax1.grid(axis="y", color=GRID, linestyle="--", alpha=0.8)
ax1.set_axisbelow(True)
ax1.legend(loc="lower right", frameon=True, facecolor=BG, edgecolor=GRID, fontsize=10.5)

# Latency log-scale bar chart
bar_colors = [SKY, SKY, MINT, CORAL]
bl = ax2.bar(x2, [max(v, 0.01) for v in lats], 0.52, color=bar_colors)
ax2.set_yscale("log")
ax2.set_ylim(0.005, 1200)
for bar, v in zip(bl, lats):
    ax2.text(bar.get_x() + bar.get_width()/2, max(v, 0.01) * 1.35, f"{v:.2f} ms" if v < 10 else f"{v:.1f} ms",
             ha="center", va="bottom", fontsize=10.5, fontweight="bold", color=TEXT)
ax2.set_xticks(x2)
ax2.set_xticklabels(stage_names, fontsize=10.5)
ax2.set_ylabel("Avg Query Latency (ms, log scale)", fontsize=11.5, fontweight="bold")
ax2.set_title("Per-Query Latency on Local CPU", fontsize=13, fontweight="bold", pad=12)
ax2.grid(axis="y", color=GRID, linestyle="--", alpha=0.8)
ax2.set_axisbelow(True)

plt.tight_layout(rect=[0, 0, 1, 0.93])
fig.savefig(OUT / "chart_pipeline_ablation.png", dpi=150, facecolor=BG)
plt.close(fig)
print("Saved both benchmark charts to outputs/")
