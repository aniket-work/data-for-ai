"""Domain models, external side-effect gateways, and chaos fault injector for Kestrel Claims & Disbursements."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


class WorkerCrashError(RuntimeError):
    """Simulated SIGKILL / OOM / deploy crash during workflow execution."""
    def __init__(self, step_name: str, phase: str):
        super().__init__(f"Worker crashed at step={step_name} phase={phase}")
        self.step_name = step_name
        self.phase = phase


@dataclass
class ClaimRequest:
    claim_id: str
    policy_holder: str
    claim_type: str
    amount_usd: float
    incident_summary: str
    crash_plan: list[tuple[str, str]] = field(default_factory=list)
    # crash_plan entries: (step_name, phase) where phase in {"before_commit", "after_side_effect_before_commit"}


@dataclass
class ExternalWorldLedger:
    """Tracks every real external call made across retries to measure duplicate damage."""
    llm_calls: list[dict[str, Any]] = field(default_factory=list)
    payout_charges: list[dict[str, Any]] = field(default_factory=list)
    payout_idempotency_store: dict[str, dict[str, Any]] = field(default_factory=dict)
    emails_sent: list[dict[str, Any]] = field(default_factory=list)
    email_idempotency_store: dict[str, dict[str, Any]] = field(default_factory=dict)
    ledger_entries: list[dict[str, Any]] = field(default_factory=list)
    ledger_idempotency_store: dict[str, dict[str, Any]] = field(default_factory=dict)

    def call_llm(self, claim_id: str, step: str, prompt_tokens: int, completion_tokens: int, cost_usd: float) -> dict[str, Any]:
        rec = {
            "claim_id": claim_id,
            "step": step,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "cost_usd": cost_usd,
        }
        self.llm_calls.append(rec)
        if step == "llm_intake_triage":
            return {"severity": "medium", "eligible": True, "triage_code": f"TRG-{claim_id[-3:]}", "cost_usd": cost_usd}
        return {"risk_score": 0.14, "requires_human_approval": True, "policy_clause": "SEC-4.2", "cost_usd": cost_usd}

    def execute_payout(self, claim_id: str, amount_usd: float, idempotency_key: str | None = None) -> dict[str, Any]:
        if idempotency_key and idempotency_key in self.payout_idempotency_store:
            # External payment gateway recognizes the idempotency key and returns original receipt without re-charging
            return {**self.payout_idempotency_store[idempotency_key], "deduplicated": True}
        receipt = {
            "tx_id": f"PAY-{len(self.payout_charges) + 1:05d}",
            "claim_id": claim_id,
            "amount_usd": amount_usd,
            "idempotency_key": idempotency_key,
            "deduplicated": False,
        }
        self.payout_charges.append(receipt)
        if idempotency_key:
            self.payout_idempotency_store[idempotency_key] = receipt
        return receipt

    def send_email(self, claim_id: str, recipient: str, subject: str, idempotency_key: str | None = None) -> dict[str, Any]:
        if idempotency_key and idempotency_key in self.email_idempotency_store:
            return {**self.email_idempotency_store[idempotency_key], "deduplicated": True}
        msg = {
            "msg_id": f"EML-{len(self.emails_sent) + 1:05d}",
            "claim_id": claim_id,
            "recipient": recipient,
            "subject": subject,
            "idempotency_key": idempotency_key,
            "deduplicated": False,
        }
        self.emails_sent.append(msg)
        if idempotency_key:
            self.email_idempotency_store[idempotency_key] = msg
        return msg

    def record_ledger(self, claim_id: str, tx_id: str, amount_usd: float, idempotency_key: str | None = None) -> dict[str, Any]:
        if idempotency_key and idempotency_key in self.ledger_idempotency_store:
            return {**self.ledger_idempotency_store[idempotency_key], "deduplicated": True}
        entry = {
            "entry_id": f"LDG-{len(self.ledger_entries) + 1:05d}",
            "claim_id": claim_id,
            "tx_id": tx_id,
            "amount_usd": amount_usd,
            "deduplicated": False,
        }
        self.ledger_entries.append(entry)
        if idempotency_key:
            self.ledger_idempotency_store[idempotency_key] = entry
        return entry


class FaultInjector:
    """Fires each scheduled crash once so retries can progress like real production crashes."""
    def __init__(self, crash_plan: list[tuple[str, str]]):
        self._remaining = list(crash_plan)
        self.fired: list[tuple[str, str]] = []

    def maybe_crash(self, step_name: str, phase: str) -> None:
        if (step_name, phase) in self._remaining:
            self._remaining.remove((step_name, phase))
            self.fired.append((step_name, phase))
            raise WorkerCrashError(step_name, phase)
