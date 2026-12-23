"""Reference 2026 Pattern: Pydantic AI + DBOS (Postgres/SQLite-backed durable workflows in your app DB).
Install: pip install 'pydantic-ai-slim[dbos]' dbos
"""
from __future__ import annotations

from dbos import DBOS, DBOSConfig
from pydantic import BaseModel
from pydantic_ai import Agent
from pydantic_ai.durable_exec.dbos import DBOSAgent


class TriageResult(BaseModel):
    eligible: bool
    severity: str
    risk_score: float


triage_agent = Agent(
    "openai:gpt-4.1-mini",
    name="kestrel_triage_agent",
    output_type=TriageResult,
    instructions="Evaluate travel and cargo insurance claims for Kestrel Claims.",
)

# Wrap once at module load: DBOS automatically journals every LLM call & tool step
durable_triage_agent = DBOSAgent(triage_agent)


@DBOS.step()
def issue_payout_step(claim_id: str, amount_usd: float) -> dict:
    # Deterministic idempotency key derived from DBOS.workflow_id + step
    idem_key = f"{DBOS.workflow_id}:payout_card_transfer:v1"
    return {"claim_id": claim_id, "amount_usd": amount_usd, "idempotency_key": idem_key, "status": "disbursed"}


@DBOS.step()
def send_email_step(claim_id: str, recipient: str, tx_id: str) -> dict:
    idem_key = f"{DBOS.workflow_id}:send_customer_email:v1"
    return {"claim_id": claim_id, "recipient": recipient, "tx_id": tx_id, "idempotency_key": idem_key}


@DBOS.workflow()
def kestrel_claim_workflow(claim_id: str, amount_usd: float, recipient: str, summary: str) -> dict:
    # Step 1 & 2: Journaled LLM calls via DBOSAgent (never re-billed after crash!)
    triage = durable_triage_agent.run_sync(f"Triage claim {claim_id}: {summary}").output

    # Step 3: Durable multi-day human approval wait (0 worker RAM while waiting)
    approval = DBOS.recv(topic="underwriter_approval", timeout_seconds=72 * 3600)
    if not approval or not approval.get("approved"):
        return {"claim_id": claim_id, "status": "declined_or_timed_out"}

    # Step 4 & 5: Idempotent side-effect steps
    payout = issue_payout_step(claim_id, amount_usd)
    email = send_email_step(claim_id, recipient, payout["idempotency_key"])
    return {"claim_id": claim_id, "triage": triage.model_dump(), "payout": payout, "email": email}


if __name__ == "__main__":
    config: DBOSConfig = {"name": "kestrel-claims", "system_database_url": "sqlite:///kestrel_dbos.sqlite"}
    DBOS(config=config)
    DBOS.launch()
    print("DBOS durable workflow engine ready (zero extra cluster needed).")
