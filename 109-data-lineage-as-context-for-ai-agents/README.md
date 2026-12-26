# Lesson 109 — Data Lineage as Context for AI Agents: Trace Broken Metrics to Exact SQL (Hands-On)

> **Video:** [Watch Lesson 109 on YouTube](https://youtu.be/i1GukGKWKJQ)

> **100% local CPU** (Python + **DuckDB** + **NetworkX** + **FastAPI**) — zero paid APIs, zero cloud accounts.

When an executive KPI jumps or drops unexpectedly (for example, **Net Revenue** doubling from **$9.64M** to **$19.34M** overnight), handing an AI agent only the metric name and raw warehouse DDL causes it to guess the wrong column **56.7%** of the time. Even table-level lineage leaves **148.6** candidate columns and noisy distractor commits in the same upstream tables.

This lesson builds a runnable **Column-Level Lineage Graph + SQL Expression Lineage Extractor + Metric Root-Cause Agent Engine** for **Brightspan Industrial** (a fictional B2B industrial equipment & spare-parts distributor) across **6 transformation layers**:

1. **Layer 1 — Source Systems (8 tables, 40 cols):** ERP orders & order lines, Billing invoices & credit memos, CRM accounts & opportunities, daily FX rates, WMS shipments.
2. **Layer 2 — Bronze Raw Ingestion (8 tables, 40 cols)**
3. **Layer 3 — Silver Cleansed Staging (8 tables, 40 cols)**
4. **Layer 4 — Gold Enterprise Marts (6 tables, 30 cols)**
5. **Layer 5 — Semantic Metric Views (4 views, 18 cols)**
6. **Layer 6 — Executive Dashboard KPIs (2 boards, 12 KPIs)**

Total graph: **36 tables**, **180 columns**, **12 executive KPIs**, **50 table edges**, **180 column edges**, and **28 SQL transforms**.

![Six-Layer Backward Column-Level Lineage Architecture](diagrams/six_layer_lineage_arch.png)

---

## Local CPU Benchmark Results (30 Metric-Discrepancy Incidents)

We evaluate **30 realistic metric-discrepancy incidents** across **6 failure classes** (`left_join_fanout`, `wrong_fx_column`, `tz_truncation_drift`, `dropped_discount_filter`, `stale_snapshot_join`, `gross_net_column_swap`), each with **3 benign distractor commits** on other columns in the same upstream tables.

### Experiment 1 — Root-Cause Diagnosis Accuracy & Search Space Pruning

| Agent Context Strategy | Exact Root-Cause Accuracy | False-Blame Rate | Avg Candidate Columns | Search Space Pruned |
|---|---:|---:|---:|---:|
| Metric + Schema Only | 43.3% (13/30) | 56.7% | 180.0 | 0.0% |
| Table-Level Lineage | 56.7% (17/30) | 43.3% | 148.6 | 17.4% |
| **Column-Level Lineage + SQL AST Context** | **100.0% (30/30)** | **0.0%** | **16.7** | **90.7%** |

![Exp 1 Root-Cause Accuracy](charts/exp1_root_cause_accuracy.png)

### Experiment 2 — Lineage Subgraph Context Compression & Trace Latency (150 Runs)

| Context Payload Passed to Agent | Estimated Prompt Tokens | Token Reduction | Local CPU Trace Latency |
|---|---:|---:|---:|
| Full 36-Table SQL Codebase + Schema | 4,088 | Baseline | — |
| Table-Level Lineage Subgraph | 2,942.5 | -28.0% | — |
| **Backward Column-Level Lineage Slice** | **635.6** | **-84.5%** | **0.128 ms p50 · 0.188 ms p95** |

![Exp 2 Context Compression](charts/exp2_context_compression.png)

### Experiment 3 — Precision Forward Blast-Radius Impact Analysis (30 Upstream Column Changes)

| Forward Lineage Strategy | Total KPI Alerts | True Positives | False Positives | Precision | Recall | Alert Noise Reduction |
|---|---:|---:|---:|---:|---:|---:|
| Naive Table-Level Forward Lineage | 312 | 56 | 256 | 17.9% | 100.0% | Baseline |
| **Column-Level Forward Lineage** | **56** | **56** | **0** | **100.0%** | **100.0%** | **-82.1% (256 avoided)** |

![Exp 3 Forward Blast Radius](charts/exp3_blast_radius.png)

---

## Interactive FastAPI Workbench (Port 8611)

The included local workbench lets you select any of the 30 broken KPI incidents, inspect the **6-layer backward column-level lineage SVG DAG**, view the exact SQL expression diff & runtime column telemetry, verify pruned distractor commits, and inspect the forward blast-radius guard.

![Agent Data Lineage Context Workbench](screenshots/workbench_inc01_fanout.png)

---

## Quick Start (100% Local CPU)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 1. Run the live DuckDB demo + 3-experiment local CPU benchmark
python src/benchmark.py

# 2. Regenerate the architecture diagram & 3 benchmark charts
python src/gen_charts.py

# 3. Launch the interactive FastAPI Workbench on http://127.0.0.1:8611
python src/app.py
```

## Repository Contents

- `src/lineage_context_engine.py` — 6-layer Brightspan Industrial schema (36 tables, 180 cols, 12 KPIs), NetworkX table + column DAGs, live DuckDB metric drift verification, 30 incidents, and 3 diagnosis strategies.
- `src/benchmark.py` — Runs Experiments 1–3 and writes `data/benchmark_results.json`.
- `src/gen_charts.py` — Generates `diagrams/six_layer_lineage_arch.png` and the 3 benchmark charts in `charts/`.
- `src/app.py` — Interactive FastAPI **Agent Data Lineage Context Workbench** on port `8611`.
