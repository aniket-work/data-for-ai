# Lesson 70 — Embeddings, Rerankers & Late Interaction (ColBERT, ColPali & Matryoshka)

**Watch the video:** [Embeddings, Rerankers & Late Interaction: ColBERT, ColPali & Matryoshka (Hands-On)](https://youtu.be/wz53HeRjcpk)

Hands-on local benchmark comparing **single-vector dense embeddings**, **Matryoshka Representation Learning (MRL)**, **ColBERT v2.0 token-level late interaction (MaxSim)**, **cross-encoder reranking (BGE-reranker-base)**, and **ColPali-style visual patch late interaction** on the fictional **Vespera Precision Optics** technical corpus — 100% local on CPU via ONNX Runtime with zero paid cloud keys.

![Architecture](architecture.png)

## Why This Matters

Standard single-vector bi-encoders mean-pool an entire technical document into one fixed vector. That works well for broad topic similarity, but blurs exact lexical details like part numbers (`VX-4420-D` vs `VX-4420-A`), tolerances (`±0.08 µm` vs `±0.80 µm`), and fault codes (`ERR-OPT-490` vs `ERR-OPT-409`).

This lesson builds a reproducible 80-document, 24-query technical benchmark plus 12 rendered visual specification sheets (tables + thermal drift bar charts) and compares all four modern retrieval upgrades head to head.

## Verified Local Benchmark Results (Vespera Precision Optics)

| Retrieval Pipeline | Recall@1 | Recall@3 | MRR@5 | Latency / Query (CPU) | Hot RAM @ 1M Docs |
|---|---:|---:|---:|---:|---:|
| Dense 768-d (`nomic-embed-text-v1.5`) | 54.2% | 75.0% | 0.6493 | 11.2 ms | 2.86 GB |
| Matryoshka 64-d → 768-d Coarse-to-Fine | 54.2% | 75.0% | 0.6493 | 10.7 ms | **0.24 GB (12× smaller)** |
| MRL-64 Top-15 → ColBERT MaxSim Rerank | 91.7% | 91.7% | 0.9167 | 25.1 ms | 0.24 GB hot |
| **ColBERT v2.0 Late Interaction (MaxSim)** | **100.0%** | **100.0%** | **1.0000** | **15.8 ms** | ~20.8 GB (fp16, 87.2 tok/doc) |
| **Dense 768 Top-15 → BGE-Reranker-Base** | **100.0%** | **100.0%** | **1.0000** | **474.2 ms** | 2.86 GB + Cross-Encoder |

### Visual Spec-Sheet Retrieval (12 Rendered Calibration Tables & Charts)

| Visual Retrieval Approach | Recall@1 | Recall@3 | MRR@5 |
|---|---:|---:|---:|
| Flat OCR + Single Pooled Vector | 58.3% | 91.7% | 0.7083 |
| **ColPali-Style Patch-Grid MaxSim** | **100.0%** | **100.0%** | **1.0000** |

## Quick Start

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# 1. Run the complete local ONNX benchmark (writes results.json + spec_pages/)
python benchmark.py

# 2. Launch the interactive Retrieval & Reranker Workbench on http://127.0.0.1:8570
python app.py
```

## Files

- `corpus.py` — 80 Vespera Precision Optics technical documents & 24 ground-truth engineering queries
- `visual_pages.py` — Renders 12 engineering spec-sheet PNGs (tables + bar charts) and builds OCR vs spatial patch views
- `benchmark.py` — Head-to-head ONNX benchmark (`nomic-embed-text-v1.5`, `colbert-ir/colbertv2.0`, `BAAI/bge-reranker-base`)
- `app.py` — FastAPI Retrieval & Reranker Workbench UI on port `8570`
- `results.json` — Verified local benchmark output
- `architecture.png` — End-to-end two-stage retrieval & late-interaction architecture
