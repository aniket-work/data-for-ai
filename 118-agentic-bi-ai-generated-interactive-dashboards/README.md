# Lesson 118 · Agentic BI: AI-Generated Interactive Dashboards with Live Drill-Downs & Persistent Specs

> **Video:** [Watch Lesson 118 on YouTube](https://youtu.be/boMURfShUhg)

Stop generating disposable static PNG charts in chat windows. This hands-on, 100% local CPU lesson builds an **Agentic BI Dashboard Compiler & Persistence Engine** for fictional enterprise **Crestline Commerce** using **Python + DuckDB + SQLite + FastAPI** (zero paid APIs).

Instead of writing fragile ad-hoc SQL or throwaway images, the engine compiles natural-language executive questions into **versioned, persistent Declarative Dashboard Specs (JSON)** grounded in:
- **12 Governed Semantic Metrics** (`net_revenue`, `gross_margin_pct`, `order_count`, `avg_order_value`, `refund_rate_pct`, `discount_rate_pct`, `active_arr`, `net_mrr`, `churn_rate_pct`, `expansion_rate_pct`, `sla_compliance_pct`, `avg_resolution_hours`)
- **Formal Chart-Grammar Validation** (temporal-only line charts, zero-baseline bar charts with max cardinality 12, automatic Table switch on high-cardinality leaves, join compatibility checks)
- **5 Multi-Level Click-Through Drill-Down Hierarchies** (`geo`, `product`, `segment`, `plan`, `support`) executed via parameterized DuckDB SQL
- **SQLite Persistent Dashboard Registry** (`dashboards`, `dashboard_versions` with `v1 -> v2` SHA-256 spec fingerprints, and `execution_log`)

![Agentic BI Architecture](diagrams/agentic_bi_architecture.png)

## 3-Experiment Local CPU Benchmark (Crestline Commerce · 100,000 -> 110,000 Rows · 30 Executive Requests)

| System | Exp 1: Semantic Metric Fidelity | Exp 1: Chart-Grammar Validity | Exp 1: Live Drill-Down Executability | Exp 2: Live Refresh (+10k Rows) |
| --- | ---: | ---: | ---: | ---: |
| **A: Disposable Chat Chart (Static PNG)** | 33.3% (10/30) | 6.7% (2/30) | 0.0% (0/30) | 0.0% (0/30) |
| **B: Ungoverned Text-to-Chart SQL** | 56.7% (17/30) | 66.7% (20/30) | 16.7% (5/30) | 56.7% (17/30) |
| **C: Semantic-Layer Agentic BI Compiler** | **100.0% (30/30)** | **100.0% (30/30)** | **100.0% (30/30)** | **100.0% (30/30)** |

### Exp 3: Local CPU Latency (90 Runs per Stage on 110,000-Row DuckDB Warehouse)
- **Spec Compilation (NL -> JSON + Chart-Grammar Gate):** `0.61 ms` p50 · `1.22 ms` p95
- **Full 3-Panel Dashboard Execution (KPI Strip + 13-Month Trend + Breakdown):** `31.15 ms` p50 · `40.72 ms` p95
- **Interactive Click-to-Drill-Down (Level 1 -> Level 2):** `32.89 ms` p50 · `39.19 ms` p95

![Exp 1](charts/exp1_fidelity_grammar_drilldown.png)
![Exp 2](charts/exp2_persistence_live_refresh.png)
![Exp 3](charts/exp3_latency_local_cpu.png)

## Live FastAPI Workbench (Port 8620)

| Executive Overview (`All geo`) | Click-Through Drill-Down (`North America -> Country`) |
| --- | --- |
| ![Workbench Overview](screenshots/workbench_overview.png) | ![Workbench Drilldown](screenshots/workbench_drilldown.png) |

## Quick Start (100% Local CPU)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 1. Build the 100k-row DuckDB warehouse & run all 3 benchmark experiments (+10k live refresh)
python src/benchmark.py

# 2. Launch the interactive Agentic BI Studio on port 8620
cd src && uvicorn app:app --host 127.0.0.1 --port 8620
```

Open `http://127.0.0.1:8620` to compile executive questions, click any bar to drill down live, and inspect the SQLite `v1 -> v2` SHA-256 spec version history.
