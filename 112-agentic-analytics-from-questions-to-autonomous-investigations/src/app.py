"""Interactive FastAPI Agentic Analytics Investigation Workbench (Port 8614)."""
from __future__ import annotations

import json
from pathlib import Path
import duckdb
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse

from investigation_agent import HypothesisDrivenInvestigationAgent

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "strathmore_analytics.duckdb"
MANIFEST = json.loads((ROOT / "data" / "scenarios_manifest.json").read_text(encoding="utf-8"))
BENCH = json.loads((ROOT / "data" / "benchmark_results.json").read_text(encoding="utf-8"))

app = FastAPI(title="Strathmore Cloud Systems — Agentic Analytics Investigation Workbench")
agent = HypothesisDrivenInvestigationAgent()


@app.get("/api/scenarios")
def list_scenarios():
    return {
        "company": "Strathmore Cloud Systems",
        "table_counts": MANIFEST["table_counts"],
        "scenarios": [
            {"scenario_id": s["scenario_id"], "title": s["title"], "quarter": s["quarter"], "total_delta_usd": s["total_delta_usd"], "pct_delta": s["pct_delta"]}
            for s in MANIFEST["scenarios"]
        ],
        "benchmark": BENCH,
    }


@app.get("/api/investigate/{scenario_id}")
def investigate(scenario_id: str):
    sc = next((s for s in MANIFEST["scenarios"] if s["scenario_id"] == scenario_id), None)
    if not sc:
        raise HTTPException(status_code=404, detail="Unknown scenario_id")
    con = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        trace = agent.investigate(con, scenario_id)
    finally:
        con.close()
    return {**trace, "title": sc["title"], "quarter": sc["quarter"]}


@app.get("/", response_class=HTMLResponse)
def index(scenario: str = "SC-01", drawer: str = "0"):
    sc = next((s for s in MANIFEST["scenarios"] if s["scenario_id"] == scenario), MANIFEST["scenarios"][0])
    con = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        trace = agent.investigate(con, sc["scenario_id"])
    finally:
        con.close()

    options_html = "".join(
        f'<option value="{s["scenario_id"]}" {"selected" if s["scenario_id"] == sc["scenario_id"] else ""}>{s["scenario_id"]} ({s["quarter"]}) — {s["title"]} ({s["pct_delta"]}%)</option>'
        for s in MANIFEST["scenarios"]
    )

    hyp_cards = []
    for h in trace["hypotheses"]:
        is_conf = h["status"] == "CONFIRMED_DRIVER"
        badge_cls = "badge-conf" if is_conf else "badge-fals"
        badge_txt = "CONFIRMED DRIVER" if is_conf else "FALSIFIED RED HERRING"
        impact_txt = f'${h["linked_impact_usd"]:,.0f}' if is_conf else "$0 (Rejected)"
        impact_col = "#F43F5E" if is_conf else "#64748B"
        sql_open = "open" if (drawer == "1" and is_conf) else ""
        hyp_cards.append(f"""
        <div class="h-card {"h-conf" if is_conf else "h-fals"}">
          <div class="h-top">
            <div><span class="h-domain">{h["domain"]}</span> <span class="h-title">{h["label"]}</span></div>
            <span class="badge {badge_cls}">{badge_txt}</span>
          </div>
          <div class="h-meta">
            <span>Segment: <b>{h["segment"]}</b></span>
            <span>Welch t = <b>{h["t_stat"]}</b> | p = <b>{h["p_value"]:.2e}</b></span>
            <span>Latency: <b>{h["latency_ms"]} ms</b></span>
            <span style="color:{impact_col};font-weight:700;">Impact: {impact_txt}</span>
          </div>
          <div class="h-ev">{h["evidence_summary"]}</div>
          <details {sql_open}><summary>SQL Evidence Drawer ({h["dataset"]})</summary><pre class="sql-box">{h["sql"]}</pre></details>
        </div>""")

    waterfall_rows = []
    max_abs = max(1.0, abs(trace["total_delta_usd"]))
    for step in trace["bridge_waterfall"]:
        if step["type"] == "total":
            waterfall_rows.append(f'<div class="wf-row wf-tot"><span>{step["label"]}</span><b>${step["value_usd"]:,.2f}</b></div>')
        else:
            pct_w = min(100, int(100 * abs(step["value_usd"]) / max_abs))
            col = "#F43F5E" if step["type"] == "driver" else "#64748B"
            waterfall_rows.append(f'<div class="wf-row"><span>{step["label"]}</span><div class="wf-bar-wrap"><div class="wf-bar" style="width:{pct_w}%;background:{col};"></div></div><b style="color:{col};">${step["value_usd"]:,.2f}</b></div>')

    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
    <title>Agentic Analytics Investigation Workbench</title>
    <style>
      body{{margin:0;background:#0B1120;color:#F8FAFC;font-family:DejaVu Sans,system-ui,sans-serif;padding:22px 28px;}}
      .top-bar{{display:flex;justify-content:space-between;align-items:center;border-bottom:2px solid #1E293B;padding-bottom:14px;margin-bottom:18px;}}
      .brand{{font-size:22px;font-weight:800;color:#38BDF8;letter-spacing:.3px;}}
      .sub{{font-size:13px;color:#94A3B8;margin-top:3px;}}
      .picker{{display:flex;gap:10px;align-items:center;}}
      select{{background:#11192E;color:#F8FAFC;border:1px solid #38BDF8;border-radius:8px;padding:8px 12px;font-size:13px;min-width:440px;}}
      .kpi-row{{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-bottom:18px;}}
      .kpi{{background:#11192E;border:1px solid #253456;border-radius:12px;padding:14px 16px;}}
      .kpi-l{{font-size:12px;color:#94A3B8;text-transform:uppercase;}}
      .kpi-v{{font-size:24px;font-weight:800;margin-top:4px;}}
      .main{{display:grid;grid-template-columns:1.55fr 1fr;gap:18px;}}
      .panel{{background:#11192E;border:1px solid #253456;border-radius:14px;padding:16px 18px;}}
      .panel h2{{margin:0 0 12px 0;font-size:16px;color:#38BDF8;border-bottom:1px solid #1E293B;padding-bottom:8px;}}
      .h-card{{background:#0F172A;border:1px solid #253456;border-radius:10px;padding:11px 14px;margin-bottom:10px;}}
      .h-conf{{border-left:4px solid #10B981;}} .h-fals{{border-left:4px solid #64748B;opacity:0.88;}}
      .h-top{{display:flex;justify-content:space-between;align-items:center;}}
      .h-domain{{background:#1E293B;color:#38BDF8;padding:2px 8px;border-radius:6px;font-size:11px;font-weight:700;margin-right:6px;}}
      .h-title{{font-weight:700;font-size:14px;}}
      .badge{{font-size:11px;font-weight:800;padding:3px 9px;border-radius:999px;}}
      .badge-conf{{background:#064E3B;color:#34D399;border:1px solid #10B981;}}
      .badge-fals{{background:#1E293B;color:#94A3B8;border:1px solid #475569;}}
      .h-meta{{display:flex;gap:14px;font-size:12px;color:#CBD5E1;margin-top:6px;flex-wrap:wrap;}}
      .h-ev{{font-size:12.5px;color:#E2E8F0;margin-top:5px;}}
      details{{margin-top:6px;font-size:11.5px;color:#38BDF8;cursor:pointer;}}
      .sql-box{{background:#070C18;border:1px solid #1E293B;border-radius:6px;padding:8px;color:#A7F3D0;font-size:10.5px;white-space:pre-wrap;word-break:break-word;margin:6px 0 0 0;}}
      .wf-row{{display:grid;grid-template-columns:1.2fr 1fr 0.7fr;gap:10px;align-items:center;padding:8px 0;border-bottom:1px solid #1E293B;font-size:12.5px;}}
      .wf-tot{{grid-template-columns:1.5fr 1fr;font-weight:800;color:#38BDF8;background:#0F172A;padding:10px;border-radius:8px;margin:4px 0;}}
      .wf-bar-wrap{{background:#1E293B;height:12px;border-radius:6px;overflow:hidden;}}
      .wf-bar{{height:100%;border-radius:6px;}}
      .proof{{margin-top:14px;background:#064E3B;border:1px solid #10B981;border-radius:10px;padding:12px;font-size:12.5px;color:#D1FAE5;}}
    </style></head><body>
    <div class="top-bar">
      <div>
        <div class="brand">STRATHMORE CLOUD SYSTEMS  |  AGENTIC ANALYTICS WORKBENCH</div>
        <div class="sub">4-Stage Autonomous Investigation DAG  •  5 Linked DuckDB Datasets (128,256 Rows)  •  100% Local CPU</div>
      </div>
      <div class="picker"><select onchange="location.href='/?scenario='+this.value">{options_html}</select></div>
    </div>
    <div class="kpi-row">
      <div class="kpi"><div class="kpi-l">Headline Revenue Delta</div><div class="kpi-v" style="color:#F43F5E;">${trace["total_delta_usd"]:,.0f} ({trace["pct_delta"]}%)</div></div>
      <div class="kpi"><div class="kpi-l">Confirmed Root Causes</div><div class="kpi-v" style="color:#10B981;">{len(trace["claimed_drivers"])} / {len(trace["hypotheses"])} Tested</div></div>
      <div class="kpi"><div class="kpi-l">Red Herrings Falsified</div><div class="kpi-v" style="color:#F59E0B;">{len(trace["falsified_drivers"])} Rejected (p &ge; 0.01)</div></div>
      <div class="kpi"><div class="kpi-l">Dollar-Bridge Recon Error</div><div class="kpi-v" style="color:#38BDF8;">{trace["reconciliation_error_pct"]}% ({trace["latency_ms"]} ms)</div></div>
    </div>
    <div class="main">
      <div class="panel"><h2>Hypothesis Tree &amp; Controlled Statistical Falsification ({sc["scenario_id"]})</h2>{"".join(hyp_cards)}</div>
      <div class="panel">
        <h2>Exact Dollar-Bridge Waterfall Breakdown</h2>
        {"".join(waterfall_rows)}
        <div class="proof"><b>100% SQL-Backed Evidence Provenance</b><br/>All {len(trace["hypotheses"]) + len(trace["sql_traces"])} DuckDB SQL queries executed in {trace["latency_ms"]} ms. Confirmed drivers sum to <b>${trace["dollar_bridge_sum_usd"]:,.2f}</b> vs total delta <b>${trace["total_delta_usd"]:,.2f}</b> (residual ${trace["residual_usd"]:,.2f} = {trace["reconciliation_error_pct"]}%).</div>
      </div>
    </div>
    </body></html>"""