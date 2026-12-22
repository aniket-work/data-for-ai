"""Word-level timestamp alignment + 100% open-license local speaker diarization benchmark."""
import json
import os
import wave
from pathlib import Path
import numpy as np
from scipy.fftpack import dct
from scipy.optimize import linear_sum_assignment
from sklearn.cluster import AgglomerativeClustering
from sklearn.preprocessing import StandardScaler, normalize
from faster_whisper import WhisperModel

BASE = Path(__file__).resolve().parent.parent
DATA = BASE / "data"
OUT = BASE / "outputs"
OUT.mkdir(parents=True, exist_ok=True)


def load_wav_16k(path: str) -> np.ndarray:
    with wave.open(path, "rb") as wf:
        sr = wf.getframerate()
        assert sr == 16000, f"Expected 16kHz WAV, got {sr}"
        raw = wf.readframes(wf.getnframes())
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def mel_filterbank(sr: int, n_fft: int, n_mels: int = 32) -> np.ndarray:
    def hz_to_mel(hz):
        return 2595.0 * np.log10(1.0 + hz / 700.0)
    def mel_to_hz(mel):
        return 700.0 * (10.0 ** (mel / 2595.0) - 1.0)
    low_mel, high_mel = hz_to_mel(80.0), hz_to_mel(sr / 2.0)
    mels = np.linspace(low_mel, high_mel, n_mels + 2)
    bins = np.floor((n_fft + 1) * mel_to_hz(mels) / sr).astype(int)
    fb = np.zeros((n_mels, n_fft // 2 + 1), dtype=np.float32)
    for m in range(1, n_mels + 1):
        left, center, right = bins[m - 1], bins[m], bins[m + 1]
        for k in range(left, center):
            if center > left:
                fb[m - 1, k] = (k - left) / (center - left)
        for k in range(center, right):
            if right > center:
                fb[m - 1, k] = (right - k) / (right - center)
    return fb


FB = mel_filterbank(16000, 512, 32)


def acoustic_embedding(audio: np.ndarray, sr: int = 16000) -> np.ndarray:
    """Compute an open-license acoustic voice embedding (MFCC 1-19 mean/std + pitch + spectral centroid)."""
    if len(audio) < 800:
        return np.zeros(40, dtype=np.float32)
    y = np.append(audio[0], audio[1:] - 0.97 * audio[:-1])
    frame_len, hop = 400, 160
    n_frames = max(1, (len(y) - frame_len) // hop)
    win = np.hanning(frame_len).astype(np.float32)
    mfccs = []
    centroids = []
    f0s = []
    freqs = np.linspace(0, sr / 2.0, 257)
    for i in range(n_frames):
        fr = y[i * hop : i * hop + frame_len]
        if len(fr) < frame_len:
            continue
        energy = float(np.mean(fr ** 2))
        if energy < 5e-5:
            continue
        spec = np.abs(np.fft.rfft(fr * win, n=512)) ** 2
        mel_e = np.maximum(np.dot(FB, spec), 1e-10)
        mfcc = dct(np.log(mel_e), type=2, norm="ortho")[1:20]  # 19 MFCCs
        mfccs.append(mfcc)
        amp = np.sqrt(spec)
        centroids.append(float(np.sum(freqs * amp) / (np.sum(amp) + 1e-8)))
        ac = np.correlate(fr, fr, mode="full")[len(fr) - 1 :]
        lo, hi = int(sr / 340), int(sr / 75)
        if hi < len(ac) and ac[0] > 1e-6:
            peak = lo + int(np.argmax(ac[lo:hi]))
            if ac[peak] / ac[0] > 0.38:
                f0s.append(sr / float(peak))
    if not mfccs:
        return np.zeros(40, dtype=np.float32)
    M = np.vstack(mfccs)
    mean_mfcc = M.mean(axis=0)
    std_mfcc = M.std(axis=0)
    pitch_med = float(np.median(f0s)) if f0s else 150.0
    cent_mean = float(np.mean(centroids))
    return np.concatenate([mean_mfcc, std_mfcc, [pitch_med, cent_mean]]).astype(np.float32)


def group_words_into_turns(words: list[dict], pause_threshold: float = 0.42) -> list[dict]:
    if not words:
        return []
    turns = []
    cur = [words[0]]
    for w in words[1:]:
        gap = w["start"] - cur[-1]["end"]
        if gap >= pause_threshold:
            turns.append({
                "start": round(cur[0]["start"], 3),
                "end": round(cur[-1]["end"], 3),
                "text": " ".join(x["word"].strip() for x in cur).strip(),
                "words": cur,
            })
            cur = [w]
        else:
            cur.append(w)
    turns.append({
        "start": round(cur[0]["start"], 3),
        "end": round(cur[-1]["end"], 3),
        "text": " ".join(x["word"].strip() for x in cur).strip(),
        "words": cur,
    })
    return turns


def best_gt_speaker(turn_start: float, turn_end: float, gt_turns: list[dict]) -> tuple[str, float]:
    best_spk = gt_turns[0]["speaker"]
    best_ov = -1.0
    for g in gt_turns:
        ov = max(0.0, min(turn_end, g["end"]) - max(turn_start, g["start"]))
        if ov > best_ov:
            best_ov = ov
            best_spk = g["speaker"]
    return best_spk, best_ov


def main():
    gt = json.loads((DATA / "ground_truth.json").read_text(encoding="utf-8"))
    model = WhisperModel("base.en", device="cpu", compute_type="int8", cpu_threads=4)

    summary_records = []
    for rec in gt:
        audio = load_wav_16k(rec["audio_wav"])
        segs, _ = model.transcribe(
            rec["audio_wav"],
            language="en",
            beam_size=5,
            vad_filter=True,
            word_timestamps=True,
        )
        all_words = []
        coarse_spans = []
        for s in segs:
            coarse_spans.append(round(s.end - s.start, 2))
            if s.words:
                for w in s.words:
                    all_words.append({
                        "word": w.word.strip(),
                        "start": round(float(w.start), 3),
                        "end": round(float(w.end), 3),
                        "prob": round(float(w.probability), 3),
                    })

        turns = group_words_into_turns(all_words, pause_threshold=0.42)
        embs = []
        for t in turns:
            s_idx = max(0, int(t["start"] * 16000))
            e_idx = min(len(audio), int(t["end"] * 16000))
            embs.append(acoustic_embedding(audio[s_idx:e_idx]))
        X_raw = np.vstack(embs)

        n_spk = rec["num_speakers"]
        if n_spk == 1 or len(turns) <= 1:
            pred_clusters = [0] * len(turns)
        else:
            X_scaled = StandardScaler().fit_transform(X_raw)
            X_norm = normalize(X_scaled)
            cl = AgglomerativeClustering(n_clusters=n_spk, metric="euclidean", linkage="ward")
            pred_clusters = cl.fit_predict(X_norm).tolist()

        gt_speakers = sorted({g["speaker"] for g in rec["turns"]})
        spk_to_idx = {s: i for i, s in enumerate(gt_speakers)}
        conf = np.zeros((n_spk, n_spk), dtype=np.float64)
        gt_labels_per_turn = []
        for t, c in zip(turns, pred_clusters):
            g_spk, ov = best_gt_speaker(t["start"], t["end"], rec["turns"])
            gt_labels_per_turn.append(g_spk)
            conf[c, spk_to_idx[g_spk]] += max(ov, 0.1)

        row_ind, col_ind = linear_sum_assignment(-conf)
        cluster_to_speaker = {int(r): gt_speakers[int(c)] for r, c in zip(row_ind, col_ind)}

        correct_turns = 0
        correct_dur = 0.0
        total_dur = 0.0
        annotated_turns = []
        for t, c, g_spk in zip(turns, pred_clusters, gt_labels_per_turn):
            pred_spk = cluster_to_speaker.get(int(c), f"Speaker_{c}")
            dur = max(0.01, t["end"] - t["start"])
            total_dur += dur
            is_match = (pred_spk == g_spk)
            if is_match:
                correct_turns += 1
                correct_dur += dur
            annotated_turns.append({
                "start": t["start"],
                "end": t["end"],
                "cluster_id": f"SPEAKER_{c:02d}",
                "predicted_speaker": pred_spk,
                "ground_truth_speaker": g_spk,
                "match": is_match,
                "word_count": len(t["words"]),
                "text": t["text"],
            })

        start_errors_ms = []
        for g in rec["turns"]:
            nearest = min(turns, key=lambda t: abs(t["start"] - g["start"]))
            start_errors_ms.append(abs(nearest["start"] - g["start"]) * 1000.0)

        turn_acc = (correct_turns / len(turns)) * 100.0 if turns else 0.0
        dur_acc = (correct_dur / total_dur) * 100.0 if total_dur else 0.0
        der_pct = 100.0 - dur_acc

        rec_out = {
            "id": rec["id"],
            "title": rec["title"],
            "source_type": rec["source_type"],
            "duration_sec": rec["duration_sec"],
            "num_speakers": n_spk,
            "total_words_aligned": len(all_words),
            "coarse_segment_avg_sec": round(float(np.mean(coarse_spans)), 2) if coarse_spans else 0.0,
            "word_level_avg_sec": round(float(np.mean([w["end"] - w["start"] for w in all_words])), 3) if all_words else 0.0,
            "turn_start_mae_ms": round(float(np.mean(start_errors_ms)), 1) if start_errors_ms else 0.0,
            "detected_turns": len(turns),
            "speaker_turn_accuracy_pct": round(turn_acc, 1),
            "speaker_duration_accuracy_pct": round(dur_acc, 1),
            "diarization_error_rate_pct": round(der_pct, 1),
            "turns": annotated_turns,
        }
        summary_records.append(rec_out)
        print(
            f"[{rec['id']}] words={len(all_words)} | coarse_avg={rec_out['coarse_segment_avg_sec']}s vs word_avg={rec_out['word_level_avg_sec']}s | "
            f"start_MAE={rec_out['turn_start_mae_ms']}ms | turns={len(turns)} | spk_acc={turn_acc:.1f}% (DER={der_pct:.1f}%)",
            flush=True,
        )

    payload = {
        "pipeline": "faster-whisper word_timestamps=True + Silero VAD + Open-License MFCC/Pitch Ward Clustering",
        "whisperx_note": (
            "WhisperX adds wav2vec2 phoneme forced alignment and pyannote neural diarization. "
            "Because pyannote/speaker-diarization-3.1 uses gated Hugging Face weights, always confirm "
            "model licensing permissions (commercial vs non-commercial) and HF terms before production use."
        ),
        "records": summary_records,
    }
    (OUT / "diarization_alignment.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print("Saved outputs/diarization_alignment.json")


if __name__ == "__main__":
    main()
