# Lesson 83: RAG Over Spreadsheets and Tables (Adaptive SQL + Vector Router)

> **Data for AI** — Lesson 83 Hands-On Code, 5 Messy Enterprise `.xlsx` Workbooks & 100% Local CPU Benchmark
> Video: *(publishing shortly)*

Enterprise Excel workbooks break **both** plain text RAG and rigid SQL views:
- **Plain text chunking fails** because multi-row merged headers, unit annotations (`$K` vs `$M`, `MT` vs `kg`), embedded `Subtotal` / `Grand Total` rows, and narrative footnotes get severed across fixed-size chunks.
- **Rigid static SQL views also fail** because regional and quarterly workbooks suffer schema drift (renamed columns like `Rev_USD_M` / `Turnover_M_USD`, executive KPI blocks pushing headers down, extra `Promo_Discount` columns, blank spacer columns), vertically merged category cells become `NULL`, and footnotes/policies never enter SQL tables.

This lesson builds a **100% local CPU** benchmark for **Boreal Harvest Foods** (5 messy `.xlsx` workbooks, 9 sheets, 40 labeled ground-truth questions across 5 buckets) comparing:
1. **Naive Text Chunking + Vector RAG** (`BAAI/bge-small-en-v1.5` via FastEmbed + in-memory Qdrant)
2. **Rigid Static SQL View** (DuckDB assuming the North America Q1 schema)
3. **Adaptive Hybrid Table-RAG Agent** (structure-aware unmerging + unit & schema catalog + 4/4 Grand Total checksums + DuckDB normalized tables + Qdrant footnote/policy index + lightweight per-question `SQL` / `SEMANTIC` / `HYBRID` router)

---

## 100% Local CPU Benchmark Results (40 Questions, 5 Buckets)

| System | Overall Pass | Exact Numerical Acc | Unit-Error Rate (↓) | Schema-Failure Rate (↓) | Hybrid 'Why' Completeness | p50 Latency |
|---|---:|---:|---:|---:|---:|---:|
| **1. Naive Text Chunking + Vector RAG** | 22.5% | 15.2% | 30.0% | 0.0% | 0.0% | 3.90 ms |
| **2. Rigid Static SQL View (DuckDB)** | 17.5% | 27.3% | 25.0% | 30.0% | 0.0% | < 0.1 ms |
| **3. Adaptive Hybrid Table-RAG Agent** | **97.5%** (39/40) | **100.0%** | **0.0%** | **0.0%** | **87.5%** | **1.11 ms** |

### Breakdown by Question Bucket (8 Questions Each)

| Bucket | Naive Chunking | Rigid SQL View | Adaptive Hybrid Table-RAG |
|---|---:|---:|---:|
| Exact Aggregation (NA Q1) | 25.0% | 87.5% *(misses merged Berries)* | **100.0%** |
| Unit-Sensitive (`$K`+`$M`, `MT`+`kg`) | 0.0% | 0.0% | **100.0%** |
| Cross-Schema (Europe + NA Q2) | 0.0% | 0.0% | **100.0%** |
| Footnote & Policy Lookup | 87.5% | 0.0% | **100.0%** |
| Hybrid 'Why' (SQL + Footnotes) | 0.0% | 0.0% | **87.5%** |

- **Router Accuracy:** **100.0%** (40/40 routes exact: 24 `SQL`, 8 `SEMANTIC`, 8 `HYBRID`)
- **Reconciliation Checksums:** **4/4 matched** (`parsed fact sum == workbook Grand Total` to the exact dollar)
- **Candid Miss (Q36):** On *"How much did Iberia Frozen Gross Sales fall from Q1 to Q2 in USD, and why did its spoilage breach SLA?"*, DuckDB computed the exact drop (`-$120,000 USD`), while unfiltered Qdrant Top-3 returned Canada West's spoilage note instead of Iberia's heatwave note — illustrating why production Hybrid Table-RAG should pass territory/quarter metadata filters (or pair BM25 + dense vectors) into the semantic leg.

---

## Charts & Interactive Workbench (Port 8585)

![Pass Rate by Bucket](outputs/chart_bucket_accuracy.png)
![Accuracy vs Production Failure Modes](outputs/chart_failure_modes.png)
![Router Distribution & CPU Latency](outputs/chart_routing_latency.png)

---

## Quickstart (100% Local CPU, Zero API Keys)

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# 1. Regenerate the 5 messy Boreal Harvest Foods .xlsx workbooks & 40 questions
python src/generate_workbooks.py

# 2. Run the 3-system local CPU benchmark & generate charts
python src/benchmark.py
python src/make_charts.py

# 3. Launch the interactive FastAPI Spreadsheet RAG Workbench on port 8585
python app/server.py
# Open http://127.0.0.1:8585
```

---

## Folder Contents

- `data/` — 5 messy `.xlsx` workbooks + `ground_truth_questions.json`
- `src/generate_workbooks.py` — Generates the `.xlsx` workbooks with real merged cells, 3-row headers, mixed units, subtotals, and footnotes
- `src/table_parser.py` — Structure-aware unmerging, unit catalog extraction, heterogeneous schema mapping, DuckDB loader & Grand Total checksums
- `src/benchmark.py` — Runs all 3 systems locally on CPU and writes `outputs/benchmark_results.json`
- `src/make_charts.py` — Generates the 3 benchmark charts in `outputs/`
- `app/server.py` — Local FastAPI Spreadsheet RAG Workbench (port `8585`)
