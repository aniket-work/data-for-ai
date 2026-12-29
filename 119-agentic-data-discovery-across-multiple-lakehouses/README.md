# Lesson 119 · Agentic Data Discovery Across Multiple Lakehouses: Fabric, Iceberg & Object Storage

> **Video:** [Watch Lesson 119 on YouTube](https://youtu.be/Trkg7aEPa6o)

> **Data for AI** · 100% local CPU runnable build, 3-zone multi-lakehouse dataset generator, 25-task 3-experiment benchmark, and interactive FastAPI Workbench (port `8621`). Zero paid cloud APIs.

![Architecture Diagram](diagrams/multi_lakehouse_architecture.png)

## What You Will Build

Enterprise datasets rarely live in a single warehouse. Commercial and finance tables live in **Microsoft Fabric / OneLake (Delta)**, operational ledgers live in **Apache Iceberg catalogs**, and streaming telemetry, tickets, and external feeds land in **S3/ADLS Object Storage (Parquet & NDJSON)**.

This lesson builds a complete local **Agentic Multi-Lakehouse Data Discovery & Zero-Copy Federated Query Engine** for **Tidewater Logistics** (**36 datasets**, **111,548 rows**, including **12 stale/deprecated shadow decoy tables**):

1. **Unified 3-Zone Metadata Harvester (`src/discovery_agent.py`):** Parses native Delta `_delta_log` JSON commits, Iceberg `v1.metadata.json` + manifest lists, and Object Storage `_catalog_manifest.json` sidecars into a single **SQLite Federated Catalog** (`data/federated_catalog.db`) in **616.23 ms**.
2. **Semantic Ranker & Strict Freshness/Shadow-Decoy Gate:** Scores candidates across all 3 zones using domain concepts and schemas while blocking **100.0%** of `stale`, `deprecated`, and `draft` shadow tables with a full rejection audit log.
3. **Join-Key Compatibility Verifier & 1-Hop Bridge Resolver:** Verifies type match, exact value containment, Jaccard similarity, and cardinality (`1:1` > `1:N`/`N:1` > `N:M`) to bridge mismatched column names automatically (`cust_id` <-> `account_uuid` <-> `client_key`; `shipment_ref` <-> `ship_id` <-> `tracking_no`; `hub_code` <-> `port_id` <-> `facility_code`; `carrier_code` <-> `carrier_id` <-> `vendor_code`) and pulls in canonical bridge tables when needed.
4. **Unit Normalization Guardrails & Zero-Copy Federated DuckDB SQL:** Applies catalog-driven unit conversions (`freight_cost_cents / 100.0` -> USD, `duty_eur * 1.08` -> USD, `co2_grams / 1000.0` -> kg CO2) and queries all 3 zones directly via `read_parquet` / `read_json_auto` with zero staging ETL.
5. **Interactive Multi-Lakehouse Discovery Workbench (`src/app.py`, port `8621`):** 3-zone catalog browser, ranked discovery with blocked-decoy badges, verified join-key compatibility matrix, and live federated result preview.

## Benchmark Results (25 Cross-Lakehouse Tasks · Local CPU)

### Exp 1 — Cross-Lakehouse Discovery Recall, Stale-Decoy Rejection & Federated Join Success

| System | Target Table Recall | Stale-Decoy Rejection | Federated Join Success |
|---|---:|---:|---:|
| Keyword Table-Name Search Baseline | 87.9% (58/66) | 4.0% (1/25) | 4.0% (1/25) |
| Single-Lakehouse Isolated (Fabric Only) | 34.8% (23/66) | 100.0% (25/25) | 0.0% (0/25) |
| **Agentic Multi-Lakehouse Discovery** | **100.0% (66/66)** | **100.0% (25/25)** | **100.0% (25/25)** |

![Exp 1 Accuracy](charts/exp1_discovery_accuracy.png)

### Exp 2 — Zero-Copy Federated Correctness & Schema-Mismatch Guardrails
- **30/30 (100.0%)** mismatched cross-zone join-key bridges verified automatically.
- **25/25 (100.0%)** exact zero-copy federated reconciliation vs. **24.0%** unguarded baseline.
- Prevented **100.0x** raw cents inflation (`freight_cost_cents` -> USD) and **84.7%** billing error from shadow decoy `fl_invoices_legacy_2024`.

![Exp 2 Guardrails](charts/exp2_guardrails_reconciliation.png)

### Exp 3 — Local CPU Latency Breakdown
- **Metadata Harvest (all 36 datasets across 3 zones):** `616.23 ms`
- **Semantic Discovery + Decoy Gate:** `11.21 ms` p50 (`87.27 ms` p95)
- **Join-Key Overlap Verification:** `1.94 ms` p50 (`3.91 ms` p95)
- **Zero-Copy Federated DuckDB SQL:** `25.64 ms` p50 (`50.97 ms` p95)
- **End-to-End Multi-Lakehouse Execution:** `41.47 ms` p50 (`116.68 ms` p95)

![Exp 3 Latency](charts/exp3_latency_breakdown.png)

## Live FastAPI Discovery Workbench (Port 8621)

![Catalog Browser](screenshots/workbench_catalog.png)

![Federated Matrix & Results](screenshots/workbench_federated.png)

## Quickstart (100% Local CPU)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 1. Generate all 36 on-disk datasets across Fabric OneLake, Apache Iceberg & Object Storage
python src/lakehouse_builder.py

# 2. Run the 25-task 3-experiment benchmark & render charts
python src/benchmark.py

# 3. Launch the interactive Multi-Lakehouse Discovery Workbench on http://127.0.0.1:8621
python src/app.py
```
