# SPDX-License-Identifier: MIT
"""The three tools the lakehouse agent can call.

query_metrics   -> Saiku MCP run_ossie_query (governed OSSIE metrics over Iceberg + Delta)
get_ontology    -> Saiku MCP describe_ossie_ontology (business concepts and links)
search_documents-> LanceDB vector search over the service documents (active only)
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("RUST_LOG", "error")
os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
os.environ.setdefault("TQDM_DISABLE", "1")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from saiku_mcp import CONNECTION, MODEL, SaikuMCP  # noqa: E402

METRICS = ["units_shipped", "warranty_claims", "warranty_cost", "claim_rate_per_1000", "warranty_cost_per_unit",
           "avg_claim_cost", "fault_events", "fault_events_per_1000", "drain_fault_claims", "drain_fault_rate_per_1000"]
FIELDS = ["product_id", "product_name", "product_line", "region", "quarter_label", "month_label"]

SCHEMAS = {
    "query_metrics": {
        "type": "function",
        "function": {
            "name": "query_metrics",
            "description": ("Query governed metrics from the semantic model (Saiku, OSSIE) over the lakehouse tables. "
                            "Use claim_rate_per_1000 to compare products. drain_fault_claims counts E24 "
                            "(drain fault) claims; fault_events is connected-appliance telemetry."),
            "parameters": {
                "type": "object",
                "properties": {
                    "metrics": {"type": "array", "items": {"type": "string", "enum": METRICS}},
                    "group_by": {"type": "array", "items": {"type": "string", "enum": FIELDS}},
                    "quarters": {"type": "array", "items": {"type": "string"}, "description": "For example [\"Q2 2026\", \"Q3 2026\"]"},
                    "product_ids": {"type": "array", "items": {"type": "string"}, "description": "For example [\"DW-400\"]"},
                },
                "required": ["metrics"],
            },
        },
    },
    "get_ontology": {
        "type": "function",
        "function": {
            "name": "get_ontology",
            "description": "Read the business ontology: concepts (Product, Component, Supplier, WarrantyClaim, ...) and how they relate.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    "search_documents": {
        "type": "function",
        "function": {
            "name": "search_documents",
            "description": ("Semantic search over service documents (engineering bulletins, technician notes, supplier "
                            "notices, warranty policy). Returns only active documents. Use it for causes and fixes."),
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}, "product_id": {"type": "string"}},
                "required": ["query"],
            },
        },
    },
}


class Tools:
    def __init__(self) -> None:
        self.mcp = SaikuMCP()

    def query_metrics(self, metrics: list[str], group_by: list[str] | None = None,
                      quarters: list[str] | None = None, product_ids: list[str] | None = None) -> dict:
        metrics = [m for m in metrics if m in METRICS] or ["warranty_claims"]
        group_by = [g for g in (group_by or []) if g in FIELDS]
        ds = "product_quality"
        if quarters and "quarter_label" not in group_by and len(quarters) > 1:
            group_by.append("quarter_label")
        filters = []
        if quarters:
            filters.append({"dataset": ds, "field": "quarter_label", "op": "IN", "values": quarters})
        if product_ids:
            filters.append({"dataset": ds, "field": "product_id", "op": "IN", "values": product_ids})
        body = {"connection": CONNECTION, "model": MODEL,
                "rows": [{"dataset": ds, "field": g} for g in group_by],
                "values": [{"metric": m} for m in metrics], "filters": filters,
                "sorts": [{"metric": metrics[0], "direction": "DESC"}], "limit": 50}
        res = self.mcp.call("run_ossie_query", body)
        if "records" not in res:
            return {"error": res.get("error") or res}
        rows = []
        for rec in res["records"]:
            row = {}
            for k, v in rec.items():
                key = k.split(".", 1)[-1]
                if isinstance(v, dict):
                    val = v.get("value")
                    if isinstance(val, float):
                        val = int(val) if val.is_integer() else round(val, 2)
                    row[key] = val
                else:
                    row[key] = v
            rows.append(row)
        rows.sort(key=lambda r: tuple(str(r.get(g, "")) for g in group_by))
        return {"source": f"Saiku MCP run_ossie_query ({ds})", "rows": rows}

    def get_ontology(self) -> dict:
        res = self.mcp.call("describe_ossie_ontology", {"connection": CONNECTION, "model": MODEL})
        links = []
        for entry in res.get("ontology") or []:
            for rel in entry.get("relationships") or []:
                for v in rel.get("verbalizes") or []:
                    if "{String}" not in v:
                        links.append(v.replace("{", "").replace("}", ""))
        return {"source": "Saiku MCP describe_ossie_ontology", "concepts": len(res.get("ontology") or []), "links": links}

    def search_documents(self, query: str, product_id: str | None = None) -> dict:
        from index_documents import search
        hits = search(query, k=4, active_only=True, product=product_id or None)
        return {"source": "LanceDB vectors.documents (status = active)",
                "hits": [{"doc_id": h["doc_id"], "title": h["title"], "text": h["text"]} for h in hits]}

    def run(self, name: str, args: dict) -> dict:
        try:
            return getattr(self, name)(**args)
        except TypeError as exc:
            return {"error": f"bad arguments: {exc}"}
