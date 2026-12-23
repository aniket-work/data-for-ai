"""Reference 2026 Pattern: Pydantic AI + Temporal (dedicated event-sourced durable execution cluster).
Install: pip install 'pydantic-ai-slim[temporal]' temporalio
"""
from __future__ import annotations

from datetime import timedelta
from pydantic import BaseModel
from pydantic_ai import Agent
from pydantic_ai.durable_exec.temporal import TemporalAgent
from temporalio import activity, workflow


class ClaimAssessment(BaseModel):
    eligible: bool
    risk_score: float
    policy_clause: str


base_agent = Agent(
    "openai:gpt-4.1-mini",
    name="kestrel_temporal_agent",
    output_type=ClaimAssessment,
    instructions="Assess Kestrel Claims policy eligibility and fraud risk.",
)
temporal_agent = TemporalAgent(base_agent)


@activity.defn
async def disburse_payout_activity(claim_id: str, amount_usd: float, idempotency_key: str) -> dict:
    # External payment gateway deduplicates on idempotency_key if worker crashes before ACK
    return {"claim_id": claim_id, "amount_usd": amount_usd, "idempotency_key": idempotency_key, "status": "paid"}


@activity.defn
async def send_confirmation_email_activity(claim_id: str, recipient: str, idempotency_key: str) -> dict:
    return {"claim_id": claim_id, "recipient": recipient, "idempotency_key": idempotency_key, "sent": True}


@workflow.defn
class KestrelClaimWorkflow:
    def __init__(self) -> None:
        self._approval: dict | None = None

    @workflow.signal
    async def underwriter_decision(self, decision: dict) -> None:
        self._approval = decision

    @workflow.run
    async def run(self, claim_id: str, amount_usd: float, recipient: str, summary: str) -> dict:
        wf_id = workflow.info().workflow_id

        # Step 1-2: TemporalAgent automatically wraps model requests as durable activities
        result = await temporal_agent.run(f"Evaluate claim {claim_id}: {summary}")

        # Step 3: Durable signal wait — survives worker restarts & deploys for days/weeks
        await workflow.wait_condition(lambda: self._approval is not None, timeout=timedelta(hours=72))
        if not self._approval or not self._approval.get("approved"):
            return {"claim_id": claim_id, "status": "rejected"}

        # Step 4-5: Activities with deterministic workflow-scoped idempotency keys
        payout = await workflow.execute_activity(
            disburse_payout_activity,
            args=[claim_id, amount_usd, f"{wf_id}:payout:v1"],
            start_to_close_timeout=timedelta(seconds=30),
        )
        email = await workflow.execute_activity(
            send_confirmation_email_activity,
            args=[claim_id, recipient, f"{wf_id}:email:v1"],
            start_to_close_timeout=timedelta(seconds=20),
        )
        return {"claim_id": claim_id, "assessment": result.output.model_dump(), "payout": payout, "email": email}
