"""Generate crisp 1920x1080 dark-mode benchmark charts for Lesson 77."""
import json
from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np

BASE = Path(__file__).resolve().parent.parent
OUT = BASE / "outputs"

BG = "#0B1120"
CARD = "#131C31"
BORDER = "#263554"
WHITE = "#F8FAFC"
MUTED = "#94A3B8"
EMERALD = "#10B981"
VIOLET = "#A855F7"
AMBER = "#F59E0B"
SLATE_BAR = "#475569"

plt.rcParams.update({
    "figure.facecolor": BG,
    "axes.facecolor": CARD,
    "axes.edgecolor": BORDER,
    "axes.labelcolor": WHITE,
    "xtick.color": WHITE,
    "ytick.color": WHITE,
    "text.color": WHITE,
    "font.family": "DejaVu Sans",
})

# Chart 1: Whisper CPU Benchmark (Latency & Speedup + WER)
wb = json.loads((OUT / "whisper_benchmark.json").read_text(encoding="utf-8"))
rows = wb["results"]
labels = [
    "openai-whisper\n(fp32, beam=5)",
    "faster-whisper\n(float32, beam=5)",
    "faster-whisper\n(int8, beam=5)",
    "faster-whisper\n(int8 + VAD, beam=5)",
]
times = [r["total_transcribe_sec"] for r in rows]
speedups = [r["speedup_vs_openai"] for r in rows]
wers = [r["wer_pct"] for r in rows]
colors = [SLATE_BAR, VIOLET, EMERALD, "#34D399"]

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(19.2, 10.8), dpi=100)
fig.subplots_adjust(left=0.07, right=0.95, top=0.80, bottom=0.14, wspace=0.22)
fig.suptitle(
    "Local CPU Transcription Benchmark · Cascadia Soundworks (153.7s Audio, base.en, 4 Threads)",
    fontsize=25, fontweight="bold", color=WHITE, y=0.93,
)
fig.text(
    0.5, 0.875,
    "CTranslate2 int8 + VAD delivers 5.11x speedup over openai-whisper with identical 4.45% Word Error Rate (WER)",
    ha="center", fontsize=17, color=EMERALD,
)

x = np.arange(len(labels))
bars1 = ax1.bar(x, times, color=colors, width=0.56, edgecolor=WHITE, linewidth=0.8)
ax1.set_title("Total CPU Transcription Time (seconds · lower is better)", fontsize=18, fontweight="bold", pad=16)
ax1.set_xticks(x)
ax1.set_xticklabels(labels, fontsize=13)
ax1.set_ylabel("Wall-Clock Seconds", fontsize=15)
ax1.set_ylim(0, max(times) * 1.24)
ax1.grid(axis="y", color=BORDER, linestyle="--", alpha=0.6)
for b, t, sp in zip(bars1, times, speedups):
    ax1.text(
        b.get_x() + b.get_width() / 2, t + 0.65,
        f"{t:.2f}s\n({sp:.2f}x)", ha="center", va="bottom",
        fontsize=14, fontweight="bold", color=WHITE,
    )

bars2 = ax2.bar(x, wers, color=colors, width=0.56, edgecolor=WHITE, linewidth=0.8)
ax2.set_title("Word Error Rate vs Ground Truth (% · lower is better)", fontsize=18, fontweight="bold", pad=16)
ax2.set_xticks(x)
ax2.set_xticklabels(labels, fontsize=13)
ax2.set_ylabel("WER (%)", fontsize=15)
ax2.set_ylim(0, 8.0)
ax2.grid(axis="y", color=BORDER, linestyle="--", alpha=0.6)
for b, w in zip(bars2, wers):
    ax2.text(
        b.get_x() + b.get_width() / 2, w + 0.2,
        f"{w:.2f}%", ha="center", va="bottom",
        fontsize=15, fontweight="bold", color=WHITE,
    )

fig.text(0.07, 0.04, "Data for AI · Lesson 77 · 100% Local CPU Benchmark (Zero Cloud Fees)", fontsize=13, color=MUTED)
plt.savefig(OUT / "chart_whisper_benchmark.png", dpi=100, facecolor=BG)
plt.close(fig)

# Chart 2: Diarization Accuracy + Word-Level Precision + hearsay Caption-First vs Fallback
diar = json.loads((OUT / "diarization_alignment.json").read_text(encoding="utf-8"))
hs = json.loads((OUT / "hearsay_benchmark.json").read_text(encoding="utf-8"))

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(19.2, 10.8), dpi=100)
fig.subplots_adjust(left=0.07, right=0.95, top=0.80, bottom=0.14, wspace=0.24)
fig.suptitle(
    "Word-Level Alignment, Open-License Diarization & hearsay Ingest Speed",
    fontsize=25, fontweight="bold", color=WHITE, y=0.93,
)
fig.text(
    0.5, 0.875,
    "91.7%-100% local speaker attribution (0.0%-1.2% DER) and 9,483x faster caption-first Markdown via hearsay",
    ha="center", fontsize=17, color=VIOLET,
)

rec_names = ["Podcast Ep 14\n(2 speakers)", "Design Review\n(3 speakers)", "Lecture Video\n(1 speaker)"]
spk_accs = [r["speaker_turn_accuracy_pct"] for r in diar["records"]]
dur_accs = [r["speaker_duration_accuracy_pct"] for r in diar["records"]]
x1 = np.arange(len(rec_names))
w = 0.34
b1 = ax1.bar(x1 - w / 2, spk_accs, width=w, color=EMERALD, label="Turn Attribution Accuracy (%)")
b2 = ax1.bar(x1 + w / 2, dur_accs, width=w, color=VIOLET, label="Duration Accuracy (100 - DER %)")
ax1.set_title("Open-License Local Diarization (MFCC + Pitch Ward Clustering)", fontsize=17, fontweight="bold", pad=16)
ax1.set_xticks(x1)
ax1.set_xticklabels(rec_names, fontsize=13)
ax1.set_ylabel("Accuracy (%)", fontsize=15)
ax1.set_ylim(0, 118)
ax1.legend(loc="lower right", facecolor=BG, edgecolor=BORDER, fontsize=13)
ax1.grid(axis="y", color=BORDER, linestyle="--", alpha=0.6)
for bar in list(b1) + list(b2):
    val = bar.get_height()
    ax1.text(bar.get_x() + bar.get_width() / 2, val + 1.8, f"{val:.1f}%", ha="center", fontsize=13, fontweight="bold")

# Panel 2: hearsay caption-first vs local transcription fallback (log scale ms)
modes = ["Caption-First\n(existing .vtt -> MD)", "hearsay CLI Fallback\n(local Whisper base)"]
ms_vals = [hs["caption_first_ms"], hs["hearsay_cli_fallback_sec"] * 1000.0]
bars_h = ax2.bar([0, 1], ms_vals, width=0.48, color=[EMERALD, VIOLET], edgecolor=WHITE, linewidth=0.8)
ax2.set_yscale("log")
ax2.set_title("hearsay Ingest Latency on 34.5s Lecture MP4 (ms · log scale)", fontsize=17, fontweight="bold", pad=16)
ax2.set_xticks([0, 1])
ax2.set_xticklabels(modes, fontsize=14)
ax2.set_ylabel("Latency (milliseconds, log scale)", fontsize=15)
ax2.set_ylim(0.1, 15000)
ax2.grid(axis="y", color=BORDER, linestyle="--", alpha=0.6)
ax2.text(0, ms_vals[0] * 1.45, f"{ms_vals[0]:.2f} ms\n(9,483x faster)", ha="center", fontsize=15, fontweight="bold", color=EMERALD)
ax2.text(1, ms_vals[1] * 1.35, f"{hs['hearsay_cli_fallback_sec']:.2f} s\n(2,845 ms)", ha="center", fontsize=15, fontweight="bold", color=WHITE)

fig.text(0.07, 0.04, "Data for AI · Lesson 77 · Cascadia Soundworks Local Audio/Video Pipeline", fontsize=13, color=MUTED)
plt.savefig(OUT / "chart_diarization_hearsay.png", dpi=100, facecolor=BG)
plt.close(fig)
print("Saved both benchmark charts in outputs/")
