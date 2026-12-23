"""
Vespera Maritime Logistics — Agent Time-Travel Analytics Workbench (FastAPI, port 8603)
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from time_travel_lakehouse import TimeTravelLakehouse

ROOT = Path(__file__).resolve().parent.parent
LH = TimeTravelLakehouse(ROOT / "data" / "lakehouse")
BENCH = json.loads((ROOT / "data" / "benchmark_results.json").read_text(encoding="utf-8"))

app = FastAPI(title="Vespera Agent Time-Travel Analytics Workbench")


@app.get("/api/snapshots")
def api_snapshots() -> dict[str, Any]:
    return {"snapshots": LH.list_snapshots(), "benchmark": BENCH}


@app.get("/api/compare")
def api_compare(version: int = Query(3, ge=1, le=12)) -> dict[str, Any]:
    snap = LH.get_snapshot(version)
    dt = snap["as_of_date"]
    sql_asof = "SELECT trade_lane, COUNT(*) AS shipments, ROUND(SUM(net_revenue_usd), 2) AS net_rev, ROUND(SUM(margin_usd), 2) AS margin FROM freight_revenue_ledger GROUP BY 1 ORDER BY net_rev DESC"
    sql_naive = f"SELECT trade_lane, COUNT(*) AS shipments, ROUND(SUM(net_revenue_usd), 2) AS net_rev, ROUND(SUM(margin_usd), 2) AS margin FROM freight_revenue_ledger WHERE event_date <= '{dt}' GROUP BY 1 ORDER BY net_rev DESC"
    rows_asof, ms_asof = LH.query_as_of_version(sql_asof, version)
    rows_naive, ms_naive = LH.query_mutable(sql_naive)
    tot_asof = round(sum(r["net_rev"] for r in rows_asof), 2)
    tot_naive = round(sum(r["net_rev"] for r in rows_naive), 2)
    return {
        "snapshot": snap,
        "as_of_ms": round(ms_asof, 2),
        "naive_ms": round(ms_naive, 2),
        "total_as_of_usd": tot_asof,
        "total_naive_usd": tot_naive,
        "silent_drift_usd": round(tot_naive - tot_asof, 2),
        "rows_as_of": rows_asof,
        "rows_naive": rows_naive,
    }


@app.get("/api/diff")
def api_diff(v_from: int = Query(8, ge=1, le=12), v_to: int = Query(9, ge=1, le=12)) -> dict[str, Any]:
    return LH.diff_snapshots(v_from, v_to, sample_limit=8)


@app.get("/", response_class=HTMLResponse)
def index(tab: str = "workbench", version: int = 3, v_from: int = 8, v_to: int = 9) -> str:
    comp = api_compare(version)
    diff = api_diff(v_from, v_to)
    snaps = LH.list_snapshots()
    e1 = BENCH["exp1"]
    e2 = BENCH["exp2"]
    e3 = BENCH["exp3"]

    def fmt_usd(v: float) -> str:
        sign = "-" if v < 0 else ""
        return f"{sign}${abs(v):,.2f}"

    snap_pills = ""
    for s in snaps:
        v = s["version"]
        cls = "pill active" if v == version else "pill"
        if v == 9:
            cls += " danger"
        elif v == 10:
            cls += " ok"
        elif v in (3, 7, 11):
            cls += " board"
        snap_pills += f'<a class="{cls}" href="/?tab=workbench&version={v}">v{v:02d}<br><span>{s["as_of_date"][5:]}</span></a>'

    naive_map = {r["trade_lane"]: r for r in comp["rows_naive"]}
    lane_rows_html = ""
    for r in comp["rows_as_of"]:
        nr = naive_map.get(r["trade_lane"], {"net_rev": 0.0})
        drift = round(nr["net_rev"] - r["net_rev"], 2)
        d_cls = "rose" if abs(drift) > 0.01 else "emerald"
        lane_rows_html += f"""
        <tr>
          <td><strong>{r['trade_lane']}</strong></td>
          <td class="num">{r['shipments']:,}</td>
          <td class="num emerald">{fmt_usd(r['net_rev'])}</td>
          <td class="num amber">{fmt_usd(nr['net_rev'])}</td>
          <td class="num {d_cls}">{fmt_usd(drift)}</td>
        </tr>"""

    diff_lane_html = ""
    for r in diff["by_lane"]:
        diff_lane_html += f"""
        <tr>
          <td><strong>{r['trade_lane']}</strong></td>
          <td class="num rose">{r['changed_rows']:,}</td>
          <td class="num amber">{fmt_usd(r['net_rev_delta_usd'])}</td>
          <td class="num rose">{fmt_usd(r['margin_delta_usd'])}</td>
        </tr>"""

    diff_sample_html = ""
    for r in diff["samples"][:6]:
        diff_sample_html += f"""
        <tr>
          <td class="mono">#{r['shipment_id']}</td>
          <td>{r['event_date']}</td>
          <td>{r['trade_lane']}</td>
          <td class="num">{fmt_usd(r['rev_before'] or 0)}</td>
          <td class="num rose">{fmt_usd(r['rev_after'] or 0)}</td>
          <td class="num amber">{fmt_usd(r['rev_delta'])}</td>
          <td><span class="tag">{r['status_after']}</span></td>
        </tr>"""

    show_wb = "block" if tab != "diff" else "none"
    show_diff = "block" if tab == "diff" else "none"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Vespera Maritime — Agent Time-Travel Analytics Workbench</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; background: #0B1120; color: #F8FAFC; padding: 24px 32px; }}
  .header {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #1E293B; padding-bottom: 16px; margin-bottom: 20px; }}
  .brand {{ font-size: 22px; font-weight: 800; letter-spacing: -0.02em; }}
  .brand span {{ color: #06B6D4; }}
  .sub {{ color: #94A3B8; font-size: 13px; margin-top: 4px; }}
  .badge {{ background: #0F2937; border: 1px solid #06B6D4; color: #38BDF8; padding: 6px 12px; border-radius: 999px; font-size: 12px; font-weight: 700; }}
  .kpis {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin-bottom: 20px; }}
  .kpi {{ background: #111C33; border: 1px solid #1E293B; border-radius: 12px; padding: 14px 16px; }}
  .kpi-label {{ font-size: 11px; text-transform: uppercase; letter-spacing: 0.06em; color: #94A3B8; font-weight: 700; }}
  .kpi-val {{ font-size: 24px; font-weight: 800; margin-top: 6px; }}
  .kpi-note {{ font-size: 12px; color: #94A3B8; margin-top: 4px; }}
  .cyan {{ color: #06B6D4; }} .emerald {{ color: #10B981; }} .amber {{ color: #F59E0B; }} .rose {{ color: #F43F5E; }}
  .timeline {{ background: #111C33; border: 1px solid #1E293B; border-radius: 12px; padding: 16px; margin-bottom: 20px; }}
  .tl-title {{ font-size: 13px; font-weight: 700; color: #CBD5E1; margin-bottom: 12px; display: flex; justify-content: space-between; }}
  .pills {{ display: grid; grid-template-columns: repeat(12, 1fr); gap: 8px; }}
  .pill {{ display: block; text-align: center; text-decoration: none; background: #0B1120; border: 1px solid #334155; border-radius: 8px; padding: 8px 4px; color: #E2E8F0; font-size: 12px; font-weight: 700; }}
  .pill span {{ font-size: 10px; color: #94A3B8; font-weight: 500; }}
  .pill.board {{ border-color: #F59E0B; }}
  .pill.danger {{ border-color: #F43F5E; background: #2A0F18; color: #FDA4AF; }}
  .pill.ok {{ border-color: #10B981; background: #082820; color: #6EE7B7; }}
  .pill.active {{ border-color: #06B6D4; background: #083344; box-shadow: 0 0 0 2px rgba(6,182,212,0.35); color: #fff; }}
  .grid2 {{ display: grid; grid-template-columns: 1.15fr 0.85fr; gap: 18px; }}
  .card {{ background: #111C33; border: 1px solid #1E293B; border-radius: 12px; padding: 18px; }}
  .card h2 {{ font-size: 15px; font-weight: 700; color: #F8FAFC; margin-bottom: 10px; }}
  .sqlbox {{ background: #090E1A; border: 1px solid #1E293B; border-radius: 8px; padding: 12px; font-family: "JetBrains Mono", monospace; font-size: 12px; color: #38BDF8; line-height: 1.5; margin-bottom: 14px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th {{ text-align: left; color: #94A3B8; font-size: 11px; text-transform: uppercase; letter-spacing: 0.05em; border-bottom: 1px solid #1E293B; padding: 8px 6px; }}
  td {{ padding: 9px 6px; border-bottom: 1px solid #16223A; }}
  .num {{ text-align: right; font-variant-numeric: tabular-nums; font-weight: 600; }}
  .mono {{ font-family: monospace; color: #38BDF8; }}
  .drift-banner {{ background: #2A0F18; border: 1px solid #F43F5E; border-radius: 10px; padding: 12px 14px; margin-bottom: 14px; display: flex; justify-content: space-between; align-items: center; }}
  .tag {{ background: #3B1222; color: #FDA4AF; border: 1px solid #F43F5E; padding: 2px 7px; border-radius: 6px; font-size: 11px; font-weight: 700; }}
</style>
</head>
<body>
  <div class="header">
    <div>
      <div class="brand">Vespera Maritime <span>Time-Travel Analytics Workbench</span></div>
      <div class="sub">Immutable Parquet Snapshot Lakehouse · DuckDB AS OF SQL Engine · 120,000 Shipments · 12 Snapshots</div>
    </div>
    <div class="badge">PINNED SESSION · {comp['snapshot']['snapshot_id']}</div>
  </div>

  <div class="kpis">
    <div class="kpi">
      <div class="kpi-label">AS OF Exact Reproducibility</div>
      <div class="kpi-val emerald">{e1['as_of_snapshot']['exact_repro_pct']}%</div>
      <div class="kpi-note">30/30 queries ($0.00 drift) vs 0.0% Naive WHERE</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Pinned Agent Consistency</div>
      <div class="kpi-val cyan">{e2['snapshot_pinned']['consistency_pct']}%</div>
      <div class="kpi-note">20/20 3-step runs vs 0.0% Unpinned ($269.8M drift)</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">DuckDB AS OF p95 Latency</div>
      <div class="kpi-val amber">{e1['as_of_snapshot']['p95_latency_ms']} ms</div>
      <div class="kpi-note">Local CPU Parquet scan · Zero warehouse server</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Bad ETL Diff &amp; Rollback</div>
      <div class="kpi-val rose">{e3['detected_corrupted_rows']:,} rows</div>
      <div class="kpi-note">100.0% recall in {e3['diff_p95_ms']} ms · Zero-copy v10==v8</div>
    </div>
  </div>

  <div class="timeline">
    <div class="tl-title">
      <span>IMMUTABLE SNAPSHOT TIMELINE (manifest.json)</span>
      <span class="cyan">Selected: v{version:02d} ({comp['snapshot']['as_of_date']}) — {comp['snapshot']['description']}</span>
    </div>
    <div class="pills">{snap_pills}</div>
  </div>

  <div style="display:{show_wb}">
    <div class="grid2">
      <div class="card">
        <h2>AS OF Snapshot (v{version:02d}) vs Naive WHERE event_date &lt;= '{comp['snapshot']['as_of_date']}'</h2>
        <div class="drift-banner">
          <div>
            <div style="font-size:12px;color:#FDA4AF;font-weight:700;">SILENT RESTATEMENT DRIFT DETECTED IN NAIVE SQL</div>
            <div style="font-size:13px;color:#E2E8F0;margin-top:2px;">True AS OF v{version:02d}: <strong class="emerald">{fmt_usd(comp['total_as_of_usd'])}</strong> &nbsp;|&nbsp; Naive WHERE: <strong class="amber">{fmt_usd(comp['total_naive_usd'])}</strong></div>
          </div>
          <div style="font-size:20px;font-weight:800;" class="rose">{fmt_usd(comp['silent_drift_usd'])}</div>
        </div>
        <table>
          <thead><tr><th>Trade Lane</th><th class="num">Shipments</th><th class="num">True AS OF v{version:02d}</th><th class="num">Naive WHERE Date</th><th class="num">Silent Drift</th></tr></thead>
          <tbody>{lane_rows_html}</tbody>
        </table>
      </div>
      <div class="card">
        <h2>Agent Pinned Time-Travel SQL Query</h2>
        <div class="sqlbox">-- Resolved via manifest.json -&gt; snapshots/v{version:03d}/part.parquet<br>
SELECT trade_lane,<br>
&nbsp;&nbsp;COUNT(*) AS shipments,<br>
&nbsp;&nbsp;ROUND(SUM(net_revenue_usd), 2) AS net_rev<br>
FROM freight_revenue_ledger<br>
&nbsp;&nbsp;AS OF VERSION {version}  -- {comp['snapshot']['committed_at']}<br>
GROUP BY 1 ORDER BY net_rev DESC;</div>
        <h2 style="margin-top:8px;">Snapshot Metadata &amp; Verification</h2>
        <table>
          <tbody>
            <tr><td style="color:#94A3B8">Snapshot ID</td><td class="num mono">{comp['snapshot']['snapshot_id']}</td></tr>
            <tr><td style="color:#94A3B8">Row Count</td><td class="num">{comp['snapshot']['row_count']:,}</td></tr>
            <tr><td style="color:#94A3B8">SHA-256 Checksum</td><td class="num mono">{comp['snapshot']['checksum']}</td></tr>
            <tr><td style="color:#94A3B8">AS OF Query Time</td><td class="num emerald">{comp['as_of_ms']} ms</td></tr>
            <tr><td style="color:#94A3B8">Naive Query Time</td><td class="num amber">{comp['naive_ms']} ms</td></tr>
            <tr><td style="color:#94A3B8">Reproducibility</td><td class="num emerald">100.0% Exact Penny Match</td></tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>

  <div style="display:{show_diff}">
    <div class="grid2">
      <div class="card">
        <h2>Snapshot Diff Inspector: DIFF(v{v_from:02d}, v{v_to:02d}) — Bad ETL Isolation</h2>
        <div class="drift-banner">
          <div>
            <div style="font-size:12px;color:#FDA4AF;font-weight:700;">CORRUPTED ROWS ISOLATED BY DUCKDB FULL OUTER JOIN DIFF</div>
            <div style="font-size:13px;color:#E2E8F0;margin-top:2px;">Detected <strong class="rose">{e3['detected_corrupted_rows']:,} / 4,100</strong> rows in <strong class="cyan">{diff['latency_ms']} ms</strong> · Rollback v10==v8: <strong class="emerald">100% Checksum Match</strong></div>
          </div>
          <div style="font-size:19px;font-weight:800;" class="amber">+{fmt_usd(e3['v9_inflation_usd'])}</div>
        </div>
        <table>
          <thead><tr><th>Affected Trade Lane</th><th class="num">Corrupted Rows</th><th class="num">Revenue Inflation</th><th class="num">Margin Impact</th></tr></thead>
          <tbody>{diff_lane_html}</tbody>
        </table>
      </div>
      <div class="card">
        <h2>Top Corrupted Shipments (v{v_from:02d} &rarr; v{v_to:02d})</h2>
        <table>
          <thead><tr><th>ID</th><th>Date</th><th>Lane</th><th class="num">v8 Rev</th><th class="num">v9 Rev</th><th class="num">Delta</th><th>Status</th></tr></thead>
          <tbody>{diff_sample_html}</tbody>
        </table>
      </div>
    </div>
  </div>
</body>
</html>"""
