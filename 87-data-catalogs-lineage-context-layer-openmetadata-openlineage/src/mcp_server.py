"""Runnable MCP Context Server (JSON-RPC 2.0 over stdio + direct Python tool router).

Exposes 5 OpenMetadata 2.0-style AI context tools:
  1. search_catalog
  2. get_table_context
  3. trace_column_lineage
  4. blast_radius_impact
  5. check_data_trust
"""
from __future__ import annotations

import json
import sys
from catalog_backend import CatalogGraphBackend

TOOLS = [
    {
        "name": "search_catalog",
        "description": "Search certified warehouse tables, BI dashboards, and ML models with governance metadata.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "certified_only": {"type": "boolean", "default": True},
                "include_deprecated": {"type": "boolean", "default": False},
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_table_context",
        "description": "Return full context for a table: columns, PII tags, owner, freshness, DQ assertions, glossary KPI formulas, and lineage neighbors.",
        "inputSchema": {
            "type": "object",
            "properties": {"table_name": {"type": "string"}},
            "required": ["table_name"],
        },
    },
    {
        "name": "trace_column_lineage",
        "description": "Trace exact OpenLineage column-level lineage upstream (root cause) or downstream.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "table_name": {"type": "string"},
                "column_name": {"type": "string"},
                "direction": {"type": "string", "enum": ["upstream", "downstream"], "default": "downstream"},
            },
            "required": ["table_name", "column_name"],
        },
    },
    {
        "name": "blast_radius_impact",
        "description": "Compute exact downstream tables, columns, BI dashboards, ML models, and owners impacted by an upstream column change.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "table_name": {"type": "string"},
                "column_name": {"type": "string"},
            },
            "required": ["table_name", "column_name"],
        },
    },
    {
        "name": "check_data_trust",
        "description": "Verify table certification, freshness SLA, PII status, and upstream OpenLineage dataQualityAssertions.",
        "inputSchema": {
            "type": "object",
            "properties": {"table_name": {"type": "string"}},
            "required": ["table_name"],
        },
    },
]


class ContextLayerMCPServer:
    def __init__(self, backend: CatalogGraphBackend | None = None):
        self.backend = backend or CatalogGraphBackend()

    def list_tools(self) -> list[dict]:
        return TOOLS

    def call_tool(self, name: str, arguments: dict) -> dict:
        if name == "search_catalog":
            return {
                "results": self.backend.search_catalog(
                    query=arguments["query"],
                    certified_only=arguments.get("certified_only", True),
                    include_deprecated=arguments.get("include_deprecated", False),
                )
            }
        if name == "get_table_context":
            return self.backend.get_table_context(arguments["table_name"])
        if name == "trace_column_lineage":
            return self.backend.trace_column_lineage(
                arguments["table_name"],
                arguments["column_name"],
                arguments.get("direction", "downstream"),
            )
        if name == "blast_radius_impact":
            return self.backend.blast_radius_impact(arguments["table_name"], arguments["column_name"])
        if name == "check_data_trust":
            return self.backend.check_data_trust(arguments["table_name"])
        raise ValueError(f"Unknown MCP tool: {name}")

    def handle_jsonrpc(self, req: dict) -> dict:
        rid = req.get("id")
        method = req.get("method")
        params = req.get("params") or {}
        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": rid,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "serverInfo": {"name": "helios-context-layer-mcp", "version": "1.0.0"},
                    "capabilities": {"tools": {}},
                },
            }
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": rid, "result": {"tools": TOOLS}}
        if method == "tools/call":
            out = self.call_tool(params["name"], params.get("arguments") or {})
            return {
                "jsonrpc": "2.0",
                "id": rid,
                "result": {"content": [{"type": "text", "text": json.dumps(out, indent=2)}]},
            }
        return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"Method not found: {method}"}}


def serve_stdio():
    server = ContextLayerMCPServer()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        resp = server.handle_jsonrpc(json.loads(line))
        sys.stdout.write(json.dumps(resp) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    serve_stdio()
