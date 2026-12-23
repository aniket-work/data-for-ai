"""Three workflow execution engines for Lesson 89:
1. PlainJobQueueEngine: standard retry-from-step-1 worker (no step memoization, no idempotency keys)
2. ManualCheckpointEngine: ad-hoc DB status checkpointing (suffers dual-write gap after external side effects)
3. DurableExecutionEngine: SQLite-journaled deterministic replay + pre-registered idempotency keys + durable signal wait
"""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any

from models import ClaimRequest, ExternalWorldLedger, FaultInjector, WorkerCrashError

STEP_ORDER = [
    "llm_intake_triage",
    "llm_policy_risk_check",
    "wait_human_approval",
    "payout_card_transfer",
    "send_customer_email",
    "finalize_ledger",
]


def run_plain_job_queue(claim: ClaimRequest, world: ExternalWorldLedger, max_attempts: int = 4) -> dict[str, Any]:
    """Plain job queue: on crash, worker restarts the entire job from Step 1."""
    injector = FaultInjector(claim.crash_plan)
    attempts = 0
    step_executions = 0
    events: list[dict[str, Any]] = []
    completed = False

    while attempts < max_attempts:
        attempts += 1
        try:
            # Step 1: LLM Intake
            step_executions += 1
            triage = world.call_llm(claim.claim_id, "llm_intake_triage", 900, 300, 0.018)
            events.append({"attempt": attempts, "step": "llm_intake_triage", "status": "ran"})
            injector.maybe_crash("llm_intake_triage", "after_side_effect_before_commit")

            # Step 2: LLM Policy & Risk
            step_executions += 1
            risk = world.call_llm(claim.claim_id, "llm_policy_risk_check", 1200, 400, 0.024)
            events.append({"attempt": attempts, "step": "llm_policy_risk_check", "status": "ran"})
            injector.maybe_crash("llm_policy_risk_check", "after_side_effect_before_commit")

            # Step 3: Human approval wait (blocking in-memory wait)
            step_executions += 1
            injector.maybe_crash("wait_human_approval", "during_wait")
            approval = {"approved": True, "approver": "underwriter_04"}
            events.append({"attempt": attempts, "step": "wait_human_approval", "status": "ran"})

            # Step 4: Card Payout (no idempotency key!)
            step_executions += 1
            receipt = world.execute_payout(claim.claim_id, claim.amount_usd, idempotency_key=None)
            events.append({"attempt": attempts, "step": "payout_card_transfer", "status": "ran", "tx_id": receipt["tx_id"]})
            injector.maybe_crash("payout_card_transfer", "after_side_effect_before_commit")

            # Step 5: Customer Email (no idempotency key!)
            step_executions += 1
            email = world.send_email(
                claim.claim_id,
                f"{claim.policy_holder.lower().replace(' ', '.')}@kestrel-claims.example.invalid",
                f"Payout {receipt['tx_id']} issued for {claim.claim_id}",
                idempotency_key=None,
            )
            events.append({"attempt": attempts, "step": "send_customer_email", "status": "ran", "msg_id": email["msg_id"]})
            injector.maybe_crash("send_customer_email", "after_side_effect_before_commit")

            # Step 6: Ledger finalize
            step_executions += 1
            world.record_ledger(claim.claim_id, receipt["tx_id"], claim.amount_usd, idempotency_key=None)
            events.append({"attempt": attempts, "step": "finalize_ledger", "status": "ran"})
            injector.maybe_crash("finalize_ledger", "after_side_effect_before_commit")

            completed = True
            break
        except WorkerCrashError as e:
            events.append({"attempt": attempts, "step": e.step_name, "status": "crashed", "phase": e.phase})

    return {
        "engine": "plain_job_queue",
        "claim_id": claim.claim_id,
        "completed": completed,
        "attempts": attempts,
        "step_executions": step_executions,
        "crashes_injected": len(injector.fired),
        "events": events,
    }


def run_manual_checkpoints(claim: ClaimRequest, world: ExternalWorldLedger, max_attempts: int = 4) -> dict[str, Any]:
    """Ad-hoc DB checkpoints: saves step output AFTER external call completes.
    Avoids earlier step reruns, BUT crashes between external side-effect and DB commit still duplicate charges/emails.
    """
    injector = FaultInjector(claim.crash_plan)
    checkpoints: dict[str, Any] = {}
    attempts = 0
    step_executions = 0
    events: list[dict[str, Any]] = []
    completed = False

    while attempts < max_attempts:
        attempts += 1
        try:
            if "llm_intake_triage" not in checkpoints:
                step_executions += 1
                res = world.call_llm(claim.claim_id, "llm_intake_triage", 900, 300, 0.018)
                injector.maybe_crash("llm_intake_triage", "after_side_effect_before_commit")
                checkpoints["llm_intake_triage"] = res
                events.append({"attempt": attempts, "step": "llm_intake_triage", "status": "ran"})
            else:
                events.append({"attempt": attempts, "step": "llm_intake_triage", "status": "skipped_checkpoint"})

            if "llm_policy_risk_check" not in checkpoints:
                step_executions += 1
                res = world.call_llm(claim.claim_id, "llm_policy_risk_check", 1200, 400, 0.024)
                injector.maybe_crash("llm_policy_risk_check", "after_side_effect_before_commit")
                checkpoints["llm_policy_risk_check"] = res
                events.append({"attempt": attempts, "step": "llm_policy_risk_check", "status": "ran"})
            else:
                events.append({"attempt": attempts, "step": "llm_policy_risk_check", "status": "skipped_checkpoint"})

            if "wait_human_approval" not in checkpoints:
                step_executions += 1
                injector.maybe_crash("wait_human_approval", "during_wait")
                checkpoints["wait_human_approval"] = {"approved": True, "approver": "underwriter_04"}
                events.append({"attempt": attempts, "step": "wait_human_approval", "status": "ran"})
            else:
                events.append({"attempt": attempts, "step": "wait_human_approval", "status": "skipped_checkpoint"})

            if "payout_card_transfer" not in checkpoints:
                step_executions += 1
                # External call succeeds, then worker crashes BEFORE local checkpoint commit!
                receipt = world.execute_payout(claim.claim_id, claim.amount_usd, idempotency_key=None)
                injector.maybe_crash("payout_card_transfer", "after_side_effect_before_commit")
                checkpoints["payout_card_transfer"] = receipt
                events.append({"attempt": attempts, "step": "payout_card_transfer", "status": "ran", "tx_id": receipt["tx_id"]})
            else:
                receipt = checkpoints["payout_card_transfer"]
                events.append({"attempt": attempts, "step": "payout_card_transfer", "status": "skipped_checkpoint"})

            if "send_customer_email" not in checkpoints:
                step_executions += 1
                email = world.send_email(
                    claim.claim_id,
                    f"{claim.policy_holder.lower().replace(' ', '.')}@kestrel-claims.example.invalid",
                    f"Payout {receipt['tx_id']} issued for {claim.claim_id}",
                    idempotency_key=None,
                )
                injector.maybe_crash("send_customer_email", "after_side_effect_before_commit")
                checkpoints["send_customer_email"] = email
                events.append({"attempt": attempts, "step": "send_customer_email", "status": "ran", "msg_id": email["msg_id"]})
            else:
                events.append({"attempt": attempts, "step": "send_customer_email", "status": "skipped_checkpoint"})

            if "finalize_ledger" not in checkpoints:
                step_executions += 1
                ldg = world.record_ledger(claim.claim_id, receipt["tx_id"], claim.amount_usd, idempotency_key=None)
                injector.maybe_crash("finalize_ledger", "after_side_effect_before_commit")
                checkpoints["finalize_ledger"] = ldg
                events.append({"attempt": attempts, "step": "finalize_ledger", "status": "ran"})
            else:
                events.append({"attempt": attempts, "step": "finalize_ledger", "status": "skipped_checkpoint"})

            completed = True
            break
        except WorkerCrashError as e:
            events.append({"attempt": attempts, "step": e.step_name, "status": "crashed", "phase": e.phase})

    return {
        "engine": "manual_checkpoints",
        "claim_id": claim.claim_id,
        "completed": completed,
        "attempts": attempts,
        "step_executions": step_executions,
        "crashes_injected": len(injector.fired),
        "events": events,
    }


class DurableSQLiteJournal:
    """Append-only SQLite WAL event journal for deterministic replay & durable waits."""

    def __init__(self, db_path: str | Path):
        self.db_path = str(db_path)
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.execute("PRAGMA journal_mode=WAL;")
        self.conn.execute("PRAGMA synchronous=NORMAL;")
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS workflow_events (
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                workflow_id TEXT NOT NULL,
                step_name TEXT NOT NULL,
                event_type TEXT NOT NULL,
                idempotency_key TEXT,
                payload_json TEXT,
                ts_ms REAL NOT NULL
            )
        """)
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_wf_step ON workflow_events(workflow_id, step_name, event_type)")
        self.conn.commit()

    def get_completed_steps(self, workflow_id: str) -> dict[str, dict[str, Any]]:
        cur = self.conn.execute(
            "SELECT step_name, payload_json FROM workflow_events WHERE workflow_id=? AND event_type='STEP_COMPLETED' ORDER BY seq ASC",
            (workflow_id,),
        )
        out: dict[str, dict[str, Any]] = {}
        for step_name, payload_json in cur.fetchall():
            out[step_name] = json.loads(payload_json)
        return out

    def append_event(self, workflow_id: str, step_name: str, event_type: str, idempotency_key: str | None, payload: Any) -> None:
        self.conn.execute(
            "INSERT INTO workflow_events (workflow_id, step_name, event_type, idempotency_key, payload_json, ts_ms) VALUES (?, ?, ?, ?, ?, ?)",
            (workflow_id, step_name, event_type, idempotency_key, json.dumps(payload), time.perf_counter() * 1000.0),
        )
        self.conn.commit()

    def get_workflow_history(self, workflow_id: str) -> list[dict[str, Any]]:
        cur = self.conn.execute(
            "SELECT seq, workflow_id, step_name, event_type, idempotency_key, payload_json, ts_ms FROM workflow_events WHERE workflow_id=? ORDER BY seq ASC",
            (workflow_id,),
        )
        rows = []
        for seq, wf_id, step, etype, ikey, pjson, ts in cur.fetchall():
            rows.append({
                "seq": seq,
                "workflow_id": wf_id,
                "step_name": step,
                "event_type": etype,
                "idempotency_key": ikey,
                "payload": json.loads(pjson) if pjson else None,
                "ts_ms": round(ts, 3),
            })
        return rows

    def close(self) -> None:
        self.conn.close()


def run_durable_execution(
    claim: ClaimRequest,
    world: ExternalWorldLedger,
    journal: DurableSQLiteJournal,
    max_attempts: int = 4,
) -> dict[str, Any]:
    """Durable Execution + Idempotency Keys:
    - Deterministic replay loads completed steps from SQLite journal in sub-millisecond time.
    - Every side-effect step writes STEP_STARTED with a deterministic idempotency key BEFORE calling external APIs.
    - On crash after external call and before STEP_COMPLETED commit, replay sends the SAME idempotency key,
      so payment/email/ledger gateways return the original receipt with 0 duplicate charges and 0 duplicate emails.
    """
    wf_id = f"wf-{claim.claim_id}"
    injector = FaultInjector(claim.crash_plan)
    attempts = 0
    step_executions = 0
    replayed_steps = 0
    events: list[dict[str, Any]] = []
    completed = False
    replay_ms_samples: list[float] = []

    def durable_step(step_name: str, fn, use_idempotency: bool = True):
        nonlocal step_executions, replayed_steps
        memo = journal.get_completed_steps(wf_id)
        if step_name in memo:
            replayed_steps += 1
            events.append({"attempt": attempts, "step": step_name, "status": "replayed_from_journal"})
            return memo[step_name]

        ikey = f"{wf_id}:{step_name}:v1" if use_idempotency else None
        journal.append_event(wf_id, step_name, "STEP_STARTED", ikey, {"attempt": attempts})
        step_executions += 1
        result = fn(ikey)
        # Crash injected right after external side effect, before STEP_COMPLETED is committed
        injector.maybe_crash(step_name, "after_side_effect_before_commit")
        journal.append_event(wf_id, step_name, "STEP_COMPLETED", ikey, result)
        events.append({"attempt": attempts, "step": step_name, "status": "executed_and_journaled", "idempotency_key": ikey})
        return result

    while attempts < max_attempts:
        attempts += 1
        t0 = time.perf_counter()
        _ = journal.get_completed_steps(wf_id)
        replay_ms_samples.append((time.perf_counter() - t0) * 1000.0)
        try:
            durable_step(
                "llm_intake_triage",
                lambda _k: world.call_llm(claim.claim_id, "llm_intake_triage", 900, 300, 0.018),
                use_idempotency=False,
            )
            durable_step(
                "llm_policy_risk_check",
                lambda _k: world.call_llm(claim.claim_id, "llm_policy_risk_check", 1200, 400, 0.024),
                use_idempotency=False,
            )

            # Step 3: Durable signal wait (survives restarts during wait with 0 worker RAM)
            memo = journal.get_completed_steps(wf_id)
            if "wait_human_approval" in memo:
                replayed_steps += 1
                events.append({"attempt": attempts, "step": "wait_human_approval", "status": "replayed_from_journal"})
            else:
                journal.append_event(wf_id, "wait_human_approval", "WAITING_SIGNAL", None, {"signal": "underwriter_approval"})
                step_executions += 1
                injector.maybe_crash("wait_human_approval", "during_wait")
                approval = {"approved": True, "approver": "underwriter_04", "waited_hours": 72}
                journal.append_event(wf_id, "wait_human_approval", "STEP_COMPLETED", None, approval)
                events.append({"attempt": attempts, "step": "wait_human_approval", "status": "signal_received_and_journaled"})

            receipt = durable_step(
                "payout_card_transfer",
                lambda ikey: world.execute_payout(claim.claim_id, claim.amount_usd, idempotency_key=ikey),
                use_idempotency=True,
            )
            durable_step(
                "send_customer_email",
                lambda ikey: world.send_email(
                    claim.claim_id,
                    f"{claim.policy_holder.lower().replace(' ', '.')}@kestrel-claims.example.invalid",
                    f"Payout {receipt['tx_id']} issued for {claim.claim_id}",
                    idempotency_key=ikey,
                ),
                use_idempotency=True,
            )
            durable_step(
                "finalize_ledger",
                lambda ikey: world.record_ledger(claim.claim_id, receipt["tx_id"], claim.amount_usd, idempotency_key=ikey),
                use_idempotency=True,
            )

            completed = True
            break
        except WorkerCrashError as e:
            journal.append_event(wf_id, e.step_name, "WORKER_CRASHED", None, {"phase": e.phase, "attempt": attempts})
            events.append({"attempt": attempts, "step": e.step_name, "status": "crashed", "phase": e.phase})

    return {
        "engine": "durable_execution",
        "workflow_id": wf_id,
        "claim_id": claim.claim_id,
        "completed": completed,
        "attempts": attempts,
        "step_executions": step_executions,
        "replayed_steps": replayed_steps,
        "crashes_injected": len(injector.fired),
        "avg_replay_ms": round(sum(replay_ms_samples) / max(1, len(replay_ms_samples)), 4),
        "events": events,
    }
