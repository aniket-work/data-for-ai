# Lesson 116 · Event-Driven AI Agents with Kafka & Streaming Data: Autonomous Incident Investigations

> **Video:** [Watch Lesson 116 on YouTube](https://youtu.be/t--AKylzB4s)

100% local CPU hands-on implementation and 3-experiment benchmark for **Anchorpoint Commerce**, demonstrating why hourly batch polling wakes agents too late and why wiring an AI agent directly to a raw Kafka firehose triggers alert storms, duplicate investigations, poison-pill crashes, and runaway token spend.

## Architecture

![Event-Driven AI Agent Architecture](diagrams/event_driven_kafka_architecture.png)

**Production Pattern — Stateful Sliding-Window Gate:**
1. **Partitioned Event Log (`LocalKafkaBroker` in SQLite WAL mode):** 3 operational topics (`payments.events`, `gateway.telemetry`, `fulfillment.sla` — 4 deterministic `SHA-256(region:service)` partitions each = 12 partitions) + Dead-Letter Queue (`events.dlq`).
2. **Schema Guard & Committed Offsets:** Validates every payload before it reaches agent state; quarantines malformed poison pills to `events.dlq` with source topic/partition/offset metadata and commits the offset so partitions never stall.
3. **Stateful Sliding-Window Gate + Idempotent Cooldown:** Maintains a 60-second event-time sliding window per `region:service`, waking the Autonomous Incident Investigator **only** when `>= 2` distinct topics and `>= 3` anomalous signals correlate inside the window and the entity is outside its 300-second cooldown.
4. **Autonomous Incident Investigator:** Produces structured root-cause memos with correlated cross-topic evidence, severity, event IDs, and recommended runbook actions in ~1.41 ms on local CPU.

## Workload (Anchorpoint Commerce — 12,000 Events over 6 Hours)

| Category | Count | Details |
| :--- | ---: | :--- |
| Real Multi-Signal Incidents | **18** (108 events) | Correlated across `payments.events`, `gateway.telemetry`, `fulfillment.sla` within 18s |
| Noisy Transient Spikes | **420** | Single-topic self-healing blips (GC pauses, one-off retries, carrier jitter) |
| Duplicate Redeliveries | **350** | At-least-once broker redeliveries (180 incident dups + 170 noise dups) |
| Malformed Poison Pills | **40** | Corrupt JSON, missing required fields, bad timestamps, negative latency/amounts |
| Healthy Baseline Events | **11,082** | Normal operational telemetry across all 12 partitions |
| **Total** | **12,000** | Deterministic seed (`seed=116`), zero external broker dependencies |

## Measured Local CPU Benchmark Results

### Experiment 1 — Detection Latency (MTTD), Recall & Alert-Storm Suppression
| Strategy | Incident Recall | Agent Triggers | False / Dup Triggers | Mean MTTD (Event-Time) | Poison Errors | Est. Tokens |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Hourly Batch Polling** | 18/18 (100.0%) | 93 | 75 | 3,284.4 s (54.7 min) | 40 | 172,050 |
| **Naive Firehose Agent** | 18/18 (100.0%) | 878 | 860 | 1.39 s | 40 | 1,624,300 |
| **Stateful Windowed Event-Driven** | **18/18 (100.0%)** | **18** | **0** | **6.8 s (483x vs Batch)** | **0 (40/40 DLQ)** | **33,300 (-97.9%)** |

![Experiment 1 Chart](charts/exp1_mttd_and_alert_storm.png)

### Experiment 2 — Mid-Stream Crash Recovery (Crash @ Event 6,000) & DLQ Isolation
- **Committed-Offset Replay:** Phase 1 processed 6,000 events (9 incidents), simulated hard crash, Phase 2 resumed from SQLite committed offsets and processed remaining 6,000 events (9 incidents) -> **12,000/12,000 events (0 lost)**, **18/18 unique incidents (0 duplicate triggers)** vs **439 duplicate triggers** for Naive Firehose on restart.
- **DLQ Poison-Pill Isolation:** **40/40 (100.0%)** malformed poison pills isolated into `events.dlq` without stalling any partition.

![Experiment 2 Chart](charts/exp2_crash_recovery_and_dlq.png)

### Experiment 3 — Token Efficiency & Local CPU Streaming Throughput
- **Token Savings:** **97.9%** reduction vs Naive Firehose (33,300 vs 1,624,300 tokens).
- **Sustained Local CPU Throughput:** **157,457 events/sec** across 3 warm runs.
- **Trigger-to-Memo Latency:** **1.41 ms p50 / 1.41 ms p95**.

![Experiment 3 Chart](charts/exp3_throughput_and_tokens.png)

## Local FastAPI Monitor Workbench (Port 8618)

| Partitions & Sliding-Window Gate | Investigation Memos & DLQ Inspector |
| :---: | :---: |
| ![Workbench Monitor](screenshots/workbench_monitor.png) | ![Workbench DLQ & Memos](screenshots/workbench_dlq_memo.png) |

## Quickstart (100% Local CPU)

```bash
pip install -r requirements.txt
python src/benchmark.py     # Replays 12,000 events & runs all 3 experiments
python src/gen_charts.py    # Regenerates benchmark charts & architecture diagram
python src/app.py           # Launches Event-Driven Agent Monitor on http://127.0.0.1:8618
```
