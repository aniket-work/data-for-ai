# Lesson 85: LLMs Inside SQL (Snowflake, BigQuery, Databricks & Azure SQL)

Run LLMs directly on warehouse tables with a single SQL query — **without triggering a $26,000+ cloud token bill**.

This lesson builds a **100% local CPU DuckDB AISQL engine** registering Snowflake-style SQL operators (`AI_COMPLETE`, `AI_FILTER`, `AI_CLASSIFY`, `AI_JOIN`, `AI_REDACT`) backed by local FastEmbed (`BAAI/bge-small-en-v1.5`) embeddings and optional local OpenAI-compatible inference (`AISQL_LLM_BASE_URL`), and benchmarks **4 production cost & privacy patterns** on a fresh fictional company (**CinderPeak Field Services**: 2,000 commercial HVAC/refrigeration tickets, 50 replacement parts, 8 SLA policies).

## Key Benchmark Results (Local CPU DuckDB 2.0.1)

| Experiment | Naive Pattern | Optimized Pattern | Measured Impact |
| :--- | :--- | :--- | :--- |
| **Exp 1: Predicate Pushdown** (2,000 tickets) | Staging `AI_FILTER` first: **2,000 calls** ($0.858, F1 1.00) | `WHERE` CTE first: **61 calls** ($0.026, F1 1.00) | **-96.95% LLM calls**, 100% exact parity (Pure SQL `LIKE` = 0.903 F1) |
| **Exp 2: Cartesian `AI_JOIN` Trap** (200 × 50) | Bare `AI_JOIN`: **10,000 pairs** ($5.35, F1 0.794) | Vector Top-2 blocking + `AI_JOIN`: **400 pairs** ($0.23, F1 0.800) | **-96.0% LLM calls** (-95.7% cost) & **higher F1** |
| **Exp 3: Model Cascade** (500 tickets, 5 classes) | Large LLM 100% rows: **99.6% acc** ($0.235) | Small → Large on margin < 0.045 (19.4% esc): **99.6% acc** ($0.058) | **-75.2% cost** at identical 99.6% accuracy (Pure SQL `LIKE` = 75.0%) |
| **Exp 4: `AI_REDACT` Before `AI_COMPLETE`** (300 rows) | Unredacted: **117 / 117** synthetic PII rows leaked | `AI_COMPLETE(AI_REDACT(text))`: **0 / 117** leaked | **100.0% PII removal** & **-2.18%** input tokens |

### Cost Explosion Scaling (`1,000 → 100,000 → 1,000,000` Rows)

| Query Pattern | 1,000 rows | 100,000 rows | 1,000,000 rows |
| :--- | ---: | ---: | ---: |
| Pure SQL Baseline | $0.002 | $0.20 | $2.00 |
| Optimized `WHERE` + `AI_FILTER` | $0.01 | $1.31 | $13.07 |
| Confidence Cascade `AI_CLASSIFY` | $0.12 | $11.63 | $116.29 |
| Naive `AI_FILTER` (No Pushdown) | $0.43 | $42.92 | $429.22 |
| Vector-Blocked `AI_JOIN` (Top-2) | $1.15 | $115.35 | $1,153.49 |
| **Naive Cartesian `AI_JOIN` (50 parts)** | **$26.77** | **$2,676.67** | **$26,766.75** |

## Charts & Interactive Workbench

- `charts/chart1_pushdown_and_join.png` — Exp 1 Predicate Pushdown (-96.95%) & Exp 2 Vector-Blocked `AI_JOIN` (-96.0%)
- `charts/chart2_model_cascade.png` — Exp 3 Confidence-Gated Model Cascade (99.6% acc, -75.2% cost)
- `charts/chart3_cost_scaling.png` — Log-scale cost explosion across 1k, 100k, and 1M rows
- `charts/chart4_redact_pii.png` — Exp 4 `AI_REDACT` PII removal (117 → 0 leaks, -2.18% tokens)
- `screenshots/lab_runner.png`, `lab_redact.png`, `lab_cost.png` — Interactive FastAPI AISQL Workbench (port 8587)

## Quickstart (100% Local CPU, Zero API Keys)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 1. Generate the CinderPeak Field Services DuckDB warehouse (2,000 tickets, 50 parts)
python src/generate_warehouse.py

# 2. Run all 4 AISQL benchmarks & cost projections
python src/benchmark.py

# 3. Regenerate the 4 charts
python src/gen_charts.py

# 4. Launch the interactive FastAPI AISQL Operator & Cost Lab on port 8587
cd src && uvicorn app:app --host 127.0.0.1 --port 8587
```

## Cloud Warehouse Syntax Reference

See `src/warehouse_syntax.py` (and Tab 3 of the FastAPI Lab) for side-by-side production queries across:
- **Snowflake Cortex AISQL:** `AI_COMPLETE`, `AI_FILTER`, `AI_CLASSIFY`, `AI_JOIN`, `AI_REDACT`
- **Google BigQuery:** `AI.GENERATE`, `AI.GENERATE_BOOL`, `AI.GENERATE_TABLE`
- **Databricks SQL:** `ai_query`, `ai_classify`, `ai_mask`, `ai_summarize`
- **Azure SQL / Fabric:** `AI_GENERATE_EMBEDDINGS`, `sp_invoke_external_rest_endpoint`
