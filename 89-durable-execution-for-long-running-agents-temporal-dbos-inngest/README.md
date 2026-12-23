# Lesson 89: Durable Execution for Long-Running AI Agents (Temporal, DBOS, Inngest)

> **Video:** Coming soon (YouTube publish queue)  
> **Stack:** 100% local CPU Python (SQLite WAL event journal, FastAPI, matplotlib) + authentic 2026 reference templates for **Pydantic AI + DBOS**, **Pydantic AI + Temporal**, and **Inngest TypeScript**.

## Why Plain Job Queues Break Long-Running Agents

Production AI agents rarely finish in 3 seconds. They triage claims, wait **72 hours** for human approvals, issue payouts, send customer emails, and settle ledgers across rolling deploys and container restarts.

When a worker crashes on a plain job queue (Celery, RQ, SQS), the job restarts from **Step 1** — forgetting that the agent **already called the LLM twice, charged a credit card, and sent an email**. Even ad-hoc database checkpoints still double-charge customers whenever a crash hits in the **dual-write window** (after the external payment/email API succeeds, before the local DB commit finishes).

**Durable Execution** fixes this with four primitives:
1. **Append-only step journal (memoization):** every LLM call and tool step freezes its output once `STEP_COMPLETED` is committed.
2. **Deterministic workflow replay:** on crash recovery, a replacement worker replays completed steps from the journal in sub-millisecond time instead of re-calling LLMs or APIs.
3. **Pre-registered deterministic idempotency keys:** before dispatching a payment or email, the engine journals `STEP_STARTED` with `{workflow_id}:{step_name}:v1` and passes it to the external gateway so replay after a dual-write crash deduplicates cleanly.
4. **Zero-RAM durable waits & signals:** pausing 72 hours for a human underwriter writes `WAITING_SIGNAL` to disk and frees 100% of worker RAM and slots.

---

## 3-Experiment Local CPU Chaos Benchmark (Kestrel Claims & Disbursements)

Run the full benchmark locally in under 2 seconds (zero API keys required):

```bash
python src/benchmark.py
```

### Experiment 1 — 60 Chaos Workflows × 3 Engines (180 Runs)

6-step agent workflow: `llm_intake_triage` → `llm_policy_risk_check` → `wait_human_approval` → `payout_card_transfer` → `send_customer_email` → `finalize_ledger`. Includes 10 clean runs, 10 LLM crashes, 12 rolling-deploy wait crashes, 12 payout dual-write crashes, 8 email dual-write crashes, and 8 multi-crash workflows.

| Engine | Completion Rate | Duplicate Card Payouts | $ Leaked in Double Payouts | Duplicate Emails | Duplicate LLM Calls | Steps Replayed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Plain Job Queue** | 100.0% | **28** | **$16,453.89** | **12** | **111** ($2.32 wasted) | 0 |
| **Manual Ad-hoc Checkpoints** | 100.0% | **16** | **$9,488.20** | **12** | 14 ($0.31 wasted) | 0 |
| **Durable Execution + Idempotency Keys (SQLite WAL)** | **100.0%** | **0** | **$0.00** | **0** | 14 ($0.31 wasted)* | **137** |

**Honest distributed systems nuance: when a worker dies after an LLM finishes generating tokens and before the local journal commit completes, no orchestrator can recover an uncommitted HTTP body in volatile RAM — that single step retries once (at-least-once). Pairing durable execution with deterministic idempotency keys gives **effectively-once** business side effects (0 duplicate payouts, 0 duplicate emails).*

![Experiment 1 Chaos Damage](charts/exp1_chaos_damage.png)

### Experiment 2 — 72-Hour Human-in-the-Loop Wait (100 Concurrent Workflows, 4 Rolling Deploys)

| Strategy | Survival Across 4 Deploys | Active Worker RAM While Paused | Worker Slots Occupied | Wasted DB Poll Queries (72h) | Disk Footprint |
| --- | ---: | ---: | ---: | ---: | ---: |
| **In-Memory `await` / `sleep`** | **0.0%** (0/100) | 25.0 MB | 100 | 0 | 0 KB |
| **Ad-hoc DB + 30s Polling Cron** | 100.0% (100/100) | 4.2 MB | 4 | **864,000** | DB table |
| **Durable Signal Wait (SQLite WAL)** | **100.0%** (100/100) | **0.0 MB** | **0** | **0** | **32.0 KB** |

![Experiment 2 Long-Horizon Wait](charts/exp2_long_horizon_wait.png)

### Experiment 3 — Deterministic Journal Replay Latency (200 Local CPU Replays)

| Metric | Value |
| --- | ---: |
| **SQLite WAL Journal Replay (p50)** | **0.018 ms** (18 µs) |
| **SQLite WAL Journal Replay (p95 / p99)** | **0.022 ms / 0.033 ms** |
| **Full Step-1 Re-Execution (2 LLMs + Payout + Email)** | **3,200 ms** |
| **Crash Recovery Speedup** | **177,778× faster** ($0.00 extra LLM cost vs $0.042/restart) |

![Experiment 3 Replay Latency](charts/exp3_replay_latency.png)

---

## Interactive Chaos & Replay Workbench (FastAPI, Port 8591)

```bash
python src/workbench.py
# Open http://127.0.0.1:8591
```

Inject crashes at any step boundary (including Step 4 dual-write payout crashes), compare Plain Job Queue vs Manual Checkpoints vs Durable Execution live, and inspect the append-only SQLite WAL `workflow_events` journal.

![Workbench Chaos Injector](screenshots/workbench_chaos_replay.png)
![Workbench Event Journal](screenshots/workbench_event_journal.png)

---

## 2026 Reference Implementations (`reference/`)

- `reference/pydantic_ai_dbos.py` — **Pydantic AI + DBOS** (`DBOSAgent`, `@DBOS.workflow()`, `@DBOS.step()`, `DBOS.recv()` on Postgres/SQLite with zero extra cluster)
- `reference/pydantic_ai_temporal.py` — **Pydantic AI + Temporal** (`TemporalAgent`, `@workflow.defn`, `@activity.defn`, `workflow.wait_condition()` on Temporal Server/Cloud)
- `reference/inngest_durable_agent.ts` — **Inngest TypeScript** (`step.run`, `step.waitForEvent`, `step.sleep` for serverless agents)

## Repository Layout

```text
89-durable-execution-for-long-running-agents-temporal-dbos-inngest/
├── README.md
├── src/
│   ├── models.py          # Claim domain models, external gateways, fault injector
│   ├── engines.py         # Plain Queue, Manual Checkpoints, SQLite WAL Durable Engine
│   ├── benchmark.py       # 3-experiment local CPU chaos benchmark
│   ├── gen_charts.py      # Publication-grade dark-theme matplotlib charts
│   └── workbench.py       # FastAPI Chaos & Replay Workbench (port 8591)
├── reference/
│   ├── pydantic_ai_dbos.py
│   ├── pydantic_ai_temporal.py
│   └── inngest_durable_agent.ts
├── data/
│   ├── benchmark_results.json
│   └── showcase_history.json
├── charts/
│   ├── durable_architecture.png
│   ├── exp1_chaos_damage.png
│   ├── exp2_long_horizon_wait.png
│   └── exp3_replay_latency.png
└── screenshots/
    ├── workbench_chaos_replay.png
    └── workbench_event_journal.png
```
