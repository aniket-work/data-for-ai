# Lesson 68: The Context & Governance Layer (Unity Catalog, Semantic Layers & Open Standards)

> **Video:** *(YouTube link coming soon)* · **Channel:** [Data for AI (@data-4-ai)](https://www.youtube.com/@data-4-ai)

![Context and Governance Layer Architecture](architecture.png)

## Why This Matters

Giving AI agents direct SQL access to raw lakehouse tables fails silently in three ways:
1. **Metric Drift:** Operational tables mix recurring subscriptions with one-time onboarding fees, professional services, voided invoices, credit memos, and free trials. Without a canonical semantic layer, SQL clients, BI dashboards, notebooks, and AI agents return different numbers for the same KPI.
2. **One-to-Many Join Fan-Out:** Joining `raw_subscriptions` directly to `raw_usage_events` duplicates every contract row and inflates ARR by **29.86×** ($1.05B instead of $35.21M).
3. **Governance Bypass:** Prompt instructions cannot enforce GDPR regional isolation or PII redaction. Row filters, column masks, raw-table blocking, and audit logging must live in the catalog layer.

This hands-on project implements a runnable local **Context & Governance Control Plane** for **Alderbrook Cloud** (enterprise B2B SaaS) using **DuckDB**, declarative **YAML** specs, and **FastAPI** — with **zero paid cloud keys** — modeling the exact patterns of **Unity Catalog Metrics**, **Genie Ontology**, **Apache OSSIE**, and **Apache Polaris**.

---

## Verified Local Benchmark Results

Dataset: `400` enterprise accounts · `520` subscriptions · `2,400` invoices · `12,000` daily API usage events (DuckDB).

| Enterprise Check | Ungoverned Raw-Table Agent | Governed Context & Governance Layer |
|---|---|---|
| **Global ARR Consistency (SQL / BI / Agent)** | 3 numbers (Raw Agent **+27.07%**, BI **+1.59%**, Notebook **−1.82%**) | **1 exact number: $35,206,973.04 (0.00% drift)** |
| **One-to-Many Join Fan-Out (Subscriptions × Usage)** | **29.86× inflated** ($1,051,248,321.24) | **$35,206,973.04 (0.00% error**, pre-aggregated CTE) |
| **Business Synonym Resolution** | Guesses wrong table/column | `"annualized recurring"` → certified `arr` via `ontology.yaml` |
| **Regional / GDPR Row-Level Isolation (NA Analyst)** | Leaks **239** EU/APAC/LATAM accounts | **0 leaked** (**161** NA accounts only) |
| **PII Masking & Raw Table Gatekeeper (AI Agent)** | **400** raw PII rows exposed | **0 PII exposed** · `SELECT * FROM raw_accounts` **BLOCKED** |
| **Centralized Query & Policy Audit Trail** | 0% logged | **100% logged** (15/15 events in `governance_audit_log`) |

### Certified Alderbrook Cloud KPIs (Single Source of Truth)
- **Global ARR:** `$35,206,973.04`
- **Active Paying Accounts:** `334` logos (trials excluded)
- **Net Revenue Retention (NRR):** `95.66%`
- **Gross MRR Churn Rate:** `15.55%`
- **Average ARR per Account (ARPA):** `$105,410.10`

---

## Project Structure

```text
68-context-governance-unity-catalog-semantic-layer/
├── architecture.png
├── requirements.txt
├── catalog/
│   ├── ontology.yaml              # Entities, grain, join fan-out guards, business synonyms & PII tags
│   ├── metrics.yaml               # 5 certified canonical metric views (define once, reuse everywhere)
│   └── governance_policies.yaml   # Role-based row filters, column masks & raw-table gatekeeper
├── data/
│   └── seed_lakehouse.py          # Deterministic DuckDB lakehouse seeder (Alderbrook Cloud)
├── src/
│   ├── governance_engine.py       # Ontology resolver, governed SQL compiler, policy enforcer & audit log
│   ├── run_experiment.py          # 6-scenario head-to-head benchmark (Raw vs Governed)
│   └── dashboard.py               # Live FastAPI Governance Control Plane (port 8568)
└── results/
    └── benchmark_results.json     # Verified local benchmark output
```

---

## Quickstart (Local, Zero Cloud Keys)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 1. Seed DuckDB & run all 6 head-to-head governance scenarios
python -m src.run_experiment

# 2. Launch the live Context & Governance Control Plane UI
uvicorn src.dashboard:app --host 127.0.0.1 --port 8568
# Open http://127.0.0.1:8568
```
