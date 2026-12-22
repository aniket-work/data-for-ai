# Lesson 71 — Training-Data Curation: Cleaning, Filtering & 3-Tier Deduplication (Hands-On)

**Watch the video:** [Training-Data Curation: Cleaning, Filtering & 3-Tier Deduplication (Hands-On)](https://youtu.be/ibuOpCySZPo)

> **Data-centric AI for training and fine-tuning LLMs:** unpack **NVIDIA NeMo Curator** (Apache-2.0, text + image + video + audio), **Hugging Face DataTrove**, and **Data-Juicer**, then run a complete 6-stage local curation pipeline (zero paid cloud keys) with exact funnel telemetry and an interactive FastAPI workbench.

![Lesson 71 Thumbnail](thumbnail.jpg)

---

## Architecture

![6-Stage Training-Data Curation Pipeline](architecture.png)

---

## Measured Local Benchmark (Kestrel Biofoundry Corpus)

We generate a realistic 180-document noisy corpus (HTML/script scrapes, mojibake, French/German/Spanish partner lab notes, empty stubs, corrupted PLC symbol dumps, stuck 4-gram log loops, cookie walls, synthetic PII, exact mirrors, revision-header near-duplicates, reworded semantic paraphrases, and grammatically fluent office fluff) and run all 6 stages locally on CPU + ONNX Runtime (`nomic-ai/nomic-embed-text-v1.5`):

| Stage | In Docs | Out Docs | Dropped | Tokens Remaining | Latency |
|---|---:|---:|---:|---:|---:|
| **0. Raw Ingest** | 180 | 180 | 0 | 15,355 | 0.0 ms |
| **1. Extraction & Normalization** | 180 | 180 | 0 | 13,896 | 7.6 ms |
| **2. Language Filter (EN)** | 180 | 163 | -17 | 13,142 | 4.9 ms |
| **3. Rule Filter + PII Redaction** | 163 | 137 | -26 | 11,691 | 12.9 ms |
| **4a. Exact Dedup (SHA-256)** | 137 | 115 | -22 | 9,652 | 2.3 ms |
| **4b. Fuzzy Dedup (MinHash LSH 128p, 32×4)** | 115 | 91 | -24 | 7,050 | 243.0 ms |
| **4c. Semantic Dedup (ONNX cosine >= 0.84)** | 91 | 75 | -16 | 5,863 | 4,751.6 ms |
| **5. Model Quality Filter (score >= 0.55)** | 75 | **60** | -15 | **4,933** | 211.6 ms |

### Key Takeaways
- **-67.9% tokens eliminated** (`15,355 → 4,933` tokens = **~3.1× less fine-tuning compute**).
- **100% precision & recall** on the 60 core technical SOPs (zero false drops).
- **38 PII tokens scrubbed in-place** across 16 documents (14 emails, 10 synthetic `555-01xx` phones, 8 private IPv4s, 6 API keys).
- **Why 3-tier deduplication matters:**
  - Exact SHA-256 missed `kbf_0127` (same SOP with a revision header); **MinHash LSH** caught it at **Jaccard = 0.661**.
  - MinHash LSH missed `kbf_0151` (reworded bench summary, **5-shingle Jaccard = 0.000**); **Semantic ONNX Dedup** caught it at **Cosine = 0.920**.
- **Model-based quality lift:** kept documents averaged **0.819** vs dropped fluent filler averaging **0.197**.

---

## Live Curation Workbench

![Kestrel Biofoundry Curation Workbench](dashboard_live.png)

---

## Quick Start (Local, Zero Cloud Keys)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 1. Generate the 180-document noisy Kestrel Biofoundry corpus
python corpus_generator.py

# 2. Run the full 6-stage curation pipeline (~5.2 s)
python curation_pipeline.py

# 3. Launch the interactive FastAPI Curation Workbench on http://127.0.0.1:8571
python app.py
```

---

## Open-Source Curation Frameworks Compared

| Framework | License | Modalities | Best Fit |
|---|---|---|---|
| **NVIDIA NeMo Curator** | Apache-2.0 | Text, Image, Video, Audio | GPU-accelerated distributed fuzzy/semantic dedup & multimodal curation |
| **Hugging Face DataTrove** | Apache-2.0 | Text | Composable Python pipeline blocks across CPU clusters (FineWeb) |
| **Data-Juicer** | Apache-2.0 | Text, Image, Audio, Video | 100+ YAML-configurable operators & declarative recipes |
