#!/usr/bin/env python3
"""Local dbt MCP Server (JSON-RPC 2.0 over stdio + importable Python API).

Exposes 7 tools for AI coding agents working on VeloGrid Mobility's dbt project:
  1. list_models
  2. get_lineage
  3. inspect_schema
  4. compile_sql
  5. run_dbt
  6. test_dbt
  7. get_metric_definition
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import duckdb
import yaml

ROOT = Path(__file__).resolve().parent
DBT_DIR = ROOT / "velogrid_dbt"
DB_PATH = ROOT / "velogrid.duckdb"


def _find_dbt_bin() -> str:
    venv_dbt = ROOT / "venv" / "bin" / "dbt"
    if venv_dbt.exists():
        return str(venv_dbt)
    return "dbt"


class DbtMcpServer:
    """Implements the local dbt MCP tool surface."""

    def __init__(self, dbt_dir: Path = DBT_DIR, db_path: Path = DB_PATH):
        self.dbt_dir = Path(dbt_dir)
        self.db_path = Path(db_path)
        self.dbt_bin = _find_dbt_bin()

    def _run_dbt_cli(self, args: list[str], target: str = "prod") -> dict[str, Any]:
        t0 = time.perf_counter()
        env = os.environ.copy()
        env["DBT_TARGET_PATH"] = "dbt_artifacts"
        cmd = [self.dbt_bin, *args, "--profiles-dir", ".", "--target", target]
        proc = subprocess.run(
            cmd,
            cwd=str(self.dbt_dir),
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
        )
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        out = proc.stdout + ("\n" + proc.stderr if proc.stderr else "")
        clean = re.sub(r"\x1b\[[0-9;]*m", "", out)
        m = re.search(r"PASS=(\d+)\s+WARN=(\d+)\s+ERROR=(\d+)\s+SKIP=(\d+).*TOTAL=(\d+)", clean)
        summary = {}
        if m:
            summary = {
                "pass": int(m.group(1)),
                "warn": int(m.group(2)),
                "error": int(m.group(3)),
                "skip": int(m.group(4)),
                "total": int(m.group(5)),
            }
        return {
            "ok": proc.returncode == 0,
            "exit_code": proc.returncode,
            "elapsed_ms": elapsed_ms,
            "target": target,
            "summary": summary,
            "output_tail": "\n".join(clean.strip().splitlines()[-14:]),
        }

    def _load_manifest(self) -> dict[str, Any]:
        manifest = self.dbt_dir / "dbt_artifacts" / "manifest.json"
        if not manifest.exists():
            self._run_dbt_cli(["parse"])
        return json.loads(manifest.read_text(encoding="utf-8"))

    def list_models(self) -> dict[str, Any]:
        manifest = self._load_manifest()
        models = []
        for uid, node in manifest.get("nodes", {}).items():
            if node.get("resource_type") == "model":
                models.append({
                    "unique_id": uid,
                    "name": node.get("name"),
                    "schema": node.get("schema"),
                    "materialized": node.get("config", {}).get("materialized"),
                    "path": node.get("original_file_path"),
                    "description": node.get("description", ""),
                })
        models.sort(key=lambda x: x["path"] or "")
        return {"count": len(models), "models": models}

    def get_lineage(self, model_name: str) -> dict[str, Any]:
        manifest = self._load_manifest()
        target_uid = None
        for uid, node in {**manifest.get("nodes", {}), **manifest.get("sources", {})}.items():
            if node.get("name") == model_name:
                target_uid = uid
                break
        if not target_uid:
            return {"error": f"Model or source {model_name} not found in manifest"}
        parent_map = manifest.get("parent_map", {})
        child_map = manifest.get("child_map", {})

        def walk(graph: dict[str, list[str]], start: str) -> list[str]:
            seen, stack = [], list(graph.get(start, []))
            while stack:
                cur = stack.pop(0)
                if cur not in seen:
                    seen.append(cur)
                    stack.extend(graph.get(cur, []))
            return [u.split(".")[-1] for u in seen if not u.startswith("test.")]

        return {
            "target": model_name,
            "unique_id": target_uid,
            "upstream": walk(parent_map, target_uid),
            "downstream_models": walk(child_map, target_uid),
            "downstream_tests": [
                u.split(".")[-1] for u in child_map.get(target_uid, []) if u.startswith("test.")
            ],
        }

    def inspect_schema(self, schema: str, table: str) -> dict[str, Any]:
        con = duckdb.connect(str(self.db_path), read_only=True)
        try:
            cols = con.execute(
                "SELECT column_name, data_type, is_nullable FROM information_schema.columns "
                "WHERE table_schema = ? AND table_name = ? ORDER BY ordinal_position",
                [schema, table],
            ).fetchall()
            if not cols:
                return {"error": f"Table {schema}.{table} not found"}
            row_count = con.execute(f'SELECT COUNT(*) FROM "{schema}"."{table}"').fetchone()[0]
            grain_hints = {}
            for cname, _, _ in cols[:2]:
                distinct_cnt = con.execute(
                    f'SELECT COUNT(DISTINCT "{cname}") FROM "{schema}"."{table}"'
                ).fetchone()[0]
                grain_hints[cname] = {
                    "distinct_values": distinct_cnt,
                    "is_unique_grain": distinct_cnt == row_count,
                }
            return {
                "table": f"{schema}.{table}",
                "row_count": row_count,
                "columns": [{"name": c[0], "type": c[1], "nullable": c[2]} for c in cols],
                "grain_hints": grain_hints,
            }
        finally:
            con.close()

    def compile_sql(self, select: str | None = None, target: str = "dev_agent_pr") -> dict[str, Any]:
        args = ["compile"] + (["--select", select] if select else [])
        return self._run_dbt_cli(args, target=target)

    def run_dbt(self, select: str | None = None, target: str = "dev_agent_pr") -> dict[str, Any]:
        args = ["run"] + (["--select", select] if select else [])
        return self._run_dbt_cli(args, target=target)

    def test_dbt(self, select: str | None = None, target: str = "dev_agent_pr") -> dict[str, Any]:
        args = ["test"] + (["--select", select] if select else [])
        return self._run_dbt_cli(args, target=target)

    def get_metric_definition(self, metric_name: str | None = None) -> dict[str, Any]:
        data = yaml.safe_load((self.dbt_dir / "metrics.yml").read_text(encoding="utf-8"))
        metrics = data.get("metrics", {})
        if metric_name:
            if metric_name not in metrics:
                return {"error": f"Metric {metric_name} not found", "available": list(metrics.keys())}
            return {"metric": metric_name, **metrics[metric_name]}
        return {"metrics": metrics}

    def tool_schemas(self) -> list[dict[str, Any]]:
        return [
            {"name": "list_models", "description": "List all dbt models, schemas, and materializations."},
            {"name": "get_lineage", "description": "Return upstream sources and downstream models/tests from manifest.json."},
            {"name": "inspect_schema", "description": "Inspect live DuckDB columns, row count, and key grain uniqueness."},
            {"name": "compile_sql", "description": "Compile dbt Jinja SQL into executable DuckDB SQL."},
            {"name": "run_dbt", "description": "Execute dbt run in an isolated target schema (default: dev_agent_pr)."},
            {"name": "test_dbt", "description": "Execute dbt data & reconciliation tests in target schema."},
            {"name": "get_metric_definition", "description": "Read governed business metric definitions and policy approval status."},
        ]

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        args = arguments or {}
        dispatch = {
            "list_models": lambda: self.list_models(),
            "get_lineage": lambda: self.get_lineage(args["model_name"]),
            "inspect_schema": lambda: self.inspect_schema(args["schema"], args["table"]),
            "compile_sql": lambda: self.compile_sql(args.get("select"), args.get("target", "dev_agent_pr")),
            "run_dbt": lambda: self.run_dbt(args.get("select"), args.get("target", "dev_agent_pr")),
            "test_dbt": lambda: self.test_dbt(args.get("select"), args.get("target", "dev_agent_pr")),
            "get_metric_definition": lambda: self.get_metric_definition(args.get("metric_name")),
        }
        if name not in dispatch:
            return {"error": f"Unknown tool: {name}"}
        return dispatch[name]()


def run_stdio_server() -> None:
    """Minimal MCP JSON-RPC 2.0 stdio transport for Claude / Cursor / coding agents."""
    srv = DbtMcpServer()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        req = json.loads(line)
        req_id = req.get("id")
        method = req.get("method")
        params = req.get("params", {})
        if method == "initialize":
            res = {
                "protocolVersion": "2024-11-05",
                "serverInfo": {"name": "velogrid-dbt-mcp", "version": "1.0.0"},
                "capabilities": {"tools": {}},
            }
        elif method == "tools/list":
            res = {"tools": srv.tool_schemas()}
        elif method == "tools/call":
            out = srv.call_tool(params.get("name", ""), params.get("arguments", {}))
            res = {"content": [{"type": "text", "text": json.dumps(out, indent=2)}]}
        else:
            res = {"error": f"Unsupported method: {method}"}
        if req_id is not None:
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": req_id, "result": res}) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    if "--stdio" in sys.argv:
        run_stdio_server()
    else:
        srv = DbtMcpServer()
        print(json.dumps({
            "tools": [t["name"] for t in srv.tool_schemas()],
            "models": srv.list_models()["count"],
            "lineage_raw_trips": srv.get_lineage("raw_trips"),
        }, indent=2))
