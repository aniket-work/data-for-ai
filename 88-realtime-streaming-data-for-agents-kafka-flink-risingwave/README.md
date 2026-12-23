# Lesson 88: Real-Time Streaming Data for AI Agents (Kafka, Flink Agents, RisingWave v2.6)

Most enterprise data arrives through hourly or daily batch ETL jobs — fast enough for morning dashboards, but far too slow for operational AI agents reacting to live outages, inventory shifts, and fraud bursts.

This lesson unpacks the **2026 open-source streaming AI stack** (**Apache Kafka / Redpanda**, **Apache Flink & Flink Agents**, and **RisingWave v2.6+** with native HNSW vector search for real-time RAG inside a streaming database) and proves the impact with a **100% local CPU 3-experiment benchmark** on a fresh fictional logistics network, **VeloGrid Freight & Fleet**.

![2026 Real-Time Streaming Data Stack](charts/arch_streaming_stack.png)

---

## Key Benchmark Results (100% Local CPU)

### Experiment 1: Batch ETL vs Micro-Batch vs Real-Time Streaming Context (60 Live Tasks)

| Architecture | Decision Accuracy | Stale-Action Error Rate | p50 Freshness Lag | p99 Freshness Lag |
| --- | ---: | ---: | ---: | ---: |
| **Daily Batch ETL (24h)** | 30.0% (18/60) | 70.0% | 41,550.00 s | 82,260.00 s |
| **Hourly Micro-Batch (60m)** | 65.0% (39/60) | 35.0% | 1,770.00 s | 3,540.00 s |
| **Real-Time Streaming + Live Vector RAG** | **100.0% (60/60)** | **0.0%** | **0.18 s** | **0.18 s** |

![Experiment 1 Results](charts/exp1_freshness_accuracy.png)

### Experiment 2: 5-Minute Stateful Window vs Stateless Point Lookup (30 Cascading Scenarios)

| Detector | Precision | Recall | F1 Score | Confusion (TP / FP / FN) |
| --- | ---: | ---: | ---: | --- |
| **Hourly Batch Snapshot** | 0.0% | 0.0% | 0.0% | TP=0, FP=0, FN=15 |
| **Stateless Point Lookup** | 38.5% | 33.3% | 35.7% | TP=5, FP=8, FN=10 |
| **5-Min Stateful Window + Live Vector RAG** | **100.0%** | **100.0%** | **100.0%** | **TP=15, FP=0, FN=0** |

![Experiment 2 Results](charts/exp2_stateful_window.png)

### Experiment 3: Incremental Streaming Vector Upsert vs Full Batch Re-Index (`BAAI/bge-small-en-v1.5`)

| Corpus Size | Incremental 5-Event Burst | Full Batch Re-Index | Speedup | Compute Saved |
| ---: | ---: | ---: | ---: | ---: |
| 200 docs | 21.9 ms (4.4 ms/ev) | 520.4 ms | **23.7×** | 97.56% |
| 500 docs | 24.3 ms (4.8 ms/ev) | 1,201.1 ms | **49.4×** | 99.01% |
| 1,000 docs | 22.1 ms (4.4 ms/ev) | 2,531.4 ms | **114.5×** | 99.50% |
| 2,000 docs | **27.9 ms** (5.6 ms/ev) | 4,977.8 ms | **178.6×** | **99.75%** |

![Experiment 3 Results](charts/exp3_incremental_vs_batch.png)

---

## Interactive Streaming Agent Context Workbench (Port 8590)

![Workbench Live Stream & Materialized View](screenshots/wb_01_live_stream.png)

---

## Quick Start (100% Local CPU)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 1. Run all 3 local CPU benchmarks (writes data/benchmark_results.json + DuckDB)
python src/benchmarks.py

# 2. Regenerate all 4 charts
python src/make_charts.py

# 3. Launch the interactive FastAPI Workbench on http://127.0.0.1:8590
python src/workbench.py
```

## Reference Implementations

- [`reference/risingwave_v26_streaming_rag.sql`](reference/risingwave_v26_streaming_rag.sql) — RisingWave v2.6+ Kafka source, 5-minute hopping-window incremental materialized view, native HNSW vector index, and hybrid SQL + RAG query.
- [`reference/flink_agents_dispatch.py`](reference/flink_agents_dispatch.py) — Apache Flink Agents keyed stateful window & checkpointed tool-action workflow pattern.
