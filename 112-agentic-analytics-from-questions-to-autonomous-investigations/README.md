# Lesson 112: Agentic Analytics — From Questions to Autonomous Multi-Dataset Revenue Investigations

> **Video:** [Watch Lesson 112 on YouTube](https://youtu.be/Jd-qBbfkNcc)

> **100% Local CPU Hands-On Build & Benchmark** using Python, **DuckDB**, and **FastAPI** — zero cloud warehouses, zero paid API keys, fully reproducible (`seed=112`).

## Why Single-Shot Text-to-SQL Stops Too Early

Single-shot Text-to-SQL answers one headline question (*"Quarterly revenue dropped $209,164"*) and stops — forcing analysts to run a dozen manual follow-ups across CRM, product telemetry, support, and marketing. Meanwhile, naive multi-turn SQL agents loop across tables chasing whichever raw column moved the most, falling for plausible red herrings and double-counting overlapping cohorts.

**Hypothesis-Driven Agentic Analytics** turns a metric drop into a deterministic **4-Stage Investigation DAG**:

1. **Stage 1 — Variance Attribution:** Compute exact headline baseline vs current revenue delta across Billing + CRM closed ARR and slice by `(region, tier, product_line)`.
2. **Stage 2 — Cross-Dataset Hypothesis Generation:** Generate structured candidate drivers across **5 linked enterprise datasets** joined on `account_id + period`.
3. **Stage 3 — Controlled Statistical Falsification:** Test every candidate with a two-tailed **Welch's t-test** (`p < 0.01`) + direct account-level revenue linkage (`>= 3%` of total delta). Explicitly reject red herrings with full SQL proof.
4. **Stage 4 — Exact Dollar-Bridge Reconciliation:** Enforce mutually exclusive component accounting and verify `|sum(confirmed drivers) - total delta| / |total delta| <= 1.0%`.

![4-Stage Autonomous Investigation DAG](diagrams/agentic_investigation_dag.png)

---

## Strathmore Cloud Systems Benchmark Warehouse (128,256 Rows, 12 Scenarios)

Generated deterministically via `src/dataset_builder.py` into DuckDB:

| DuckDB Table | Rows | Key Operational & Financial Signals |
|---|---:|---|
| `billing_invoices` | 32,256 | `plan_mrr_usd`, `usage_mrr_usd`, `discount_usd`, `net_revenue_usd`, `churn_flag`, `contraction_flag` |
| `crm_pipeline` | 20,736 | `stage`, `expected_arr_usd`, `closed_arr_usd`, `slipped_days`, `loss_reason` |
| `product_usage_telemetry` | 43,008 | `api_calls`, `error_rate_pct`, `p99_latency_ms`, `outage_minutes`, `active_seats` |
| `support_incidents` | 16,128 | `severity`, `sla_breach`, `resolution_hours`, `csat_score`, `escalation_flag` |
| `marketing_campaigns` | 16,128 | `promo_code`, `discount_rate_pct`, `spend_usd`, `cannibalized_existing_flag` |
| **Total** | **128,256** | **12 multi-factor scenarios (31 true compounding drivers + 24 plausible red herrings)** |

---

## 3-Experiment Local CPU Benchmark Results

### Exp 1: Single-Shot Text-to-SQL vs Naive Multi-Turn SQL vs Hypothesis-Driven Agentic DAG (12 Scenarios)

| Agent Architecture | True Root-Cause Recall | Red-Herring Rejection | Dollar-Bridge Reconciliation (<= 1%) | Avg Steps |
|---|---:|---:|---:|---:|
| Single-Shot Text-to-SQL | 29.0% (9/31) | 95.8% (23/24)* | 0.0% (0/12) | 1.0 |
| Naive Multi-Turn SQL | 100.0% (31/31) | 16.7% (4/24) | 0.0% (0/12) | 5.0 |
| **Hypothesis-Driven Agentic DAG** | **100.0% (31/31)** | **100.0% (24/24)** | **100.0% (12/12)** | **7.0** |

*\*Single-Shot rejects red herrings only because it guesses at most 1 billing component and ignores the other 4 datasets.*

![Exp 1 Agent Comparison](charts/exp1_agent_comparison.png)

### Exp 2: Single-Dataset Billing Analysis vs 5-Dataset Autonomous Investigation

- **Billing-Only Analysis:** **19.4%** root-cause discovery (**6/31** — catches 6/6 Billing contractions, **0.0%** of the 25 CRM, Telemetry, Support, and Marketing drivers).
- **5-Dataset Autonomous Investigation:** **100.0%** root-cause discovery (**31/31** across all 5 enterprise domains).

![Exp 2 Cross-Dataset Discovery](charts/exp2_cross_dataset_discovery.png)

### Exp 3: Exact Dollar-Bridge Precision & Local CPU Latency

- **Median Latency (p50):** **28.1 ms** on local CPU (warm runs: 26.5–35.4 ms; cold first query: 250.4 ms).
- **SQL-Backed Evidence Provenance:** **100.0%** (**72/72** verified parameterized DuckDB SQL queries).
- **Mean Dollar-Bridge Reconciliation Error:** **0.058%** across all 12 scenarios.

![Exp 3 Latency and Dollar Bridge](charts/exp3_latency_and_bridge.png)

---

## Interactive FastAPI Investigation Workbench (Port 8614)

![Workbench Overview](screenshots/workbench_overview.png)
![Workbench SQL Evidence Drawer](screenshots/workbench_sql_evidence.png)

## Quick Start (100% Local CPU)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 1. Generate the 128,256-row Strathmore Cloud Systems DuckDB warehouse
python src/dataset_builder.py

# 2. Run the 3-experiment benchmark
python src/benchmark.py

# 3. Regenerate charts & architecture diagram
python src/gen_charts.py

# 4. Launch the interactive Investigation Workbench on port 8614
cd src && uvicorn app:app --host 127.0.0.1 --port 8614
```
