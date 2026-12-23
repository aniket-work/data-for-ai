"""Generate 3 benchmark charts and 1 architecture diagram for Lesson 113."""
from __future__ import annotations

import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = BASE_DIR / "data" / "benchmark_results.json"
CHARTS_DIR = BASE_DIR / "charts"
DIAG_DIR = BASE_DIR / "diagrams"
CHARTS_DIR.mkdir(parents=True, exist_ok=True)
DIAG_DIR.mkdir(parents=True, exist_ok=True)

BG = "#0B1120"
PANEL = "#11192E"
BORDER = "#253456"
TEXT = "#E2E8F0"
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
    "ytick.color": TEXT,
    "text.color": TEXT,
    "font.family": "DejaVu Sans",
    "grid.color": "#1E293B",
})

R = json.loads(DATA_PATH.read_text(encoding="utf-8"))


def chart_exp1() -> None:
    by_d = R["exp1"]["by_depth"]
    depths = [int(k) for k in sorted(by_d.keys())]
    x = np.arange(len(depths))
    llm = [by_d[str(d)]["llm_accuracy_pct"] for d in depths]
    kg = [by_d[str(d)]["kg_accuracy_pct"] for d in depths]
    hyb = [by_d[str(d)]["hybrid_accuracy_pct"] for d in depths]

    fig, ax = plt.subplots(figsize=(12.8, 6.8), dpi=150)
    ax.plot(x, kg, marker="o", linewidth=3.4, markersize=9, color=CYAN, label="Pure Deterministic KG (100.0% overall)")
    ax.plot(x, hyb, marker="s", linestyle="--", linewidth=2.6, markersize=7, color=EMERALD, label="Hybrid Neuro-Symbolic (100.0% overall)")
    ax.plot(x, llm, marker="D", linewidth=3.4, markersize=9, color=ROSE, label=f"Flat-Context LLM Baseline ({R['exp1']['overall_accuracy_pct']['llm_baseline']}% overall)")

    ax.fill_between(x, llm, kg, color=ROSE, alpha=0.10)
    for i, (lv, kv) in enumerate(zip(llm, kg)):
        ax.annotate(f"{lv:.0f}%", (x[i], lv), textcoords="offset points", xytext=(0, -20 if lv > 18 else 12),
                    ha="center", fontsize=11, fontweight="bold", color=ROSE)
        ax.annotate(f"{kv:.0f}%", (x[i], kv), textcoords="offset points", xytext=(0, 10),
                    ha="center", fontsize=11, fontweight="bold", color=EMERALD)

    ax.set_xticks(x)
    ax.set_xticklabels([f"{d}-Hop\n(n=10)" for d in depths], fontsize=11, fontweight="bold")
    ax.set_ylim(-5, 118)
    ax.set_ylabel("Exact Multi-Hop Answer Accuracy (%)", fontsize=12, fontweight="bold")
    ax.set_title("Experiment 1: Multi-Hop Accuracy by Traversal Depth (60 Queries, 3,500-Node Graph)", fontsize=15, fontweight="bold", pad=16, color="#F8FAFC")
    ax.grid(axis="y", linestyle="--", alpha=0.6)
    ax.legend(loc="lower left", frameon=True, facecolor=BG, edgecolor=BORDER, fontsize=11)
    fig.text(0.5, 0.015, "Ardenvale Global Holdings Supply-Chain & Ownership Risk Graph  |  Flat-Context LLM = transparent local serialized-triples simulation",
             ha="center", fontsize=9.5, color=MUTED)
    plt.tight_layout(rect=[0, 0.04, 1, 1])
    fig.savefig(CHARTS_DIR / "exp1_multihop_accuracy.png", dpi=150, facecolor=BG)
    plt.close(fig)


def chart_exp2() -> None:
    e2 = R["exp2"]
    metrics = ["Hallucinated\nEdges (%)\n(Lower is better)", "Cycle & Cascade\nRecall (%)\n(Higher is better)", "Proof-Certificate\nCoverage (%)\n(Higher is better)"]
    llm_v = [e2["hallucination_rate_pct"]["llm_baseline"], e2["cycle_cascade_recall_pct"]["llm_baseline"], e2["proof_certificate_coverage_pct"]["llm_baseline"]]
    kg_v = [e2["hallucination_rate_pct"]["deterministic_kg"], e2["cycle_cascade_recall_pct"]["deterministic_kg"], e2["proof_certificate_coverage_pct"]["deterministic_kg"]]
    hyb_v = [e2["hallucination_rate_pct"]["hybrid_neuro_symbolic"], e2["cycle_cascade_recall_pct"]["hybrid_neuro_symbolic"], e2["proof_certificate_coverage_pct"]["hybrid_neuro_symbolic"]]

    x = np.arange(len(metrics))
    w = 0.25
    fig, ax = plt.subplots(figsize=(12.8, 6.8), dpi=150)
    b1 = ax.bar(x - w, llm_v, width=w, color=ROSE, label="Flat-Context LLM Baseline")
    b2 = ax.bar(x, kg_v, width=w, color=CYAN, label="Pure Deterministic KG")
    b3 = ax.bar(x + w, hyb_v, width=w, color=EMERALD, label="Hybrid Neuro-Symbolic")

    for bars, col in [(b1, ROSE), (b2, CYAN), (b3, EMERALD)]:
        for bar in bars:
            h = bar.get_height()
            ax.annotate(f"{h:.1f}%", (bar.get_x() + bar.get_width() / 2, h),
                        xytext=(0, 6), textcoords="offset points", ha="center", fontsize=11, fontweight="bold", color=col)

    ax.set_xticks(x)
    ax.set_xticklabels(metrics, fontsize=11.5, fontweight="bold")
    ax.set_ylim(0, 118)
    ax.set_ylabel("Percentage (%)", fontsize=12, fontweight="bold")
    ax.set_title("Experiment 2: Hallucinated Edges, Cycle/Cascade Recall & Verifiable Proof Coverage", fontsize=15, fontweight="bold", pad=16, color="#F8FAFC")
    ax.grid(axis="y", linestyle="--", alpha=0.6)
    ax.legend(loc="upper center", ncol=3, frameon=True, facecolor=BG, edgecolor=BORDER, fontsize=11)
    fig.text(0.5, 0.015, f"60 Multi-Hop Queries ({e2['cycle_cascade_recall_pct']['total_positive_cases']} Positive Cycle/Cascade Cases)  |  0.0% Hallucination & 100.0% SHA-256 Proofs for KG & Hybrid",
             ha="center", fontsize=9.5, color=MUTED)
    plt.tight_layout(rect=[0, 0.04, 1, 1])
    fig.savefig(CHARTS_DIR / "exp2_hallucination_proofs.png", dpi=150, facecolor=BG)
    plt.close(fig)


def chart_exp3() -> None:
    e3 = R["exp3"]
    systems = ["Flat-Context\nLLM Baseline", "Pure\nDeterministic KG", "Hybrid\nNeuro-Symbolic"]
    det = [e3["repeat_run_determinism_pct"]["llm_baseline"], e3["repeat_run_determinism_pct"]["deterministic_kg"], e3["repeat_run_determinism_pct"]["hybrid_neuro_symbolic"]]
    p50 = [e3["latency_ms"]["llm_baseline"]["p50"], e3["latency_ms"]["deterministic_kg"]["p50"], e3["latency_ms"]["hybrid_neuro_symbolic"]["p50"]]
    p95 = [e3["latency_ms"]["llm_baseline"]["p95"], e3["latency_ms"]["deterministic_kg"]["p95"], e3["latency_ms"]["hybrid_neuro_symbolic"]["p95"]]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.8, 6.4), dpi=150)
    cols = [ROSE, CYAN, EMERALD]
    bars = ax1.bar(systems, det, color=cols, width=0.52)
    for b, c in zip(bars, cols):
        h = b.get_height()
        ax1.annotate(f"{h:.1f}%", (b.get_x() + b.get_width() / 2, h), xytext=(0, 6), textcoords="offset points",
                     ha="center", fontsize=12, fontweight="bold", color=c)
    ax1.set_ylim(0, 118)
    ax1.set_ylabel("5x Repeat-Run Exact Consistency (%)", fontsize=11, fontweight="bold")
    ax1.set_title("5x Repeat-Run Determinism", fontsize=13.5, fontweight="bold", color="#F8FAFC")
    ax1.grid(axis="y", linestyle="--", alpha=0.6)

    x = np.arange(len(systems))
    w = 0.34
    b50 = ax2.bar(x - w / 2, p50, width=w, color=CYAN, label="p50 Latency (ms)")
    b95 = ax2.bar(x + w / 2, p95, width=w, color=AMBER, label="p95 Latency (ms)")
    for bars_g, c in [(b50, CYAN), (b95, AMBER)]:
        for b in bars_g:
            h = b.get_height()
            ax2.annotate(f"{h:.2f} ms" if h < 1 else f"{h:.1f} ms", (b.get_x() + b.get_width() / 2, h),
                         xytext=(0, 6), textcoords="offset points", ha="center", fontsize=10, fontweight="bold", color=c)
    ax2.set_xticks(x)
    ax2.set_xticklabels(systems, fontsize=10.5)
    ax2.set_ylim(0, max(p95) * 1.25)
    ax2.set_ylabel("Query Latency (ms, Local CPU)", fontsize=11, fontweight="bold")
    ax2.set_title("Local CPU Traversal Latency (p50 & p95)", fontsize=13.5, fontweight="bold", color="#F8FAFC")
    ax2.grid(axis="y", linestyle="--", alpha=0.6)
    ax2.legend(loc="upper right", frameon=True, facecolor=BG, edgecolor=BORDER, fontsize=10)

    fig.suptitle("Experiment 3: Repeat-Run Determinism & Local CPU Traversal Latency (300 Total Executions)", fontsize=15, fontweight="bold", color="#F8FAFC", y=0.98)
    fig.text(0.5, 0.015, "60 Queries x 5 Runs = 300 Executions on Local CPU  |  Sub-millisecond NetworkX Traversal vs Serialized Context Overhead",
             ha="center", fontsize=9.5, color=MUTED)
    plt.tight_layout(rect=[0, 0.04, 1, 0.93])
    fig.savefig(CHARTS_DIR / "exp3_determinism_latency.png", dpi=150, facecolor=BG)
    plt.close(fig)


def diagram_architecture() -> None:
    fig, ax = plt.subplots(figsize=(14.4, 7.6), dpi=150)
    ax.set_xlim(0, 14.4)
    ax.set_ylim(0, 7.6)
    ax.axis("off")

    ax.text(7.2, 7.15, "Hybrid Neuro-Symbolic Architecture: Fluent Language + Mathematical Proof",
            ha="center", va="center", fontsize=17, fontweight="bold", color="#F8FAFC")
    ax.text(7.2, 6.72, "Why Enterprise Agents Separate Natural-Language Parsing from Formal Graph Execution",
            ha="center", va="center", fontsize=11.5, color=MUTED)

    def box(x, y, w, h, title, body, edge_c, fill_c=PANEL):
        rect = patches.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.14,rounding_size=0.18",
                                      linewidth=2.4, edgecolor=edge_c, facecolor=fill_c)
        ax.add_patch(rect)
        ax.text(x + w / 2, y + h - 0.36, title, ha="center", va="center", fontsize=12, fontweight="bold", color=edge_c)
        ax.text(x + w / 2, y + h / 2 - 0.18, body, ha="center", va="center", fontsize=10, color=TEXT, linespacing=1.35)

    # Top Lane: Flat-Context LLM Failure Mode
    ax.text(0.45, 6.08, "PATH A  |  FLAT-CONTEXT SERIALIZED-TRIPLES LLM (PROBABILISTIC)", fontsize=10.5, fontweight="bold", color=ROSE)
    box(0.45, 4.45, 3.0, 1.35, "1. User Question", "Natural-language\nmulti-hop risk query\n(1 to 6 hops)", MUTED)
    box(4.25, 4.45, 4.1, 1.35, "2. Serialized Text Triples", "Top-K triples stuffed into prompt\nIntermediate hops truncated\nNo formal cycle or product math", ROSE, "#23121E")
    box(9.15, 4.45, 4.8, 1.35, f"3. Probabilistic Answer ({R['exp1']['overall_accuracy_pct']['llm_baseline']}% Acc)", f"{R['exp2']['hallucination_rate_pct']['llm_baseline']}% hallucinated shortcut edges\n0.0% proof certificates\n{R['exp3']['repeat_run_determinism_pct']['llm_baseline']}% 5x repeat-run determinism", ROSE, "#23121E")

    for (x1, x2) in [(3.58, 4.12), (8.48, 9.02)]:
        ax.annotate("", xy=(x2, 5.12), xytext=(x1, 5.12), arrowprops=dict(arrowstyle="->", lw=2.5, color=ROSE))

    # Bottom Lane: Hybrid Neuro-Symbolic Architecture
    ax.text(0.45, 3.62, "PATH C  |  HYBRID NEURO-SYMBOLIC ENGINE (100% DETERMINISTIC + VERIFIABLE)", fontsize=10.5, fontweight="bold", color=EMERALD)
    box(0.45, 1.55, 2.75, 1.80, "1. NL Intent Parser", "Extracts typed intent:\n• Reasoning family\n• Source & target IDs\n• Hop bound & threshold", CYAN)
    box(3.85, 1.55, 3.35, 1.80, "2. Deterministic KG Engine", f"NetworkX + SQLite Graph\n({R['graph_stats']['nodes']:,} nodes, {R['graph_stats']['edges']:,} edges)\n• Exact BFS / Bounded DFS\n• Multiplicative UBO & Cycles", EMERALD, "#0D2421")
    box(7.85, 1.55, 2.80, 1.80, "3. Proof Certificate", "Edge-by-edge verified paths\nZero invented edges\nSHA-256 audit digest\nSub-millisecond CPU", AMBER, "#241D0F")
    box(11.30, 1.55, 2.65, 1.80, "4. Grounded Answer", "Fluent executive summary\nciting ONLY verified edges\n100.0% accuracy & 100.0%\nrepeat-run determinism", EMERALD, "#0D2421")

    for (x1, x2) in [(3.32, 3.74), (7.32, 7.74), (10.77, 11.19)]:
        ax.annotate("", xy=(x2, 2.45), xytext=(x1, 2.45), arrowprops=dict(arrowstyle="->", lw=2.8, color=EMERALD))

    # Bottom Summary Banner
    banner = patches.FancyBboxPatch((0.45, 0.35), 13.5, 0.78, boxstyle="round,pad=0.1,rounding_size=0.14",
                                    linewidth=1.8, edgecolor=CYAN, facecolor="#0E1D34")
    ax.add_patch(banner)
    ax.text(7.2, 0.74, "Rule of Thumb: Let language models parse human intent and explain verified results —\nNEVER let them approximate multi-hop graph traversal.",
            ha="center", va="center", fontsize=10.8, fontweight="bold", color="#F8FAFC", linespacing=1.35)

    plt.tight_layout()
    fig.savefig(DIAG_DIR / "neuro_symbolic_architecture.png", dpi=150, facecolor=BG)
    plt.close(fig)


if __name__ == "__main__":
    chart_exp1()
    chart_exp2()
    chart_exp3()
    diagram_architecture()
    print("Generated 3 charts and 1 architecture diagram.")
