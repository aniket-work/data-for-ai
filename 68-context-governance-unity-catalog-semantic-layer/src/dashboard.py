"""Live FastAPI Context & Governance Catalog Dashboard (port 8568)."""
from __future__ import annotations
import json
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import HTMLResponse

ROOT = Path(__file__).resolve().parent.parent
RES_PATH = ROOT / "results" / "benchmark_results.json"

app = FastAPI(title="Alderbrook Cloud — Context & Governance Layer")


@app.get("/api/results")
def api_results():
    return json.loads(RES_PATH.read_text(encoding="utf-8"))


@app.get("/", response_class=HTMLResponse)
def index():
    r = json.loads(RES_PATH.read_text(encoding="utf-8"))
    s2 = r["scenario_2_join_fanout"]
    s3 = r["scenario_3_ontology_synonyms"]
    s5 = r["scenario_5_pii_masking"]
    s6 = r["scenario_6_audit"]
    kpis = s3["certified_kpis"]

    sc_rows = "".join(
        f"<tr><td><b>{x['check']}</b></td><td class='bad'>{x['raw_agent']}</td><td class='good'>{x['governed']}</td></tr>"
        for x in r["scorecard"]
    )
    audit_rows = "".join(
        f"<tr><td>#{a['audit_id']}</td><td><code>{a['role']}</code></td><td>{a['consumer']}</td>"
        f"<td><code>{a['resolved_metric']}</code></td><td><code>{a['row_filter_applied']}</code></td>"
        f"<td class='{'bad' if a['blocked'] else 'good'}'>{'BLOCKED' if a['blocked'] else 'ALLOWED'}</td>"
        f"<td>{a['rows_returned']}</td></tr>"
        for a in s6["recent"][:6]
    )
    arr_m = f"${kpis['arr_usd']/1e6:.2f}M"

    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>Alderbrook Cloud — Context &amp; Governance Control Plane</title>
<style>
* {{ box-sizing:border-box; margin:0; padding:0; }}
body {{ background:#0B1120; color:#F8FAFC; font-family:Inter,system-ui,sans-serif; padding:28px 36px; }}
.top {{ display:flex; justify-content:space-between; align-items:center; margin-bottom:22px; }}
.badge {{ background:rgba(16,185,129,0.14); border:1px solid #10B981; color:#10B981; padding:6px 14px; border-radius:999px; font-weight:700; font-size:13px; }}
h1 {{ font-size:28px; font-weight:800; }}
h1 span {{ color:#10B981; }}
.kpis {{ display:grid; grid-template-columns:repeat(5,1fr); gap:16px; margin-bottom:22px; }}
.kpi {{ background:#111B33; border:1px solid #1E293B; border-radius:14px; padding:16px 18px; }}
.kpi .lbl {{ font-size:12px; color:#94A3B8; text-transform:uppercase; letter-spacing:0.08em; }}
.kpi .val {{ font-size:28px; font-weight:900; color:#10B981; margin-top:6px; }}
.kpi .val.gold {{ color:#F59E0B; }}
.kpi .sub {{ font-size:12px; color:#64748B; margin-top:4px; }}
.grid {{ display:grid; grid-template-columns:1.1fr 0.9fr; gap:20px; }}
.card {{ background:#111B33; border:1px solid #1E293B; border-radius:16px; padding:18px 20px; }}
.card h2 {{ font-size:17px; font-weight:800; margin-bottom:12px; color:#F8FAFC; }}
table {{ width:100%; border-collapse:collapse; font-size:13px; }}
th {{ text-align:left; padding:9px 10px; color:#94A3B8; border-bottom:1px solid #1E293B; }}
td {{ padding:9px 10px; border-bottom:1px solid #162033; color:#E2E8F0; }}
.bad {{ color:#F87171; font-weight:700; }}
.good {{ color:#10B981; font-weight:700; }}
code {{ background:#09101F; padding:2px 6px; border-radius:5px; color:#38BDF8; font-size:12px; }}
</style></head><body>
<div class="top">
  <div><h1>Alderbrook Cloud · <span>Context &amp; Governance Control Plane</span></h1></div>
  <div class="badge">Unity Catalog Metrics · Genie Ontology · Apache Polaris Pattern</div>
</div>
<div class="kpis">
  <div class="kpi"><div class="lbl">Certified Global ARR</div><div class="val">{arr_m}</div><div class="sub">0.0% drift across SQL/BI/Agent</div></div>
  <div class="kpi"><div class="lbl">Net Revenue Retention</div><div class="val gold">{kpis['nrr_pct']:.1f}%</div><div class="sub">Active + churned cohort</div></div>
  <div class="kpi"><div class="lbl">Active Enterprise Logos</div><div class="val">{kpis['active_accounts']}</div><div class="sub">Trials excluded by ontology</div></div>
  <div class="kpi"><div class="lbl">Fan-Out Error Prevented</div><div class="val">{s2['raw_fanout_multiplier']}x</div><div class="sub">Pre-aggregated usage grain</div></div>
  <div class="kpi"><div class="lbl">PII Rows Leaked</div><div class="val">0 / {s5['raw_pii_rows_exposed']}</div><div class="sub">{s6['total_audit_events']} audited queries</div></div>
</div>
<div class="grid">
  <div class="card">
    <h2>Head-to-Head: Raw-Table Agent vs Governed Context Layer</h2>
    <table><thead><tr><th>Enterprise Check</th><th>Ungoverned Raw Agent</th><th>Governed Context Layer</th></tr></thead><tbody>{sc_rows}</tbody></table>
  </div>
  <div class="card">
    <h2>Live Catalog Governance Audit Log (DuckDB)</h2>
    <table><thead><tr><th>ID</th><th>Role</th><th>Consumer</th><th>Target</th><th>Row Filter</th><th>Status</th><th>Rows</th></tr></thead><tbody>{audit_rows}</tbody></table>
  </div>
</div>
</body></html>"""
