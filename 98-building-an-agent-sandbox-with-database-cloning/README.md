# Lesson 98 · Building an Agent Sandbox with Database Cloning (PII Masking & Zero Egress)

> **Video:** [Watch Lesson 98 on YouTube](https://youtu.be/30Ta2xugcBM)

Letting AI agents test multi-step business operations directly on production or unmasked staging databases risks double refunds, negative inventory, broken double-entry ledgers, customer PII exposure, and accidental live payment or email calls.

In this hands-on lesson for **Data for AI**, we build a **100% local CPU Ephemeral Agent Sandbox & Database Cloning Harness** in Python (`sqlite3` + `DuckDB` cross-verification) for the fictional B2B distributor **Vespera Commerce & Fulfillment** (**252,000 operational rows**, **23.77 MB**, **50,000 raw PII fields**), benchmark it across 3 local CPU experiments, and inspect PII masking, intercepted side effects, and Promotion Plans in an interactive **FastAPI Workbench (port 8600)**.

> **Lesson 97 (Data Branching) vs Lesson 98 (Ephemeral Agent Sandboxes):**
> - **Data Branching (Lesson 97):** Long-lived Git-style database branches with a commit DAG and three-way merge designed to reconcile edits back into `main`.
> - **Ephemeral Agent Sandboxes (Lesson 98):** Disposable, production-faithful thin database clones paired with deterministic **PII masking**, an **egress-blocked Side-Effect Interceptor**, a **5-check Business Invariant Gate**, and **deterministic Promotion Plan export** (or sub-millisecond teardown with 0.0% production drift).

---

## Architecture

![Ephemeral Agent Sandbox Architecture](diagrams/sandbox_architecture.png)

1. **Immutable Production DB (`vespera_prod.db`)**: 252,000 rows across `customers` (10,000 rows · 50,000 raw PII cells), `inventory` (2,000 SKUs), `orders` (60,000), `invoices` (60,000), and `ledger_entries` (120,000 balanced double-entry rows) — `23.77 MB`, deterministic seed `9801`.
2. **Deterministic PII-Masked Snapshot**: Transforms all 5 sensitive customer columns (`full_name`, `email`, `phone`, `tax_id`, `billing_address`) via HMAC-SHA256 into format-preserving tokens (`CUST_XXXXXX`, `tok_xxxxxxxx@sandbox.vespera.invalid`, `TAX-MASK-XXXXXX`) while preserving join keys and operational attributes.
3. **Thin Copy-on-Write Overlay (`sandbox_*.sqlite`)**: Attaches the shared masked snapshot `mode=ro` and routes agent writes to lightweight `delta_*` tables (~20 KB per sandbox, ~0.90 ms provision).
4. **Egress-Blocked Side-Effect Interceptor**: Intercepts `stripe.refund`, `stripe.charge`, `sendgrid.send_email`, `erp.dispatch_shipment`, `slack.notify_finance`, and rogue webhooks — blocking all real network egress while enforcing connector allowlists, raw PII egress scanning, and payment idempotency keys.
5. **5-Check Business Invariant Gate & Promotion Plan**: Verifies double-entry ledger balance, non-negative inventory, no over-refunds, no orphaned references, and clean side-effect policies (cross-checked with DuckDB). Valid runs export a signed Promotion Plan JSON; faulty sandboxes are destroyed in **0.274 ms**.

---

## Local CPU Benchmark Results (252,000 Rows, Zero Paid APIs)

### Experiment 1 · Full Logical Backup vs Thin Snapshot Clone + Deterministic PII Masking (1 → 40 Sandboxes)

![Exp 1 Scaling Chart](charts/exp1_cloning_scale.png)

| Concurrent Sandboxes | Full Backup Latency | Thin Clone Latency | Speedup | Full Disk | Thin Disk | Storage Reduction | Raw PII Exposed (Full vs Thin) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 50.73 ms | 0.99 ms | 51.0× | 23.77 MB | 0.020 MB | 1,217× | 50,000 vs **0** |
| 5 | 285.85 ms | 4.35 ms | 65.7× | 118.83 MB | 0.098 MB | 1,217× | 250,000 vs **0** |
| 10 | 496.81 ms | 11.13 ms | 44.6× | 237.66 MB | 0.195 MB | 1,217× | 500,000 vs **0** |
| 20 | 1,054.65 ms | 19.70 ms | 53.5× | 475.31 MB | 0.391 MB | 1,217× | 1,000,000 vs **0** |
| **40** | **1,755.54 ms** | **35.85 ms (0.90 ms/SB)** | **49.0× faster** | **950.63 MB** | **0.781 MB** | **1,216.8× leaner** | **2,000,000 vs 0** |

### Experiment 2 · Static SQL Check Only vs End-to-End Cloned Sandbox (30 Multi-Step Agent Ops: 18 Valid, 12 Buggy)

![Exp 2 Bug Catch Chart](charts/exp2_bug_catch.png)

| Bug Class (3 Ops Each) | Static SQL / EXPLAIN Only | End-to-End Cloned Sandbox + 5-Check Gate |
| --- | :---: | :---: |
| Double Refunds (140% refunded + duplicate Stripe key) | 0 / 3 (0%) | **3 / 3 (100%)** |
| Negative Inventory Over-Allocation | 0 / 3 (0%) | **3 / 3 (100%)** |
| Orphaned / Unbalanced Double-Entry Ledger | 0 / 3 (0%) | **3 / 3 (100%)** |
| Unauthorized External Webhook / PII Egress | 0 / 3 (0%) | **3 / 3 (100%)** |
| **Total Incident Prevention (12 Faulty Ops)** | **0 / 12 (0.0%)** | **12 / 12 (100.0%) · 0 False Rejects · 54.99 ms avg** |

### Experiment 3 · Sandbox Assertion Gate & Deterministic Promotion Plan

![Exp 3 Promotion Gate Chart](charts/exp3_promotion_gate.png)

- **18 / 18 valid runs** exported deterministic Promotion Plans (SQL diff statements + intercepted external call manifest + DuckDB proof + SHA-256 digest).
- **12 / 12 faulty sandboxes** blocked and destroyed cleanly in **0.274 ms avg teardown**.
- **36 external API calls** intercepted with **0 real external egress** and **0.0% production drift** (`vespera_prod.db` SHA-256 verified bit-identical before and after).

---

## Interactive FastAPI Workbench (Port 8600)

![PII Masking Inspector](screenshots/ui_pii_masking.png)
![Intercepted Side-Effect Ledger](screenshots/ui_side_effects.png)
![Invariant Diff & Promotion Gate](screenshots/ui_promotion_gate.png)

---

## Quick Start (100% Local CPU)

```bash
pip install duckdb fastapi uvicorn matplotlib pillow
python src/benchmark.py
python src/make_charts.py
uvicorn app:app --app-dir src --host 127.0.0.1 --port 8600
# Open http://127.0.0.1:8600
```
