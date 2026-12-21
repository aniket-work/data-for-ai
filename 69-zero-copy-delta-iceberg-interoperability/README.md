# Lesson 69 · Zero-Copy Interoperability: Delta Lake, Iceberg, and Cross-Platform Access

![Lesson 69 Thumbnail](thumbnail.jpg)

> **Video:** [Watch Lesson 69 on YouTube](https://youtu.be/qHuEgQGd3Bk) · **Runtime:** 11:19 · **100% local, zero paid cloud keys**

At the fictional global maritime operator **Tidecrest Maritime**, the exact same 250,000 container shipments were copied three times every night across Delta Lake, Apache Iceberg, and BI exports — tripling storage costs and causing hours of dashboard drift.

This hands-on lesson unpacks how modern lakehouses achieve **zero-copy interoperability** across Delta Lake and Apache Iceberg — including Unity Catalog Open APIs, bidirectional Azure Databricks and Microsoft Fabric zero-copy, and Snowflake and Google Cloud on Iceberg REST — and builds a runnable local implementation with **Delta Lake, PyIceberg, Polars, DuckDB, and FastAPI**.

## Architecture

![Zero-Copy Lakehouse Interoperability Architecture](architecture.png)

## Live Zero-Copy Interop Control Plane (Port 8569)

![Zero-Copy Interop Control Plane Dashboard](dashboard.png)

## Verified Local Benchmark Results

| Metric | Value | Notes |
| --- | --- | --- |
| Physical Parquet copy (shared) | **4.90 MB** (`5,140,844 B`) | 5 Parquet files, 265,000 rows after +15,000 streaming append |
| Parquet bytes duplicated | **0 bytes** | OS Linux inode audit: `all_inodes_match = True` across Delta, Iceberg & Delta Sharing |
| Delta `_delta_log` metadata | **13.2 KB** | JSON commits for `shipments` + `corridor_sla_mv` |
| Iceberg v2 metadata overhead | **44.0 KB** | **0.876%** of Parquet size (JSON snapshots + Avro manifests) |
| Storage vs traditional 3-copy ETL | **4.96 MB vs 14.75 MB** | **66.4% storage saved** immediately |
| Incremental streaming + MV sync | **148.8 ms** | +15,000 rows (66.7 ms) + MV refresh (23.7 ms) + UniForm sync (148.8 ms) |

### Cross-Engine Live Query Parity (Post-Streaming v1 — 265,000 Rows)

| Engine | Open Protocol | Rows | Freight Revenue | Demurrage Fees | Cold-Chain Breaches | Latency | Drift |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Polars** | Delta Lake (`_delta_log`) | 265,000 | $3,415,441,105.69 | $99,150,167.49 | 6,569 | 7.1 ms | **0.00%** |
| **PyIceberg** | Iceberg REST Catalog API | 265,000 | $3,415,441,105.69 | $99,150,167.49 | 6,569 | 71.1 ms | **0.00%** |
| **DuckDB (Delta)** | `delta_scan()` | 265,000 | $3,415,441,105.69 | $99,150,167.49 | 6,569 | 9.0 ms | **0.00%** |
| **DuckDB (Iceberg)** | `iceberg_scan()` | 265,000 | $3,415,441,105.69 | $99,150,167.49 | 6,569 | 8.8 ms | **0.00%** |

## Quick Start (Zero Paid Cloud Keys)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Run the complete end-to-end benchmark (write Delta -> UniForm Iceberg bridge -> 4-engine verify -> streaming + MV refresh)
python run_all.py

# Start the live Iceberg REST Catalog + Delta Sharing server & dashboard on http://127.0.0.1:8569
python 03_interop_catalog_server.py
```

## Files in This Folder

- `common.py` — Deterministic Tidecrest Maritime dataset generator (250k base + 15k live streaming arrivals) and Linux inode/byte audit helpers.
- `01_write_delta_lakehouse.py` — Writes ONE physical copy of Parquet files into Delta Lake (`shipments` + `corridor_sla_mv` materialized view).
- `02_uniform_iceberg_bridge.py` — Translates Delta `_delta_log` active Parquet paths into real Iceberg v2 metadata (`pyiceberg` `add_files`) with 0 bytes duplicated.
- `03_interop_catalog_server.py` — Local FastAPI server (port `8569`) exposing Iceberg REST Catalog v1 (`/v1/namespaces/tidecrest/tables/{table}`), Delta Sharing (`/shares/tidecrest_share/...`), and the live Control Plane dashboard.
- `04_cross_engine_and_streaming_demo.py` — Queries the exact same single Parquet copy from Polars, PyIceberg (via REST API), and DuckDB (`delta_scan` + `iceberg_scan`), streams +15,000 rows + MV refresh, and saves verified metrics to `results.json`.
- `run_all.py` — One-command runner for steps 1–4.
