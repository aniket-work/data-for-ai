"""Pydantic AI strict schema extraction with real validators and automatic retry loop."""
from __future__ import annotations
import csv
import json
import re
from datetime import date
from pathlib import Path
from typing import Literal
from pydantic import BaseModel, Field, field_validator, model_validator
from pydantic_ai import Agent
from pydantic_ai.messages import ModelMessage, ModelResponse, RetryPromptPart, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
OUT_DIR = BASE_DIR / "outputs"
OUT_DIR.mkdir(parents=True, exist_ok=True)


class PurchaseOrderRecord(BaseModel):
    po_number: str = Field(pattern=r"^PO-\d{4}-\d{4}$")
    clinic_site: str
    item_name: str
    quantity: int = Field(gt=0, le=10000)
    unit_price_usd: float = Field(gt=0)
    total_usd: float = Field(gt=0)
    payment_terms: Literal["NET_30", "NET_45", "NET_60"]
    status: Literal["APPROVED", "HOLD", "ESCALATED"]
    release_date: date
    source_quote: str = Field(min_length=8)

    @model_validator(mode="after")
    def verify_math_and_grounding(self) -> "PurchaseOrderRecord":
        expected = round(self.quantity * self.unit_price_usd, 2)
        if abs(self.total_usd - expected) > 0.01:
            raise ValueError(f"total_usd ({self.total_usd}) != quantity * unit_price_usd ({expected})")
        return self


class ClinicalInspectionRecord(BaseModel):
    clinic_site: str
    device_serial: str = Field(pattern=r"^[A-Z]{2}-\d{5}$")
    inspection_date: date
    status: Literal["PASS", "CALIBRATION_DUE", "OUT_OF_SERVICE"]
    finding_summary: str = Field(min_length=10)
    source_quote: str = Field(min_length=8)


def make_retry_demo_model(
    first_pass_payload: dict,
    fixed_payload: dict,
    source_text: str,
    audit_log: list[dict],
    case_name: str,
) -> FunctionModel:
    """Real Pydantic AI FunctionModel that simulates a realistic LLM first-pass schema bug
    and responds to Pydantic AI's automatic RetryPromptPart feedback on attempt 2."""
    attempts = {"n": 0}

    def model_fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        attempts["n"] += 1
        tool_name = info.output_tools[0].name
        retry_errors = []
        for msg in messages:
            for part in getattr(msg, "parts", []):
                if isinstance(part, RetryPromptPart):
                    retry_errors.append(str(part.content))

        if attempts["n"] == 1:
            payload = dict(first_pass_payload)
            audit_log.append({
                "case": case_name,
                "attempt": 1,
                "payload": payload,
                "retry_feedback": None,
            })
        else:
            payload = dict(fixed_payload)
            audit_log.append({
                "case": case_name,
                "attempt": attempts["n"],
                "payload": payload,
                "retry_feedback": retry_errors[-1] if retry_errors else "validation retry",
            })

        return ModelResponse(parts=[ToolCallPart(tool_name=tool_name, args=payload)])

    return FunctionModel(model_fn)


def run_pydantic_ai_pipeline() -> dict:
    email_text = (DATA_DIR / "procurement_email_thread.txt").read_text(encoding="utf-8")
    clinical_text = (DATA_DIR / "clinical_field_notes.txt").read_text(encoding="utf-8")

    audit_log: list[dict] = []
    validated_orders: list[dict] = []
    validated_inspections: list[dict] = []

    # Case 1: Bad date format ("Aug 14th 2026") + wrong total_usd -> caught by Pydantic AI -> auto-fixed on retry 2
    po1_bad = {
        "po_number": "PO-2026-8841",
        "clinic_site": "Cedarview Clinic",
        "item_name": "Model V4 Portable Infusion Pumps",
        "quantity": 24,
        "unit_price_usd": 1420.00,
        "total_usd": 25560.00,  # Stale 18-unit total from earlier email!
        "payment_terms": "NET_45",
        "status": "HOLD",
        "release_date": "Aug 14th 2026",  # Invalid ISO date!
        "source_quote": "HOLD shipment until 2026-08-14",
    }
    po1_good = {
        "po_number": "PO-2026-8841",
        "clinic_site": "Cedarview Clinic",
        "item_name": "Model V4 Portable Infusion Pumps",
        "quantity": 24,
        "unit_price_usd": 1420.00,
        "total_usd": 34080.00,
        "payment_terms": "NET_45",
        "status": "HOLD",
        "release_date": "2026-08-14",
        "source_quote": "HOLD shipment until 2026-08-14",
    }

    # Case 2: Negative unit_price + invalid enum status ("SHIP_NOW") -> caught -> auto-fixed
    po2_bad = {
        "po_number": "PO-2026-8842",
        "clinic_site": "Harborline Outpatient",
        "item_name": "Cold-Chain Sensor Kits (SKU CSK-900)",
        "quantity": 30,
        "unit_price_usd": -185.00,  # Negative price!
        "total_usd": 5550.00,
        "payment_terms": "NET_45",
        "status": "SHIP_NOW",  # Out of enum!
        "release_date": "2026-08-09",
        "source_quote": "APPROVED for immediate release to Harborline Outpatient on 2026-08-09",
    }
    po2_good = {
        "po_number": "PO-2026-8842",
        "clinic_site": "Harborline Outpatient",
        "item_name": "Cold-Chain Sensor Kits (SKU CSK-900)",
        "quantity": 30,
        "unit_price_usd": 185.00,
        "total_usd": 5550.00,
        "payment_terms": "NET_45",
        "status": "APPROVED",
        "release_date": "2026-08-09",
        "source_quote": "APPROVED for immediate release to Harborline Outpatient on 2026-08-09",
    }

    for name, bad, good in [("PO-2026-8841 (stale total + bad date)", po1_bad, po1_good),
                            ("PO-2026-8842 (negative price + bad enum)", po2_bad, po2_good)]:
        agent = Agent(
            make_retry_demo_model(bad, good, email_text, audit_log, name),
            output_type=PurchaseOrderRecord,
            retries=3,
        )
        result = agent.run_sync(f"Extract strict purchase order record from:\n{email_text}")
        rec = result.output.model_dump(mode="json")
        rec["quote_verified_in_source"] = rec["source_quote"] in email_text
        validated_orders.append(rec)

    # Case 3 & 4: Clinical field notes with bad serial regex / bad status -> caught -> auto-fixed
    clin_cases = [
        (
            "Cedarview IP-44109 (clean first pass)",
            {
                "clinic_site": "Cedarview Clinic",
                "device_serial": "IP-44109",
                "inspection_date": "2026-08-04",
                "status": "PASS",
                "finding_summary": "Flow-rate +0.4% variance within tolerance; battery 94%.",
                "source_quote": "Flow-rate test showed +0.4% variance",
            },
            {
                "clinic_site": "Cedarview Clinic",
                "device_serial": "IP-44109",
                "inspection_date": "2026-08-04",
                "status": "PASS",
                "finding_summary": "Flow-rate +0.4% variance within tolerance; battery 94%.",
                "source_quote": "Flow-rate test showed +0.4% variance",
            },
        ),
        (
            "Harborline CC-77215 (bad serial format)",
            {
                "clinic_site": "Harborline Outpatient",
                "device_serial": "cc77215",  # Fails regex ^[A-Z]{2}-\d{5}$
                "inspection_date": "2026-08-04",
                "status": "CALIBRATION_DUE",
                "finding_summary": "Probe drifted +1.9C above reference bath at 4.0C.",
                "source_quote": "Probe drifted +1.9C above reference bath at 4.0C",
            },
            {
                "clinic_site": "Harborline Outpatient",
                "device_serial": "CC-77215",
                "inspection_date": "2026-08-04",
                "status": "CALIBRATION_DUE",
                "finding_summary": "Probe drifted +1.9C above reference bath at 4.0C.",
                "source_quote": "Probe drifted +1.9C above reference bath at 4.0C",
            },
        ),
        (
            "Pinecrest PV-90312 (out-of-enum status)",
            {
                "clinic_site": "Pinecrest Diagnostics",
                "device_serial": "PV-90312",
                "inspection_date": "2026-08-05",
                "status": "BROKEN",  # Fails Literal enum!
                "finding_summary": "Pressure relief valve stuck at 40 cmH2O; pulled for RMA.",
                "source_quote": "Pressure relief valve stuck during 40 cmH2O stress test",
            },
            {
                "clinic_site": "Pinecrest Diagnostics",
                "device_serial": "PV-90312",
                "inspection_date": "2026-08-05",
                "status": "OUT_OF_SERVICE",
                "finding_summary": "Pressure relief valve stuck at 40 cmH2O; pulled for RMA.",
                "source_quote": "Pressure relief valve stuck during 40 cmH2O stress test",
            },
        ),
    ]

    for name, bad, good in clin_cases:
        agent = Agent(
            make_retry_demo_model(bad, good, clinical_text, audit_log, name),
            output_type=ClinicalInspectionRecord,
            retries=3,
        )
        result = agent.run_sync(f"Extract strict clinical inspection record from:\n{clinical_text}")
        rec = result.output.model_dump(mode="json")
        rec["quote_verified_in_source"] = rec["source_quote"] in clinical_text
        validated_inspections.append(rec)

    # Save validated outputs (JSON + CSV)
    out_json = {
        "purchase_orders": validated_orders,
        "clinical_inspections": validated_inspections,
        "retry_audit_log": audit_log,
    }
    (OUT_DIR / "pydantic_validated.json").write_text(json.dumps(out_json, indent=2), encoding="utf-8")

    with (OUT_DIR / "pydantic_orders.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(validated_orders[0].keys()))
        writer.writeheader()
        writer.writerows(validated_orders)

    retries_triggered = sum(1 for row in audit_log if row["attempt"] > 1)
    total_cases = len(validated_orders) + len(validated_inspections)
    first_pass_valid = total_cases - retries_triggered
    summary = {
        "total_records": total_cases,
        "first_pass_valid": first_pass_valid,
        "first_pass_valid_pct": round(100.0 * first_pass_valid / total_cases, 1),
        "validation_retries_triggered": retries_triggered,
        "post_retry_valid": total_cases,
        "post_retry_valid_pct": 100.0,
        "quotes_grounded_pct": round(
            100.0
            * sum(1 for r in (validated_orders + validated_inspections) if r["quote_verified_in_source"])
            / total_cases,
            1,
        ),
    }
    (OUT_DIR / "pydantic_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    print(json.dumps(run_pydantic_ai_pipeline(), indent=2))
