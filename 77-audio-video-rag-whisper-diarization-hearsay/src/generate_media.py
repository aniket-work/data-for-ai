"""Generate the Cascadia Soundworks local multi-speaker audio & video corpus with exact ground truth."""
import asyncio
import json
import subprocess
from pathlib import Path
import edge_tts
from PIL import Image, ImageDraw, ImageFont

BASE = Path(__file__).resolve().parent.parent
DATA = BASE / "data"
TMP = DATA / "tmp_tts"
TMP.mkdir(parents=True, exist_ok=True)

CORPUS = [
    {
        "id": "cascadia_podcast_ep14",
        "title": "Cascadia Soundworks Podcast Ep 14: Indexing Audio for RAG",
        "source_type": "podcast",
        "output_file": "cascadia_podcast_ep14.wav",
        "turns": [
            {
                "speaker": "Maya Chen",
                "voice": "en-US-AriaNeural",
                "text": "Welcome back to Cascadia Soundworks Engineering. Today we are unpacking how we turned forty hours of internal podcasts into a searchable knowledge base."
            },
            {
                "speaker": "Devon Brooks",
                "voice": "en-US-GuyNeural",
                "text": "Our biggest bottleneck at launch was transcription speed. Original Whisper on a standard CPU node took almost as long as the recording itself."
            },
            {
                "speaker": "Maya Chen",
                "voice": "en-US-AriaNeural",
                "text": "Moving to faster whisper with eight bit integer quantization on CTranslate2 cut our CPU latency by roughly four times with virtually identical word error rate."
            },
            {
                "speaker": "Devon Brooks",
                "voice": "en-US-GuyNeural",
                "text": "Once we paired word level timestamps with hybrid search, engineers could click a timestamp citation and jump straight to the exact sentence in the audio."
            },
            {
                "speaker": "Maya Chen",
                "voice": "en-US-AriaNeural",
                "text": "And for YouTube talks that already publish clean captions, using a caption first pipeline like hearsay avoids running local inference altogether."
            },
            {
                "speaker": "Devon Brooks",
                "voice": "en-US-GuyNeural",
                "text": "Exactly. Only fall back to local Whisper transcription when captions are missing or corrupted. That keeps our nightly ingest budget tiny."
            },
        ],
    },
    {
        "id": "cascadia_design_review",
        "title": "Cascadia Architecture Design Review: Diarization & Compliance",
        "source_type": "meeting",
        "output_file": "cascadia_design_review.wav",
        "turns": [
            {
                "speaker": "Elena Ortiz",
                "voice": "en-US-JennyNeural",
                "text": "Let us review the two compliance blockers before we ship speaker diarization for our customer advisory meetings."
            },
            {
                "speaker": "Marcus Patel",
                "voice": "en-US-ChristopherNeural",
                "text": "First, check the model license. Gated diarization weights like pyannote require accepting Hugging Face terms and reviewing commercial usage permissions."
            },
            {
                "speaker": "Priya Nair",
                "voice": "en-GB-SoniaNeural",
                "text": "Second, verify content rights. Every meeting needs recorded participant consent, and external podcasts or lectures need clear permission before indexing."
            },
            {
                "speaker": "Elena Ortiz",
                "voice": "en-US-JennyNeural",
                "text": "Good catch. For our open source demo and offline workstations, we can run acoustic embedding clustering locally with zero gated tokens."
            },
            {
                "speaker": "Marcus Patel",
                "voice": "en-US-ChristopherNeural",
                "text": "Agreed. Let us also store speaker attribution alongside minute and second timestamps inside plain markdown so any retrieval engine can ingest it."
            },
            {
                "speaker": "Priya Nair",
                "voice": "en-GB-SoniaNeural",
                "text": "That gives our legal team an auditable trail from every generated answer back to the exact speaker and second in the original recording."
            },
        ],
    },
    {
        "id": "cascadia_lecture_clip",
        "title": "Cascadia University Lecture: Forced Alignment & Word Timestamps",
        "source_type": "lecture_video",
        "output_file": "cascadia_lecture_clip.mp4",
        "turns": [
            {
                "speaker": "Prof. Lin",
                "voice": "en-US-EricNeural",
                "text": "Standard Whisper segments span ten to thirty seconds, which is too coarse when a student wants to jump to a single formula explanation."
            },
            {
                "speaker": "Prof. Lin",
                "voice": "en-US-EricNeural",
                "text": "Forced alignment models like WhisperX use a phoneme recognition network to snap every spoken word to millisecond boundaries."
            },
            {
                "speaker": "Prof. Lin",
                "voice": "en-US-EricNeural",
                "text": "Even without external phoneme weights, faster whisper can extract cross attention word timestamps directly during beam search on CPU."
            },
            {
                "speaker": "Prof. Lin",
                "voice": "en-US-EricNeural",
                "text": "Combine those timestamps with voice activity detection, and you eliminate hallucinated phrases during long classroom silences."
            },
        ],
    },
]

GAP_SEC = 0.45


def probe_duration(path: Path) -> float:
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path)
    ], text=True).strip()
    return float(out)


def fmt_vtt(sec: float) -> str:
    ms = int(round(sec * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"


def make_lecture_frame(out_png: Path):
    img = Image.new("RGB", (1280, 720), (11, 17, 32))
    d = ImageDraw.Draw(img)
    f_b = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 44)
    f_s = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 28)
    d.rectangle([0, 0, 1280, 8], fill=(16, 185, 129))
    d.text((72, 68), "CASCADIA UNIVERSITY · CS 482", font=f_s, fill=(168, 85, 247))
    d.text((72, 126), "Forced Alignment & Word-Level Timestamps", font=f_b, fill=(248, 250, 252))
    d.rounded_rectangle([72, 230, 1208, 600], radius=18, fill=(19, 28, 49), outline=(38, 53, 84), width=2)
    bullets = [
        "1. Standard Whisper chunks span 10-30s (too coarse for RAG jump links)",
        "2. WhisperX phoneme forced alignment snaps words to millisecond edges",
        "3. faster-whisper cross-attention word_timestamps=True runs on CPU",
        "4. Silero/energy VAD filters silence to prevent Whisper hallucinations",
    ]
    y = 285
    for b in bullets:
        d.text((112, y), b, font=f_s, fill=(226, 232, 240))
        y += 74
    d.text((72, 645), "Speaker: Prof. Lin  ·  Sample Local Lecture Video (.mp4)", font=f_s, fill=(148, 163, 184))
    img.save(out_png)


async def synth_turn(voice: str, text: str, mp3_path: Path):
    if mp3_path.exists() and mp3_path.stat().st_size > 1000:
        return
    for attempt in range(1, 6):
        try:
            comm = edge_tts.Communicate(text, voice, rate="+0%")
            await comm.save(str(mp3_path))
            if mp3_path.exists() and mp3_path.stat().st_size > 1000:
                return
        except Exception:
            await asyncio.sleep(1.2 * attempt)
    raise RuntimeError(f"Failed TTS for {mp3_path}")


async def main():
    silence_wav = TMP / "silence.wav"
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-f", "lavfi", "-t", str(GAP_SEC), "-i", "anullsrc=channel_layout=mono:sample_rate=16000",
        "-c:a", "pcm_s16le", str(silence_wav)
    ], check=True)

    gt_records = []
    for item in CORPUS:
        cid = item["id"]
        concat_parts = []
        turns_gt = []
        cursor = 0.0
        for ti, turn in enumerate(item["turns"]):
            mp3_p = TMP / f"{cid}_t{ti:02d}.mp3"
            wav_p = TMP / f"{cid}_t{ti:02d}.wav"
            await synth_turn(turn["voice"], turn["text"], mp3_p)
            subprocess.run([
                "ffmpeg", "-y", "-v", "error", "-i", str(mp3_p),
                "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(wav_p)
            ], check=True)
            dur = probe_duration(wav_p)
            turns_gt.append({
                "turn_idx": ti,
                "speaker": turn["speaker"],
                "voice": turn["voice"],
                "start": round(cursor, 3),
                "end": round(cursor + dur, 3),
                "duration": round(dur, 3),
                "text": turn["text"],
            })
            concat_parts.append(wav_p)
            cursor += dur
            if ti < len(item["turns"]) - 1:
                concat_parts.append(silence_wav)
                cursor += GAP_SEC

        concat_txt = TMP / f"{cid}_concat.txt"
        concat_txt.write_text("\n".join(f"file '{p}'" for p in concat_parts) + "\n", encoding="utf-8")
        merged_wav = DATA / f"{cid}.wav"
        subprocess.run([
            "ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
            "-i", str(concat_txt), "-c", "copy", str(merged_wav)
        ], check=True)

        total_dur = probe_duration(merged_wav)
        out_path = DATA / item["output_file"]
        vtt_path = None
        if item["output_file"].endswith(".mp4"):
            frame_png = TMP / f"{cid}_frame.png"
            make_lecture_frame(frame_png)
            subprocess.run([
                "ffmpeg", "-y", "-v", "error",
                "-loop", "1", "-i", str(frame_png),
                "-i", str(merged_wav),
                "-r", "24", "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "128k", "-shortest", str(out_path)
            ], check=True)
            # Also write companion VTT captions to demonstrate caption-first ingestion
            vtt_path = DATA / f"{cid}.vtt"
            vtt_lines = ["WEBVTT", ""]
            for t in turns_gt:
                vtt_lines.append(f"{fmt_vtt(t['start'])} --> {fmt_vtt(t['end'])}")
                vtt_lines.append(f"{t['speaker']}: {t['text']}")
                vtt_lines.append("")
            vtt_path.write_text("\n".join(vtt_lines), encoding="utf-8")

        gt_records.append({
            "id": cid,
            "title": item["title"],
            "source_type": item["source_type"],
            "audio_wav": str(merged_wav),
            "media_file": str(out_path),
            "vtt_file": str(vtt_path) if vtt_path else None,
            "duration_sec": round(total_dur, 3),
            "num_speakers": len({t["speaker"] for t in turns_gt}),
            "speakers": sorted({t["speaker"] for t in turns_gt}),
            "reference_text": " ".join(t["text"] for t in turns_gt),
            "turns": turns_gt,
        })
        print(f"Generated {cid}: {total_dur:.2f}s, {len(turns_gt)} turns, {len({t['speaker'] for t in turns_gt})} speakers -> {out_path.name}")

    (DATA / "ground_truth.json").write_text(json.dumps(gt_records, indent=2), encoding="utf-8")
    print("Saved data/ground_truth.json")


if __name__ == "__main__":
    asyncio.run(main())
