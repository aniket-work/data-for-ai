# Lesson 108 — Agentic Data Quality & Autonomous Data Remediation (Hands-On)

> **Video:** [Watch Lesson 108 on YouTube](https://youtu.be/4MLBsma5bMQ)

> **Detect, Quarantine, Trace, Sandbox-Verify, and Safely Fix Broken Data Pipelines — 100% Local CPU with DuckDB & FastAPI (Zero Paid APIs).**

## Why This Matters
Traditional data-quality monitors fire noisy threshold alerts (*"daily revenue dropped 41%"*) only **after** corrupted rows have already poisoned downstream marts and AI agents. Meanwhile, naive auto-fix heuristics mutate production tables blindly without lineage context or verification — deleting valid records (like legitimate Japanese Yen orders) or corrupting foreign-exchange conversions.

In this hands-on lesson, we build and benchmark a closed-loop **Agentic Data Quality & Autonomous Remediation Engine** for **Ferncrest Global Commerce** over a **4-stage DuckDB ELT pipeline** (`raw_orders`, `raw_fx_rates`, `stg_orders_enriched`, `mart_daily_revenue`, **12,000** multi-currency B2B orders, **11,265** completed orders, **$25,457,101.40 USD** clean baseline across 30 days) tested against **24 broken-pipeline incidents across 6 enterprise failure classes**:

1. **Duplicate Primary-Key Replay** (CDC / Kafka offset resets — *Tier-1 Auto-Heal*)
2. **Upstream Column Rename & Type Drift** (ERP rename / `$1,234.50` string drift — *Tier-2 Human PR*)
3. **Join-Key NULL Spike** (`region` / `currency` nulls — *Tier-1 Auto-Heal via Quarantine*)
4. **Stale / Zero / Missing / 10x Spiked FX Rate** (*Tier-1 Auto-Heal via LKG FX Fallback*)
5. **100x Currency Unit Bug** (payment gateway switching dollars to cents — *Tier-2 Human PR*)
6. **Missing / Late Daily Partition Gap** (*Tier-2 Human PR via Verified Archive Backfill*)

---

## Architecture

![Closed-Loop Agentic Data Remediation Architecture](diagrams/agentic_remediation_architecture.png)

---

## Measured 100% Local CPU Benchmark Results

### Exp 1: Static Alerts vs Blind Auto-Fix vs Sandboxed Agentic Remediation (24 Incidents)

| Strategy | Root-Cause Accuracy | Verified Patch Success | Downstream Corruption Rate | Median Latency |
|---|---:|---:|---:|---:|
| **Static Threshold Alerts** | 0.0% (0/24) | 0.0% (0/24) | 87.5% (21/24) | 60.91 ms |
| **Blind Auto-Fix Heuristics** | 16.7% (4/24) | 16.7% (4/24) | 83.3% (20/24) | 70.16 ms |
| **Sandboxed Agentic Remediation** | **100.0% (24/24)** | **100.0% (24/24)** | **0.0% (0/24)** | **212.69 ms** |

![Exp 1 Remediation Comparison](charts/exp1_remediation_comparison.png)

### Exp 2: Quarantine & Blast-Radius Containment
- **51,213** suspect upstream rows isolated across 24 incidents before `mart_daily_revenue` refreshes.
- **Unguarded pipeline leaked:** 51,016 corrupted rows into `mart_daily_revenue`.
- **Blind Auto-Fix leaked:** 50,833 corrupted rows into `mart_daily_revenue`.
- **Quarantine-First Agentic pipeline leaked:** **0 rows** (**100.0% blast-radius reduction**).

![Exp 2 Quarantine Blast Radius](charts/exp2_quarantine_blast_radius.png)

### Exp 3: Risk-Tiered Autonomy Governance & Rollback Audit
- **Tier-1 Reversible Auto-Heal (12 incidents):** 12/12 verified patches auto-applied, **12/12 bit-exact rollback snapshot restores verified**.
- **Tier-2 High-Risk PR Diffs (12 incidents):** 12/12 sandbox-proven unified SQL diffs opened with before-and-after metric proofs for human sign-off, **0 unauthorized production writes**.

![Exp 3 Tiered Autonomy Governance](charts/exp3_tiered_autonomy_governance.png)

---

## Interactive FastAPI Remediation Workbench (Port 8610)

![Agentic Data Remediation Workbench](screenshots/workbench_overview.png)

---

## Quickstart (100% Local CPU)

```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt

# Run all 3 experiments across 24 broken-pipeline incidents (~2 seconds)
python src/benchmark.py
python src/gen_charts.py

# Launch the interactive FastAPI Remediation Workbench on port 8610
uvicorn app:app --app-dir src --host 127.0.0.1 --port 8610
```

Open `http://127.0.0.1:8610` to inspect the Incident Feed, Upstream Lineage Trace, Sandbox SQL Patch Diff + Before/After Metric Proof, and Tier-2 Human Approval Queue.
