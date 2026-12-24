# Lesson 81 — Permission-Aware RAG: Access Control with ReBAC, ABAC & wardowl (Hands-On)

> **Video:** [Watch on YouTube](https://youtu.be/28CgYT-sOEg)  
> **Stack:** 100% Local CPU · `BAAI/bge-small-en-v1.5` (FastEmbed) · Qdrant · `wardowl 3.3.0` · ReBAC Tuple Graph (OpenFGA/SpiceDB model) · ABAC Rules (OPA/Cerbos model) · FastAPI (port `8583`)  
> **Zero paid API keys required.**

![Permission-Aware RAG Architecture](architecture.png)

## Why Naive RAG Leaks Secrets

Vector search ranks document chunks by **semantic similarity**, not by **who is allowed to read them**. In real enterprise corpora, confidential documents (M&A term sheets, executive pay bands, legal self-disclosures, internal project specs) are dense with exact technical and business terms — so they routinely outscore generic public documentation in embedding space.

To measure this honestly, we built a fresh **240-chunk, 5-tier enterprise corpus** for the fictional **Helios Orbital Logistics** across **5 user personas** (`alex_contractor`, `maya_eng`, `carlos_sales_na`, `priya_legal`, `david_vp_fin`) and evaluated **45 labeled access-controlled queries** on local CPU.

## Real Local CPU Benchmark Results

### Steady-State Retrieval (39 Queries, Top-K = 5)

| Retrieval Mode | Query Leak Rate | Chunk Leak Rate | Empty Context (0 chunks) | Starved Context (<3 chunks) | Authorized Recall@5 | Authorized MRR@10 | p50 Latency | p95 Latency |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **1. Naive Vector RAG (No ACL)** | **71.8%** | **39.0%** | 10.3% | 35.9% | 0.816 | 0.859 | 0.53 ms | 0.63 ms |
| **2. Naive Post-Filtering (Top-K -> Drop)** | **0.0%** | **0.0%** | **10.3%** *(25.0% cross-tier)* | **35.9%** *(83.3% cross-tier)* | **0.816** *(0.528 cross-tier)* | **0.859** | 0.51 ms | 0.60 ms |
| **3. Pre-Filter Pushdown (`wardowl` + ReBAC + ABAC)** | **0.0%** | **0.0%** | **0.0%** | **0.0%** | **0.962 (+14.6 pts)** | **0.949 (+9.0 pts)** | **5.10 ms** | **7.07 ms** |

### Test 4 — Permission Revocation / Stale Index Test (6 Queries after revoking `maya_eng` from `proj:aurora`)

| Access Control Strategy | Query Leak Rate | Chunk Leak Rate | Authorized Recall@5 | Vector Re-Index Required? |
|---|---:|---:|---:|---|
| **Static Document-Tag ACL (Stale Metadata)** | **66.7%** | **26.7%** | 1.000 | Yes (leaks until re-indexed) |
| **Dynamic ReBAC Filter Pushdown (`wardowl` + Live Tuples)** | **0.0%** | **0.0%** | **1.000** | **No (instant zero-leak revocation)** |

## Visual Benchmarks

| Overall Leakage vs Authorized Recall | Cross-Tier Starvation & Empty Collapse | Revocation & Latency Overhead |
|---|---|---|
| ![Leak vs Recall](outputs/chart1_leak_vs_recall.png) | ![Starvation Collapse](outputs/chart2_starvation_collapse.png) | ![Revocation & Latency](outputs/chart3_revocation_stale_acl.png) |

## Quickstart (100% Local CPU)

```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt

# 1. Generate the 240-chunk Helios Orbital Logistics corpus & 45 queries
python src/generate_corpus.py

# 2. Run all 4 retrieval modes + revocation test & write outputs/benchmark_results.json
python src/benchmark.py

# 3. Regenerate charts & architecture diagram
python src/gen_charts.py

# 4. Launch the live FastAPI Permission-Aware RAG Security Workbench (port 8583)
python app/workbench.py
# Open http://127.0.0.1:8583
```

## Project Layout

```text
81-permission-aware-rag-access-control/
├── README.md
├── requirements.txt
├── architecture.png
├── data/
│   ├── corpus.json                   # 240 multi-tier Helios Orbital Logistics chunks
│   └── queries.json                  # 45 labeled access-controlled queries across 5 buckets
├── src/
│   ├── generate_corpus.py            # Deterministic corpus + query generator
│   ├── policy_engine.py              # ReBAC tuple store + ABAC rules + wardowl 3.3.0 + Qdrant
│   ├── benchmark.py                  # 4-mode benchmark + revocation test + JSONL audit log
│   └── gen_charts.py                 # Dark-navy charts + architecture diagram
├── app/
│   └── workbench.py                  # Live FastAPI Security Workbench (port 8583)
└── outputs/
    ├── benchmark_results.json
    ├── chart1_leak_vs_recall.png
    ├── chart2_starvation_collapse.png
    ├── chart3_revocation_stale_acl.png
    ├── workbench_leak_collapse.png
    └── workbench_revocation.png
```
