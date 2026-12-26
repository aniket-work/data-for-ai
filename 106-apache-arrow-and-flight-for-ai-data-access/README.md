# Lesson 106 · Apache Arrow & Flight for AI Data Access: Zero-Copy Streaming (Hands-On)

> **Video:** [Watch Lesson 106 on YouTube](https://youtu.be/pQ2CXTmvJZE) · **Duration:** 10:30 · **100% Local CPU**

Pulling analytical datasets into AI agents over classic JSON REST APIs or row-based database cursors imposes a massive **serialization tax** — row-by-row UTF-8 encoding, bloated wire payloads, and huge Python dictionary memory spikes.

In this hands-on lesson, we build a complete local **Apache Arrow Flight gRPC Server**, a **FastAPI REST / Streaming NDJSON comparison server**, a **Zero-Copy DuckDB Agent Query Runner**, and an interactive **Arrow Flight AI Data Access Workbench** for the fictional enterprise **Meridian Telemetry & Freight Systems** (500,000 cold-chain intermodal shipment telemetry rows across 4 regional hub partitions: `NA-EAST`, `NA-WEST`, `EU-CENTRAL`, `APAC-SOUTH`).

![Architecture Diagram](diagrams/architecture.png)

## 3-Experiment Local CPU Benchmark Results

All numbers below were measured locally on CPU against live servers (Arrow Flight gRPC on port `8816`, FastAPI REST on port `8608`), with wall-clock latency measured cleanly without profiler overhead and peak client memory measured in a dedicated `tracemalloc` pass.

### Experiment 1 · Transport & Serialization Tax (50k → 250k → 500k Rows)

| Rows | JSON REST Latency (Wire / RAM) | Streaming NDJSON Latency (Wire) | Apache Arrow Flight DoGet (Wire / RAM) | Flight vs JSON Speedup | Wire Reduction | RAM Reduction |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 50,000 | 394.96 ms (13.83 MB / 68.60 MB) | 503.89 ms (13.78 MB) | **11.68 ms** (4.81 MB / 4.81 MB) | **33.8x** | -65.2% | -93.0% |
| 250,000 | 1,490.55 ms (69.40 MB / 343.02 MB) | 2,253.75 ms (69.15 MB) | **35.91 ms** (24.07 MB / 24.07 MB) | **41.5x** | -65.3% | -93.0% |
| 500,000 | 3,258.79 ms (139.68 MB / 688.53 MB) | 4,456.73 ms (139.18 MB) | **29.90 ms** (48.91 MB / 48.91 MB) | **109.0x** | -65.0% | -92.9% |

At 500,000 rows, Apache Arrow Flight sustains **16.72 million rows/sec** compared to **153,431 rows/sec** over JSON REST.

![Experiment 1 Chart](charts/exp1_serialization_tax.png)

### Experiment 2 · 4-Partition Parallel `GetFlightInfo` + Column Projection & Predicate Pushdown

Agent task: retrieve all **27,266 SLA breach rows** across 6 projected columns (`shipment_id`, `hub_code`, `cargo_class`, `transit_delay_min`, `freight_cost_usd`, `sla_breach`).

| Mode | Latency (ms) | Wire Payload (MB) | Rows Transferred | Speedup vs JSON | Wire Reduction |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Full JSON REST + Client Filter | 3,203.04 ms | 139.68 MB | 500,000 | 1.0x | 0.0% |
| Single-Stream Full Arrow Flight | 25.56 ms | 48.91 MB | 500,000 | 125.3x | -65.0% |
| **4-Partition Parallel Flight + Pushdown** | **17.36 ms** | **1.42 MB** | **27,266** | **184.6x** | **-99.0%** |

![Experiment 2 Chart](charts/exp2_parallel_pushdown.png)

### Experiment 3 · Zero-Copy Arrow → DuckDB Agent Analytical Queries (500k Rows)

| Query | Description | JSON + Materialize E2E | Flight + Zero-Copy DuckDB E2E | DuckDB SQL Only | E2E Speedup | Exact Parity |
| :--- | :--- | ---: | ---: | ---: | ---: | :---: |
| Q1 | Hub SLA Breach Rate & Cost Exposure | 3,752.88 ms | **69.18 ms** | 6.94 ms | **54.3x** | 100% |
| Q2 | Cold-Chain Pharma/Biologics Temp Anomaly | 3,750.29 ms | **67.26 ms** | 5.02 ms | **55.8x** | 100% |
| Q3 | Top-5 Hub × Cargo p95 Delay Hotspots | 3,755.95 ms | **70.77 ms** | 8.54 ms | **53.1x** | 100% |

![Experiment 3 Chart](charts/exp3_zerocopy_duckdb.png)

## Interactive FastAPI Workbench

![Workbench Transport Race](screenshots/workbench_transport_race.png)

![Workbench Zero-Copy DuckDB Runner](screenshots/workbench_duckdb_runner.png)

## Quickstart (100% Local CPU)

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# 1. Generate the 500,000-row dataset and run all 3 benchmark experiments
python src/benchmark.py

# 2. (Optional) Regenerate all charts and architecture diagram
python src/make_charts.py

# 3. Launch the live Arrow Flight gRPC Server (:8816) and FastAPI Workbench (:8608)
PYTHONPATH=src python src/flight_server.py --port 8816 &
PYTHONPATH=src uvicorn app:app --host 127.0.0.1 --port 8608
# Open http://127.0.0.1:8608
```

## Folder Structure

```text
106-apache-arrow-and-flight-for-ai-data-access/
├── README.md
├── requirements.txt
├── src/
│   ├── dataset.py          # Deterministic 500k-row Meridian Telemetry Parquet generator
│   ├── flight_server.py    # Apache Arrow Flight gRPC server (GetFlightInfo + DoGet + pushdown)
│   ├── rest_server.py      # Classic JSON REST & Streaming NDJSON comparison endpoints
│   ├── benchmark.py        # 3-experiment local CPU benchmark suite
│   ├── app.py              # Interactive FastAPI Workbench (:8608)
│   └── make_charts.py      # Chart & architecture diagram generator
├── data/
│   └── benchmark_results.json
├── charts/
├── diagrams/
└── screenshots/
```
