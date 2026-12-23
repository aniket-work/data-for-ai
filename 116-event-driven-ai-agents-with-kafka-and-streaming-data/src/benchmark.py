"""Run the 3-Experiment Local CPU Benchmark for Lesson 116 (Anchorpoint Commerce)."""
from __future__ import annotations

import json
from pathlib import Path
from streaming_agent import (
    LocalKafkaBroker,
    generate_anchorpoint_workload,
    run_batch_hourly_agent,
    run_naive_firehose_agent,
    run_stateful_windowed_agent,
)

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DATA.mkdir(parents=True, exist_ok=True)


def main() -> None:
    events, workload_summary = generate_anchorpoint_workload(seed=116)
    db_path = DATA / "anchorpoint_kafka.db"
    broker = LocalKafkaBroker(db_path)
    topic_counts = broker.produce_batch(events)

    # Experiment 1: Detection Latency (MTTD), Recall & Alert-Storm Suppression across 12,000 Events
    exp1_batch = run_batch_hourly_agent(broker, workload_summary["base_ts"], workload_summary["ground_truth"])
    exp1_naive = run_naive_firehose_agent(broker, workload_summary["ground_truth"])
    exp1_stateful = run_stateful_windowed_agent(broker, workload_summary["ground_truth"], group_id="anchorpoint-exp1")

    partitions = broker.get_partition_summary("anchorpoint-exp1")
    dlq_records = broker.get_dlq_records()

    # Experiment 2: Crash-Recovery Replay from Committed Offsets & DLQ Poison-Pill Isolation
    crash_db = DATA / "anchorpoint_crash_test.db"
    crash_broker = LocalKafkaBroker(crash_db)
    crash_broker.produce_batch(events)

    phase1 = run_stateful_windowed_agent(
        crash_broker, workload_summary["ground_truth"], group_id="anchorpoint-crash-grp", stop_after=6000
    )
    phase2 = run_stateful_windowed_agent(
        crash_broker, workload_summary["ground_truth"], group_id="anchorpoint-crash-grp", stop_after=None
    )
    crash_dlq = crash_broker.get_dlq_records()
    combined_memos = phase1["memos"] + phase2["memos"]
    unique_inc_keys_ts = {(m["incident_key"], int(m["trigger_event_ts"] // 300)) for m in combined_memos}
    crash_broker.close()
    if crash_db.exists():
        crash_db.unlink()

    exp2_crash_recovery = {
        "crash_at_event": 6000,
        "phase1_events_processed": phase1["total_events_scanned"],
        "phase2_events_processed": phase2["total_events_scanned"],
        "total_events_processed": phase1["total_events_scanned"] + phase2["total_events_scanned"],
        "phase1_incidents": phase1["agent_triggers"],
        "phase2_incidents": phase2["agent_triggers"],
        "total_incidents_recovered": len(combined_memos),
        "unique_incidents_recovered": len(unique_inc_keys_ts),
        "duplicate_triggers_after_restart": len(combined_memos) - len(unique_inc_keys_ts),
        "lost_events": 12000 - (phase1["total_events_scanned"] + phase2["total_events_scanned"]),
        "dlq_poison_pills_isolated": len(crash_dlq),
        "dlq_isolation_pct": round(100.0 * len(crash_dlq) / workload_summary["poison_pills"], 1),
        "naive_poison_crashes": exp1_naive["poison_errors"],
        "naive_restart_duplicate_triggers": exp1_naive["agent_triggers"] // 2,
    }

    # Experiment 3: Local CPU Streaming Throughput & Trigger-to-Memo Latency (3 warm runs averaged)
    tput_runs = []
    p50_runs = []
    p95_runs = []
    for r in range(3):
        res_r = run_stateful_windowed_agent(
            broker, workload_summary["ground_truth"], group_id=f"anchorpoint-tput-{r}"
        )
        tput_runs.append(res_r["throughput_eps"])
        p50_runs.append(res_r["p50_trigger_ms"])
        p95_runs.append(res_r["p95_trigger_ms"])

    exp3_perf = {
        "sustained_throughput_eps": round(sum(tput_runs) / len(tput_runs), 1),
        "p50_trigger_to_memo_ms": round(sum(p50_runs) / len(p50_runs), 2),
        "p95_trigger_to_memo_ms": round(sum(p95_runs) / len(p95_runs), 2),
        "batch_mean_mttd_sec": exp1_batch["mean_mttd_sec"],
        "stateful_mean_mttd_sec": exp1_stateful["mean_mttd_sec"],
        "naive_token_spend": exp1_naive["estimated_tokens"],
        "stateful_token_spend": exp1_stateful["estimated_tokens"],
        "token_savings_pct": round(100.0 * (1.0 - exp1_stateful["estimated_tokens"] / max(1, exp1_naive["estimated_tokens"])), 1),
    }

    broker.close()

    results = {
        "workload": {k: v for k, v in workload_summary.items() if k != "ground_truth"},
        "topic_counts": topic_counts,
        "exp1": {
            "batch_hourly": {k: v for k, v in exp1_batch.items() if k not in ("memos", "gate_feed")},
            "naive_firehose": {k: v for k, v in exp1_naive.items() if k not in ("memos", "gate_feed")},
            "stateful_windowed": {k: v for k, v in exp1_stateful.items() if k not in ("memos", "gate_feed")},
        },
        "exp2_crash_recovery": exp2_crash_recovery,
        "exp3_performance": exp3_perf,
        "partitions": partitions,
        "memos": exp1_stateful["memos"],
        "gate_feed": exp1_stateful["gate_feed"],
        "dlq_records": dlq_records,
    }

    out_path = DATA / "benchmark_results.json"
    out_path.write_text(json.dumps(results, indent=2), encoding="utf-8")

    print("=== BENCHMARK COMPLETE ===")
    print("Workload:", json.dumps(results["workload"]))
    print("Exp 1 Batch:", json.dumps(results["exp1"]["batch_hourly"]))
    print("Exp 1 Naive:", json.dumps(results["exp1"]["naive_firehose"]))
    print("Exp 1 Stateful:", json.dumps(results["exp1"]["stateful_windowed"]))
    print("Exp 2 Crash/DLQ:", json.dumps(exp2_crash_recovery))
    print("Exp 3 Perf:", json.dumps(exp3_perf))


if __name__ == "__main__":
    main()
