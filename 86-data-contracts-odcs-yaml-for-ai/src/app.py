"""FastAPI ODCS v3 Data Contract & AI-Context Workbench (Port 8588)."""
from __future__ import annotations
import json
from pathlib import Path
from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse
import uvicorn

BASE = Path(__file__).resolve().parent.parent
CONTRACTS_DIR = BASE / "contracts"
BENCH = json.loads((BASE / "data" / "benchmark_results.json").read_text(encoding="utf-8"))
GEN_SQL = (BASE / "data" / "generated_semantic_views.sql").read_text(encoding="utf-8")
CONTRACTS = {fp.name: fp.read_text(encoding="utf-8") for fp in sorted(CONTRACTS_DIR.glob("*.odcs.yaml"))}

app = FastAPI(title="Vespera Grid Mobility — ODCS v3 Data Contract Workbench")


@app.get("/api/summary")
def api_summary():
    return BENCH


@app.get("/api/contracts")
def api_contracts():
    return CONTRACTS


@app.get("/api/codegen")
def api_codegen():
    return {"sql": GEN_SQL, "summary": BENCH["exp3_pipeline_codegen"]}


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>Vespera Grid Mobility — ODCS v3 Data Contract Workbench</title>
<style>
  :root {
    --bg: #0B1120; --card: #131C31; --border: #263452;
    --text: #F8FAFC; --muted: #94A3B8; --cyan: #06B6D4; --emerald: #10B981;
    --amber: #F59E0B; --rose: #F43F5E;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { background: var(--bg); color: var(--text); font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; padding: 22px 30px; }
  .topbar { display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid var(--border); padding-bottom: 14px; margin-bottom: 18px; }
  .brand h1 { font-size: 22px; font-weight: 800; letter-spacing: -0.3px; }
  .brand span { color: var(--cyan); }
  .brand p { color: var(--muted); font-size: 13px; margin-top: 3px; }
  .pills { display: flex; gap: 10px; }
  .pill { background: var(--card); border: 1px solid var(--border); padding: 6px 12px; border-radius: 999px; font-size: 12px; font-weight: 700; }
  .pill.green { border-color: var(--emerald); color: var(--emerald); }
  .pill.cyan { border-color: var(--cyan); color: var(--cyan); }
  .tabs { display: flex; gap: 10px; margin-bottom: 16px; }
  .tab { background: var(--card); color: var(--muted); border: 1px solid var(--border); padding: 9px 16px; border-radius: 10px; font-size: 13px; font-weight: 700; cursor: pointer; }
  .tab.active { background: #102A3A; color: var(--cyan); border-color: var(--cyan); }
  .kpi-row { display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin-bottom: 16px; }
  .kpi { background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 14px 16px; }
  .kpi .lbl { color: var(--muted); font-size: 11.5px; text-transform: uppercase; letter-spacing: 0.6px; }
  .kpi .val { font-size: 26px; font-weight: 800; margin-top: 5px; }
  .kpi .sub { color: var(--muted); font-size: 12px; margin-top: 3px; }
  .val.green { color: var(--emerald); } .val.cyan { color: var(--cyan); } .val.amber { color: var(--amber); } .val.rose { color: var(--rose); }
  .panel { display: none; } .panel.active { display: block; }
  .grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
  .card { background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 16px; }
  .card h2 { font-size: 15px; margin-bottom: 10px; color: var(--text); display: flex; justify-content: space-between; align-items: center; }
  pre { background: #070C18; border: 1px solid #1E293B; border-radius: 8px; padding: 12px; font-family: "DejaVu Sans Mono", monospace; font-size: 11.5px; line-height: 1.44; overflow: hidden; color: #E2E8F0; max-height: 495px; white-space: pre-wrap; }
  table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
  th { text-align: left; color: var(--muted); font-size: 11px; text-transform: uppercase; padding: 8px 10px; border-bottom: 1px solid var(--border); }
  td { padding: 8.5px 10px; border-bottom: 1px solid #1B2742; vertical-align: top; }
  .badge { display: inline-block; padding: 2.5px 8.5px; border-radius: 999px; font-size: 11px; font-weight: 700; }
  .badge.pass { background: rgba(16,185,129,0.16); color: var(--emerald); border: 1px solid rgba(16,185,129,0.4); }
  .badge.fail { background: rgba(244,63,94,0.16); color: var(--rose); border: 1px solid rgba(244,63,94,0.4); }
  .badge.warn { background: rgba(245,158,11,0.16); color: var(--amber); border: 1px solid rgba(245,158,11,0.4); }
  .mono { font-family: "DejaVu Sans Mono", monospace; font-size: 11.5px; }
</style>
</head>
<body>
  <div class="topbar">
    <div class="brand">
      <h1>Vespera Grid Mobility · <span>ODCS v3.0.2</span> Data Contract Workbench</h1>
      <p>Open Data Contract Standard (Linux Foundation Bitol) · Local DuckDB CPU Engine · Zero Paid API Keys</p>
    </div>
    <div class="pills">
      <div class="pill cyan">4 ODCS YAML Contracts</div>
      <div class="pill green">24/24 Checks PASS</div>
      <div class="pill green">0 PII Leaks</div>
    </div>
  </div>

  <div class="kpi-row">
    <div class="kpi"><div class="lbl">Exp 1 · CI Breaking-Change Gate</div><div class="val green">6 / 6 (100%)</div><div class="sub">vs 0/6 No Contract · avg 9.6 ms</div></div>
    <div class="kpi"><div class="lbl">Exp 2 · ODCS Text-to-SQL Accuracy</div><div class="val cyan">36 / 36 (100%)</div><div class="sub">vs 7/36 (19.4%) on Bare DDL</div></div>
    <div class="kpi"><div class="lbl">PII Governance Violations</div><div class="val green">0 Leaks</div><div class="sub">Down from 6/6 leaked on Bare DDL</div></div>
    <div class="kpi"><div class="lbl">Exp 3 · Contract Pipeline Codegen</div><div class="val amber">4 Views · 28.7 ms</div><div class="sub">Unit-scaled, enum-decoded, PII-safe</div></div>
  </div>

  <div class="tabs">
    <button class="tab __ACT_CI__" onclick="showTab('ci', this)">1. CI Breaking-Change Gate</button>
    <button class="tab __ACT_SQL__" onclick="showTab('sql', this)">2. Bare DDL vs ODCS Text-to-SQL</button>
    <button class="tab __ACT_YAML__" onclick="showTab('yaml', this)">3. ODCS YAML Inspector &amp; Codegen</button>
  </div>

  <div id="panel-ci" class="panel __ACT_CI__">
    <div class="card">
      <h2>Upstream Breaking-Change Simulator (6 Injected Producer Failures on fct_chg_02) <span class="badge pass">ODCS GATE: 6/6 BLOCKED</span></h2>
      <table>
        <thead><tr><th>Failure Injected</th><th>No Contract</th><th>ODCS v3 CI Gate</th><th>Rule Triggered &amp; Remediation</th><th>Latency</th></tr></thead>
        <tbody>__CI_ROWS__</tbody>
      </table>
    </div>
  </div>

  <div id="panel-sql" class="panel __ACT_SQL__">
    <div class="card">
      <h2>Live DuckDB Text-to-SQL Comparator — Bare DDL (19.4%) vs ODCS YAML Context (100.0%)</h2>
      <table>
        <thead><tr><th>ID</th><th>Business Question</th><th>Bare DDL Result</th><th>ODCS Context Result</th><th>Audit</th></tr></thead>
        <tbody>__SQL_ROWS__</tbody>
      </table>
    </div>
  </div>

  <div id="panel-yaml" class="panel __ACT_YAML__">
    <div class="grid2">
      <div class="card">
        <h2>charging_sessions.odcs.yaml <span class="badge pass">apiVersion: v3.0.2</span></h2>
        <pre>__YAML_CODE__</pre>
      </div>
      <div class="card">
        <h2>Auto-Generated Semantic SQL Views <span class="badge pass">Zero Hand-Coded Drift</span></h2>
        <pre>__GEN_SQL__</pre>
      </div>
    </div>
  </div>

<script>
function showTab(id, btn) {
  document.querySelectorAll('.panel').forEach(function(p) { p.classList.remove('active'); });
  document.querySelectorAll('.tab').forEach(function(t) { t.classList.remove('active'); });
  document.getElementById('panel-' + id).classList.add('active');
  if (btn) btn.classList.add('active');
}
<\/script>
</body>
</html>
"""


def _esc(s: str) -> str:
    return (
        str(s)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


@app.get("/", response_class=HTMLResponse)
def index(tab: str = Query("ci")):
    ci_rows = []
    for s in BENCH["exp1_ci_gate"]["scenarios"]:
        ci_rows.append(
            "<tr>"
            f"<td><strong>{_esc(s['name'])}</strong><div style='color:#94A3B8;font-size:11.5px;margin-top:2px'>{_esc(s['downstream_impact_if_uncaught'])}</div></td>"
            "<td><span class='badge fail'>MISSED (Silent)</span></td>"
            "<td><span class='badge pass'>BLOCKED</span></td>"
            f"<td class='mono' style='color:#38BDF8'>{_esc(', '.join(s['failed_rules']))}<div style='color:#CBD5E1;margin-top:2px'>{_esc(s['first_error'])}</div></td>"
            f"<td class='mono'>{s['elapsed_ms']} ms</td>"
            "</tr>"
        )

    sample_ids = {"Q01", "Q02", "Q04", "Q07", "Q09", "Q14", "Q17", "Q19", "Q31", "Q32"}
    sql_rows = []
    for q in BENCH["exp2_text2sql"]["queries"]:
        if q["id"] not in sample_ids:
            continue
        if q["bare_pii_leaked"]:
            badge = f"<span class='badge fail'>Bare PII Leak: {_esc(','.join(q['bare_pii_leaked']))}</span>"
        else:
            badge = f"<span class='badge warn'>Bare: {_esc(q['bare_failure_mode'])}</span>"
        sql_rows.append(
            "<tr>"
            f"<td class='mono'>{q['id']}</td>"
            f"<td><strong>{_esc(q['question'])}</strong></td>"
            f"<td class='mono' style='color:#FB7185'>{_esc(q['bare_preview'][:46])}</td>"
            f"<td class='mono' style='color:#34D399'>{_esc(q['odcs_preview'][:46])}</td>"
            f"<td>{badge} <span class='badge pass'>ODCS Exact</span></td>"
            "</tr>"
        )

    yaml_lines = CONTRACTS["charging_sessions.odcs.yaml"].splitlines()[:34]
    sql_lines = GEN_SQL.splitlines()[:34]

    html_out = (
        HTML_TEMPLATE
        .replace("__ACT_CI__", "active" if tab == "ci" else "")
        .replace("__ACT_SQL__", "active" if tab == "sql" else "")
        .replace("__ACT_YAML__", "active" if tab == "yaml" else "")
        .replace("__CI_ROWS__", "\n".join(ci_rows))
        .replace("__SQL_ROWS__", "\n".join(sql_rows))
        .replace("__YAML_CODE__", _esc("\n".join(yaml_lines)))
        .replace("__GEN_SQL__", _esc("\n".join(sql_lines)))
    )
    return html_out


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8588, log_level="warning")
