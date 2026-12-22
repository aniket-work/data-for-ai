# Lesson 79 · RAG Chunking: What Actually Works in 2026 (Local CPU Benchmarks)

**Watch the video:** [RAG Chunking: What Actually Works in 2026 (Local CPU Benchmarks)](https://youtu.be/c0gA3tYWcgA)

> **Video:** *(publishing soon on [Data for AI](https://www.youtube.com/@data-4-ai))*  
> **Stack:** Python · `sentence-transformers` (`all-MiniLM-L6-v2`, `BAAI/bge-small-en-v1.5`, `cross-encoder/ms-marco-MiniLM-L-6-v2`) · `rank-bm25` · FastAPI · Matplotlib (100% local CPU, zero paid cloud API keys)

![Architecture](architecture.png)

## Why This Lesson Exists

Chunking is the most common reason RAG systems return wrong or incomplete answers — and the benchmark evidence is far more nuanced than most tutorials claim:

1. **Paragraph-group vs fixed character chunking:** Large multi-domain benchmarks across 36 strategies, 6 domains, and 5 embedders found paragraph-group chunking roughly doubled ranking quality compared with fixed-character splitting.
2. **Semantic & proposition chunking reality check:** Controlled evaluations found recursive semantic chunking scored 89.36 vs 87.71 for plain fixed-size splitting, while proposition-based extraction took 15 hours to build.
3. **Embedding model swap ablation:** Upgrading the embedding model frequently produces a larger retrieval gain than switching between complex chunking algorithms — provided chunk boundaries are clean.
4. **Contextual Retrieval + BM25 + Cross-Encoder Reranker (and its cost):** Adding chunk context, lexical BM25 hybrid fusion, and reranking cuts top-20 retrieval failures sharply, but LLM-generated contextual summaries incur non-trivial indexing cost unless chunks genuinely lose headers or entities.

## Fresh Enterprise Corpus: Vespera Geothermal Power

To reproduce every finding locally on CPU, `src/build_corpus.py` generates **10 realistic Markdown documents** (21,794 chars) for the fictional **Vespera Geothermal Power** (Turbine Cold-Start SOP, Brine Chemistry & Silica Scaling Manual with tables, Wellhead H2S Safety Protocol, mirror-structured Q1/Q2/Q3 2026 Generation & Financial Reviews with pronouns, two SEV-1/SEV-2 Incident Postmortems, District Heating SLA Contract, and SCADA Telemetry Spec) plus **36 verified evaluation queries** across 3 balanced failure modes:

- **12 Direct Procedure & ID queries** (equipment codes like `VGP-INT-104`, `BRINE-SEP-2B`, `ESD-V09`, `SUB-BR3-52A`)
- **12 Cross-Paragraph queries** (multi-paragraph root cause + remediation chains)
- **12 Context-Stripped queries** (pronoun-heavy Q1/Q2/Q3 reserve & capacity-factor lookups)

## Measured Local CPU Results

### 1. Six Chunking Strategies × Two Local Embedders

![Chunking Strategies Benchmark](outputs/chart_chunking_strategies.png)

| Strategy | Chunks | `all-MiniLM-L6-v2` MRR@10 | `bge-small-en-v1.5` MRR@10 | `bge-small` Fail@20 | `bge-small` Index Time |
|---|---:|---:|---:|---:|---:|
| `fixed_char_256` (0 overlap) | 90 | 0.381 | 0.350 | 33.3% | 0.58 s |
| `fixed_char_512_ov50` | 51 | 0.565 | 0.607 | 30.6% | 1.21 s |
| `recursive_512_ov64` | 70 | 0.559 | 0.585 | 25.0% | 1.29 s |
| `semantic_cosine` | 49 | 0.772 | 0.759 | 11.1% | **1.61 s (slowest)** |
| `paragraph_group_750` | 48 | 0.906 | **0.904** | **0.0%** | 0.89 s |
| `contextual_para_group` ($0 headers) | 48 | 0.924 | **0.954** | **0.0%** | 1.07 s |

### 2. Incremental Retrieval Pipeline Ablation (`BAAI/bge-small-en-v1.5`)

![Pipeline Ablation](outputs/chart_pipeline_ablation.png)

| Pipeline Stage | Overall MRR@10 | Context-Stripped MRR@10 | nDCG@10 | Top-20 Fail | Avg CPU Query Latency |
|---|---:|---:|---:|---:|---:|
| 1. Paragraph-Group + Dense | 0.904 | 0.833 | 0.928 | 0.0% | 0.01 ms |
| 2. + Deterministic Contextual Headers ($0) | 0.954 | 0.861 | 0.966 | 0.0% | 0.01 ms |
| 3. **+ BM25 Hybrid (RRF k=60)** | **0.986** | **0.958** | **0.990** | **0.0%** | **0.21 ms** |
| 4. + Cross-Encoder Reranker (`ms-marco-MiniLM-L-6-v2`) | 0.982 | 0.944 | 0.986 | 0.0% | 359.0 ms |

## Live FastAPI Chunking & Retrieval Debugger (Port 8581)

Inspect naive vs. contextual hybrid retrieval side by side on any query:

![FastAPI Workbench Context Query](outputs/shot_workbench_context.png)

## Quick Start (100% Local CPU)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 1. Regenerate corpus & 36 verified evaluation queries
python src/build_corpus.py

# 2. Run all 6 chunkers x 2 embedders + BM25 + Cross-Encoder ablation
python src/run_benchmarks.py

# 3. Regenerate benchmark charts & architecture diagram
python src/make_charts.py && python src/make_arch.py

# 4. Launch the interactive FastAPI Chunking & Retrieval Debugger on port 8581
uvicorn app.workbench:app --host 127.0.0.1 --port 8581
```

## Engineering Takeaway

1. **Build a 30–50 query evaluation set first** with exact evidence spans.
2. **Start with structure-aware paragraph-group splitting** + a strong local embedder (`bge-small-en-v1.5`).
3. **Add zero-cost deterministic structural headers + BM25 Hybrid RRF** before paying for LLM contextualization or heavy CPU rerankers.
4. **Reserve semantic chunking, proposition extraction, and LLM contextual summaries** for specific, diagnosed retrieval failures (e.g., headerless transcripts or OCR blobs).
