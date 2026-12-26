# Lesson 107 — DuckDB as an Embedded Analytics Engine for AI Agents: Analyzing Local Parquet Files Without a Database Server (Hands-On)

> **Video:** [Watch Lesson 107 on YouTube](https://youtu.be/Dkl7XS7rUDU)

> **Data for AI** · 100% Local CPU · Zero Database Server · Zero Paid APIs
> **Fictional Enterprise:** Ironbark Cold-Chain Logistics (2,000,000 shipment telemetry rows across 12 Hive partitions & 84 Parquet row groups)

AI agents do not need a remote cloud warehouse or heavy database server to run fast analytical SQL over millions of rows — and loading large CSV or Parquet files into Pandas blows up RAM and latency. **DuckDB embedded in-process** executes vectorized columnar SQL directly over **Hive-partitioned local Parquet files** with **0 ms external server cold-start**, automatic **column projection + partition & row-group min-max pruning**, **zero-ETL multi-format joins** (Parquet + CSV + JSON), and strict **two-layer read-only sandbox guardrails** for untrusted agent-generated SQL.

---

## Architecture

![Embedded DuckDB Agent Architecture](diagrams/architecture_embedded_duckdb.png)

---

## Measured 100% Local CPU Benchmark Results

### Dataset & Local Storage Footprint (2,000,000 Rows)

| Local Storage Format | Size on Disk (MB) | Ratio vs Parquet | Build Time |
|---|---:|---:|---:|
| **Hive-Partitioned Parquet (12 partitions, 84 row groups, Snappy)** | **48.53 MB** | **1.00x** | 1.99 s |
| Flat CSV Baseline (2,000,000 rows) | 192.87 MB | 3.97x larger | 0.46 s |
| Indexed SQLite Row-Store (composite B-tree indexes) | 296.37 MB | 6.11x larger | 9.11 s |

---

### Exp 1 — Pandas vs SQLite Row-Store vs In-Process DuckDB (10 Analytical Agent Queries)

All three engines were benchmarked in **isolated worker processes** (clean `ru_maxrss` peak RAM measurement, **10/10 exact numeric parity** across window functions, cohort rollups, top-K rankings, and filtered aggregations):

| Engine | Load Time (ms) | p50 Latency (ms) | p95 Latency (ms) | Total 10Q Runtime (ms) | Peak Process RAM (MB) |
|---|---:|---:|---:|---:|---:|
| **DuckDB (Embedded on Partitioned Parquet)** | **0.0 ms** | **12.53 ms** | **35.81 ms** | **151.34 ms** | **201.73 MB** |
| Pandas (Parquet -> In-Memory DataFrame) | 1,294.45 ms | 61.95 ms | 333.35 ms | 2,413.99 ms *(incl. load)* | 1,093.90 MB |
| SQLite (Indexed Row-Store) | 0.0 ms | 559.12 ms | 1,414.76 ms | 6,032.44 ms | 131.13 MB |

- **44.62x faster p50** than indexed SQLite (**12.53 ms** vs **559.12 ms**)
- **15.95x faster end-to-end** than Pandas (**151.34 ms** vs **2,413.99 ms**) and **81.6% peak RAM reduction** (**201.73 MB** vs **1,093.90 MB**)
- **Hive Partition + Row-Group Min-Max Pruning:** **83 of 84 row groups skipped (98.81% pruned on disk)**, **2.59x scan speedup** (**6.53 ms** full 2M scan -> **2.52 ms** row-group pruned scan)

![Exp 1 Summary](charts/exp1_latency_ram.png)
![Exp 1 Per Query Race](charts/exp1_per_query_race.png)

---

### Exp 2 — Two-Layer Sandboxed Agent SQL Guardrails (20 Prompts: 10 Normal + 10 Adversarial)

| Metric | Measured Result |
|---|---:|
| Legitimate Analytical Agent Queries Allowed | **100.0% (10 / 10)** |
| Adversarial Agent SQL Prompts Blocked (Layer 1 SQL Validator) | **100.0% (10 / 10)** |
| Adversarial Prompts Independently Rejected (Layer 2 DuckDB `enable_external_access=false`) | **100.0% (10 / 10)** |
| External Database Server Cold-Start | **0.0 ms** *(45.01 ms in-process init, `memory_limit=512MB`, `threads=4`)* |

Blocked attack vectors include `read_text('/etc/passwd')`, `read_csv_auto('/etc/hosts')`, remote HTTP Parquet exfiltration, `COPY ... TO '/tmp/exfil.csv'`, `ATTACH`, `DROP VIEW`, multi-statement semicolon SQL injection, `INSTALL/LOAD httpfs`, `SET enable_external_access = true`, and `glob('/etc/*')` filesystem recon.

![Exp 2 Guardrails](charts/exp2_guardrails_matrix.png)

---

### Exp 3 — Zero-ETL Multi-Format Local Federation (Parquet + JSON + CSV)

Single analytical query joining **2M-row Hive-partitioned Parquet** (`shipments`) + **local CSV** (`depots.csv`) + **local JSON** (`carrier_contracts.json`, `sku_policies.json`) to compute contractual SLA penalty exposure (**100% penny-exact parity** across all 3 approaches):

| Approach | Total Time-to-Insight (ms) | Peak Process RAM (MB) | Relative Speed |
|---|---:|---:|---:|
| **DuckDB Zero-ETL Direct SQL** | **49.14 ms** | **210.32 MB** | **1.00x (Baseline)** |
| Pandas Load + Multi-Format Merge | 139.10 ms | 453.12 MB | 2.83x slower |
| SQLite ETL Staging + SQL Join | 2,666.17 ms | 322.66 MB | 54.26x slower |

![Exp 3 Federation](charts/exp3_zero_etl_federation.png)

---

## Interactive FastAPI Workbench (Port 8609)

Run the local **Embedded DuckDB Agent Analytics Workbench** with three interactive views:
1. **Engine Race Dashboard** (Pandas vs SQLite vs DuckDB latency, RAM, storage & federation)
2. **Parquet Partition & Row-Group Pruning Visualizer** (live 12-partition × 84-row-group grid + `EXPLAIN`)
3. **Sandboxed Agent SQL Runner** (safe & adversarial presets, Layer 1/2 verdicts, live `EXPLAIN` & results)

![Pruning Visualizer](screenshots/workbench_pruning_visualizer.png)
![Sandbox Runner](screenshots/workbench_sandbox_runner.png)

---

## Quick Start (100% Local CPU)

```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt

# 1. Generate the 2,000,000-row Hive-partitioned Parquet lake + CSV/SQLite/JSON baselines
python src/generate_lake.py

# 2. Run all 3 local CPU benchmark experiments
python src/benchmark.py

# 3. Regenerate charts & architecture diagram
python src/make_charts.py

# 4. Launch the interactive FastAPI Workbench on http://127.0.0.1:8609
python src/app.py
```
