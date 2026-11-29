#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Build a Saiku .saikudash for insurance OSSIE metrics + ontology showcase."""

from __future__ import annotations

import json
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    print("error: PyYAML required", file=sys.stderr)
    sys.exit(1)

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "saiku" / "dashboards" / "InsuranceClaimsSLA.saikudash"
HOME = (
    ROOT
    / "saiku"
    / "home"
    / "repository"
    / "data"
    / "unknown"
    / "dashboards"
    / "InsuranceClaimsSLA.saikudash"
)

OSSIE_CUBE = {
    "kind": "ossie",
    "connectionName": "Insurance Claims SLA",
    "modelName": "insurance_claims_sla",
    "catalog": "default",
    "schema": "default",
    "cubeName": "default",
}


def ontology_tiles() -> tuple[str, str, str]:
    doc = yaml.safe_load((ROOT / "ossie" / "ontology.yaml").read_text(encoding="utf-8"))
    concepts = doc.get("ontology") or []
    ai = doc.get("ai_context") or {}
    counts = ai.get("counts") or {}

    concept_md = [
        "# Ontology concepts",
        "",
        f"{counts.get('concepts', len(concepts))} concepts, "
        f"{sum(len(c.get('relationships') or []) for c in concepts if isinstance(c, dict))} relationships.",
        "",
        "> Saiku executes the **semantic model**. Ontology is the "
        "concept map from ontology.yaml (showcase) — Saiku does not OWL-reason over it.",
        "",
    ]
    for c in concepts:
        if not isinstance(c, dict):
            continue
        concept_md.extend(
            [
                f"## {c.get('concept')}",
                "",
                (c.get("description") or "").strip() or "_No description_",
                "",
            ]
        )

    rel_md = ["# Ontology relationships", ""]
    for c in concepts:
        if not isinstance(c, dict):
            continue
        for rel in c.get("relationships") or []:
            if not isinstance(rel, dict):
                continue
            for v in rel.get("verbalizes") or []:
                if "refers to" in str(v):
                    rel_md.append(f"- {v}")
    rel_md.extend(
        [
            "",
            "Graph sketch:",
            "",
            "Customer <- InsurancePolicy / Incident <- **Claim** -> Adjuster",
            "",
        ]
    )

    policy_md = [
        "# SLA policy (ontology AI context)",
        "",
        str(ai.get("instructions") or "").strip() or "_No instructions_",
        "",
        "## Metrics that operationalize this",
        "",
        "- **open_claims_count**: open claim volume",
        "- **avg_settlement_days**: mean settlement cycle (closed claims)",
        "- **sla_breach_rate**: share of closed claims past the 30-day SLA",
        "",
        "",
    ]
    return "\n".join(concept_md), "\n".join(rel_md), "\n".join(policy_md)


def build(*, include_live_metrics: bool = True) -> dict:
    concepts_md, rels_md, policy_md = ontology_tiles()
    tiles: list[dict] = [
        {
            "id": "hero",
            "x": 0,
            "y": 0,
            "w": 12,
            "h": 2,
            "type": "text",
            "title": "Insurance Claims SLA",
            "text": (
                "# Insurance Claims SLA\n\n"
                "Live **OSSIE** metrics (Insurance Claims SLA → DuckDB) plus "
                "**ontology showcase** from `ontology.yaml`."
            ),
        }
    ]
    y = 2
    if include_live_metrics:
        tiles.extend(
            [
                {
                    "id": "kpi-open",
                    "x": 0,
                    "y": y,
                    "w": 4,
                    "h": 3,
                    "type": "kpi",
                    "title": "Open claims",
                    "cube": dict(OSSIE_CUBE),
                    "kpi": {
                        "measure": "open_claims_count",
                        "format": "number",
                        "comparison": "none",
                    },
                },
                {
                    "id": "kpi-avg",
                    "x": 4,
                    "y": y,
                    "w": 4,
                    "h": 3,
                    "type": "kpi",
                    "title": "Avg settlement days",
                    "cube": dict(OSSIE_CUBE),
                    "kpi": {
                        "measure": "avg_settlement_days",
                        "format": "number",
                        "comparison": "none",
                    },
                },
                {
                    "id": "kpi-sla",
                    "x": 8,
                    "y": y,
                    "w": 4,
                    "h": 3,
                    "type": "kpi",
                    "title": "SLA breach rate",
                    "cube": dict(OSSIE_CUBE),
                    "kpi": {
                        "measure": "sla_breach_rate",
                        "format": "number",
                        "comparison": "none",
                    },
                },
                {
                    "id": "chart-status",
                    "x": 0,
                    "y": y + 3,
                    "w": 6,
                    "h": 6,
                    "type": "chart",
                    "title": "Open claims by claim_status",
                    "chartType": "bar",
                    "cube": dict(OSSIE_CUBE),
                    "query": {
                        "kind": "inline",
                        "body": {
                            "rows": [
                                {"dataset": "claim", "field": "claim_status"}
                            ],
                            "values": [{"metric": "open_claims_count"}],
                            "columns": [],
                            "filters": [],
                        },
                    },
                },
                {
                    "id": "chart-level",
                    "x": 6,
                    "y": y + 3,
                    "w": 6,
                    "h": 6,
                    "type": "chart",
                    "title": "Avg settlement by adjuster level",
                    "chartType": "bar",
                    "cube": dict(OSSIE_CUBE),
                    "query": {
                        "kind": "inline",
                        "body": {
                            "rows": [
                                {
                                    "dataset": "adjuster",
                                    "field": "professional_level",
                                }
                            ],
                            "values": [{"metric": "avg_settlement_days"}],
                            "columns": [],
                            "filters": [],
                        },
                    },
                },
            ]
        )
        y = y + 9
    else:
        tiles.append(
            {
                "id": "metrics-note",
                "x": 0,
                "y": y,
                "w": 12,
                "h": 3,
                "type": "text",
                "title": "Metrics",
                "text": (
                    "# Metrics (Query Editor)\n\n"
                    "Open **Query Editor** → Cubes → **Insurance Claims SLA** → "
                    "drag `open_claims_count`, `avg_settlement_days`, "
                    "`sla_breach_rate` onto Values."
                ),
            }
        )
        y = y + 3

    tiles.extend(
        [
            {
                "id": "onto-c",
                "x": 0,
                "y": y,
                "w": 4,
                "h": 10,
                "type": "text",
                "title": "Ontology — concepts",
                "text": concepts_md,
            },
            {
                "id": "onto-r",
                "x": 4,
                "y": y,
                "w": 4,
                "h": 10,
                "type": "text",
                "title": "Ontology — relationships",
                "text": rels_md,
            },
            {
                "id": "onto-p",
                "x": 8,
                "y": y,
                "w": 4,
                "h": 10,
                "type": "text",
                "title": "Ontology — SLA policy",
                "text": policy_md,
            },
        ]
    )
    return {
        "id": "insurance-claims-sla",
        "name": "Insurance Claims SLA",
        "version": 1,
        "tags": ["insurance", "ossie", "ontology"],
        "layout": {"cols": 12, "tiles": tiles},
        "filters": [],
        "filterPanel": {"collapsed": False, "filters": []},
    }


def main() -> int:
    live = "--text-only" not in sys.argv
    dash = build(include_live_metrics=live)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    HOME.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(dash, indent=2) + "\n"
    OUT.write_text(text, encoding="utf-8")
    HOME.write_text(text, encoding="utf-8")
    print(f"ok  wrote {OUT}")
    print(f"ok  staged {HOME} (live_metrics={live})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
