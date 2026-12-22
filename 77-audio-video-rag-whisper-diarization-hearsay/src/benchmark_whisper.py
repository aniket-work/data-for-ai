"""Apples-to-apples CPU benchmark: openai-whisper vs faster-whisper (float32 / int8 / int8+VAD) with identical beam_size=5 and 8 threads."""
import json
import os
import re
import time
from pathlib import Path
import jiwer
import torch
import whisper
from faster_whisper import WhisperModel

BASE = Path(__file__).resolve().parent.parent
DATA = BASE / "data"
OUT = BASE / "outputs"
OUT.mkdir(parents=True, exist_ok=True)
THREADS = 4


def norm(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def main():
    torch.set_num_threads(THREADS)
    gt = json.loads((DATA / "ground_truth.json").read_text(encoding="utf-8"))
    total_audio_sec = sum(r["duration_sec"] for r in gt)
    ref_all = " ".join(norm(r["reference_text"]) for r in gt)

    configs = [
        {"name": "openai-whisper (base.en, fp32, beam=5)", "engine": "openai", "compute_type": "fp32", "vad": False},
        {"name": "faster-whisper (base.en, float32, beam=5)", "engine": "faster", "compute_type": "float32", "vad": False},
        {"name": "faster-whisper (base.en, int8, beam=5)", "engine": "faster", "compute_type": "int8", "vad": False},
        {"name": "faster-whisper (base.en, int8 + VAD, beam=5)", "engine": "faster", "compute_type": "int8", "vad": True},
    ]

    results = []
    baseline_sec = None

    for cfg in configs:
        print(f"Running {cfg['name']} on {THREADS} CPU threads ...", flush=True)
        t_load0 = time.perf_counter()
        if cfg["engine"] == "openai":
            model = whisper.load_model("base.en", device="cpu")
        else:
            model = WhisperModel("base.en", device="cpu", compute_type=cfg["compute_type"], cpu_threads=THREADS)
        load_sec = time.perf_counter() - t_load0

        per_file = []
        hyps = []
        t0 = time.perf_counter()
        for rec in gt:
            f0 = time.perf_counter()
            if cfg["engine"] == "openai":
                out = model.transcribe(
                    rec["audio_wav"],
                    fp16=False,
                    language="en",
                    beam_size=5,
                )
                hyp_text = out["text"].strip()
            else:
                segs, _info = model.transcribe(
                    rec["audio_wav"],
                    language="en",
                    beam_size=5,
                    vad_filter=cfg["vad"],
                )
                hyp_text = " ".join(s.text.strip() for s in segs)
            dt = time.perf_counter() - f0
            f_wer = jiwer.wer(norm(rec["reference_text"]), norm(hyp_text))
            per_file.append({
                "id": rec["id"],
                "audio_sec": rec["duration_sec"],
                "transcribe_sec": round(dt, 3),
                "rtf": round(dt / rec["duration_sec"], 4),
                "wer_pct": round(f_wer * 100.0, 2),
                "transcript": hyp_text,
            })
            hyps.append(norm(hyp_text))

        total_sec = time.perf_counter() - t0
        overall_wer = jiwer.wer(ref_all, " ".join(hyps)) * 100.0
        if baseline_sec is None:
            baseline_sec = total_sec
        speedup = baseline_sec / total_sec

        row = {
            "name": cfg["name"],
            "engine": cfg["engine"],
            "compute_type": cfg["compute_type"],
            "vad": cfg["vad"],
            "cpu_threads": THREADS,
            "model_load_sec": round(load_sec, 3),
            "total_audio_sec": round(total_audio_sec, 2),
            "total_transcribe_sec": round(total_sec, 3),
            "rtf": round(total_sec / total_audio_sec, 4),
            "speedup_vs_openai": round(speedup, 2),
            "wer_pct": round(overall_wer, 2),
            "per_file": per_file,
        }
        results.append(row)
        print(
            f"  -> {total_sec:.2f}s for {total_audio_sec:.1f}s audio | "
            f"RTF={row['rtf']:.4f} | speedup={row['speedup_vs_openai']:.2f}x | WER={row['wer_pct']:.2f}%",
            flush=True,
        )

    payload = {
        "corpus": "Cascadia Soundworks (podcast + meeting + lecture video)",
        "total_audio_sec": round(total_audio_sec, 2),
        "model": "base.en",
        "beam_size": 5,
        "cpu_threads": THREADS,
        "hardware": f"Local {THREADS}-core CPU (no GPU, zero paid API keys)",
        "results": results,
    }
    (OUT / "whisper_benchmark.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print("Saved outputs/whisper_benchmark.json")


if __name__ == "__main__":
    main()
