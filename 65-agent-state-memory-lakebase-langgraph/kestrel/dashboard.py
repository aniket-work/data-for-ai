"""Live web dashboard on port 8565 inspecting Postgres Prod, Synced Parquet Lakehouse, and CoW Debug Branch."""
from __future__ import annotations
import json
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
import uvicorn
from .config import REPORTS_DIR

app = FastAPI(title="Kestrel Freight — Lakebase + LangGraph State Console")


def _load(name: str) -> dict:
    p = REPORTS_DIR / name
    return json.loads(p.read_text()) if p.exists() else {}


@app.get("/api/summary")
def api_summary():
    return {
        "summary": _load("summary.json"),
        "prod": _load("01_prod_run.json"),
        "sync": _load("02_lakehouse_sync.json"),
        "branch": _load("03_branch_debug.json"),
    }


@app.get("/", response_class=HTMLResponse)
def index():
    sm = _load("summary.json")
    r1 = _load("01_prod_run.json")
    r2 = _load("02_lakehouse_sync.json")
    r3 = _load("03_branch_debug.json")

    rows_html = ""
    for r in r1.get("results", []):
        badge = '<span class="ok">TEMP SAFE</span>' if r["temp_safe"] else '<span class="bad">UNSAFE BUG</span>'
        extra = []
        if r["crashed_and_recovered"]:
            extra.append('<span class="tag gold">CRASH RECOVERED</span>')
        if r["human_interrupted"]:
            extra.append('<span class="tag mint">HITL RESUMED</span>')
        rows_html += (
            f"<tr><td><b>{r['shipment_id']}</b></td><td>{r['shipper_id']}</td>"
            f"<td>{r['cargo']}</td><td><code>{r['selected_depot_id']}</code></td>"
            f"<td>{badge}</td><td>${r['approved_credit_usd']:.0f}</td>"
            f"<td>{r['checkpoint_count']}</td><td>{' '.join(extra)}</td></tr>"
        )

    shipper_html = ""
    for s in r2.get("analytics", {}).get("by_shipper", []):
        u = f'<span class="bad">{s["unsafe_routes"]} UNSAFE</span>' if s["unsafe_routes"] else '<span class="ok">0</span>'
        shipper_html += f"<tr><td><b>{s['shipper_id']}</b></td><td>{s['shipments']}</td><td>${s['total_claims_usd']:.0f}</td><td>{u}</td></tr>"

    pb = r3.get("prod_after", {})
    ba = r3.get("branch_after", {})

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Kestrel Freight — Lakebase + LangGraph Console</title>
<style>
  body {{ margin:0; font-family: Inter, system-ui, sans-serif; background:#0B1120; color:#F8FAFC; padding:28px 36px; }}
  h1 {{ margin:0 0 6px; font-size:28px; letter-spacing:-0.02em; }}
  .sub {{ color:#94A3B8; font-size:15px; margin-bottom:22px; }}
  .kpis {{ display:grid; grid-template-columns:repeat(5,1fr); gap:14px; margin-bottom:24px; }}
  .kpi {{ background:#111B33; border:1px solid #1E293B; border-radius:12px; padding:14px 18px; }}
  .kpi .lbl {{ color:#94A3B8; font-size:12px; text-transform:uppercase; letter-spacing:0.05em; }}
  .kpi .val {{ font-size:28px; font-weight:800; margin-top:4px; }}
  .gold {{ color:#FFB830; }} .mint {{ color:#00E5A3; }} .red {{ color:#F87171; }}
  .grid {{ display:grid; grid-template-columns:1.55fr 1fr; gap:20px; }}
  .card {{ background:#111B33; border:1px solid #1E293B; border-radius:14px; padding:18px 20px; margin-bottom:18px; }}
  .card h2 {{ margin:0 0 12px; font-size:17px; color:#E2E8F0; }}
  table {{ width:100%; border-collapse:collapse; font-size:13px; }}
  th, td {{ text-align:left; padding:8px 10px; border-bottom:1px solid #1E293B; }}
  th {{ color:#94A3B8; font-weight:600; font-size:11px; text-transform:uppercase; }}
  code {{ background:#0F172A; padding:2px 6px; border-radius:5px; color:#00E5A3; font-size:12px; }}
  .ok {{ background:#064E3B; color:#6EE7B7; padding:2px 8px; border-radius:999px; font-weight:700; font-size:11px; }}
  .bad {{ background:#7F1D1D; color:#FCA5A5; padding:2px 8px; border-radius:999px; font-weight:700; font-size:11px; }}
  .tag {{ background:#1E293B; padding:2px 7px; border-radius:6px; font-size:11px; font-weight:700; }}
  .tag.gold {{ color:#FFB830; }} .tag.mint {{ color:#00E5A3; }}
</style></head>
<body>
  <h1>Kestrel Freight — Agent State &amp; Memory Console</h1>
  <div class="sub">Operational Postgres 17 (LangGraph PostgresSaver + PostgresStore) &middot; Synced Parquet Lakehouse (DuckDB) &middot; Copy-on-Write Debug Branch</div>
  <div class="kpis">
    <div class="kpi"><div class="lbl">Checkpoints Saved</div><div class="val mint">{sm.get('checkpoints_synced', 0)}</div></div>
    <div class="kpi"><div class="lbl">Crashes Recovered</div><div class="val gold">{sm.get('crashes_recovered', 0)} / 2</div></div>
    <div class="kpi"><div class="lbl">HITL Approvals</div><div class="val mint">{sm.get('human_interrupts_resumed', 0)}</div></div>
    <div class="kpi"><div class="lbl">Lakehouse Sync</div><div class="val gold">{sm.get('sync_elapsed_ms', 0)} ms</div></div>
    <div class="kpi"><div class="lbl">CoW Branch Clone</div><div class="val mint">{sm.get('branch_create_ms', 0)} ms</div></div>
  </div>
  <div class="grid">
    <div class="card">
      <h2>1. Operational Agent Threads (PostgresSaver on kestrel_prod)</h2>
      <table>
        <thead><tr><th>Shipment</th><th>Shipper</th><th>Cargo</th><th>Depot</th><th>Status</th><th>Credit</th><th>Ckpts</th><th>Events</th></tr></thead>
        <tbody>{rows_html}</tbody>
      </table>
    </div>
    <div>
      <div class="card">
        <h2>2. Synced Lakehouse Audit (DuckDB on Parquet &mdash; {sm.get('duckdb_analytics_ms', 0)} ms)</h2>
        <table>
          <thead><tr><th>Shipper</th><th>Shipments</th><th>Claims</th><th>Unsafe Routes</th></tr></thead>
          <tbody>{shipper_html}</tbody>
        </table>
      </div>
      <div class="card">
        <h2>3. CoW Branch Debug Diff (SHP-8841 Time-Travel Replay)</h2>
        <table>
          <thead><tr><th>Database</th><th>Biovax Depot</th><th>Ckpts</th><th>Unmasked PII</th></tr></thead>
          <tbody>
            <tr><td><code>kestrel_prod</code></td><td><code>{pb.get('biovax_fallback_depot')}</code></td><td>{pb.get('checkpoints')}</td><td>{pb.get('unmasked_pii_rows')} (Prod untouched)</td></tr>
            <tr><td><code>kestrel_debug_shp8841</code></td><td><code>{ba.get('biovax_fallback_depot')}</code></td><td>{ba.get('checkpoints')}</td><td><span class="ok">{ba.get('unmasked_pii_rows')} (100% Masked)</span></td></tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</body></html>"""


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8565)
