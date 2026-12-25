# Lesson 90 — Python-Native Data Ingestion with dlt (and Airbyte)

> **Core idea:** `dlt` (data load tool) is an open-source **Python library you embed** inside your scripts, notebooks, serverless functions, or AI agents — **not a platform you operate** (the key architectural contrast with **Airbyte** and **Fivetran**).

- **Video:** [Watch Lesson 90 on YouTube](https://youtu.be/uUbXNucuXTg)
- **Fictional Scenario:** **Sunstone Roastery** — a specialty coffee roaster with a paginated REST Orders API returning deeply nested JSON (`orders` → `line_items` → `lot_tags` + `shipment_events`) and evolving upstream schemas.
- **Stack:** Real `dlt[duckdb]` (`dlt 1.34.0` + `DuckDB 2.0.1`), FastAPI + Uvicorn (port `8592`), Matplotlib — 100% local CPU, zero cloud accounts, zero Docker, zero API keys.

---

## Key Benchmark Results (Local CPU)

### Experiment 1 — Hand-Rolled Python ETL vs Real `dlt[duckdb]`
| Metric / Injected Failure | Hand-Rolled Python ETL | Real `dlt[duckdb]` (v1.34.0) |
| --- | --- | --- |
| Pipeline Code Size | 94 LOC | **22 LOC** (4.3× less code) |
| DuckDB Relational Tables Created | 1 flat table (JSON text blobs) | **5 auto-normalized tables** (`_dlt_id` / `_dlt_parent_id`) |
| Mid-Batch Crash + Retry (400 orders) | **33.33% duplicates** (600 rows) | **0.0% duplicates** (400 rows via `merge` + cursor) |
| Drift 1: New Nested Field (`loyalty_tier`, `delivery_instructions`) | Silently dropped | **Auto-evolved** (new columns added) |
| Drift 2: New Child Array (`promo_discounts[]`) | Silently dropped | **Auto-normalized** (`orders__promo_discounts`, 100 rows) |
| Drift 3: Breaking Type (`order_total_usd` → `"19.50 USD"`) | **Crashed** (`ValueError`) | `evolve`: safe variant `order_total_usd__v_text` · `freeze`: cleanly halted at normalize |

![Experiment 1: Hand-Rolled ETL vs dlt[duckdb]](charts/chart1_drift_and_duplicates.png)

### Experiment 2 — Full Refresh (`replace`) vs 5% Incremental Delta (`merge` + `dlt.sources.incremental`)
| Dataset Orders | Normalized Rows (5 Tables) | Full Refresh | Incremental (5% Delta) | Speedup | Duplicates |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 5,000 | 53,329 | 3.103 s | **0.535 s** | **5.80×** | 0 |
| 10,000 | 106,662 | 5.911 s | **0.734 s** | **8.05×** | 0 |
| 15,000 | 160,000 | 9.025 s | **1.039 s** | **8.69×** | 0 |
| 25,000 | 266,662 | 14.956 s | **1.422 s** | **10.52×** | 0 |

![Experiment 2: Incremental Cursor vs Full-Refresh Scaling](charts/chart2_incremental_scaling.png)

### Experiment 3 — Honest Architecture Matrix (`dlt` vs Airbyte vs Fivetran)
- **Pick `dlt`** when you are a Python/AI team ingesting custom REST APIs, deeply nested JSON, webhooks, or internal services, or embedding ingestion inside serverless functions, CI/CD, and AI agents (0 MB idle platform RAM, LLM-native workflow).
- **Pick Airbyte** when you need **700+ prebuilt connectors** (Salesforce, HubSpot, Stripe, Postgres/MySQL CDC) and a shared UI / Connector Builder for a broader analytics team.
- **Pick Fivetran** when zero-maintenance vendor SLAs outweigh monthly active row (MAR) pricing.

![Experiment 3: dlt vs Airbyte vs Fivetran](charts/chart3_dlt_vs_airbyte_matrix.png)

---

## Interactive Explorer (Port 8592)

![Sunstone Roastery dlt Explorer — Nested JSON to Normalized DuckDB](screenshots/ui_1_normalize.png)

---

## Reproduce Locally in 60 Seconds

```bash
python3 -m venv venv && source venv/bin/activate
pip install "dlt[duckdb]" fastapi uvicorn matplotlib

# 1. Run all 3 real dlt[duckdb] benchmarks
python src/run_benchmarks.py

# 2. Regenerate the 3 charts
python src/gen_charts.py

# 3. Launch the interactive dlt Ingestion & Schema Evolution Explorer
cd src && uvicorn explorer_app:app --port 8592
# Open http://127.0.0.1:8592
```

## Folder Layout
- `src/mock_api.py` — Deterministic Sunstone Roastery nested Orders API generator with 3 schema-drift toggles
- `src/hand_rolled_etl.py` — 94-line naive DuckDB Python ETL baseline
- `src/dlt_pipeline.py` — Real `dlt[duckdb]` pipeline with `merge`, `dlt.sources.incremental`, and `schema_contract`
- `src/run_benchmarks.py` — Runs Experiments 1, 2, and 3 and writes `data/benchmark_results.json` & `data/normalized_schema.json`
- `src/gen_charts.py` — Generates all 3 benchmark charts
- `src/explorer_app.py` — Interactive 4-tab FastAPI Explorer (port 8592)
- `data/`, `charts/`, `screenshots/` — Recorded outputs & visuals
