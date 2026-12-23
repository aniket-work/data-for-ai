# Lesson 86 — Data Contracts (ODCS): YAML Schemas, CI Gates & AI-Ready Data

Hands-on 100% local CPU lab demonstrating the **Open Data Contract Standard (ODCS v3.0.2)** — graduated by Linux Foundation Bitol in July 2026 and placed in **Adopt** on the Thoughtworks Technology Radar in November 2026.

## Why ODCS Matters for AI Agents & Modern Pipelines
Bare warehouse DDL (`CREATE TABLE fct_chg_02 (amt_c INTEGER, e_wh INTEGER, st_cd INTEGER, drv_em VARCHAR)`) tells an LLM column types, never units, enum meanings, join keys, freshness SLAs, or PII boundaries.

An **ODCS v3.0.2 YAML contract** unifies schema, business semantics, executable SQL quality rules, freshness SLAs, and role-based PII policies in one version-controlled file that both **CI gates** and **AI agents** consume directly.

## Fictional Company & Local DuckDB Warehouse
- **Company:** Vespera Grid Mobility (urban e-cargo charging network across North America & Europe)
- **Warehouse (`DuckDB`):**
  - `dim_hub_01` (24 charging hubs; `mgr_em` restricted PII)
  - `dim_flt_03` (45 fleet accounts; `tier_cd` T1/T2/T3; `tax_id` restricted PII)
  - `fct_chg_02` (6,000 charging sessions; `e_wh` in Wh, `amt_c` in USD cents, `dur_s` in seconds, `st_cd` 1..4; `drv_em` & `drv_ph` restricted PII)
  - `fct_inc_04` (420 battery thermal & fault incidents; `tmp_dc` in deci-Celsius, `sev_lv` 1..4)

## 3-Part Benchmark Results (100% Local CPU)

| Experiment | Baseline | With ODCS v3.0.2 Contract |
| --- | --- | --- |
| **Exp 1 · CI Breaking-Change Gate** (6 injected upstream failures) | **0 / 6 caught (0.0%)** — silent KPI poisoning & PII exposure | **6 / 6 caught (100.0%)** pre-merge in **9.56 ms avg** |
| **Exp 2 · AI Text-to-SQL** (36 live DuckDB queries across 6 categories) | **7 / 36 (19.4%)** — 12 unit errors, 9 enum errors, 2 wrong joins, **6 PII leaks** | **36 / 36 (100.0%)** exact parity, **0 PII leaks** |
| **Exp 3 · Contract-Driven Pipeline Codegen** | Hand-coded SQL views & tests (drift-prone) | **4 semantic views + 24/24 quality & SLA checks + 4 PII cols redacted** in **28.7 ms** |

### Charts
![Exp 1 CI Gate](charts/chart_exp1_ci_gate.png)
![Exp 2 Text-to-SQL](charts/chart_exp2_text2sql.png)
![Exp 3 Pipeline Codegen](charts/chart_exp3_codegen.png)

## Quick Start (Zero Paid API Keys)
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install duckdb pyyaml pydantic jsonschema fastapi uvicorn matplotlib pillow numpy

# 1. Build DuckDB warehouse & run all 3 experiments
python src/generate_warehouse.py
python src/benchmark.py

# 2. Regenerate charts
python src/gen_charts.py

# 3. Launch the interactive ODCS Data Contract Workbench on port 8588
python src/app.py
# Open http://127.0.0.1:8588
```

## Folder Structure
- `contracts/` — 4 ODCS v3.0.2 YAML contracts (`charging_hubs`, `fleet_accounts`, `charging_sessions`, `battery_incidents`)
- `src/` — DuckDB warehouse generator, ODCS parser/validator/codegen engine, 36-query Text-to-SQL evaluator, benchmark runner, chart generator, FastAPI workbench (port 8588)
- `data/` — `benchmark_results.json` and auto-generated `generated_semantic_views.sql`
- `charts/` — Publication-grade benchmark charts
- `screenshots/` — Workbench UI screenshots (CI Gate, Text-to-SQL Comparator, YAML Inspector & Codegen)
