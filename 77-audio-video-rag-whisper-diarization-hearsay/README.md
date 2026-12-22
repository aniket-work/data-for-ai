# Lesson 77 · Audio & Video to Searchable RAG Data: faster-whisper, Diarization & hearsay (Hands-On)

**Watch the video:** [Audio & Video to Searchable RAG Data: faster-whisper, Diarization & hearsay (Hands-On)](https://youtu.be/yu0vxiqeQ_k)

Turn podcasts, engineering meetings, and video lectures into a searchable RAG knowledge base with exact `[MM:SS]` speaker citations — **100% locally on CPU** with zero paid cloud keys.

![Architecture](architecture.png)

## Fictional Domain & Corpus: Cascadia Soundworks

To measure transcription speed, word error rate (WER), word-level alignment precision, and speaker diarization error rate (DER) honestly against ground truth, `src/generate_media.py` synthesizes **153.74 seconds** of clean multi-speaker audio and MP4 video for the fictional **Cascadia Soundworks**:

| Recording | Type | Speakers | Duration | Companion Track |
| --- | --- | --- | --- | --- |
| `cascadia_podcast_ep14.wav` | Podcast | 2 (Maya Chen, Devon Brooks) | 60.28 s | — |
| `cascadia_design_review.wav` | Engineering Meeting | 3 (Elena Ortiz, Marcus Patel, Priya Nair) | 58.99 s | — |
| `cascadia_lecture_clip.mp4` | 1280×720 H.264 Lecture Video | 1 (Prof. Lin) | 34.47 s | `cascadia_lecture_clip.vtt` |

## Measured Local CPU Benchmarks

### 1. `openai-whisper` vs `faster-whisper` (CTranslate2, `base.en`, `beam=5`, 4 CPU threads)

| Engine & Config | Total Time (153.7s audio) | RTF | Speedup | WER vs Ground Truth |
| --- | --- | --- | --- | --- |
| `openai-whisper` (`fp32`) | 24.72 s | 0.1608 | 1.00× | 4.45% |
| `faster-whisper` (`float32`) | 7.78 s | 0.0506 | 3.18× | 4.45% |
| `faster-whisper` (`int8`) | 4.19 s | 0.0273 | 5.90× | 4.75% |
| `faster-whisper` (`int8 + Silero VAD`) | **4.84 s** | **0.0315** | **5.11×** | **4.45%** |

![Whisper CPU Benchmark](outputs/chart_whisper_benchmark.png)

### 2. Word-Level Alignment & Open-License Local Speaker Diarization

Using `faster-whisper` (`word_timestamps=True`) + Silero VAD + open-license 40-dim acoustic embeddings (19-dim MFCC mean/std + vocal pitch + spectral centroid) with Ward agglomerative clustering (zero gated tokens):

| Recording | Speakers | Words Aligned | Avg Span (Coarse → Word) | Turn-Start MAE | Speaker Turn Accuracy | DER |
| --- | --- | --- | --- | --- | --- | --- |
| Podcast Ep 14 | 2 | 140 | 3.67 s → 0.338 s | 186.3 ms | **100.0%** | **0.0%** |
| Design Review Meeting | 3 | 123 | 4.50 s → 0.355 s | 79.0 ms | **91.7%** | **1.2%** |
| CS 482 Lecture Video | 1 | 77 | 7.25 s → 0.358 s | 231.0 ms | **100.0%** | **0.0%** |

> **WhisperX & `pyannote` note:** WhisperX adds `wav2vec2` phoneme forced alignment and neural `pyannote/speaker-diarization-3.1` diarization for noisy overlapping audio. Because `pyannote` checkpoints are gated on Hugging Face, verify HF terms and commercial licensing permissions before production use.

### 3. `hearsay` Caption-First vs Local Transcription Fallback (`cascadia_lecture_clip.mp4`)

| Ingest Path | Latency (34.47s MP4) | Output |
| --- | --- | --- |
| Caption-First (`.vtt` → timestamped Markdown) | **0.30 ms** | 4 timestamped cues |
| `hearsay ingest` CLI fallback (`--model base --json`) | **2.845 s** | 803 chars LLM-ready Markdown + JSON sidecar |

![Diarization & hearsay Benchmark](outputs/chart_diarization_hearsay.png)

### 4. Hybrid Audio/Video RAG Knowledge Base (`src/rag_kb.py`)

- Merges consecutive turns from the same predicted speaker while preserving the opening `[MM:SS]` timestamp (**17 coherent speaker-turn chunks**).
- Indexes with **BM25 + bigram TF-IDF Cosine + Reciprocal Rank Fusion (RRF)**.
- Evaluated across 6 cross-media queries (podcast, meeting, lecture video): **100.0% (6/6) Top-1 document recall**, **100.0% (6/6) Top-1 speaker citation accuracy**, **0.89 ms average query latency**.

## Mandatory Production Warnings

1. **Confirm Diarization Model Licensing:** Audit the license of every model in your stack (speech recognition, VAD, forced aligner, and diarizer). Gated checkpoints such as `pyannote` carry specific Hugging Face terms and commercial vs non-commercial usage rules.
2. **Verify Legal Right to Process Content:** Confirm copyright clearance, platform Terms of Service (for YouTube/podcasts), and explicit participant recording & AI-indexing consent before ingesting any meeting, call, or lecture.

## Quickstart (100% Local on CPU)

```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt

# 1. Generate the local multi-speaker podcast, meeting, and lecture MP4 corpus
python src/generate_media.py

# 2. Benchmark openai-whisper vs faster-whisper (float32 / int8 / int8+VAD)
python src/benchmark_whisper.py

# 3. Run word-level alignment + open-license local speaker diarization
python src/diarize_and_align.py

# 4. Run hearsay caption-first vs local Whisper fallback & export [MM:SS] Markdown
python src/hearsay_pipeline.py

# 5. Evaluate the local hybrid RAG knowledge base & generate benchmark charts
python src/rag_kb.py
python src/generate_charts.py

# 6. Launch the interactive FastAPI Audio/Video RAG Workbench on port 8577
cd src && uvicorn app:app --host 127.0.0.1 --port 8577
```
