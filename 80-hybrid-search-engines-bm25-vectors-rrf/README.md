# Lesson 80 · Hybrid Search Engines (BM25 + Vectors + Reciprocal Rank Fusion)

> **Video:** [Watch on YouTube](https://youtu.be/T7gkrRzubYw)  
> **Core Question:** Do you even need a dedicated vector database at all?

Pure vector search struggles with exact identifiers (part numbers, SKUs, firmware error codes, regulatory clause IDs), while pure BM25 keyword search misses semantic paraphrases and human typos. **Reciprocal Rank Fusion (RRF)** combines both ranked lists without brittle score normalization.

This folder reproduces the entire Lesson 80 benchmark **100% locally on CPU with zero paid API keys** on a fresh 320-document corpus for the fictional **Kestrel MedTech Diagnostics** (90 spare parts with near-duplicate sibling SKUs, 80 firmware error codes, 80 field service SOPs, 70 regulatory FAQs) and **48 labeled evaluation queries** split into 4 buckets of 12.

![Hybrid Search Architecture](architecture.png)

## Measured Local CPU Benchmark Results (`BAAI/bge-small-en-v1.5`, 48 Queries)

### Overall Retrieval Quality & Latency
| Backend | MRR@10 | Recall@10 | nDCG@10 | Top-1 | End-to-End p50 | Index-Only p50 |
|---|---:|---:|---:|---:|---:|---:|
| **Pure BM25** (`rank_bm25`) | 0.8340 | 0.8750 | 0.8441 | 81.3% | 0.63 ms | 0.67 ms |
| **Pure Dense Vector** (Qdrant Cosine) | 0.8417 | 0.9375 | 0.8653 | 79.2% | 19.31 ms | 0.83 ms |
| **SQLite FTS5 + Dense RRF** (1.1 MB `.db`) | **0.8852** | **0.9583** | **0.9028** | 85.4% | 14.41 ms | **0.43 ms** |
| **Qdrant Native Hybrid RRF** (Sparse + Dense) | 0.8681 | **0.9583** | 0.8903 | 81.3% | 20.34 ms | 2.27 ms |
| **Typo-Tolerant Fuzzy + Hybrid RRF** | **0.9729** | **1.0000** | **0.9795** | **95.8%** | 17.95 ms | — |

### MRR@10 by Query Bucket (12 Queries Each)
| Backend | Exact Code / SKU | Semantic Paraphrase | Typo / Noisy Query | Mixed Multi-Constraint |
|---|---:|---:|---:|---:|
| Pure BM25 | **1.0000** | 0.8361 | 0.5000 | 1.0000 |
| Pure Dense Vector | 0.7528 | **0.9444** | 0.6694 | 1.0000 |
| SQLite FTS5 + Dense RRF | **1.0000** | 0.8889 | 0.6521 | 1.0000 |
| Qdrant Native Hybrid RRF | 0.9583 | 0.9167 | 0.5972 | 1.0000 |
| Typo-Tolerant Hybrid RRF | 0.9583 | 0.9333 | **1.0000** | 1.0000 |

- **RRF `k` sensitivity (`k = 10, 30, 60, 100`):** Identical `0.8852` MRR@10 and `0.9583` Recall@10 across all four values — rank-based fusion needs zero weight babysitting.
- **Footprint:** Single-file SQLite hybrid DB is **1,116 KB** (9.5 ms index build after embedding); local Qdrant persistent store is **1,485 KB** (368.3 ms index build).

![Overall Metrics](outputs/chart_overall_metrics.png)
![Per-Bucket MRR@10](outputs/chart_bucket_mrr.png)
![Latency & Footprint](outputs/chart_latency_footprint.png)

## Candid Production Engine Matrix (No Vendor Bias)
Vendor roundups frequently rank their own product first. Choose by the stack you already operate:
- **Zero-Infra (< ~50k docs):** **SQLite FTS5 + Local Dense Vectors + RRF** — single portable `.db` file, zero cluster ops.
- **Keyword-First Stack:** **Elasticsearch / OpenSearch** — add HNSW/kNN vectors to your existing inverted index with zero data migration.
- **Vector-First AI Stack:** **Qdrant / Weaviate** — add native BM25 / sparse vectors + server-side RRF with rich payload filtering.
- **Fast Setup + Heavy Human Typos:** **Typesense** — fast setup with strong built-in typo tolerance + hybrid vector search.

## Live FastAPI Hybrid Search Workbench (Port 8582)
Compare all 5 backends side by side on exact SKUs, paraphrases, and noisy typo queries:

![Workbench Exact SKU](outputs/workbench_exact_sku.png)
![Workbench Typo Query](outputs/workbench_typo_query.png)

## Quick Start (100% Local CPU)
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# 1. Regenerate corpus & 48 queries (optional — already included in data/)
python src/generate_corpus.py

# 2. Run all 5 backends and save outputs/benchmark_results.json
python src/benchmark.py

# 3. Regenerate charts & architecture diagram
python src/gen_charts.py

# 4. Launch the interactive FastAPI Hybrid Search Workbench on port 8582
uvicorn app.workbench:app --host 127.0.0.1 --port 8582
```
