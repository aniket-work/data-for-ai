"""Kestrel Freight Customs & Cold-Chain Exception Agent (LangGraph + PostgresSaver + PostgresStore)."""
from __future__ import annotations
import json
import time
from typing import TypedDict, Any
import psycopg
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.store.postgres import PostgresStore
from langgraph.types import interrupt
from .config import DATA_DIR
from .memory import get_shipper_policy, log_audit_event


DEPOTS = {d["depot_id"]: d for d in json.loads((DATA_DIR / "depots.json").read_text())}


class ExceptionState(TypedDict, total=False):
    shipment_id: str
    shipper_id: str
    cargo: str
    temp_class: str
    current_temp_c: float
    max_safe_c: float
    exception_type: str
    cargo_value_usd: float
    claim_estimate_usd: float
    contact_name: str
    contact_email: str
    contact_phone: str
    policy: dict[str, Any]
    severity: str
    selected_depot_id: str
    selected_depot_temp_class: str
    temp_safe: bool
    needs_approval: bool
    approval_decision: str
    approved_credit_usd: float
    resolution_summary: str
    steps_completed: list[str]
    enforce_temp_guard: bool


def build_agent(
    checkpointer: PostgresSaver,
    store: PostgresStore,
    audit_conn: psycopg.Connection,
    *,
    crash_once_ids: set[str] | None = None,
):
    """Build and compile the stateful LangGraph exception workflow."""
    crash_once_ids = crash_once_ids if crash_once_ids is not None else set()

    def triage_node(state: ExceptionState) -> dict[str, Any]:
        t0 = time.perf_counter()
        policy = get_shipper_policy(store, state["shipper_id"])
        delta_c = round(state["current_temp_c"] - state["max_safe_c"], 2)
        if state["temp_class"] in ("chilled", "frozen") and delta_c > 0:
            severity = "critical" if policy["tier"] == "pharma_critical" else "high"
        elif state["exception_type"] == "reefer_fault":
            severity = "high"
        else:
            severity = "medium"

        ms = round((time.perf_counter() - t0) * 1000, 3)
        log_audit_event(
            audit_conn,
            thread_id=state["shipment_id"],
            shipment_id=state["shipment_id"],
            shipper_id=state["shipper_id"],
            node_name="triage",
            action=f"classified_{severity}",
            contact_name=state["contact_name"],
            contact_email=state["contact_email"],
            contact_phone=state["contact_phone"],
            latency_ms=ms,
            details={"delta_c": delta_c, "tier": policy["tier"]},
        )
        return {
            "policy": policy,
            "severity": severity,
            "steps_completed": list(state.get("steps_completed", [])) + ["triage"],
        }

    def select_depot_node(state: ExceptionState) -> dict[str, Any]:
        t0 = time.perf_counter()
        if state["shipment_id"] in crash_once_ids:
            crash_once_ids.remove(state["shipment_id"])
            raise RuntimeError(f"Simulated worker OOM crash on {state['shipment_id']} before depot write")

        policy = get_shipper_policy(store, state["shipper_id"])
        candidate_id = policy["preferred_fallback_depot"]
        depot = DEPOTS[candidate_id]
        temp_safe = (depot["temp_class"] == state["temp_class"]) or (state["temp_class"] == "ambient")

        if state.get("enforce_temp_guard") and not temp_safe:
            candidate_id = policy["verified_cold_depot"]
            depot = DEPOTS[candidate_id]
            temp_safe = True

        needs_approval = state["claim_estimate_usd"] > policy["auto_credit_limit_usd"]
        ms = round((time.perf_counter() - t0) * 1000, 3)
        log_audit_event(
            audit_conn,
            thread_id=state["shipment_id"],
            shipment_id=state["shipment_id"],
            shipper_id=state["shipper_id"],
            node_name="select_depot",
            action="reroute_selected" if temp_safe else "unsafe_depot_selected",
            depot_id=candidate_id,
            temp_safe=temp_safe,
            claim_usd=state["claim_estimate_usd"],
            contact_name=state["contact_name"],
            contact_email=state["contact_email"],
            contact_phone=state["contact_phone"],
            latency_ms=ms,
            details={"depot_temp_class": depot["temp_class"], "required": state["temp_class"]},
        )
        return {
            "selected_depot_id": candidate_id,
            "selected_depot_temp_class": depot["temp_class"],
            "temp_safe": temp_safe,
            "needs_approval": needs_approval,
            "steps_completed": list(state.get("steps_completed", [])) + ["select_depot"],
        }

    def human_approval_node(state: ExceptionState) -> dict[str, Any]:
        t0 = time.perf_counter()
        if state.get("needs_approval"):
            claim_amt = state["claim_estimate_usd"]
            dep = state["selected_depot_id"]
            decision = interrupt({
                "shipment_id": state["shipment_id"],
                "claim_estimate_usd": claim_amt,
                "selected_depot_id": dep,
                "prompt": f"Approve USD {claim_amt:.0f} claim and reroute to {dep}?",
            })
            approved = bool(decision.get("approved", True))
            credit = float(decision.get("credit_usd", claim_amt)) if approved else 0.0
            status = "human_approved" if approved else "human_rejected"
        else:
            status = "auto_approved"
            credit = float(state["claim_estimate_usd"])

        ms = round((time.perf_counter() - t0) * 1000, 3)
        log_audit_event(
            audit_conn,
            thread_id=state["shipment_id"],
            shipment_id=state["shipment_id"],
            shipper_id=state["shipper_id"],
            node_name="human_approval",
            action=status,
            depot_id=state["selected_depot_id"],
            temp_safe=state["temp_safe"],
            claim_usd=credit,
            contact_name=state["contact_name"],
            contact_email=state["contact_email"],
            contact_phone=state["contact_phone"],
            latency_ms=ms,
            details={"needs_approval": state.get("needs_approval", False)},
        )
        return {
            "approval_decision": status,
            "approved_credit_usd": credit,
            "steps_completed": list(state.get("steps_completed", [])) + ["human_approval"],
        }

    def finalize_node(state: ExceptionState) -> dict[str, Any]:
        t0 = time.perf_counter()
        credit = state["approved_credit_usd"]
        summary = (
            f"{state['shipment_id']} ({state['cargo']}): rerouted to {state['selected_depot_id']} "
            f"[temp_safe={state['temp_safe']}], {state['approval_decision']} (USD {credit:.0f})"
        )
        store.put(
            namespace=("resolutions", state["shipper_id"]),
            key=state["shipment_id"],
            value={
                "shipment_id": state["shipment_id"],
                "depot_id": state["selected_depot_id"],
                "temp_safe": state["temp_safe"],
                "approved_credit_usd": credit,
                "decision": state["approval_decision"],
            },
        )
        ms = round((time.perf_counter() - t0) * 1000, 3)
        log_audit_event(
            audit_conn,
            thread_id=state["shipment_id"],
            shipment_id=state["shipment_id"],
            shipper_id=state["shipper_id"],
            node_name="finalize",
            action="workflow_complete",
            depot_id=state["selected_depot_id"],
            temp_safe=state["temp_safe"],
            claim_usd=credit,
            contact_name=state["contact_name"],
            contact_email=state["contact_email"],
            contact_phone=state["contact_phone"],
            latency_ms=ms,
            details={"summary": summary},
        )
        return {
            "resolution_summary": summary,
            "steps_completed": list(state.get("steps_completed", [])) + ["finalize"],
        }

    builder = StateGraph(ExceptionState)
    builder.add_node("triage", triage_node)
    builder.add_node("select_depot", select_depot_node)
    builder.add_node("human_approval", human_approval_node)
    builder.add_node("finalize", finalize_node)

    builder.add_edge(START, "triage")
    builder.add_edge("triage", "select_depot")
    builder.add_edge("select_depot", "human_approval")
    builder.add_edge("human_approval", "finalize")
    builder.add_edge("finalize", END)

    return builder.compile(checkpointer=checkpointer, store=store)
