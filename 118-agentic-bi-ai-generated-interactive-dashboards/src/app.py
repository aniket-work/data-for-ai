"""
FastAPI Agentic BI Studio & Live Dashboard Workbench (Port 8620)
Fictional Enterprise: Crestline Commerce (DuckDB + SQLite Persistent Registry)
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from agentic_bi import (
    REGISTRY_PATH,
    SEMANTIC_METRICS,
    WAREHOUSE_PATH,
    DashboardRegistry,
    build_warehouse,
    compile_dashboard_spec,
    execute_dashboard_spec,
    ingest_refresh_month,
)

app = FastAPI(title="Crestline Agentic BI Studio", version="1.0.0")
registry = DashboardRegistry(REGISTRY_PATH)


def _ensure_ready() -> None:
    if not WAREHOUSE_PATH.exists():
        build_warehouse(WAREHOUSE_PATH, seed=42)
    if not registry.list_dashboards():
        for q, role in [
            ("Show net revenue by region with monthly trend", "CFO"),
            ("Build a gross margin dashboard by product category", "VP Finance"),
            ("Track active ARR by plan tier with monthly trend", "CEO"),
            ("Monitor support SLA compliance by ticket priority", "VP Support"),
        ]:
            sp = compile_dashboard_spec(q, owner_role=role)
            registry.save_dashboard(sp, "v1: Initial executive dashboard")


class CompileRequest(BaseModel):
    question: str
    owner_role: str = "VP Analytics"
    save: bool = True


@app.get("/api/dashboards")
def api_list_dashboards() -> dict[str, Any]:
    _ensure_ready()
    return {"dashboards": registry.list_dashboards(), "metrics_count": len(SEMANTIC_METRICS)}


@app.post("/api/compile")
def api_compile(req: CompileRequest) -> dict[str, Any]:
    _ensure_ready()
    spec = compile_dashboard_spec(req.question, owner_role=req.owner_role)
    saved = None
    if req.save:
        saved = registry.save_dashboard(spec, change_note="Compiled via Agentic BI Studio")
    result = execute_dashboard_spec(spec, db_path=WAREHOUSE_PATH)
    loaded = registry.get_dashboard(spec["slug"]) if req.save else None
    return {"saved": saved, "registry_entry": loaded, "spec": spec, "execution": result}


@app.get("/api/dashboard/{slug}")
def api_get_dashboard(
    slug: str,
    version: int | None = None,
    region: str | None = None,
    country: str | None = None,
    category: str | None = None,
    sub_category: str | None = None,
    segment: str | None = None,
    industry: str | None = None,
    plan_tier: str | None = None,
    priority: str | None = None,
    ticket_category: str | None = None,
) -> dict[str, Any]:
    _ensure_ready()
    entry = registry.get_dashboard(slug, version=version)
    if not entry:
        raise HTTPException(status_code=404, detail="Dashboard not found")
    drill_filters = {
        k: v
        for k, v in {
            "region": region,
            "country": country,
            "category": category,
            "sub_category": sub_category,
            "segment": segment,
            "industry": industry,
            "plan_tier": plan_tier,
            "priority": priority,
            "ticket_category": ticket_category,
        }.items()
        if v
    }
    execution = execute_dashboard_spec(entry["spec"], drill_filters=drill_filters, db_path=WAREHOUSE_PATH)
    return {"registry_entry": entry, "spec": entry["spec"], "execution": execution}


@app.post("/api/refresh_warehouse")
def api_refresh_warehouse() -> dict[str, Any]:
    counts = ingest_refresh_month(WAREHOUSE_PATH, seed=2027)
    return {"status": "refreshed", "counts": counts}


HTML_PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Crestline Commerce · Agentic BI Studio</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: #0B1120; color: #F8FAFC; min-height: 100vh;
  }
  .topbar {
    display: flex; align-items: center; justify-content: space-between;
    padding: 14px 24px; background: #0F172A; border-bottom: 1px solid #1E293B;
  }
  .brand { display: flex; align-items: center; gap: 12px; }
  .badge {
    background: rgba(56, 189, 248, 0.14); color: #38BDF8; border: 1px solid #38BDF8;
    padding: 4px 10px; border-radius: 999px; font-size: 12px; font-weight: 700;
  }
  .badge-green {
    background: rgba(16, 185, 129, 0.14); color: #10B981; border: 1px solid #10B981;
  }
  .badge-amber {
    background: rgba(245, 158, 11, 0.14); color: #F59E0B; border: 1px solid #F59E0B;
  }
  .layout { display: grid; grid-template-columns: 270px 1fr 330px; min-height: calc(100vh - 58px); }
  .sidebar { background: #0F172A; border-right: 1px solid #1E293B; padding: 16px; overflow-y: auto; }
  .drawer { background: #0F172A; border-left: 1px solid #1E293B; padding: 16px; overflow-y: auto; }
  .main { padding: 18px 22px; overflow-y: auto; }
  h2 { font-size: 12px; text-transform: uppercase; letter-spacing: 0.06em; color: #94A3B8; margin-bottom: 10px; }
  .dash-item {
    padding: 10px 12px; border-radius: 10px; background: #111827; border: 1px solid #1E293B;
    margin-bottom: 8px; cursor: pointer; transition: all 0.15s;
  }
  .dash-item:hover, .dash-item.active { border-color: #38BDF8; background: #162238; }
  .dash-title { font-size: 13px; font-weight: 600; color: #F8FAFC; margin-bottom: 4px; }
  .dash-meta { font-size: 11px; color: #94A3B8; display: flex; justify-content: space-between; }
  .ask-bar {
    display: flex; gap: 10px; margin-bottom: 16px; background: #111827; padding: 10px 12px;
    border-radius: 12px; border: 1px solid #334155;
  }
  .ask-bar input {
    flex: 1; background: transparent; border: none; color: #F8FAFC; font-size: 14px; outline: none;
  }
  .btn {
    background: #38BDF8; color: #0B1120; border: none; padding: 8px 16px; border-radius: 8px;
    font-weight: 700; font-size: 13px; cursor: pointer;
  }
  .breadcrumbs {
    display: flex; align-items: center; gap: 8px; margin-bottom: 14px; flex-wrap: wrap;
  }
  .crumb {
    padding: 5px 12px; border-radius: 999px; background: #1E293B; color: #38BDF8;
    font-size: 12px; font-weight: 600; cursor: pointer; border: 1px solid #334155;
  }
  .crumb.current { background: rgba(16, 185, 129, 0.18); color: #10B981; border-color: #10B981; }
  .kpi-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; margin-bottom: 16px; }
  .kpi-card {
    background: #111827; border: 1px solid #1E293B; border-radius: 12px; padding: 14px 16px;
  }
  .kpi-label { font-size: 12px; color: #94A3B8; margin-bottom: 6px; font-weight: 600; }
  .kpi-val { font-size: 26px; font-weight: 800; color: #F8FAFC; }
  .kpi-sub { font-size: 11px; color: #10B981; margin-top: 4px; }
  .panels-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
  .panel {
    background: #111827; border: 1px solid #1E293B; border-radius: 12px; padding: 16px;
  }
  .panel-hdr { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
  .panel-title { font-size: 14px; font-weight: 700; color: #F8FAFC; }
  .hint { font-size: 11px; color: #38BDF8; }
  .bar-row {
    display: grid; grid-template-columns: 130px 1fr 90px; align-items: center; gap: 10px;
    padding: 7px 8px; border-radius: 8px; cursor: pointer; margin-bottom: 5px;
  }
  .bar-row:hover { background: #162238; }
  .bar-track { height: 18px; background: #1E293B; border-radius: 6px; overflow: hidden; }
  .bar-fill { height: 100%; background: linear-gradient(90deg, #38BDF8, #10B981); border-radius: 6px; }
  .bar-val { text-align: right; font-size: 12px; font-weight: 700; color: #E2E8F0; }
  .bar-lbl { font-size: 12px; color: #CBD5E1; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  table { width: 100%; border-collapse: collapse; font-size: 12px; }
  th, td { text-align: left; padding: 7px 8px; border-bottom: 1px solid #1E293B; }
  th { color: #94A3B8; font-weight: 600; }
  pre {
    background: #0B1120; border: 1px solid #1E293B; border-radius: 10px; padding: 10px;
    font-size: 11px; color: #CBD5E1; overflow-x: auto; max-height: 410px; line-height: 1.45;
  }
  .ver-row {
    padding: 8px 10px; border-radius: 8px; background: #111827; border: 1px solid #1E293B;
    margin-bottom: 8px; font-size: 11px;
  }
  .ver-row strong { color: #F59E0B; }
</style>
</head>
<body>
  <div class="topbar">
    <div class="brand">
      <strong style="font-size:17px;">Crestline Commerce · Agentic BI Studio</strong>
      <span class="badge">Semantic Layer v1.0 (12 KPIs)</span>
      <span class="badge badge-green" id="wh-badge">DuckDB: 110,000 rows</span>
      <span class="badge badge-amber" id="lat-badge">Latency: -- ms</span>
    </div>
    <div style="display:flex;gap:8px;align-items:center;">
      <span style="font-size:12px;color:#94A3B8;">SQLite Persistent Registry</span>
    </div>
  </div>

  <div class="layout">
    <aside class="sidebar">
      <h2>Saved Dashboards (SQLite)</h2>
      <div id="dash-list"></div>
    </aside>

    <main class="main">
      <div class="ask-bar">
        <input id="q-input" value="Show net revenue by region with monthly trend" placeholder="Ask an executive question to compile a live persistent dashboard..." />
        <button class="btn" onclick="compileQuestion()">Compile &amp; Save</button>
      </div>

      <div class="breadcrumbs" id="breadcrumbs"></div>
      <div class="kpi-grid" id="kpi-grid"></div>
      <div class="panels-grid" id="panels-grid"></div>
    </main>

    <aside class="drawer">
      <h2>Declarative Spec &amp; Version History</h2>
      <div id="ver-list"></div>
      <h2 style="margin-top:12px;">Validated JSON Spec</h2>
      <pre id="spec-json"></pre>
    </aside>
  </div>

<script>
let currentSlug = null;
let currentFilters = {};

function fmtVal(val, fmt) {
  if (fmt === "currency") {
    if (val >= 1e6) return "$" + (val / 1e6).toFixed(2) + "M";
    if (val >= 1e3) return "$" + (val / 1e3).toFixed(1) + "K";
    return "$" + val.toFixed(2);
  }
  if (fmt === "percent") return val.toFixed(2) + "%";
  if (fmt === "hours") return val.toFixed(2) + " hrs";
  return Math.round(val).toLocaleString();
}

function renderLineSVG(rows, fmt) {
  if (!rows.length) return "<p style='color:#94A3B8'>No data</p>";
  const W = 430, H = 225, padL = 56, padR = 16, padT = 18, padB = 34;
  const vals = rows.map(r => r.value);
  const minV = Math.min(...vals) * 0.92;
  const maxV = Math.max(...vals) * 1.04 || 1;
  const pts = rows.map((r, i) => {
    const x = padL + (i / Math.max(1, rows.length - 1)) * (W - padL - padR);
    const y = H - padB - ((r.value - minV) / Math.max(1e-6, maxV - minV)) * (H - padT - padB);
    return { x, y, dim: r.dim, value: r.value };
  });
  const pathD = pts.map((p, i) => (i === 0 ? "M" : "L") + p.x.toFixed(1) + "," + p.y.toFixed(1)).join(" ");
  const areaD = pathD + " L" + pts[pts.length - 1].x.toFixed(1) + "," + (H - padB) + " L" + pts[0].x.toFixed(1) + "," + (H - padB) + " Z";
  let svg = '<svg viewBox="0 0 ' + W + ' ' + H + '" style="width:100%;height:225px;">';
  svg += '<defs><linearGradient id="lg" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#38BDF8" stop-opacity="0.35"/><stop offset="100%" stop-color="#38BDF8" stop-opacity="0.02"/></linearGradient></defs>';
  for (let g = 0; g <= 3; g++) {
    const gy = padT + (g / 3) * (H - padT - padB);
    const gv = maxV - (g / 3) * (maxV - minV);
    svg += '<line x1="' + padL + '" y1="' + gy + '" x2="' + (W - padR) + '" y2="' + gy + '" stroke="#1E293B" stroke-dasharray="3,3"/>';
    svg += '<text x="' + (padL - 6) + '" y="' + (gy + 4) + '" text-anchor="end" fill="#94A3B8" font-size="10">' + fmtVal(gv, fmt) + '</text>';
  }
  svg += '<path d="' + areaD + '" fill="url(#lg)"/>';
  svg += '<path d="' + pathD + '" fill="none" stroke="#38BDF8" stroke-width="2.6"/>';
  pts.forEach((p, idx) => {
    svg += '<circle cx="' + p.x.toFixed(1) + '" cy="' + p.y.toFixed(1) + '" r="3.5" fill="#10B981" stroke="#0B1120" stroke-width="1.2"/>';
    if (idx === 0 || idx === Math.floor(pts.length / 2) || idx === pts.length - 1) {
      svg += '<text x="' + p.x.toFixed(1) + '" y="' + (H - 10) + '" text-anchor="middle" fill="#94A3B8" font-size="10">' + p.dim + '</text>';
    }
  });
  svg += "</svg>";
  return svg;
}

function renderDashboard(data) {
  const ex = data.execution;
  const entry = data.registry_entry;
  currentSlug = ex.slug;
  document.getElementById("q-input").value = ex.question;
  document.getElementById("wh-badge").textContent = "DuckDB: " + ex.warehouse_rows.toLocaleString() + " rows";
  document.getElementById("lat-badge").textContent = "Latency: " + ex.latency_ms.toFixed(1) + " ms";

  const bc = document.getElementById("breadcrumbs");
  bc.innerHTML = '<span style="font-size:12px;color:#94A3B8;font-weight:600;">Drill Path:</span>' +
    ex.breadcrumbs.map((b, i) => {
      const label = i === 0 ? "All (" + ex.drill_hierarchy + ")" : b.level + ": " + b.value;
      const cls = i === ex.breadcrumbs.length - 1 ? "crumb current" : "crumb";
      return '<span class="' + cls + '" onclick="resetToCrumb(' + i + ')">' + label + '</span>' +
        (i < ex.breadcrumbs.length - 1 ? '<span style="color:#64748B;">&rsaquo;</span>' : "");
    }).join("") +
    '<span style="margin-left:auto;font-size:12px;color:#10B981;font-weight:600;">Active Level: ' + ex.active_level + '</span>';

  const kpiPanel = ex.panels[0];
  document.getElementById("kpi-grid").innerHTML = kpiPanel.kpis.map(k =>
    '<div class="kpi-card">' +
      '<div class="kpi-label">' + k.label + '</div>' +
      '<div class="kpi-val">' + fmtVal(k.value, k.format) + '</div>' +
      '<div class="kpi-sub">Governed Metric · ' + k.metric_id + '</div>' +
    '</div>'
  ).join("");

  const trendP = ex.panels[1];
  const drillP = ex.panels[2];
  let drillBody = "";
  if (drillP.chart_type === "table") {
    drillBody = '<table><thead><tr><th>' + drillP.dimension_label + '</th><th style="text-align:right;">Value</th></tr></thead><tbody>' +
      drillP.rows.slice(0, 8).map(r => '<tr><td>' + r.dim + '</td><td style="text-align:right;font-weight:700;color:#38BDF8;">' + fmtVal(r.value, drillP.format) + '</td></tr>').join("") +
      '</tbody></table>';
  } else {
    const maxV = Math.max(...drillP.rows.map(r => r.value), 1);
    drillBody = drillP.rows.map(r => {
      const pct = Math.max(4, (r.value / maxV) * 100);
      const clickAttr = drillP.can_drill ? 'data-dim="' + drillP.dimension + '" data-val="' + r.dim.replace(/"/g, "&quot;") + '" onclick="drillFromEl(this)"' : "";
      return '<div class="bar-row" ' + clickAttr + '>' +
        '<div class="bar-lbl">' + r.dim + '</div>' +
        '<div class="bar-track"><div class="bar-fill" style="width:' + pct.toFixed(1) + '%"></div></div>' +
        '<div class="bar-val">' + fmtVal(r.value, drillP.format) + '</div>' +
      '</div>';
    }).join("");
  }

  document.getElementById("panels-grid").innerHTML =
    '<div class="panel">' +
      '<div class="panel-hdr"><div class="panel-title">' + trendP.title + '</div><span class="hint">Temporal Line · Live DuckDB</span></div>' +
      renderLineSVG(trendP.rows, trendP.format) +
    '</div>' +
    '<div class="panel">' +
      '<div class="panel-hdr"><div class="panel-title">' + drillP.title + '</div><span class="hint">' +
        (drillP.can_drill ? "Click bar -> " + drillP.next_level_label : "Leaf Account Detail") +
      '</span></div>' +
      drillBody +
    '</div>';

  if (entry) {
    document.getElementById("ver-list").innerHTML = entry.versions.map(v =>
      '<div class="ver-row"><div><strong>v' + v.version + '</strong> · SHA ' + v.spec_sha256.slice(0, 12) + '</div>' +
      '<div style="color:#94A3B8;margin-top:2px;">' + v.change_note + '</div></div>'
    ).join("");
  }
  document.getElementById("spec-json").textContent = JSON.stringify(data.spec, null, 2);
}

async function loadList(selectSlug) {
  const r = await fetch("/api/dashboards");
  const d = await r.json();
  const listEl = document.getElementById("dash-list");
  listEl.innerHTML = d.dashboards.slice(0, 9).map(item =>
    '<div class="dash-item ' + (item.slug === (selectSlug || currentSlug) ? "active" : "") + '" data-slug="' + item.slug + '" onclick="openDashboard(this.getAttribute(&quot;data-slug&quot;))">' +
      '<div class="dash-title">' + item.title + '</div>' +
      '<div class="dash-meta"><span>' + item.owner_role + '</span><span style="color:#F59E0B;">v' + item.current_version + '</span></div>' +
    '</div>'
  ).join("");
  if (selectSlug) await openDashboard(selectSlug);
  else if (!currentSlug && d.dashboards.length) await openDashboard(d.dashboards[0].slug);
}

async function openDashboard(slug, filters) {
  currentFilters = filters || {};
  const qs = new URLSearchParams(currentFilters).toString();
  const r = await fetch("/api/dashboard/" + slug + (qs ? "?" + qs : ""));
  const data = await r.json();
  renderDashboard(data);
}

function drillFromEl(el) { drillInto(el.getAttribute("data-dim"), el.getAttribute("data-val")); }
async function drillInto(dim, val) {
  const next = Object.assign({}, currentFilters);
  next[dim] = val;
  await openDashboard(currentSlug, next);
}

async function resetToCrumb(idx) {
  if (idx === 0) {
    await openDashboard(currentSlug, {});
  } else {
    const keys = Object.keys(currentFilters).slice(0, idx);
    const next = {};
    keys.forEach(k => { next[k] = currentFilters[k]; });
    await openDashboard(currentSlug, next);
  }
}

async function compileQuestion() {
  const q = document.getElementById("q-input").value.trim();
  if (!q) return;
  const r = await fetch("/api/compile", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question: q, owner_role: "Executive", save: true })
  });
  const data = await r.json();
  renderDashboard(data);
  await loadList(data.execution.slug);
}

window.addEventListener("DOMContentLoaded", () => {
  if (window.__INITIAL_LIST__ && window.__INITIAL_DASH__) {
    const listEl = document.getElementById("dash-list");
    const activeSlug = window.__INITIAL_DASH__.execution.slug;
    listEl.innerHTML = window.__INITIAL_LIST__.slice(0, 9).map(item =>
      '<div class="dash-item ' + (item.slug === activeSlug ? "active" : "") + '" data-slug="' + item.slug + '" onclick="openDashboard(this.getAttribute(&quot;data-slug&quot;))">' +
        '<div class="dash-title">' + item.title + '</div>' +
        '<div class="dash-meta"><span>' + item.owner_role + '</span><span style="color:#F59E0B;">v' + item.current_version + '</span></div>' +
      '</div>'
    ).join("");
    currentFilters = window.__INITIAL_FILTERS__ || {};
    renderDashboard(window.__INITIAL_DASH__);
    return;
  }
  const params = new URLSearchParams(window.location.search);
  const slug = params.get("slug");
  const initFilters = {};
  for (const k of ["region", "country", "category", "sub_category", "segment", "industry", "plan_tier", "priority"]) {
    if (params.get(k)) initFilters[k] = params.get(k);
  }
  if (slug) {
    loadList(null).then(() => openDashboard(slug, initFilters));
  } else {
    loadList(null);
  }
});
</script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
def index(request: Request) -> HTMLResponse:
    _ensure_ready()
    dashboards = registry.list_dashboards()
    slug = request.query_params.get("slug") or (dashboards[0]["slug"] if dashboards else None)
    drill_filters = {
        k: request.query_params[k]
        for k in ("region", "country", "category", "sub_category", "segment", "industry", "plan_tier", "priority", "ticket_category")
        if k in request.query_params and request.query_params[k]
    }
    init_dash = None
    if slug:
        entry = registry.get_dashboard(slug)
        if entry:
            ex = execute_dashboard_spec(entry["spec"], drill_filters=drill_filters, db_path=WAREHOUSE_PATH)
            init_dash = {"registry_entry": entry, "spec": entry["spec"], "execution": ex}
    inject = (
        "<script>window.__INITIAL_LIST__ = " + json.dumps(dashboards) + ";"
        "window.__INITIAL_DASH__ = " + json.dumps(init_dash) + ";"
        "window.__INITIAL_FILTERS__ = " + json.dumps(drill_filters) + ";</script>"
    )
    return HTMLResponse(HTML_PAGE.replace("<script>", inject + "\n<script>", 1))


if __name__ == "__main__":
    import uvicorn
    _ensure_ready()
    uvicorn.run(app, host="127.0.0.1", port=8620)
