# Lesson 87 — Data Catalogs & Lineage as the AI Context Layer (OpenMetadata, DataHub, OpenLineage)

Hands-on 100% local CPU lab showing why enterprise AI data agents fail on bare warehouse schemas and how **OpenLineage v2** (wire format) + a **Catalog & Column-Lineage Backend** (OpenMetadata / DataHub pattern) + a **built-in MCP Context Server** fix discovery, KPI accuracy, PII governance, and blast-radius impact analysis.

## Core Distinction: Wire Format vs Catalog Backend
- **OpenLineage** is the open **wire format** — a standard JSON `RunEvent` protocol emitted by Spark, dbt, Airflow, DuckDB, and Python jobs carrying `schema`, `columnLineage`, and `dataQualityAssertions` facets.
- **OpenMetadata** (2.0 shipped August 2026 with a built-in MCP server) and **DataHub** are the **catalog and lineage backends** that ingest those events, govern certifications/owners/PII/glossaries, and serve structured context to AI agents over MCP.

![End-to-End Context Layer Architecture](charts/chart3_context_architecture.png)

## Fictional Company & Local DuckDB Warehouse
- **Company:** Helios ColdChain Logistics (temperature-controlled pharmaceutical & biologics freight)
- **Warehouse (`DuckDB`, 18 tables):**
  - **Raw (4):** `raw_shipments` (5,000 rows, PII), `raw_sensor_telemetry` (12,000 readings), `raw_clinics` (120 clinics, PII), `raw_carrier_lanes` (36 lanes)
  - **Staging (3):** `stg_telemetry_agg`, `stg_clinics_enriched` (PII hashed), `stg_shipments_clean`
  - **Certified Gold & BI/ML (5):** `gold_coldchain_shipments`, `gold_lane_sla_daily`, `gold_clinic_retention`, `ml_excursion_risk_features`, `bi_exec_coldchain_kpis`
  - **Enterprise Lookalike Traps (6):** `shipments_v1_deprecated`, `shipments_tmp_backfill`, `coldchain_shipments_backup`, `lane_sla_legacy_mart`, `clinic_revenue_scratch`, `exec_kpis_staging_broken` (active OpenLineage `dataQualityAssertions` failure)
  - **Downstream BI & ML Assets (3):** `dashboard.exec_coldchain_overview`, `dashboard.carrier_sla_scorecard`, `ml_model.excursion_risk_xgb_v3`

## 3-Experiment, 40-Task Local CPU Benchmark

| Experiment | Bare `INFORMATION_SCHEMA` Agent | Context-Layer MCP Agent |
| --- | --- | --- |
| **Exp 1 · Table Discovery & Trust Selection** (16 tasks) | **6 / 16 (37.5%)** | **15 / 16 (93.8%)** |
| **Exp 2 · Semantic KPI SQL & PII Governance** (12 tasks) | **1 / 12 (8.3%)**, **4 / 4 PII leaks** | **12 / 12 (100.0%)**, **0 / 4 PII leaks** |
| **Exp 3 · Column Root-Cause & Blast Radius** (12 tasks) | Name Scan **19.7% F1** · Table-Only **12.9% Prec (22.3% F1)** | **100.0% Prec / 100.0% Rec (100.0% F1)** in **0.235 ms avg** |
| **Overall 40-Task Exact Pass Rate** | **7 / 40 (17.5%)** | **39 / 40 (97.5%)** |

![40-Task Benchmark Accuracy](charts/chart1_benchmark_accuracy.png)

![Column Blast Radius & Root Cause](charts/chart2_column_lineage_blast_radius.png)

## Interactive Context Layer & OpenLineage Explorer (Port 8589)

![Catalog & Trust Gate](screenshots/01_catalog_benchmark.png)

![Column Blast Radius & MCP](screenshots/02_column_lineage_mcp.png)

## Quickstart (100% Local CPU, Zero Paid Keys)

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# 1. Build 18-table DuckDB warehouse
python src/warehouse.py

# 2. Emit 12 OpenLineage v2.0.2 JSON RunEvents
python src/openlineage_emitter.py

# 3. Ingest into SQLite + NetworkX catalog backend (21 assets, 107 column-lineage edges)
python src/catalog_backend.py

# 4. Run the 40-task benchmark & regenerate charts
python src/benchmark.py
python src/charts.py

# 5. Launch the interactive Explorer at http://127.0.0.1:8589
python src/app.py
```

### Test the Runnable Stdio MCP Server

```bash
printf '{"jsonrpc":"2.0","id":1,"method":"tools/list"}\n{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"blast_radius_impact","arguments":{"table_name":"raw_sensor_telemetry","column_name":"temp_c"}}}\n' | python src/mcp_server.py
```
