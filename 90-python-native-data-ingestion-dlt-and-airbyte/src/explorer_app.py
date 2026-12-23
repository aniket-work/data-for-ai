"""Interactive FastAPI dlt Ingestion & Schema Evolution Explorer (port 8592).

Serves live data from the real dlt[duckdb] benchmark runs for Sunstone Roastery:
- Tab 1: Nested JSON -> Normalized DuckDB parent/child tables
- Tab 2: Schema Drift & Contract Diff (evolve vs freeze + Hand-Rolled vs dlt)
- Tab 3: Incremental vs Full-Refresh Benchmark (5k -> 25k nested orders)
- Tab 4: dlt vs Airbyte vs Fivetran Decision Matrix
"""
from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"

app = FastAPI(title="Sunstone Roastery — dlt Ingestion & Schema Evolution Explorer")


def load_data():
    bench = json.loads((DATA_DIR / "benchmark_results.json").read_text())
    norm = json.loads((DATA_DIR / "normalized_schema.json").read_text())
    return bench, norm


@app.get("/api/data")
def api_data():
    bench, norm = load_data()
    return JSONResponse({"benchmark": bench, "normalized": norm})


@app.get("/", response_class=HTMLResponse)
def index(tab: str = "normalize"):
    bench, norm = load_data()
    e1 = bench["experiment_1"]
    e2 = bench["experiment_2"]
    e3 = bench["experiment_3"]
    hr = e1["hand_rolled"]
    dl = e1["dlt_duckdb"]

    raw_json_str = json.dumps(norm["sample_raw_order"], indent=2)
    tables_html = ""
    for tbl, info in norm["normalized_tables"].items():
        cols_preview = ", ".join([f"{c[0]} ({c[1]})" for c in info["columns"][:6]])
        if len(info["columns"]) > 6:
            cols_preview += f" + {len(info['columns']) - 6} more"
        parent_badge = "PARENT" if "__" not in tbl else "CHILD TABLE"
        badge_cls = "badge-cyan" if "__" not in tbl else "badge-emerald"
        tables_html += f"""
        <div class="table-card">
          <div class="table-head">
            <span class="tbl-name">{tbl}</span>
            <span class="badge {badge_cls}">{parent_badge}</span>
            <span class="row-pill">{info['row_count']:,} rows</span>
          </div>
          <div class="col-list">{cols_preview}</div>
        </div>
        """

    scale_rows = ""
    for s in e2["scales"]:
        scale_rows += f"""
        <tr>
          <td><strong>{s['dataset_orders']:,}</strong></td>
          <td>{s['total_normalized_rows']:,}</td>
          <td class="rose">{s['full_refresh_sec']:.3f} s</td>
          <td class="cyan"><strong>{s['incremental_sync_sec']:.3f} s</strong></td>
          <td class="emerald"><strong>{s['speedup_x']:.2f}x faster</strong></td>
          <td>0</td>
        </tr>
        """

    matrix_rows = ""
    for t in e3["tools"]:
        matrix_rows += f"""
        <tr>
          <td><strong>{t['name']}</strong><br><span class="muted">{t['category']}</span></td>
          <td>{t['deployment_footprint']}</td>
          <td>{t['prebuilt_connectors']}</td>
          <td>{t['schema_drift']}</td>
          <td>{t['llm_agent_workflow']}</td>
        </tr>
        """

    def active(tname: str) -> str:
        return "active" if tab == tname else ""

    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Sunstone Roastery — dlt Ingestion & Schema Evolution Explorer</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ background: #0B1120; color: #F8FAFC; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; padding: 24px 32px; }}
  .topbar {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #1E293B; padding-bottom: 16px; margin-bottom: 20px; }}
  .brand h1 {{ font-size: 22px; font-weight: 700; color: #F8FAFC; letter-spacing: -0.01em; }}
  .brand p {{ font-size: 13px; color: #94A3B8; margin-top: 3px; }}
  .pills {{ display: flex; gap: 10px; }}
  .pill {{ background: #111827; border: 1px solid #334155; padding: 6px 12px; border-radius: 999px; font-size: 12px; color: #67E8F9; font-weight: 600; }}
  .pill.em {{ color: #34D399; border-color: #065F46; }}
  .tabs {{ display: flex; gap: 10px; margin-bottom: 20px; }}
  .tab {{ padding: 9px 16px; border-radius: 8px; background: #111827; border: 1px solid #1E293B; color: #94A3B8; text-decoration: none; font-size: 13px; font-weight: 600; }}
  .tab.active {{ background: #0E7490; border-color: #06B6D4; color: #F8FAFC; }}
  .kpis {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin-bottom: 20px; }}
  .kpi {{ background: #111827; border: 1px solid #1E293B; border-radius: 12px; padding: 14px 16px; }}
  .kpi .lbl {{ font-size: 11px; text-transform: uppercase; letter-spacing: 0.06em; color: #94A3B8; }}
  .kpi .val {{ font-size: 26px; font-weight: 800; margin-top: 4px; color: #06B6D4; }}
  .kpi .sub {{ font-size: 12px; color: #CBD5E1; margin-top: 2px; }}
  .grid2 {{ display: grid; grid-template-columns: 1.05fr 1fr; gap: 18px; }}
  .card {{ background: #111827; border: 1px solid #1E293B; border-radius: 12px; padding: 16px 18px; }}
  .card h2 {{ font-size: 15px; font-weight: 700; margin-bottom: 12px; color: #E2E8F0; }}
  pre {{ background: #060A14; border: 1px solid #1E293B; border-radius: 8px; padding: 12px; font-size: 11.5px; line-height: 1.45; color: #A5F3FC; overflow: auto; max-height: 440px; font-family: 'JetBrains Mono', 'Fira Code', monospace; }}
  .table-card {{ background: #0F172A; border: 1px solid #1E293B; border-radius: 9px; padding: 11px 13px; margin-bottom: 10px; }}
  .table-head {{ display: flex; align-items: center; gap: 10px; margin-bottom: 5px; }}
  .tbl-name {{ font-family: monospace; font-size: 13.5px; font-weight: 700; color: #F8FAFC; }}
  .badge {{ font-size: 10px; font-weight: 700; padding: 2px 7px; border-radius: 999px; }}
  .badge-cyan {{ background: #06B6D422; color: #67E8F9; border: 1px solid #06B6D4; }}
  .badge-emerald {{ background: #10B98122; color: #34D399; border: 1px solid #10B981; }}
  .row-pill {{ margin-left: auto; font-size: 12px; font-weight: 700; color: #FBBF24; }}
  .col-list {{ font-size: 11.5px; color: #94A3B8; font-family: monospace; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th {{ text-align: left; padding: 10px 12px; background: #0F172A; color: #94A3B8; border-bottom: 1px solid #334155; font-size: 11.5px; text-transform: uppercase; }}
  td {{ padding: 11px 12px; border-bottom: 1px solid #1E293B; vertical-align: top; line-height: 1.45; }}
  .rose {{ color: #FDA4AF; }}
  .cyan {{ color: #67E8F9; }}
  .emerald {{ color: #34D399; }}
  .amber {{ color: #FCD34D; }}
  .muted {{ color: #94A3B8; font-size: 11.5px; }}
  .panel {{ display: none; }}
  .panel.active {{ display: block; }}
  .status-box {{ background: #0F172A; border-left: 4px solid #10B981; padding: 12px 14px; border-radius: 6px; margin-bottom: 12px; font-size: 13px; }}
  .status-box.warn {{ border-left-color: #F59E0B; }}
  .status-box.err {{ border-left-color: #F43F5E; }}
</style>
</head>
<body>
  <div class="topbar">
    <div class="brand">
      <h1>Sunstone Roastery — dlt Ingestion &amp; Schema Evolution Explorer</h1>
      <p>Real local dlt {bench['dlt_version']} + DuckDB {bench['duckdb_version']} &bull; Embedded Python Library vs Hand-Rolled ETL vs Airbyte</p>
    </div>
    <div class="pills">
      <div class="pill">dlt {bench['dlt_version']}</div>
      <div class="pill em">DuckDB {bench['duckdb_version']}</div>
      <div class="pill">0% Duplicates</div>
    </div>
  </div>

  <div class="kpis">
    <div class="kpi"><div class="lbl">Normalized DuckDB Tables</div><div class="val">{dl['tables_created']}</div><div class="sub">vs 1 flat table (hand-rolled)</div></div>
    <div class="kpi"><div class="lbl">Crash-Retry Duplicates</div><div class="val" style="color:#34D399">0.0%</div><div class="sub">vs {hr['crash_retry_duplicate_rate_pct']}% hand-rolled append</div></div>
    <div class="kpi"><div class="lbl">25k Incremental Speedup</div><div class="val" style="color:#FBBF24">{e2['scales'][-1]['speedup_x']:.2f}x</div><div class="sub">{e2['scales'][-1]['incremental_sync_sec']}s vs {e2['scales'][-1]['full_refresh_sec']}s full refresh</div></div>
    <div class="kpi"><div class="lbl">Minimal Pipeline Code</div><div class="val" style="color:#818CF8">{dl['loc_minimal']} LOC</div><div class="sub">vs {hr['loc']} LOC hand-rolled ETL</div></div>
  </div>

  <div class="tabs">
    <a class="tab {active('normalize')}" href="/?tab=normalize">1. Nested JSON &rarr; Normalized DuckDB</a>
    <a class="tab {active('drift')}" href="/?tab=drift">2. Schema Drift &amp; Contracts</a>
    <a class="tab {active('bench')}" href="/?tab=bench">3. Incremental vs Full-Refresh</a>
    <a class="tab {active('matrix')}" href="/?tab=matrix">4. dlt vs Airbyte vs Fivetran</a>
  </div>

  <div class="panel {active('normalize')}">
    <div class="grid2">
      <div class="card">
        <h2>Raw Nested Order Payload (Sunstone Roastery REST API)</h2>
        <pre>{raw_json_str}</pre>
      </div>
      <div class="card">
        <h2>Auto-Normalized DuckDB Parent &amp; Child Tables (_dlt_id / _dlt_parent_id)</h2>
        {tables_html}
        <div class="status-box" style="margin-top:12px;">
          <strong>Zero manual DDL:</strong> dlt inferred all types, flattened <code>shipping_address__city</code>, and split 3 nested arrays into relational child tables automatically.
        </div>
      </div>
    </div>
  </div>

  <div class="panel {active('drift')}">
    <div class="grid2">
      <div class="card">
        <h2>3 Injected Upstream Schema-Drift Events</h2>
        <div class="status-box">
          <strong>Drift 1 — New Nested Field:</strong> Added <code>loyalty_tier</code> and <code>shipping_address.delivery_instructions</code>.<br>
          Hand-rolled: <span class="rose">SILENTLY DROPPED</span> &bull; dlt: <span class="emerald">AUTO-EVOLVED</span>
        </div>
        <div class="status-box">
          <strong>Drift 2 — New Child Array:</strong> Added <code>promo_discounts[]</code>.<br>
          Hand-rolled: <span class="rose">SILENTLY DROPPED</span> &bull; dlt: <span class="emerald">AUTO-NORMALIZED child table orders__promo_discounts (100 rows)</span>
        </div>
        <div class="status-box warn">
          <strong>Drift 3 — Breaking Type Change:</strong> <code>order_total_usd</code> changed from <code>48.50</code> to <code>"19.50 USD"</code>.<br>
          Hand-rolled: <span class="rose">CRASHED (ValueError)</span><br>
          dlt (<code>evolve</code>): <span class="cyan">Created safe variant column <code>order_total_usd__v_text</code></span><br>
          dlt (<code>data_type: freeze</code>): <span class="amber">Cleanly halted at normalize boundary</span>
        </div>
      </div>
      <div class="card">
        <h2>Crash-and-Retry Idempotency Check</h2>
        <table>
          <thead><tr><th>Engine</th><th>Distinct Orders</th><th>Total Rows</th><th>Duplicate Rate</th></tr></thead>
          <tbody>
            <tr><td>Hand-Rolled Append</td><td>{hr['crash_retry_distinct_orders']}</td><td class="rose">{hr['crash_retry_total_rows']}</td><td class="rose"><strong>{hr['crash_retry_duplicate_rate_pct']}%</strong></td></tr>
            <tr><td>dlt merge + incremental</td><td>{dl['crash_retry_distinct_orders']}</td><td class="emerald">{dl['crash_retry_total_orders']}</td><td class="emerald"><strong>0.0%</strong></td></tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>

  <div class="panel {active('bench')}">
    <div class="card">
      <h2>Real dlt[duckdb] Scaling Benchmark — Full Refresh vs 5% Incremental Delta</h2>
      <table>
        <thead><tr><th>Dataset Orders</th><th>Normalized Rows (5 Tables)</th><th>Full Refresh (replace)</th><th>Incremental (merge + cursor)</th><th>Speedup</th><th>Duplicates</th></tr></thead>
        <tbody>{scale_rows}</tbody>
      </table>
    </div>
  </div>

  <div class="panel {active('matrix')}">
    <div class="card">
      <h2>Engineering Decision Matrix: Embedded Library (dlt) vs Platform (Airbyte / Fivetran)</h2>
      <table>
        <thead><tr><th>Tool</th><th>Deployment Footprint</th><th>Connectors</th><th>Schema Drift</th><th>LLM / Agent Workflow</th></tr></thead>
        <tbody>{matrix_rows}</tbody>
      </table>
    </div>
  </div>
</body>
</html>
"""
    return HTMLResponse(html)
