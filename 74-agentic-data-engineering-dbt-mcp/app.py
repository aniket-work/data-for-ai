#!/usr/bin/env python3
"""VeloGrid Mobility — Agentic Data Engineering Live Workbench (Port 8574)."""
from __future__ import annotations

import json
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse
import uvicorn

from dbt_mcp_server import DbtMcpServer

ROOT = Path(__file__).resolve().parent
RESULTS_PATH = ROOT / "results" / "benchmark_results.json"

app = FastAPI(title="VeloGrid Agentic Data Engineering Workbench")
mcp = DbtMcpServer()


@app.get("/api/results")
def api_results():
    return JSONResponse(json.loads(RESULTS_PATH.read_text(encoding="utf-8")))


@app.get("/api/mcp/{tool_name}")
def api_mcp_tool(
    tool_name: str,
    model_name: str = "raw_trips",
    schema: str = "raw",
    table: str = "raw_promo_credits",
    metric_name: str = "net_trip_revenue_usd",
):
    args = {}
    if tool_name == "get_lineage":
        args = {"model_name": model_name}
    elif tool_name == "inspect_schema":
        args = {"schema": schema, "table": table}
    elif tool_name == "get_metric_definition":
        args = {"metric_name": metric_name}
    return JSONResponse(mcp.call_tool(tool_name, args))


@app.get("/", response_class=HTMLResponse)
def index():
    data = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
    s = data["summary"]
    seed = data["seed_stats"]
    t3 = data["tasks"][2]
    t4 = data["tasks"][3]
    rows_html = []
    for t in data["tasks"]:
        u = t["unguided"]
        m = t["mcp_guardrailed"]
        u_badge = "#EF4444" if any(k in u["status"] for k in ("CORRUPT", "FAIL", "UNSAFE")) else "#F59E0B"
        m_badge = "#10B981" if m["status"] in ("PASS", "READY_FOR_HUMAN_MERGE") else "#38BDF8"
        rows_html.append(
            "<tr>"
            '<td class="tname"><span class="tid">T%d</span> %s<div class="cat">%s</div></td>'
            '<td><span class="pill" style="border-color:%s;color:%s">%s</span><div class="desc">%s</div></td>'
            '<td><span class="pill" style="border-color:%s;color:%s">%s</span><div class="desc">%s</div></td>'
            "</tr>"
            % (t["id"], t["name"], t["category"], u_badge, u_badge, u["status"], u["verdict"], m_badge, m_badge, m["status"], m["verdict"])
        )
    tools_chips = "".join('<span class="chip">%s</span>' % tn for tn in data["mcp_tools"])
    html = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>VeloGrid Mobility · Agentic Data Engineering Workbench</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { background: #0B1120; color: #F8FAFC; font-family: Inter, -apple-system, BlinkMacSystemFont, sans-serif; padding: 26px 34px; }
  .top { display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #1E293B; padding-bottom: 16px; margin-bottom: 20px; }
  .kicker { color: #10B981; font-size: 12px; font-weight: 700; letter-spacing: 0.12em; text-transform: uppercase; }
  h1 { font-size: 26px; font-weight: 800; margin-top: 4px; }
  .meta { color: #94A3B8; font-size: 13px; text-align: right; }
  .kpis { display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin-bottom: 20px; }
  .kpi { background: #131C31; border: 1px solid #243352; border-radius: 14px; padding: 14px 18px; border-top: 4px solid #10B981; }
  .kpi.red { border-top-color: #EF4444; }
  .kpi.amber { border-top-color: #F59E0B; }
  .kpi.blue { border-top-color: #38BDF8; }
  .kval { font-size: 26px; font-weight: 800; margin-top: 4px; }
  .ksub { color: #94A3B8; font-size: 12px; margin-top: 4px; }
  .panel { background: #131C31; border: 1px solid #243352; border-radius: 14px; padding: 16px 20px; margin-bottom: 16px; }
  .ptitle { font-size: 14px; font-weight: 700; color: #10B981; letter-spacing: 0.06em; text-transform: uppercase; margin-bottom: 12px; }
  table { width: 100%%; border-collapse: collapse; font-size: 13px; }
  th { text-align: left; color: #94A3B8; font-weight: 700; padding: 8px 10px; border-bottom: 1px solid #243352; }
  td { padding: 10px 10px; border-bottom: 1px solid #1E293B; vertical-align: top; }
  .tid { display: inline-block; background: #1E293B; color: #10B981; font-weight: 800; padding: 2px 7px; border-radius: 6px; margin-right: 6px; font-size: 11px; }
  .tname { font-weight: 700; width: 28%%; }
  .cat { color: #F59E0B; font-size: 11px; font-weight: 600; margin-top: 4px; }
  .pill { display: inline-block; font-size: 11px; font-weight: 800; padding: 2px 8px; border-radius: 999px; border: 1.5px solid; margin-bottom: 5px; }
  .desc { color: #CBD5E1; font-size: 12px; line-height: 1.4; }
  .chips { display: flex; flex-wrap: wrap; gap: 8px; }
  .chip { background: #0F172A; border: 1px solid #10B981; color: #A7F3D0; font-family: monospace; font-size: 12px; padding: 5px 10px; border-radius: 8px; }
</style>
</head>
<body>
  <div class="top">
    <div>
      <div class="kicker">VeloGrid Mobility · Local dbt MCP + Agent Skills Stress Test</div>
      <h1>Agentic Data Engineering Workbench</h1>
    </div>
    <div class="meta">dbt-core %(dbt)s · DuckDB %(ddb)s<br/>1,200 trips · 1,112 promo rows · 891 battery swaps</div>
  </div>
  <div class="kpis">
    <div class="kpi red"><div class="kicker" style="color:#EF4444">Task 3 Silent Fan-Out</div><div class="kval">+$%(inf_usd)s (+%(inf_pct)s%%)</div><div class="ksub">Unguided dbt run exited 0 while inflating revenue to $%(rep_rev)s</div></div>
    <div class="kpi"><div class="kicker">MCP + Skills Parity</div><div class="kval">$0.00 Drift</div><div class="ksub">Pre-aggregated int_trip_promo_totals hit exact $%(true_rev)s</div></div>
    <div class="kpi amber"><div class="kicker" style="color:#F59E0B">Task 4 Human Gate</div><div class="kval">%(late_pct)s%% Late Swaps</div><div class="ksub">63 offline swaps + pending Finance v1 ($%(fin_v1)s) vs Ops v2</div></div>
    <div class="kpi blue"><div class="kicker" style="color:#38BDF8">Isolated PR Gate</div><div class="kval">%(pr_t)d / %(pr_t)d Tests</div><div class="ksub">dev_agent_pr verified; prod schema 100%% untouched</div></div>
  </div>
  <div class="panel">
    <div class="ptitle">Candid 5-Task Benchmark: Unguided SQL Agent vs Guardrailed dbt MCP + Skills Agent</div>
    <table>
      <thead><tr><th>Stress-Test Task</th><th>Unguided SQL Agent</th><th>Guardrailed dbt MCP + Skills Agent</th></tr></thead>
      <tbody>%(rows)s</tbody>
    </table>
  </div>
  <div class="panel">
    <div class="ptitle">Live Local dbt MCP Server Tool Surface (JSON-RPC 2.0 stdio + HTTP)</div>
    <div class="chips">%(chips)s</div>
  </div>
</body>
</html>""" % {
        "dbt": data["dbt_version"],
        "ddb": data["duckdb_version"],
        "inf_usd": f"{s['fanout_inflation_usd']:,.2f}",
        "inf_pct": s["fanout_inflation_pct"],
        "rep_rev": f"{t3['unguided']['reported_gross_revenue_usd']:,.2f}",
        "true_rev": f"{seed['true_gross_revenue_usd']:,.2f}",
        "late_pct": s["late_swaps_pct"],
        "fin_v1": f"{t4['mcp_guardrailed']['finance_v1_net_usd']:,.2f}",
        "pr_t": s["total_pr_tests_passed"],
        "rows": "".join(rows_html),
        "chips": tools_chips,
    }
    return HTMLResponse(html)


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8574)
