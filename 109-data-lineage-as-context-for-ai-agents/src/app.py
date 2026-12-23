"""
Lesson 109 — Interactive FastAPI Agent Data Lineage Context Workbench (Port 8611)
Enterprise: Brightspan Industrial
"""
from __future__ import annotations

import html
import json
from pathlib import Path
from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse, JSONResponse
import uvicorn

from lineage_context_engine import (
    LAYERS,
    LineageContextEngine,
    build_30_incidents,
    diagnose_column_lineage,
    estimate_tokens,
)

ROOT = Path(__file__).resolve().parents[1]
BENCH = json.loads((ROOT / "data" / "benchmark_results.json").read_text(encoding="utf-8"))

engine = LineageContextEngine()
incidents = build_30_incidents(engine)
inc_map = {inc.incident_id: inc for inc in incidents}
full_tokens = estimate_tokens(engine.build_full_codebase_context())

app = FastAPI(title="Brightspan Industrial — Agent Data Lineage Context Workbench")


@app.get("/api/incident/{incident_id}")
def get_incident(incident_id: str):
    inc = inc_map.get(incident_id, incidents[0])
    diag = diagnose_column_lineage(engine, inc)
    sub = engine.extract_backward_subgraph_payload(inc.affected_kpi)
    slice_tokens = estimate_tokens(engine.build_column_lineage_context(inc.affected_kpi))
    col_impact = sorted(k.split(".")[1] for k in engine.forward_column_impacted_kpis(inc.root_column))
    tbl_impact = sorted(k.split(".")[1] for k in engine.forward_table_impacted_kpis(inc.root_column))
    return JSONResponse({
        "incident": inc.__dict__,
        "diagnosis": diag,
        "subgraph": sub,
        "tokens": {
            "full_codebase": full_tokens,
            "column_slice": slice_tokens,
            "reduction_pct": round((1.0 - slice_tokens / full_tokens) * 100.0, 1),
        },
        "blast_radius": {
            "column_level_kpis": col_impact,
            "table_level_kpis": tbl_impact,
            "false_alarms_avoided": sorted(set(tbl_impact) - set(col_impact)),
        },
    })


def render_svg_dag(inc, diag, sub) -> str:
    """Render a crisp 6-layer interactive SVG backward column-level lineage DAG."""
    layer_names = [l[0] for l in LAYERS]
    layer_labels = {
        "source": "L1 SOURCE",
        "bronze": "L2 BRONZE",
        "silver": "L3 SILVER",
        "gold": "L4 GOLD MART",
        "semantic": "L5 SEMANTIC",
        "dashboard": "L6 DASHBOARD",
    }
    by_layer = {l: [] for l in layer_names}
    for n in sub["nodes"]:
        by_layer[n["layer"]].append(n)

    # Keep SVG compact: cap displayed nodes per layer to 5 (always including traced path nodes)
    path_set = set(diag.get("lineage_path", []))
    for l in layer_names:
        arr = by_layer[l]
        if len(arr) > 5:
            must = [n for n in arr if n["id"] in path_set or n["id"] == inc.root_column]
            rest = [n for n in arr if n not in must]
            by_layer[l] = (must + rest)[:5]

    W, H = 1040, 390
    col_x = {l: 24 + i * 170 for i, l in enumerate(layer_names)}
    pos = {}
    parts = [f'<svg viewBox="0 0 {W} {H}" width="100%" height="{H}" style="background:#070D1A;border-radius:12px;border:1px solid #253456;">']

    # Column headers
    for l in layer_names:
        x = col_x[l]
        parts.append(f'<text x="{x+74}" y="24" text-anchor="middle" fill="#94A3B8" font-size="11" font-weight="700">{layer_labels[l]}</text>')
        parts.append(f'<line x1="{x}" y1="34" x2="{x+148}" y2="34" stroke="#1E293B" stroke-width="1.5"/>')
        nodes = by_layer[l]
        gap = (H - 58) / max(len(nodes), 1)
        for idx, n in enumerate(nodes):
            ny = 46 + idx * gap + max(0, (gap - 54) / 2)
            pos[n["id"]] = (x, ny)

    # Edges
    for e in sub["edges"]:
        if e["source"] in pos and e["target"] in pos:
            x1, y1 = pos[e["source"]]
            x2, y2 = pos[e["target"]]
            on_path = e["source"] in path_set and e["target"] in path_set
            stroke = "#F43F5E" if e["source"] == inc.root_column else ("#38BDF8" if on_path else "#334155")
            sw = "2.6" if on_path else "1.3"
            op = "0.95" if on_path else "0.55"
            mx = (x1 + 148 + x2) / 2
            parts.append(
                f'<path d="M {x1+148} {y1+24} C {mx} {y1+24}, {mx} {y2+24}, {x2} {y2+24}" '
                f'fill="none" stroke="{stroke}" stroke-width="{sw}" opacity="{op}"/>'
            )

    # Nodes
    for nid, (x, y) in pos.items():
        tbl, col = nid.split(".")
        is_root = nid == inc.root_column
        is_kpi = nid == inc.affected_kpi
        on_path = nid in path_set
        if is_root:
            fill, border, tcol = "#3B1222", "#F43F5E", "#FDA4AF"
        elif is_kpi:
            fill, border, tcol = "#0D2E2C", "#10B981", "#6EE7B7"
        elif on_path:
            fill, border, tcol = "#0F2644", "#38BDF8", "#BAE6FD"
        else:
            fill, border, tcol = "#11192E", "#334155", "#94A3B8"
        parts.append(f'<rect x="{x}" y="{y}" width="148" height="48" rx="8" fill="{fill}" stroke="{border}" stroke-width="2"/>')
        parts.append(f'<text x="{x+8}" y="{y+18}" fill="{tcol}" font-size="9.5" font-weight="700">{html.escape(tbl[:20])}</text>')
        parts.append(f'<text x="{x+8}" y="{y+35}" fill="#F8FAFC" font-size="10.2" font-family="monospace">{html.escape(col[:20])}</text>')

    parts.append("</svg>")
    return "".join(parts)


@app.get("/", response_class=HTMLResponse)
def index(incident: str = Query(default="INC-01")):
    inc = inc_map.get(incident, incidents[0])
    diag = diagnose_column_lineage(engine, inc)
    sub = engine.extract_backward_subgraph_payload(inc.affected_kpi)
    slice_tokens = estimate_tokens(engine.build_column_lineage_context(inc.affected_kpi))
    red_pct = round((1.0 - slice_tokens / full_tokens) * 100.0, 1)

    col_impact = sorted(k.split(".")[1] for k in engine.forward_column_impacted_kpis(inc.root_column))
    tbl_impact = sorted(k.split(".")[1] for k in engine.forward_table_impacted_kpis(inc.root_column))
    false_alarms = sorted(set(tbl_impact) - set(col_impact))

    svg_dag = render_svg_dag(inc, diag, sub)

    options_html = "".join(
        f'<option value="{i.incident_id}" {"selected" if i.incident_id == inc.incident_id else ""}>'
        f'{i.incident_id} · {html.escape(i.affected_kpi.split(".")[1])} ({html.escape(i.delta_label)}) — {html.escape(i.bug_class)}'
        f'</option>'
        for i in incidents
    )

    col_badges = "".join(f'<span class="badge emerald">{html.escape(k)}</span>' for k in col_impact)
    fp_badges = "".join(f'<span class="badge rose-muted">{html.escape(k)} (pruned)</span>' for k in false_alarms) or '<span class="muted">None</span>'
    dist_rows = "".join(
        f'<div class="dist-item"><span class="mono">{html.escape(d["column"])}</span> · <code>{d["commit_sha"]}</code> · <span class="emerald-txt">PRUNED (not in column DAG)</span></div>'
        for d in inc.distractor_commits
    )

    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>Brightspan Industrial · Agent Data Lineage Context Workbench</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ background: #0B1120; color: #E2E8F0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; padding: 20px 26px; }}
  .topbar {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #253456; padding-bottom: 14px; margin-bottom: 16px; }}
  .brand {{ font-size: 20px; font-weight: 800; color: #F8FAFC; }}
  .brand span {{ color: #38BDF8; }}
  .pill {{ background: #0D2E2C; color: #10B981; border: 1px solid #10B981; padding: 5px 12px; border-radius: 20px; font-size: 12px; font-weight: 700; }}
  .controls {{ display: flex; gap: 14px; align-items: center; background: #11192E; border: 1px solid #253456; border-radius: 12px; padding: 12px 16px; margin-bottom: 16px; }}
  select {{ background: #070D1A; color: #F8FAFC; border: 1px solid #38BDF8; border-radius: 8px; padding: 8px 12px; font-size: 14px; flex: 1; }}
  .kpi-strip {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 16px; }}
  .stat-card {{ background: #11192E; border: 1px solid #253456; border-radius: 12px; padding: 12px 16px; }}
  .stat-label {{ font-size: 11px; text-transform: uppercase; letter-spacing: 0.06em; color: #94A3B8; margin-bottom: 4px; }}
  .stat-val {{ font-size: 22px; font-weight: 800; color: #F8FAFC; }}
  .stat-sub {{ font-size: 12px; color: #38BDF8; margin-top: 2px; }}
  .rose-txt {{ color: #F43F5E; }}
  .emerald-txt {{ color: #10B981; }}
  .amber-txt {{ color: #F59E0B; }}
  .dag-box {{ background: #11192E; border: 1px solid #253456; border-radius: 12px; padding: 14px 16px; margin-bottom: 16px; }}
  .sec-title {{ font-size: 13px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.06em; color: #38BDF8; margin-bottom: 10px; }}
  .grid-2 {{ display: grid; grid-template-columns: 1.15fr 0.85fr; gap: 14px; }}
  .card {{ background: #11192E; border: 1px solid #253456; border-radius: 12px; padding: 14px 16px; }}
  pre {{ background: #070D1A; border: 1px solid #253456; border-radius: 8px; padding: 10px 12px; font-size: 12.5px; color: #F8FAFC; overflow-x: auto; line-height: 1.5; margin-top: 8px; }}
  .badge {{ display: inline-block; padding: 4px 10px; border-radius: 14px; font-size: 11.5px; font-weight: 700; margin: 3px 5px 3px 0; }}
  .badge.emerald {{ background: #0D2E2C; color: #10B981; border: 1px solid #10B981; }}
  .badge.rose-muted {{ background: #2A121D; color: #FDA4AF; border: 1px solid #881337; text-decoration: line-through; }}
  .mono {{ font-family: monospace; color: #BAE6FD; }}
  .dist-item {{ font-size: 12px; padding: 5px 0; border-bottom: 1px solid #1E293B; }}
  .muted {{ color: #94A3B8; font-size: 12px; }}
</style>
</head>
<body>
  <div class="topbar">
    <div class="brand">Brightspan Industrial · <span>Agent Data Lineage Context Workbench</span></div>
    <div class="pill">36 Tables · 180 Columns · 12 KPIs · 100% Local CPU</div>
  </div>

  <form class="controls" method="get" action="/">
    <strong style="color:#94A3B8;font-size:13px;">BROKEN KPI INCIDENT:</strong>
    <select name="incident" onchange="this.form.submit()">{options_html}</select>
    <span class="pill" style="background:#3B1222;color:#FDA4AF;border-color:#F43F5E;">{html.escape(inc.bug_class)}</span>
  </form>

  <div class="kpi-strip">
    <div class="stat-card">
      <div class="stat-label">Broken Executive KPI</div>
      <div class="stat-val rose-txt">{html.escape(inc.broken_value)} <span style="font-size:15px;">({html.escape(inc.delta_label)})</span></div>
      <div class="stat-sub">Baseline: {html.escape(inc.baseline_value)} · {html.escape(inc.affected_kpi.split(".")[1])}</div>
    </div>
    <div class="stat-card">
      <div class="stat-label">Traced Root-Cause Column</div>
      <div class="stat-val emerald-txt" style="font-size:17px;margin-top:4px;">{html.escape(inc.root_column)}</div>
      <div class="stat-sub">Commit {html.escape(inc.commit_sha)} · {html.escape(inc.root_transform)}</div>
    </div>
    <div class="stat-card">
      <div class="stat-label">Agent Context Compression</div>
      <div class="stat-val amber-txt">{slice_tokens} <span style="font-size:14px;">tok (-{red_pct}%)</span></div>
      <div class="stat-sub">vs {full_tokens:,} tok full codebase · {BENCH["exp2_context_compression"]["p95_trace_latency_ms"]} ms p95</div>
    </div>
    <div class="stat-card">
      <div class="stat-label">Search Space Pruned</div>
      <div class="stat-val" style="color:#38BDF8;">{diag["pruned_pct"]}%</div>
      <div class="stat-sub">{diag["candidates_searched"]} ancestor cols vs 180 warehouse cols</div>
    </div>
  </div>

  <div class="dag-box">
    <div class="sec-title">Backward Column-Level Lineage DAG (L6 Broken KPI &rarr; L1 Source · Coral = Exact Root Cause)</div>
    {svg_dag}
  </div>

  <div class="grid-2">
    <div class="card">
      <div class="sec-title">Exact SQL Expression Diff &amp; Column Telemetry Context</div>
      <div style="font-size:13px;color:#F8FAFC;font-weight:700;">{html.escape(inc.title)}</div>
      <div class="muted" style="margin-top:4px;">Commit <code>{html.escape(inc.commit_sha)}</code>: {html.escape(inc.commit_msg)}</div>
      <pre>{html.escape(inc.sql_diff)}</pre>
      <div style="margin-top:10px;font-size:12.5px;"><strong class="amber-txt">Runtime Signal:</strong> <span class="mono">{html.escape(inc.telemetry_signal)}</span></div>
      <div style="margin-top:10px;">
        <div class="muted" style="margin-bottom:4px;">Distractor Commits in Same Upstream Tables (Automatically Pruned):</div>
        {dist_rows}
      </div>
    </div>
    <div class="card">
      <div class="sec-title">Forward Blast-Radius Impact Analysis (Precision Guard)</div>
      <div style="font-size:13px;margin-bottom:8px;">
        Changing <span class="mono">{html.escape(inc.root_column)}</span> impacts <strong class="emerald-txt">{len(col_impact)} KPI(s)</strong> (100% precision) instead of <strong class="rose-txt">{len(tbl_impact)} KPIs</strong> under naive table-level lineage:
      </div>
      <div class="muted" style="margin-bottom:4px;">Truly Impacted KPIs (Column-Level Forward Lineage):</div>
      <div style="margin-bottom:12px;">{col_badges}</div>
      <div class="muted" style="margin-bottom:4px;">False-Positive KPI Alerts Avoided ({len(false_alarms)} pruned):</div>
      <div>{fp_badges}</div>
    </div>
  </div>
</body>
</html>"""
    return HTMLResponse(page)


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8611, log_level="warning")
