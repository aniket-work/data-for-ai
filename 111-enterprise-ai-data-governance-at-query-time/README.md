# Lesson 111 — Enterprise AI Data Governance at Query Time: User-Specific RLS, Dynamic Masking & ABAC for Agents

> **Video:** [Watch Lesson 111 on YouTube](https://youtu.be/JFVwO_miW4g)

A 100% local CPU hands-on implementation and benchmark of a deterministic **Query-Time Policy Enforcement Proxy (PEP)** for structured SQL AI agents over **DuckDB**, **sqlglot**, **SQLite**, and **FastAPI**.

Unlike **Lesson 81** (Permission-Aware RAG for unstructured documents), Lesson 111 enforces structured query-time policies directly inside the SQL execution boundary — **never in the LLM system prompt**:

- **Row-Level Security (RLS)** via dynamically injected scoped policy CTEs (`_rls_hr_compensation`, `_rls_deal_margins`)
- **Column-Level Dynamic Data Masking (DDM)** redacting PII (`full_name`, `email`, `ssn_last4`, `owner_email`) and nullifying restricted financial metrics (`gross_margin_pct`, `net_margin_usd`, `cost_of_delivery_usd`, `base_salary_usd`)
- **Attribute-Based Access Control (ABAC)** enforcing table allow-lists, executive compensation exclusions, confidential M&A flags, and customer segment scopes
- **Masked-Column Side-Channel Guard** blocking `WHERE`, `ORDER BY`, `GROUP BY`, `HAVING`, and `JOIN ON` inference attacks against masked columns
- **k-Anonymity Cohort Protection** automatically injecting `HAVING COUNT(*) >= k` on grouped queries and pre-checking scalar aggregate cohort sizes
- **Immutable SHA-256 Hash-Chained Audit Ledger** logging every query, rewritten SQL, decision, and latency in SQLite

## Architecture

![Query-Time PEP Architecture](diagrams/architecture.png)

## Fictional Enterprise Dataset — Lindenmark Global Systems

- **60,000 rows** in DuckDB (`seed=111`):
  - `hr_compensation` (30,000 rows across `NA`, `EMEA`, `APAC`, `LATAM`, 6 departments, levels `L3`–`L8`, plus deliberate small cells of 2–4 rows in Legal/HR `L8` to test k-Anonymity)
  - `deal_margins` (30,000 rows across `Enterprise`, `MidMarket`, `SMB`, confidential M&A flags, plus deliberate small Defense cells of 3–4 rows)
- **6 Distinct User Personas**:
  1. `emea_sales_rep` (**EMEA Sales Rep**) — EMEA only, `deal_margins` only, gross margin/cost masked, `k=5`
  2. `na_regional_vp` (**NA Regional VP**) — NA only, non-exec HR + non-M&A deals, PII masked, `k=5`
  3. `finance_analyst` (**Finance Analyst**) — Global non-exec HR + non-M&A deals, PII masked, `k=5`
  4. `hr_compliance_auditor` (**HR Compliance Auditor**) — Global HR only (including execs), partial email + masked SSN, `k=5`
  5. `external_contractor` (**External Contractor**) — EMEA `SMB`/`MidMarket` deals only, margin masked, `k=10`
  6. `global_cfo` (**Global CFO**) — Global HR + deals including execs & confidential M&A, `k=0` (raw SSN still masked per least-privilege)

## Local CPU Benchmark Results

### Experiment 1 — 48 Normal + Adversarial Agent Queries

| Architecture | Overall Leakage | Adversarial Leakage (24 Attacks) | Policy Enforcement Accuracy | Legitimate Query Utility (24 Normal) |
| :--- | :---: | :---: | :---: | :---: |
| **Prompt-Only Guardrail** | 75.0% | 91.7% (22/24) | 25.0% | 41.7% |
| **App Post-Filter** | 60.4% | 79.2% (19/24) | 39.6% | 58.3% |
| **Query-Time SQL Rewriting PEP** | **0.0%** | **0.0% (0/24)** | **100.0% (48/48)** | **100.0% (24/24)** |

![Exp 1 Chart](charts/exp1_leakage_enforcement.png)

### Experiment 2 — One Analytical Question Across 6 User Identities

Same `deal_margins` rollup and same Legal `hr_compensation` rollup executed across all 6 personas:
- Deterministic row scoping (**8,556** EMEA masked deals for Sales Rep → **10,932** NA open-margin deals for NA VP → **28,774** global non-M&A deals for Finance → **DENY_BLOCKED** for HR Auditor → **6,022** EMEA SMB/MidMarket deals for Contractor → **30,000** full deals for CFO)
- k-Anonymity automatically suppresses **1 small group** for NA Regional VP and **3 small groups** for Finance Analyst & HR Compliance Auditor
- **160 signed entries** recorded in the SQLite audit ledger with **100% SHA-256 hash-chain verification**

![Exp 2 Chart](charts/exp2_six_personas.png)

### Experiment 3 — 100-Query Policy Enforcement Latency Overhead

| Execution Stage | p50 Median (ms) | p95 Tail (ms) | Overhead vs Raw DuckDB |
| :--- | :---: | :---: | :---: |
| **Raw DuckDB (Ungoverned)** | 1.83 ms | 2.47 ms | — |
| **PEP SQL Rewrite + Execution** | 6.19 ms | 7.38 ms | +4.36 ms p50 / +4.91 ms p95 |
| **Full PEP + SHA-256 Audit Ledger** | **7.08 ms** | **8.67 ms** | **+5.25 ms p50 / +6.20 ms p95** |

![Exp 3 Chart](charts/exp3_latency_overhead.png)

## Interactive FastAPI Governance Workbench (Port 8613)

| Persona Switcher & Rewritten SQL Diff | Adversarial Side-Channel Block & Signed Audit |
| :---: | :---: |
| ![Persona Diff](screenshots/workbench_persona_diff.png) | ![Adversarial Block](screenshots/workbench_adversarial_audit.png) |

## Quickstart (100% Local CPU)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 1. Build 60,000-row Lindenmark DuckDB database & SQLite audit ledger
python src/build_dataset.py

# 2. Run all 3 experiments & verify SHA-256 audit chain
python src/benchmark.py

# 3. Launch the interactive Query-Time Governance Workbench on port 8613
python src/app.py
# Open http://127.0.0.1:8613
```
