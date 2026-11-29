#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Build a Saiku .saikudash for underwriting OSSIE metrics + an ontology API pointer."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "saiku" / "dashboards" / "InsuranceUnderwriting.saikudash"
HOME = ROOT / "saiku" / "home" / "repository" / "data" / "unknown" / "dashboards" / "InsuranceUnderwriting.saikudash"

OSSIE_CUBE = {
    "kind": "ossie",
    "connectionName": "Insurance Underwriting",
    "modelName": "insurance_underwriting",
    "catalog": "default",
    "schema": "default",
    "cubeName": "default",
}


def kpi(tile_id, x, y, title, measure, fmt="number"):
    return {
        "id": tile_id,
        "x": x,
        "y": y,
        "w": 3,
        "h": 3,
        "type": "kpi",
        "title": title,
        "cube": dict(OSSIE_CUBE),
        "kpi": {"measure": measure, "format": fmt, "comparison": "none"},
    }


def build() -> dict:
    tiles = [
        {
            "id": "hero",
            "x": 0,
            "y": 0,
            "w": 12,
            "h": 2,
            "type": "text",
            "title": "P&C Underwriting — CY 2025",
            "text": (
                "# P&C Underwriting — calendar year 2025\n\n"
                "Live **OSSIE semantic model** metrics in this dashboard and the Query Editor. "
                "The **ontology** (concepts and relationships in the same package) is served to "
                "agents by Saiku's AI API, not as a reasoner — see the note at the bottom."
            ),
        },
        kpi("kpi-cr", 0, 2, "Combined ratio", "combined_ratio"),
        kpi("kpi-lr", 3, 2, "Loss ratio", "loss_ratio"),
        kpi("kpi-er", 6, 2, "Expense ratio", "expense_ratio"),
        kpi("kpi-ret", 9, 2, "Retention rate", "retention_rate"),
        kpi("kpi-wp", 0, 5, "Written premium", "written_premium"),
        kpi("kpi-ep", 3, 5, "Earned premium", "earned_premium"),
        kpi("kpi-loss", 6, 5, "Incurred losses", "incurred_losses"),
        kpi("kpi-freq", 9, 5, "Claim frequency", "claim_frequency"),
        {
            "id": "chart-lob",
            "x": 0,
            "y": 8,
            "w": 6,
            "h": 6,
            "type": "chart",
            "title": "Combined ratio by line of business",
            "chartType": "bar",
            "cube": dict(OSSIE_CUBE),
            "query": {
                "kind": "inline",
                "body": {
                    "rows": [{"dataset": "product", "field": "line_of_business"}],
                    "values": [{"metric": "combined_ratio"}],
                    "columns": [],
                    "filters": [],
                },
            },
        },
        {
            "id": "chart-peril",
            "x": 6,
            "y": 8,
            "w": 6,
            "h": 6,
            "type": "chart",
            "title": "Incurred losses by peril class",
            "chartType": "bar",
            "cube": dict(OSSIE_CUBE),
            "query": {
                "kind": "inline",
                "body": {
                    "rows": [],
                    "values": [
                        {"metric": "natural_peril_losses"},
                        {"metric": "manmade_peril_losses"},
                    ],
                    "columns": [],
                    "filters": [],
                },
            },
        },
        {
            "id": "onto-note",
            "x": 0,
            "y": 14,
            "w": 12,
            "h": 5,
            "type": "text",
            "title": "Ontology — AI API (not a reasoner)",
            "text": (
                "# Ontology for agents\n\n"
                "The same OSSIE package includes an ontology: lines of business, products, "
                "coverages, perils, parties and roles, policies and claims.\n\n"
                "Saiku exposes it to AI agents as structured data:\n\n"
                "- `GET /rest/saiku/api/ai/ossie/ontology/Insurance Underwriting/insurance_underwriting`\n"
                "- MCP tool `describe_ossie_ontology` at `/rest/saiku/api/mcp`\n\n"
                "Run `python scripts/ask_ontology.py` (or `./run-local.sh --ask-ontology`) to "
                "fetch it and ask a local LLM a question such as how Policy relates to Coverage. "
                "Saiku does **not** run an OWL reasoner and does **not** execute regulatory rules; "
                "it makes the concept map readable so an agent can explain it."
            ),
        },
    ]
    return {
        "id": "insurance-underwriting",
        "name": "Insurance Underwriting",
        "version": 1,
        "tags": ["insurance", "ossie", "underwriting", "ontology"],
        "layout": {"cols": 12, "tiles": tiles},
        "filters": [],
        "filterPanel": {"collapsed": False, "filters": []},
    }


def main() -> int:
    dash = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(dash, indent=2) + "\n"
    OUT.write_text(text, encoding="utf-8")
    print(f"ok  wrote {OUT}")
    if "--stage-home" in sys.argv:
        HOME.parent.mkdir(parents=True, exist_ok=True)
        HOME.write_text(text, encoding="utf-8")
        print(f"ok  staged {HOME}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
