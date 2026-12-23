"""Lesson 85 Interactive FastAPI AISQL Operator & Cost Lab (port 8587)."""
from __future__ import annotations

import json
import time
from pathlib import Path
import duckdb
from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse, JSONResponse
from aisql_engine import LocalAISQLEngine
from warehouse_syntax import SYNTAX_REF

BASE = Path(__file__).resolve().parent.parent
DB_PATH = BASE / "data" / "cinderpeak_warehouse.duckdb"
BENCH = json.loads((BASE / "data" / "benchmark_results.json").read_text(encoding="utf-8"))

app = FastAPI(title="CinderPeak AISQL Operator & Cost Lab")
ENGINE = LocalAISQLEngine()

PRESET_QUERIES = {
    "opt_pushdown": {
        "label": "Optimized: WHERE Pushdown -> AI_FILTER",
        "sql": (
            "WITH urgent_open AS (\n"
            "    SELECT ticket_id, site_name, priority, status, ticket_text\n"
            "    FROM service_tickets\n"
            "    WHERE status IN ('OPEN', 'ESCALATED')\n"
            "      AND priority IN ('P1', 'P2')\n"
            "      AND created_at >= TIMESTAMP '2026-11-22 00:00:00'\n"
            ")\n"
            "SELECT ticket_id, site_name, priority, status,\n"
            "       AI_REDACT(ticket_text) AS safe_preview\n"
            "FROM urgent_open\n"
            "WHERE AI_FILTER(ticket_text, 'is this a refrigerant leak') = TRUE\n"
            "LIMIT 7;"
        ),
    },
    "cascade_classify": {
        "label": "Model Cascade: Small -> Large",
        "sql": (
            "WITH first_pass AS (\n"
            "    SELECT ticket_id, site_name, ticket_text,\n"
            "           AI_CLASSIFY_CONF(ticket_text, 'refrigerant_leak,compressor_failure,sensor_calibration,preventive_pm,billing_dispute') AS cj\n"
            "    FROM service_tickets WHERE ticket_id <= 30\n"
            ")\n"
            "SELECT ticket_id, site_name,\n"
            "       json_extract_string(cj, '$.label') AS small_label,\n"
            "       ROUND(CAST(json_extract(cj, '$.margin') AS DOUBLE), 4) AS margin,\n"
            "       CASE WHEN CAST(json_extract(cj, '$.margin') AS DOUBLE) < 0.045\n"
            "            THEN AI_CLASSIFY(ticket_text, 'refrigerant_leak,compressor_failure,sensor_calibration,preventive_pm,billing_dispute')\n"
            "            ELSE json_extract_string(cj, '$.label') END AS final_label\n"
            "FROM first_pass LIMIT 8;"
        ),
    },
    "blocked_join": {
        "label": "Vector Top-2 Blocking + AI_JOIN",
        "sql": (
            "WITH sample_t AS (\n"
            "    SELECT ticket_id, site_name, ticket_text FROM service_tickets WHERE ticket_id <= 10\n"
            "),\n"
            "ranked AS (\n"
            "    SELECT t.ticket_id, t.site_name, t.ticket_text, p.part_sku, p.part_name,\n"
            "           p.part_name || ': ' || p.description AS part_text,\n"
            "           ROW_NUMBER() OVER (PARTITION BY t.ticket_id ORDER BY AI_SIMILARITY(t.ticket_text, p.part_name || ': ' || p.description) DESC) AS rk\n"
            "    FROM sample_t t CROSS JOIN parts_catalog p\n"
            ")\n"
            "SELECT ticket_id, site_name, part_sku, part_name FROM ranked\n"
            "WHERE rk <= 2 AND AI_JOIN(ticket_text, part_text, 'ticket needs this part') LIMIT 8;"
        ),
    },
}

def run_sql(sql: str) -> dict:
    con = duckdb.connect(":memory:")
    con.execute(f"ATTACH '{DB_PATH}' AS wh (READ_ONLY); USE wh;")
    ENGINE.register(con)
    ENGINE.telemetry.reset()
    t0 = time.perf_counter()
    cur = con.execute(sql)
    cols = [d[0] for d in cur.description]
    rows = cur.fetchall()
    wall_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    snap = ENGINE.telemetry.snapshot()
    con.close()
    return {"columns": cols, "rows": [[str(v)[:130] for v in r] for r in rows[:10]], "row_count": len(rows), "wall_ms": wall_ms, "telemetry": snap}

@app.get("/api/run")
def api_run(preset: str = Query("opt_pushdown")):
    q = PRESET_QUERIES.get(preset, PRESET_QUERIES["opt_pushdown"])
    return JSONResponse({"preset": preset, "label": q["label"], "sql": q["sql"], **run_sql(q["sql"])})

@app.get("/", response_class=HTMLResponse)
def index(tab: str = Query("runner")):
    bench_js = json.dumps(BENCH)
    syntax_js = json.dumps(SYNTAX_REF)
    presets_js = json.dumps(PRESET_QUERIES)
    default_run = json.dumps(run_sql(PRESET_QUERIES["opt_pushdown"]["sql"]))
    con = duckdb.connect(str(DB_PATH), read_only=True)
    ENGINE.register(con)
    red_rows = con.execute("SELECT ticket_id, site_name, priority, ticket_text, AI_REDACT(ticket_text), AI_COMPLETE(AI_REDACT(ticket_text), 'large') FROM service_tickets WHERE has_pii = TRUE LIMIT 3").fetchall()
    con.close()
    redact_js = json.dumps([{"ticket_id": r[0], "site_name": r[1], "priority": r[2], "raw_text": r[3], "redacted_text": r[4], "ai_summary": r[5]} for r in red_rows])
    t_run = "active" if tab == "runner" else ""
    t_red = "active" if tab == "redact" else ""
    t_cst = "active" if tab == "cost" else ""
    h_run = "" if tab == "runner" else "hidden"
    h_red = "" if tab == "redact" else "hidden"
    h_cst = "" if tab == "cost" else "hidden"
    return HTMLResponse(f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"/><title>CinderPeak AISQL Operator & Cost Lab</title>
<style>
:root {{ --bg:#0B1120; --panel:#111A2E; --panel2:#16213B; --border:#1E293B; --text:#F8FAFC; --muted:#94A3B8; --emerald:#10B981; --amber:#F59E0B; --rose:#F43F5E; --sky:#38BDF8; }}
* {{ box-sizing:border-box; margin:0; padding:0; }}
body {{ font-family:DejaVu Sans,system-ui,sans-serif; background:var(--bg); color:var(--text); padding:20px 26px; }}
.topbar {{ display:flex; justify-content:space-between; align-items:center; border-bottom:2px solid var(--border); padding-bottom:14px; margin-bottom:18px; }}
.brand {{ display:flex; align-items:center; gap:14px; }}
.badge {{ background:var(--emerald); color:#0B1120; font-weight:800; padding:5px 12px; border-radius:999px; font-size:13px; }}
h1 {{ font-size:21px; }} .sub {{ color:var(--muted); font-size:12.5px; margin-top:2px; }}
.tabs {{ display:flex; gap:10px; }}
.tab {{ background:var(--panel); border:1px solid var(--border); color:var(--muted); padding:9px 15px; border-radius:10px; font-weight:700; font-size:13px; text-decoration:none; }}
.tab.active {{ background:#132A2E; border-color:var(--emerald); color:var(--emerald); }}
.kpis {{ display:grid; grid-template-columns:repeat(4,1fr); gap:14px; margin-bottom:18px; }}
.kpi {{ background:var(--panel); border:1px solid var(--border); border-radius:12px; padding:13px 16px; }}
.kpi .k {{ font-size:11.5px; color:var(--muted); text-transform:uppercase; }} .kpi .v {{ font-size:25px; font-weight:800; margin-top:4px; }} .kpi .s {{ font-size:12px; color:var(--muted); margin-top:2px; }}
.em {{ color:var(--emerald); }} .am {{ color:var(--amber); }} .ro {{ color:var(--rose); }} .sk {{ color:var(--sky); }}
.grid2 {{ display:grid; grid-template-columns:1.05fr 1fr; gap:16px; }}
.card {{ background:var(--panel); border:1px solid var(--border); border-radius:14px; padding:16px 18px; }}
.card h2 {{ font-size:15px; color:var(--sky); margin-bottom:10px; display:flex; justify-content:space-between; }}
pre {{ background:#070D19; border:1px solid var(--border); border-radius:10px; padding:12px 14px; font-family:DejaVu Sans Mono,monospace; font-size:12px; line-height:1.45; color:#E2E8F0; white-space:pre-wrap; }}
table {{ width:100%; border-collapse:collapse; font-size:12px; margin-top:6px; }}
th {{ text-align:left; padding:7px 9px; background:var(--panel2); color:var(--sky); border-bottom:1px solid var(--border); }}
td {{ padding:7px 9px; border-bottom:1px solid var(--border); color:#E2E8F0; vertical-align:top; }}
.pill-btn {{ background:var(--panel2); border:1px solid var(--border); color:var(--text); padding:6px 11px; border-radius:8px; font-size:12px; font-weight:700; cursor:pointer; margin-right:6px; }}
.pill-btn.sel {{ border-color:var(--emerald); color:var(--emerald); background:#0F2925; }}
.pii-box {{ border-radius:9px; padding:10px 13px; margin-bottom:8px; font-size:12.5px; line-height:1.48; }}
.pii-raw {{ background:#26121B; border:1px solid var(--rose); }} .pii-safe {{ background:#0E2621; border:1px solid var(--emerald); }} .pii-sum {{ background:#102136; border:1px solid var(--sky); }}
.hl-pii {{ background:rgba(244,63,94,0.34); color:#FDA4AF; padding:1px 4px; border-radius:4px; font-weight:700; }}
.hl-tok {{ background:rgba(16,185,129,0.28); color:#6EE7B7; padding:1px 5px; border-radius:4px; font-weight:700; }}
.bar-row {{ margin:11px 0; }} .bar-lbl {{ display:flex; justify-content:space-between; font-size:13px; margin-bottom:4px; }}
.bar-track {{ height:14px; background:#070D19; border-radius:7px; overflow:hidden; border:1px solid var(--border); }} .bar-fill {{ height:100%; border-radius:7px; }}
.hidden {{ display:none; }}
</style></head><body>
<div class="topbar"><div class="brand"><span class="badge">LESSON 85 · AISQL LAB</span><div><h1>CinderPeak Field Services — LLMs Inside SQL Workbench</h1><div class="sub">DuckDB 2.0.1 · Local CPU FastEmbed (BAAI/bge-small-en-v1.5) · 2,000 Tickets · 50 Parts</div></div></div>
<div class="tabs"><a class="tab {t_run}" href="/?tab=runner">1. Live AISQL Runner</a><a class="tab {t_red}" href="/?tab=redact">2. AI_REDACT Inspector</a><a class="tab {t_cst}" href="/?tab=cost">3. Cost Explosion & Syntax</a></div></div>
<div class="kpis">
<div class="kpi"><div class="k">Predicate Pushdown</div><div class="v em">-96.95%</div><div class="s">2,000 -> 61 LLM calls (F1 = 1.00)</div></div>
<div class="kpi"><div class="k">Blocked AI_JOIN</div><div class="v em">-96.00%</div><div class="s">10,000 -> 400 pairs (F1 0.800)</div></div>
<div class="kpi"><div class="k">Model Cascade</div><div class="v sk">99.6% Acc</div><div class="s">-75.2% cost vs Large (19.4% esc)</div></div>
<div class="kpi"><div class="k">AI_REDACT PII</div><div class="v am">100.0%</div><div class="s">117 -> 0 leaked rows (-2.18% tok)</div></div>
</div>
<div id="panel-runner" class="{h_run}"><div class="grid2">
<div class="card"><h2><span>Live DuckDB AISQL Query</span><span id="run-stats" class="em" style="font-size:12px"></span></h2><div style="margin-bottom:10px" id="preset-btns"></div><pre id="sql-code"></pre>
<div style="margin-top:12px;display:grid;grid-template-columns:repeat(3,1fr);gap:10px">
<div class="kpi" style="padding:10px 12px"><div class="k">LLM Calls</div><div class="v sk" style="font-size:20px" id="m-calls">-</div></div>
<div class="kpi" style="padding:10px 12px"><div class="k">Local CPU Wall</div><div class="v em" style="font-size:20px" id="m-wall">-</div></div>
<div class="kpi" style="padding:10px 12px"><div class="k">Est. Cloud USD</div><div class="v am" style="font-size:20px" id="m-usd">-</div></div>
</div></div>
<div class="card"><h2><span>Query Output Rows</span><span style="color:var(--muted);font-size:12px">Live DuckDB Execution</span></h2><div id="result-table"></div></div>
</div></div>
<div id="panel-redact" class="{h_red}"><div class="card"><h2><span>AI_REDACT(ticket_text) Before AI_COMPLETE — Synthetic PII Scrubbing</span><span class="em">0 / 117 PII Rows Leaked</span></h2><div id="redact-list"></div></div></div>
<div id="panel-cost" class="{h_cst}"><div class="grid2">
<div class="card"><h2><span>Cost Explosion Simulator (1k -> 1M Rows)</span><span class="am" id="scale-lbl">100,000 rows</span></h2>
<div style="margin-bottom:12px"><input type="range" id="scale-slider" min="0" max="2" step="1" value="1" style="width:100%;accent-color:#10B981"/><div style="display:flex;justify-content:space-between;font-size:12px;color:var(--muted);margin-top:4px"><span>1,000 rows</span><span>100,000 rows</span><span>1,000,000 rows</span></div></div><div id="cost-bars"></div></div>
<div class="card"><h2><span>Cloud Warehouse Syntax Switcher</span><span class="sk" id="wh-name">Snowflake Cortex AISQL</span></h2><div style="margin-bottom:10px" id="wh-btns"></div><pre id="wh-sql"></pre><div id="wh-note" style="margin-top:10px;font-size:12.5px;color:var(--amber)"></div></div>
</div></div>
<script>
const BENCH = {bench_js};
const SYNTAX = {syntax_js};
const PRESETS = {presets_js};
const DEFAULT_RUN = {default_run};
const REDACT_SAMPLES = {redact_js};
function renderRun(d) {{
  document.getElementById("sql-code").textContent = d.sql || PRESETS.opt_pushdown.sql;
  document.getElementById("m-calls").textContent = d.telemetry.total_llm_calls;
  document.getElementById("m-wall").textContent = d.wall_ms + " ms";
  document.getElementById("m-usd").textContent = "$" + d.telemetry.estimated_usd.toFixed(5);
  document.getElementById("run-stats").textContent = d.row_count + " rows returned";
  let tbl = "<table><thead><tr>" + d.columns.map(c => "<th>" + c + "</th>").join("") + "</tr></thead><tbody>";
  for (const r of d.rows) {{ tbl += "<tr>" + r.map(v => "<td>" + v.replace(/</g, "&lt;") + "</td>").join("") + "</tr>"; }}
  tbl += "</tbody></table>";
  document.getElementById("result-table").innerHTML = tbl;
}}
const pBtns = document.getElementById("preset-btns");
Object.entries(PRESETS).forEach(([k, v], i) => {{
  const b = document.createElement("button"); b.className = "pill-btn" + (i === 0 ? " sel" : ""); b.textContent = v.label;
  b.onclick = async () => {{ document.querySelectorAll("#preset-btns .pill-btn").forEach(x => x.classList.remove("sel")); b.classList.add("sel"); const resp = await fetch("/api/run?preset=" + k); renderRun(await resp.json()); }};
  pBtns.appendChild(b);
}});
renderRun(DEFAULT_RUN);
const rList = document.getElementById("redact-list");
REDACT_SAMPLES.forEach(s => {{
  const rawHl = s.raw_text.replace(/([A-Za-z0-9._%+-]+@example\\.invalid)/g, '<span class="hl-pii">$1</span>').replace(/(555-01\\d\\d)/g, '<span class="hl-pii">$1</span>').replace(/(ACCT-\\d+|TECH-\\d+)/g, '<span class="hl-pii">$1</span>');
  const safeHl = s.redacted_text.replace(/(\\[EMAIL\\]|\\[PHONE\\]|\\[ACCOUNT_ID\\]|\\[TECH_ID\\])/g, '<span class="hl-tok">$1</span>');
  rList.innerHTML += '<div style="margin-bottom:13px;border-bottom:1px solid var(--border);padding-bottom:10px"><div style="font-size:12.5px;color:var(--sky);font-weight:700;margin-bottom:5px">Ticket #' + s.ticket_id + ' · ' + s.site_name + ' · ' + s.priority + '</div><div class="pii-box pii-raw"><strong class="ro">BEFORE (Raw Column):</strong> ' + rawHl + '</div><div class="pii-box pii-safe"><strong class="em">AFTER AI_REDACT():</strong> ' + safeHl + '</div><div class="pii-box pii-sum"><strong class="sk">AI_COMPLETE(AI_REDACT()):</strong> ' + s.ai_summary + '</div></div>';
}});
function renderScale(idx) {{
  const row = BENCH.cost_scaling[idx];
  document.getElementById("scale-lbl").textContent = row.rows.toLocaleString() + " rows";
  const items = [["Pure SQL Baseline", row.pure_sql_usd, "#94A3B8"], ["Optimized WHERE + AI_FILTER", row.optimized_pushdown_usd, "#10B981"], ["Model Cascade (Small -> Large)", row.cascade_classify_usd, "#38BDF8"], ["Naive AI_FILTER (No Pushdown)", row.naive_ai_filter_usd, "#A78BFA"], ["Blocked AI_JOIN (Top-2)", row.blocked_ai_join_usd, "#F59E0B"], ["Naive Cartesian AI_JOIN (50 parts)", row.naive_cartesian_ai_join_usd, "#F43F5E"]];
  const maxLog = Math.log10(Math.max(1, row.naive_cartesian_ai_join_usd) * 1000);
  document.getElementById("cost-bars").innerHTML = items.map(([lbl, val, col]) => {{
    const pct = Math.max(4, Math.min(100, (Math.log10(Math.max(0.001, val) * 1000) / maxLog) * 100));
    const fmt = val >= 1 ? "$" + val.toLocaleString(undefined, {{minimumFractionDigits:2, maximumFractionDigits:2}}) : "$" + val.toFixed(3);
    return '<div class="bar-row"><div class="bar-lbl"><span>' + lbl + '</span><strong style="color:' + col + '">' + fmt + '</strong></div><div class="bar-track"><div class="bar-fill" style="width:' + pct + '%;background:' + col + '"></div></div></div>';
  }}).join("");
}}
document.getElementById("scale-slider").oninput = e => renderScale(Number(e.target.value));
renderScale(1);
const whBtns = document.getElementById("wh-btns");
function selectWh(key) {{
  const obj = SYNTAX[key];
  document.getElementById("wh-name").textContent = obj.name;
  document.getElementById("wh-sql").textContent = obj.sql;
  document.getElementById("wh-note").textContent = "Billing: " + obj.pricing_note;
  document.querySelectorAll("#wh-btns .pill-btn").forEach(x => x.classList.toggle("sel", x.dataset.k === key));
}}
Object.entries(SYNTAX).forEach(([k, v]) => {{
  const b = document.createElement("button"); b.className = "pill-btn"; b.dataset.k = k; b.textContent = v.name.split(" ")[0];
  b.onclick = () => selectWh(k); whBtns.appendChild(b);
}});
selectWh("snowflake");
</script></body></html>""")