"""Generate 3 crisp dark-theme benchmark charts and 1 architecture diagram for Lesson 115."""
from __future__ import annotations

import json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
DATA = json.loads((ROOT / "data" / "benchmark_results.json").read_text(encoding="utf-8"))
CHARTS = ROOT / "charts"
DIAGS = ROOT / "diagrams"
CHARTS.mkdir(parents=True, exist_ok=True)
DIAGS.mkdir(parents=True, exist_ok=True)

BG = "#0B1120"
PANEL = "#111A2E"
BORDER = "#24334D"
WHITE = "#F8FAFC"
MUTED = "#94A3B8"
CYAN = "#38BDF8"
EMERALD = "#10B981"
AMBER = "#F59E0B"
ROSE = "#F43F5E"

plt.rcParams.update({
    "figure.facecolor": BG,
    "axes.facecolor": PANEL,
    "axes.edgecolor": BORDER,
    "axes.labelcolor": WHITE,
    "xtick.color": WHITE,
    "ytick.color": WHITE,
    "text.color": WHITE,
    "font.family": "DejaVu Sans",
    "axes.grid": True,
    "grid.color": "#1E293B",
    "grid.linestyle": "--",
    "grid.alpha": 0.6,
})

STRAT_KEYS = ["raw_uncompressed", "naive_head_tail", "generic_extractive_tfidf", "four_stage_fact_anchored"]
STRAT_LABELS = ["(A) Raw\nUncompressed", "(B) Naive\nHead/Tail", "(C) Generic\nTF-IDF", "(D) 4-Stage\nFact-Anchored"]
STRAT_COLORS = [ROSE, AMBER, CYAN, EMERALD]

# ---- Chart 1: Exp 1 — Tokens vs Critical Fact Retention & SNR ----
e1 = DATA["exp1_compression_and_retention"]
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 6.2), dpi=160)
fig.suptitle("Experiment 1: Token Volume vs Critical Fact Retention & Signal-to-Noise (30 Trajectories)",
             fontsize=16, fontweight="bold", color=WHITE, y=0.97)

toks = [e1[k]["avg_compressed_tokens"] for k in STRAT_KEYS]
bars1 = ax1.bar(STRAT_LABELS, toks, color=STRAT_COLORS, width=0.56, edgecolor=WHITE, linewidth=0.8)
ax1.axhline(4096, color=AMBER, linestyle="--", linewidth=1.8, label="Strict 4,096-Token Budget")
ax1.set_title("Average Context Tokens Sent to LLM", fontsize=13, fontweight="bold", pad=12)
ax1.set_ylabel("Tokens per Agent Trajectory", fontsize=11)
ax1.set_ylim(0, 7400)
ax1.legend(loc="upper right", facecolor=PANEL, edgecolor=BORDER, fontsize=10)
for b, k in zip(bars1, STRAT_KEYS):
    v = e1[k]["avg_compressed_tokens"]
    red = e1[k]["token_reduction_pct"]
    lbl = f"{v:,.0f} tok\n(-{red:.1f}%)" if red > 0 else f"{v:,.0f} tok\n(baseline)"
    ax1.text(b.get_x() + b.get_width()/2, v + 140, lbl, ha="center", va="bottom", fontsize=10, fontweight="bold")

x = np.arange(len(STRAT_KEYS))
w = 0.36
ret = [e1[k]["fact_retention_pct"] for k in STRAT_KEYS]
snr = [e1[k]["avg_snr_pct"] for k in STRAT_KEYS]
b_ret = ax2.bar(x - w/2, ret, width=w, color=EMERALD, label="Critical Fact Retention (%)", edgecolor=WHITE, linewidth=0.7)
b_snr = ax2.bar(x + w/2, snr, width=w, color=CYAN, label="Signal-to-Noise Ratio (%)", edgecolor=WHITE, linewidth=0.7)
ax2.set_xticks(x)
ax2.set_xticklabels(STRAT_LABELS)
ax2.set_ylim(0, 128)
ax2.set_title("Critical Fact Retention vs Context Signal-to-Noise", fontsize=13, fontweight="bold", pad=12)
ax2.set_ylabel("Percentage (%)", fontsize=11)
ax2.legend(loc="upper left", facecolor=PANEL, edgecolor=BORDER, fontsize=10)
for b in b_ret:
    v = b.get_height()
    ax2.text(b.get_x() + b.get_width()/2, v + 2.0, f"{v:.1f}%", ha="center", va="bottom", fontsize=9.5, fontweight="bold", color=EMERALD)
for b in b_snr:
    v = b.get_height()
    ax2.text(b.get_x() + b.get_width()/2, v + 2.0, f"{v:.1f}%", ha="center", va="bottom", fontsize=9.5, fontweight="bold", color=CYAN)

plt.tight_layout(rect=[0, 0, 1, 0.93])
fig.savefig(CHARTS / "exp1_tokens_vs_retention.png", facecolor=BG)
plt.close(fig)

# ---- Chart 2: Exp 2 — 4-Stage Token Funnel & Strict 4,096 Budget Fit ----
e2 = DATA["exp2_distractors_and_budget"]
funnel = DATA["stage_funnel_avg_tokens"]
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 6.2), dpi=160)
fig.suptitle("Experiment 2: 4-Stage Compression Funnel, Distractor Elimination & Strict 4,096-Token Budget Fit",
             fontsize=15.5, fontweight="bold", color=WHITE, y=0.97)

f_labels = ["Raw\nTool Outputs", "Stage 1\nSchema Proj.", "Stage 2\nDedup Fold", "Stage 3\nTF-IDF Salience", "Stage 4\nFact Anchors"]
f_vals = [
    funnel["raw"], funnel["stage1_schema_proj"], funnel["stage2_dedup_fold"],
    funnel["stage3_tfidf_salience"], funnel["stage4_fact_anchored"],
]
f_cols = [ROSE, AMBER, "#38BDF8", "#818CF8", EMERALD]
bars_f = ax1.bar(f_labels, f_vals, color=f_cols, width=0.58, edgecolor=WHITE, linewidth=0.8)
ax1.axhline(4096, color=AMBER, linestyle="--", linewidth=1.6, label="4,096 Budget Ceiling")
ax1.set_title("Stage-by-Stage Token Funnel (Avg Tokens / Trajectory)", fontsize=12.5, fontweight="bold", pad=12)
ax1.set_ylabel("Tokens", fontsize=11)
ax1.set_ylim(0, 7400)
ax1.legend(loc="upper right", facecolor=PANEL, edgecolor=BORDER, fontsize=10)
raw_v = f_vals[0]
for b, v in zip(bars_f, f_vals):
    pct = (raw_v - v) / raw_v * 100.0
    lbl = f"{v:,.0f}\n(-{pct:.1f}%)" if pct > 0.1 else f"{v:,.0f}\n(100%)"
    ax1.text(b.get_x() + b.get_width()/2, v + 140, lbl, ha="center", va="bottom", fontsize=9.5, fontweight="bold")

x = np.arange(len(STRAT_KEYS))
w = 0.36
dist_e = [e2[k]["distractor_elimination_pct"] for k in STRAT_KEYS]
intact = [e2[k]["budget_fit_intact_pct"] for k in STRAT_KEYS]
b1 = ax2.bar(x - w/2, dist_e, width=w, color=CYAN, label="Distractor Elimination (%)", edgecolor=WHITE, linewidth=0.7)
b2 = ax2.bar(x + w/2, intact, width=w, color=EMERALD, label="<=4,096 Budget & 100% Facts Intact (%)", edgecolor=WHITE, linewidth=0.7)
ax2.set_xticks(x)
ax2.set_xticklabels(STRAT_LABELS)
ax2.set_ylim(0, 120)
ax2.set_title("Noise Removal & Lossless Budget Fit (30 Trajectories)", fontsize=12.5, fontweight="bold", pad=12)
ax2.set_ylabel("Percentage (%)", fontsize=11)
ax2.legend(loc="upper left", facecolor=PANEL, edgecolor=BORDER, fontsize=9.5)
for b in b1:
    v = b.get_height()
    ax2.text(b.get_x() + b.get_width()/2, v + 2.0, f"{v:.0f}%", ha="center", va="bottom", fontsize=9.5, fontweight="bold", color=CYAN)
for b in b2:
    v = b.get_height()
    ax2.text(b.get_x() + b.get_width()/2, v + 2.0, f"{v:.0f}%", ha="center", va="bottom", fontsize=9.5, fontweight="bold", color=EMERALD)

plt.tight_layout(rect=[0, 0, 1, 0.93])
fig.savefig(CHARTS / "exp2_stage_funnel_and_budget.png", facecolor=BG)
plt.close(fig)

# ---- Chart 3: Exp 3 — Local CPU Latency & 10k Runs/Day Cost Projection ----
e3_lat = DATA["exp3_latency_ms"]
e3_cost = DATA["exp3_cost_projection_10k_runs_day"]
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 6.2), dpi=160)
fig.suptitle("Experiment 3: Local CPU Pipeline Latency (150 Runs) & 10,000 Runs/Day Token Cost Projection",
             fontsize=15.5, fontweight="bold", color=WHITE, y=0.97)

x = np.arange(len(STRAT_KEYS))
w = 0.36
p50 = [e3_lat[k]["p50_ms"] for k in STRAT_KEYS]
p95 = [e3_lat[k]["p95_ms"] for k in STRAT_KEYS]
bp50 = ax1.bar(x - w/2, p50, width=w, color=CYAN, label="p50 Latency (ms)", edgecolor=WHITE, linewidth=0.7)
bp95 = ax1.bar(x + w/2, p95, width=w, color=AMBER, label="p95 Latency (ms)", edgecolor=WHITE, linewidth=0.7)
ax1.set_xticks(x)
ax1.set_xticklabels(STRAT_LABELS)
ax1.set_ylim(0, max(p95) * 1.32)
ax1.set_title("Local CPU Compression Latency (ms / Trajectory)", fontsize=12.5, fontweight="bold", pad=12)
ax1.set_ylabel("Milliseconds (ms)", fontsize=11)
ax1.legend(loc="upper right", facecolor=PANEL, edgecolor=BORDER, fontsize=10)
for b in bp50:
    v = b.get_height()
    ax1.text(b.get_x() + b.get_width()/2, v + 0.18, f"{v:.2f}", ha="center", va="bottom", fontsize=9.5, fontweight="bold", color=CYAN)
for b in bp95:
    v = b.get_height()
    ax1.text(b.get_x() + b.get_width()/2, v + 0.18, f"{v:.2f}", ha="center", va="bottom", fontsize=9.5, fontweight="bold", color=AMBER)

cost_labels = ["Raw Uncompressed\n(63.4M tok/day)", "4-Stage Fact-Anchored\n(4.1M tok/day)"]
monthly_vals = [e3_cost["daily_raw_cost_usd"] * 30, e3_cost["daily_compressed_cost_usd"] * 30]
bars_c = ax2.bar(cost_labels, monthly_vals, color=[ROSE, EMERALD], width=0.48, edgecolor=WHITE, linewidth=0.9)
ax2.set_title("Projected Monthly Input Token Cost (10k Runs/Day @ $3/1M)", fontsize=12.5, fontweight="bold", pad=12)
ax2.set_ylabel("Monthly Cost (USD)", fontsize=11)
ax2.set_ylim(0, max(monthly_vals) * 1.28)
for b, v in zip(bars_c, monthly_vals):
    ax2.text(b.get_x() + b.get_width()/2, v + 180, "$" + f"{v:,.2f}/mo", ha="center", va="bottom", fontsize=11.5, fontweight="bold")
ax2.annotate(
    "Saves $" + f"{e3_cost['monthly_savings_usd']:,.2f}/mo\n($" + f"{e3_cost['annual_savings_usd']:,.2f}/yr)",
    xy=(1, monthly_vals[1] + 500), xytext=(0.48, max(monthly_vals) * 0.72),
    fontsize=11, fontweight="bold", color=EMERALD,
    bbox=dict(boxstyle="round,pad=0.5", facecolor="#0F2925", edgecolor=EMERALD, linewidth=1.5),
    arrowprops=dict(arrowstyle="->", color=EMERALD, lw=2.0),
)

plt.tight_layout(rect=[0, 0, 1, 0.93])
fig.savefig(CHARTS / "exp3_latency_and_cost.png", facecolor=BG)
plt.close(fig)

# ---- Architecture Diagram: 1920x1080 dark-theme 4-Stage Pipeline ----
W, H = 1920, 1080
img = Image.new("RGB", (W, H), (11, 17, 32))
d = ImageDraw.Draw(img)

FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_R = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_M = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
f_h1 = ImageFont.truetype(FONT_B, 42)
f_sub = ImageFont.truetype(FONT_R, 24)
f_box_t = ImageFont.truetype(FONT_B, 24)
f_box_b = ImageFont.truetype(FONT_R, 19)
f_mono = ImageFont.truetype(FONT_M, 20)

d.rectangle([0, 0, 640, 8], fill=(56, 189, 248))
d.rectangle([640, 0, 1280, 8], fill=(16, 185, 129))
d.rectangle([1280, 0, 1920, 8], fill=(245, 158, 11))

d.text((64, 42), "Structured 4-Stage Fact-Anchored Context Compression Boundary", fill=(248, 250, 252), font=f_h1)
d.text((64, 98), "Silveroak Industrial Supply  |  Intercepts Verbose Enterprise Tool Outputs Before LLM Context Injection (100% Local CPU)", fill=(148, 163, 184), font=f_sub)

d.rounded_rectangle([54, 164, 440, 910], radius=18, fill=(24, 20, 38), outline=(244, 63, 94), width=3)
d.text((80, 184), "RAW TOOL OUTPUTS", fill=(244, 63, 94), font=f_box_t)
d.text((80, 218), "Avg 6,338 tokens | 5.7% SNR", fill=(226, 232, 240), font=f_mono)

tools = [
    ("1. Verbose ERP JSON", "40+ keys: _links, etag, audit_trail,\nwarehouse_geo_cache, null fields"),
    ("2. 28-Col SQL Dump", "28 rows x 28 cols: 22 ETL/hash\nmetadata cols + 26 distractor rows"),
    ("3. Ticket Thread", "6 turns quoting full prior thread,\nlegal footers & auto-responder pings"),
    ("4. Policy Handbook", "13 clauses: 12 unrelated policies\nburying 1 active governance rule"),
]
ty = 270
for title, desc in tools:
    d.rounded_rectangle([76, ty, 418, ty + 138], radius=12, fill=(17, 26, 46), outline=(56, 72, 102), width=2)
    d.text((94, ty + 16), title, fill=(248, 250, 252), font=f_box_t)
    d.text((94, ty + 54), desc, fill=(148, 163, 184), font=f_box_b)
    ty += 156

d.rounded_rectangle([490, 164, 1410, 910], radius=18, fill=(14, 24, 44), outline=(56, 189, 248), width=3)
d.text((520, 184), "4-STAGE COMPRESSION ENGINE (Python + SQLite + TF-IDF)", fill=(56, 189, 248), font=f_box_t)
d.text((520, 218), "p50 Latency: 5.35 ms  |  Zero Paid APIs  |  100% Deterministic", fill=(16, 185, 129), font=f_mono)

stages = [
    ("STAGE 1: Schema & Field Projection", "Drops 21 ERP metadata keys, 22 SQL ETL columns & legal footers", "6,338 -> 1,653 tok (-73.9%)", (245, 158, 11)),
    ("STAGE 2: Near-Duplicate Folding", "3-gram shingle Jaccard folding collapses quoted ticket reply chains", "1,653 -> 1,340 tok (-78.9%)", (56, 189, 248)),
    ("STAGE 3: Query-Conditioned Salience", "scikit-learn TF-IDF cosine + entity join prunes 26 SQL rows & 12 policies", "1,340 -> 323 tok (-94.9%)", (129, 140, 248)),
    ("STAGE 4: Lossless Fact-Anchor Pinning", "Extracts & pins IDs, $ amounts, %, dates, policy codes + SHA-256 hash", "323 -> 407 tok (-93.6%, 100% Ret.)", (16, 185, 129)),
]
sy = 270
for st_title, st_desc, st_stat, st_col in stages:
    d.rounded_rectangle([518, sy, 1382, sy + 138], radius=12, fill=(17, 26, 46), outline=st_col, width=3)
    d.text((540, sy + 16), st_title, fill=st_col, font=f_box_t)
    d.text((540, sy + 54), st_desc, fill=(226, 232, 240), font=f_box_b)
    d.rounded_rectangle([540, sy + 88, 1020, sy + 124], radius=8, fill=(11, 17, 32), outline=st_col, width=1)
    d.text((554, sy + 95), st_stat, fill=st_col, font=f_mono)
    sy += 156

d.rounded_rectangle([1460, 164, 1866, 910], radius=18, fill=(13, 35, 34), outline=(16, 185, 129), width=3)
d.text((1486, 184), "VERIFIED LLM CONTEXT", fill=(16, 185, 129), font=f_box_t)
d.text((1486, 218), "Avg 407 tokens | 88.4% SNR", fill=(248, 250, 252), font=f_mono)

out_cards = [
    ("[FACT ANCHORS]", "SHA-256 verified IDs, $ amounts,\nexception & policy codes, dates", (16, 185, 129)),
    ("100.0% Fact Retention", "270 / 270 ground-truth facts\nintact across all 30 trajectories", (56, 189, 248)),
    ("30/30 Fit <=4,096", "100% pass strict token budget\nwith 100% distractor removal", (245, 158, 11)),
    ("$64,937/yr Saved", "At 10k runs/day ($3/1M input)\n59.3M fewer tokens every day", (16, 185, 129)),
]
oy = 270
for ot, od, oc in out_cards:
    d.rounded_rectangle([1482, oy, 1844, oy + 138], radius=12, fill=(17, 26, 46), outline=oc, width=2)
    d.text((1500, oy + 16), ot, fill=oc, font=f_box_t)
    d.text((1500, oy + 54), od, fill=(226, 232, 240), font=f_box_b)
    oy += 156

for ay in [340, 500, 660, 820]:
    d.line([(440, ay), (488, ay)], fill=(56, 189, 248), width=4)
    d.polygon([(488, ay), (476, ay - 8), (476, ay + 8)], fill=(56, 189, 248))
    d.line([(1410, ay), (1458, ay)], fill=(16, 185, 129), width=4)
    d.polygon([(1458, ay), (1446, ay - 8), (1446, ay + 8)], fill=(16, 185, 129))

d.text((64, 954), "Lesson 115  |  Data for AI  |  github.com/aniket-work/data-for-ai  |  SQLite Audit + scikit-learn TF-IDF", fill=(148, 163, 184), font=f_sub)
img.save(DIAGS / "context_compression_pipeline.png", "PNG")
print("Generated 3 charts + 1 architecture diagram successfully.")
