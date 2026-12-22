"""Demonstrate hearsay caption-first vs local-transcription fallback and export LLM-ready [MM:SS] Markdown."""
import json
import re
import subprocess
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DATA = BASE / "data"
OUT = BASE / "outputs"
TRANSCRIPTS_DIR = OUT / "transcripts"
TRANSCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
HEARSAY_BIN = "hearsay"


def fmt_mmss(sec: float) -> str:
    s = int(max(0.0, sec))
    m, s = divmod(s, 60)
    return f"{m:02d}:{s:02d}"


def parse_vtt_to_markdown(vtt_path: Path, title: str, source_file: str) -> tuple[str, int]:
    """Fast caption-first path (mirrors hearsay's caption-first logic for YouTube/podcasts with captions)."""
    raw = vtt_path.read_text(encoding="utf-8")
    blocks = re.split(r"\n\s*\n", raw.strip())
    lines = [
        "---",
        f"title: {title}",
        f"source: {source_file}",
        "ingest_mode: caption_first_vtt",
        "---",
        "",
        f"# {title}",
        "",
    ]
    cues = 0
    for blk in blocks:
        b_lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
        if not b_lines or b_lines[0].startswith("WEBVTT"):
            continue
        m = re.match(r"(\d{2}):(\d{2}):(\d{2})\.(\d{3})\s*-->", b_lines[0])
        if not m:
            continue
        sec = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3)) + int(m.group(4)) / 1000.0
        text = " ".join(b_lines[1:])
        lines.append(f"- **[{fmt_mmss(sec)}]** {text}")
        cues += 1
    return "\n".join(lines) + "\n", cues


def main():
    gt = json.loads((DATA / "ground_truth.json").read_text(encoding="utf-8"))
    diar = json.loads((OUT / "diarization_alignment.json").read_text(encoding="utf-8"))
    diar_map = {r["id"]: r for r in diar["records"]}

    lecture = next(r for r in gt if r["id"] == "cascadia_lecture_clip")
    vtt_path = Path(lecture["vtt_file"])

    t0 = time.perf_counter()
    cap_md, cue_count = parse_vtt_to_markdown(vtt_path, lecture["title"], "cascadia_lecture_clip.mp4")
    caption_ms = (time.perf_counter() - t0) * 1000.0
    (TRANSCRIPTS_DIR / "cascadia_lecture_caption_first.md").write_text(cap_md, encoding="utf-8")

    # Run real hearsay CLI on local MP4 (local faster-whisper fallback path)
    hearsay_out_md = TRANSCRIPTS_DIR / "cascadia_lecture_hearsay_cli.md"
    t1 = time.perf_counter()
    proc = subprocess.run(
        [
            HEARSAY_BIN, "ingest", lecture["media_file"],
            "--model", "base",
            "--json",
            "-o", str(hearsay_out_md),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    hearsay_sec = time.perf_counter() - t1
    hearsay_chars = len(hearsay_out_md.read_text(encoding="utf-8")) if hearsay_out_md.exists() else 0

    # Export speaker-attributed [MM:SS] LLM-ready Markdown for ALL 3 recordings
    exported_files = []
    for rec in gt:
        d = diar_map[rec["id"]]
        md_lines = [
            "---",
            f"id: {rec['id']}",
            f"title: {rec['title']}",
            f"source_type: {rec['source_type']}",
            f"media_file: {Path(rec['media_file']).name}",
            f"duration_sec: {rec['duration_sec']}",
            f"speakers: {', '.join(rec['speakers'])}",
            "---",
            "",
            f"# {rec['title']}",
            "",
        ]
        for turn in d["turns"]:
            ts = fmt_mmss(turn["start"])
            md_lines.append(f"- **[{ts}] {turn['predicted_speaker']}:** {turn['text']}")
        out_p = TRANSCRIPTS_DIR / f"{rec['id']}.md"
        out_p.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
        exported_files.append(str(out_p.name))

    report = {
        "lecture_media": "cascadia_lecture_clip.mp4",
        "lecture_duration_sec": lecture["duration_sec"],
        "caption_first_ms": round(caption_ms, 2),
        "caption_first_cues": cue_count,
        "hearsay_cli_fallback_sec": round(hearsay_sec, 3),
        "hearsay_cli_speedup_caption_vs_fallback": round((hearsay_sec * 1000.0) / max(caption_ms, 0.01), 1),
        "hearsay_cli_output_chars": hearsay_chars,
        "hearsay_cli_stdout": proc.stdout.strip()[:400],
        "exported_rag_markdown": exported_files,
    }
    (OUT / "hearsay_benchmark.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
