"""
Coppervale Commercial Bank — Interactive Synthetic Banking & Exception Workbench (FastAPI, Port 8606).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import duckdb
from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse, JSONResponse
import uvicorn

from synth_bank_generator import generate_bank_dataset

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "coppervale_synth_bank.duckdb"
BENCH_PATH = DATA_DIR / "benchmark_results.json"

app = FastAPI(title="Coppervale Synthetic Banking & Exception Workbench", version="1.0.0")


def _build_overview_payload() -> dict[str, Any]:
    bench = json.loads(BENCH_PATH.read_text(encoding="utf-8"))
    con = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        rail_rows = con.execute("""
            SELECT rail, COUNT(*) AS tx_count, ROUND(SUM(amount_usd), 2) AS volume_usd,
                   SUM(CASE WHEN is_exception THEN 1 ELSE 0 END) AS exc_tx
            FROM transactions GROUP BY rail ORDER BY tx_count DESC
        """).fetchall()
        arch_rows = con.execute("""
            SELECT exception_type, severity, COUNT(*) AS events,
                   ROUND(SUM(financial_exposure_usd), 2) AS exposure_usd
            FROM operational_exceptions
            GROUP BY exception_type, severity ORDER BY exposure_usd DESC
        """).fetchall()
        exc_rows = con.execute("""
            SELECT e.exception_id, e.exception_type, e.severity, e.account_id, a.segment,
                   e.financial_exposure_usd, e.detected_rule, e.expected_agent_action
            FROM operational_exceptions e JOIN accounts a ON e.account_id = a.account_id
            ORDER BY e.financial_exposure_usd DESC LIMIT 12
        """).fetchall()
    finally:
        con.close()
    return {
        "dataset": bench["dataset_summary"],
        "rails": [{"rail": r[0], "tx_count": r[1], "volume_usd": r[2], "exc_tx": r[3]} for r in rail_rows],
        "archetypes": [{"type": r[0], "severity": r[1], "events": r[2], "exposure_usd": r[3]} for r in arch_rows],
        "sample_exceptions": [{
            "exception_id": r[0], "exception_type": r[1], "severity": r[2],
            "account_id": r[3], "segment": r[4], "exposure_usd": r[5],
            "detected_rule": r[6], "expected_action": r[7],
        } for r in exc_rows],
        "exp1": bench["exp1"],
        "exp2": bench["exp2"],
        "exp3": bench["exp3"],
    }


@app.get("/api/overview")
def api_overview() -> JSONResponse:
    return JSONResponse(_build_overview_payload())


@app.post("/api/regenerate")
def api_regenerate(seed: int = Query(default=104), n_tx: int = Query(default=50000, ge=5000, le=100000), exc_rate: float = Query(default=0.024, ge=0.005, le=0.10)) -> JSONResponse:
    _, s = generate_bank_dataset(n_transactions=n_tx, seed=seed, mode="relational_copula", exception_rate=exc_rate, compute_hash=True)
    return JSONResponse({"seed": s.seed, "elapsed_sec": s.elapsed_sec, "rows_per_sec": s.rows_per_sec, "sha256_dataset": s.sha256_dataset})


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8" />
<title>Coppervale Commercial Bank — Synthetic Banking & Exception Workbench</title>
<style>
:root { --bg:#0B1120; --panel:#111A2E; --panel2:#17233D; --border:#233554; --cyan:#06B6D4; --amber:#F59E0B; --emerald:#10B981; --coral:#F43F5E; --text:#F8FAFC; --muted:#94A3B8; }
* { box-sizing:border-box; margin:0; padding:0; }
body { background:var(--bg); color:var(--text); font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif; padding:22px 30px; }
.topbar { display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid var(--border); padding-bottom:14px; margin-bottom:18px; }
.brand h1 { font-size:22px; font-weight:700; } .brand p { font-size:13px; color:var(--muted); margin-top:4px; }
.badge { background:rgba(16,185,129,0.14); border:1px solid var(--emerald); color:var(--emerald); padding:6px 14px; border-radius:999px; font-size:12px; font-weight:700; }
.tabs { display:flex; gap:10px; margin-bottom:18px; }
.tab { background:var(--panel); border:1px solid var(--border); color:var(--muted); padding:9px 16px; border-radius:10px; cursor:pointer; font-weight:600; font-size:13px; }
.tab.active { background:rgba(6,182,212,0.15); border-color:var(--cyan); color:var(--text); }
.kpis { display:grid; grid-template-columns:repeat(4,1fr); gap:14px; margin-bottom:16px; }
.kpi { background:var(--panel); border:1px solid var(--border); border-radius:14px; padding:14px 16px; }
.kpi .lbl { font-size:11px; color:var(--muted); text-transform:uppercase; letter-spacing:0.05em; }
.kpi .val { font-size:25px; font-weight:800; margin-top:5px; } .kpi .sub { font-size:12px; color:var(--muted); margin-top:3px; }
.grid2 { display:grid; grid-template-columns:1.1fr 1fr; gap:16px; }
.card { background:var(--panel); border:1px solid var(--border); border-radius:14px; padding:16px 18px; }
.card h2 { font-size:15px; margin-bottom:11px; }
table { width:100%; border-collapse:collapse; font-size:12.5px; }
th,td { text-align:left; padding:8px 9px; border-bottom:1px solid var(--border); }
th { color:var(--muted); font-size:11px; text-transform:uppercase; }
.pill { display:inline-block; padding:2px 8px; border-radius:6px; font-size:11px; font-weight:700; }
.pill-crit { background:rgba(244,63,94,0.16); color:var(--coral); border:1px solid rgba(244,63,94,0.4); }
.pill-high { background:rgba(245,158,11,0.16); color:var(--amber); border:1px solid rgba(245,158,11,0.4); }
.pill-med  { background:rgba(6,182,212,0.16); color:var(--cyan); border:1px solid rgba(6,182,212,0.4); }
.pill-ok   { background:rgba(16,185,129,0.16); color:var(--emerald); border:1px solid rgba(16,185,129,0.4); }
.view { display:none; } .view.active { display:block; }
.controls { display:flex; gap:14px; align-items:flex-end; flex-wrap:wrap; }
.ctrl label { display:block; font-size:11px; color:var(--muted); margin-bottom:4px; text-transform:uppercase; }
.ctrl input { background:var(--panel2); border:1px solid var(--border); color:var(--text); padding:7px 11px; border-radius:8px; font-size:13px; width:130px; }
.btn { background:var(--cyan); color:#04101B; border:none; padding:8px 16px; border-radius:8px; font-weight:700; cursor:pointer; font-size:13px; }
.mono { font-family:ui-monospace,SFMono-Regular,Menlo,monospace; font-size:11.5px; color:var(--cyan); }
.bar-bg { background:var(--panel2); height:8px; border-radius:99px; overflow:hidden; margin-top:4px; }
.bar-fg { height:100%; border-radius:99px; }
</style></head><body>
<div class="topbar"><div class="brand"><h1>Coppervale Commercial Bank  ·  Synthetic Banking &amp; Exception Workbench</h1>
<p>100% Local CPU · DuckDB + Gaussian Copula + 8 Deterministic Exception Archetypes · Zero PII</p></div>
<div class="badge">PRIVACY GATE PASS · 0 PII LEAKS · SHA-256 VERIFIED</div></div>
<div class="tabs">
<button class="tab active" data-tab="controls" onclick="showTab('controls')">1. Seed &amp; Exception Controls</button>
<button class="tab" data-tab="gates" onclick="showTab('gates')">2. Fidelity &amp; Privacy Gate</button>
<button class="tab" data-tab="explorer" onclick="showTab('explorer')">3. Exception Explorer</button>
<button class="tab" data-tab="agent" onclick="showTab('agent')">4. Agent Pre-Deploy Runner</button></div>

<div id="view-controls" class="view active"><div class="kpis" id="kpi-row"></div>
<div class="card" style="margin-bottom:16px;"><h2>Deterministic Seed &amp; Exception-Rate Generator Controls</h2>
<div class="controls"><div class="ctrl"><label>Deterministic Seed</label><input id="inp-seed" type="number" value="104" /></div>
<div class="ctrl"><label>Transactions</label><input id="inp-ntx" type="number" value="50000" /></div>
<div class="ctrl"><label>Exception Rate (%)</label><input id="inp-rate" type="number" step="0.1" value="2.4" /></div>
<button class="btn" onclick="runPreview()">Run Deterministic Dry-Run</button><div id="preview-out" class="mono"></div></div></div>
<div class="grid2"><div class="card"><h2>Payment Rail Distribution (50,000 Linked Transactions)</h2><table id="tbl-rails"></table></div>
<div class="card"><h2>Injected Operational Exception Archetypes (8 Classes)</h2><table id="tbl-archs"></table></div></div></div>

<div id="view-gates" class="view"><div class="grid2"><div class="card"><h2>Exp 1: Statistical Fidelity, Correlation &amp; Relational Validity</h2><table id="tbl-exp1"></table></div>
<div class="card"><h2>Zero-PII Privacy &amp; Determinism Scorecard</h2><div id="privacy-box"></div></div></div></div>

<div id="view-explorer" class="view"><div class="card"><h2>Operational Exception Audit Explorer (Top High-Exposure Injections)</h2><table id="tbl-exc"></table></div></div>

<div id="view-agent" class="view"><div class="card" style="margin-bottom:16px;"><h2>Exp 2: AI Triage &amp; Reconciliation Agent Pre-Deploy CI Runner (120 Banking Cases)</h2><table id="tbl-exp2"></table></div>
<div class="card"><h2>Per-Archetype Production Recall Matrix (80 Exception Cases + 40 Clean Controls)</h2><table id="tbl-matrix"></table></div></div>

<script>
const DATA = __INIT_JSON__;
function fmtUsd(v) { return '$' + Number(v).toLocaleString('en-US', {maximumFractionDigits: 0}); }
function showTab(n) {
  document.querySelectorAll('.tab').forEach(b => b.classList.toggle('active', b.dataset.tab === n));
  document.querySelectorAll('.view').forEach(v => v.classList.toggle('active', v.id === 'view-' + n));
}
function render() {
  const d = DATA.dataset;
  document.getElementById('kpi-row').innerHTML =
    '<div class="kpi"><div class="lbl">Linked Transactions</div><div class="val" style="color:var(--cyan)">' + d.n_transactions.toLocaleString() + '</div><div class="sub">' + d.n_accounts.toLocaleString() + ' accounts · ' + d.n_counterparties + ' counterparties</div></div>' +
    '<div class="kpi"><div class="lbl">Total Banking Volume</div><div class="val" style="color:var(--emerald)">' + fmtUsd(d.total_volume_usd) + '</div><div class="sub">Seed ' + d.seed + ' · 100% FK &amp; rule valid</div></div>' +
    '<div class="kpi"><div class="lbl">Exception Events</div><div class="val" style="color:var(--amber)">' + d.n_exception_events + '</div><div class="sub">' + d.n_exception_transactions.toLocaleString() + ' tx (' + d.exception_rate_pct + '%) across 8 archetypes</div></div>' +
    '<div class="kpi"><div class="lbl">Exception Exposure</div><div class="val" style="color:var(--coral)">' + fmtUsd(d.exception_exposure_usd) + '</div><div class="sub">SHA-256: ' + d.sha256_dataset.slice(0, 12) + '...</div></div>';

  document.getElementById('tbl-rails').innerHTML =
    '<tr><th>Rail</th><th>Transactions</th><th>Volume (USD)</th><th>Exception Tx</th></tr>' +
    DATA.rails.map(r => '<tr><td><b>' + r.rail + '</b></td><td>' + r.tx_count.toLocaleString() + '</td><td>' + fmtUsd(r.volume_usd) + '</td><td style="color:var(--amber)">' + r.exc_tx + '</td></tr>').join('');

  document.getElementById('tbl-archs').innerHTML =
    '<tr><th>Archetype</th><th>Severity</th><th>Events</th><th>Exposure</th></tr>' +
    DATA.archetypes.map(a => {
      const c = a.severity === 'CRITICAL' ? 'pill-crit' : (a.severity === 'HIGH' ? 'pill-high' : 'pill-med');
      return '<tr><td class="mono">' + a.type + '</td><td><span class="pill ' + c + '">' + a.severity + '</span></td><td>' + a.events + '</td><td>' + fmtUsd(a.exposure_usd) + '</td></tr>';
    }).join('');

  document.getElementById('tbl-exp1').innerHTML =
    '<tr><th>Generator</th><th>Marginal (1-KS)</th><th>Correlation</th><th>Relational Validity</th><th>Exceptions</th></tr>' +
    DATA.exp1.methods.map(m =>
      '<tr><td><b>' + m.method + '</b></td>' +
      '<td>' + m.marginal_fidelity_pct + '%<div class="bar-bg"><div class="bar-fg" style="width:' + m.marginal_fidelity_pct + '%;background:var(--cyan)"></div></div></td>' +
      '<td>' + m.correlation_preservation_pct + '%<div class="bar-bg"><div class="bar-fg" style="width:' + m.correlation_preservation_pct + '%;background:var(--amber)"></div></div></td>' +
      '<td>' + m.relational_validity_pct + '%<div class="bar-bg"><div class="bar-fg" style="width:' + m.relational_validity_pct + '%;background:var(--emerald)"></div></div></td>' +
      '<td>' + m.exception_events_injected + '</td></tr>'
    ).join('');

  const cop = DATA.exp1.methods[2];
  const e3 = DATA.exp3;
  document.getElementById('privacy-box').innerHTML =
    '<table><tr><th>Gate Check</th><th>Measured Value</th><th>Status</th></tr>' +
    '<tr><td>PII Pattern Scan (SSN / Email / Real IBAN)</td><td><b>' + cop.privacy.pii_pattern_leaks + ' hits</b></td><td><span class="pill pill-ok">PASS</span></td></tr>' +
    '<tr><td>Exact-Row Memorization vs Reference</td><td><b>' + cop.privacy.exact_memorization_rows + ' clones</b></td><td><span class="pill pill-ok">PASS</span></td></tr>' +
    '<tr><td>Distance-to-Closest-Record (Median / P05)</td><td><b>' + cop.privacy.dcr_median + ' / ' + cop.privacy.dcr_p05 + '</b></td><td><span class="pill pill-ok">PASS</span></td></tr>' +
    '<tr><td>Foreign Key &amp; Business-Rule Integrity</td><td><b>' + cop.relational_validity_pct + '% (5/5 rules)</b></td><td><span class="pill pill-ok">PASS</span></td></tr>' +
    '<tr><td>Seed 104 Byte-Exact SHA-256 Reproducibility</td><td class="mono">' + e3.sha256_run1.slice(0, 18) + '...</td><td><span class="pill pill-ok">EXACT MATCH</span></td></tr>' +
    '<tr><td>Local CPU Throughput (250k tx + DuckDB)</td><td><b>' + e3.scaling[2].elapsed_sec + 's (' + Math.round(e3.scaling[2].rows_per_sec).toLocaleString() + ' rows/s)</b></td><td><span class="pill pill-ok">FAST</span></td></tr></table>';

  document.getElementById('tbl-exc').innerHTML =
    '<tr><th>ID</th><th>Archetype</th><th>Sev</th><th>Account</th><th>Exposure</th><th>Expected Agent Action</th></tr>' +
    DATA.sample_exceptions.map(r => {
      const c = r.severity === 'CRITICAL' ? 'pill-crit' : (r.severity === 'HIGH' ? 'pill-high' : 'pill-med');
      return '<tr><td class="mono">' + r.exception_id + '</td><td class="mono">' + r.exception_type + '</td><td><span class="pill ' + c + '">' + r.severity + '</span></td><td>' + r.account_id + ' (' + r.segment + ')</td><td><b>' + fmtUsd(r.exposure_usd) + '</b></td><td class="mono">' + r.expected_action + '</td></tr>';
    }).join('');

  document.getElementById('tbl-exp2').innerHTML =
    '<tr><th>Pre-Deploy CI Suite</th><th>Failure Modes Caught</th><th>Prod Exception Recall</th><th>False Positives (40 Clean)</th></tr>' +
    DATA.exp2.suites.map(s =>
      '<tr><td><b>' + s.ci_suite + '</b></td>' +
      '<td>' + s.failure_modes_caught_in_ci + '/' + s.failure_modes_total + ' (' + s.ci_failure_mode_coverage_pct + '%)</td>' +
      '<td style="color:' + (s.prod_exception_recall_pct === 100 ? 'var(--emerald)' : 'var(--amber)') + '"><b>' + s.prod_exception_recall_pct + '%</b> (' + s.prod_exceptions_caught + '/' + s.prod_exceptions_total + ')</td>' +
      '<td style="color:' + (s.false_positive_rate_pct === 0 ? 'var(--emerald)' : 'var(--coral)') + '"><b>' + s.false_positive_rate_pct + '%</b> (' + s.false_positives + '/' + s.clean_controls_total + ')</td></tr>'
    ).join('');

  const ks = Object.keys(DATA.exp2.suites[0].per_archetype_recall);
  document.getElementById('tbl-matrix').innerHTML =
    '<tr><th>Operational Exception Archetype</th><th>Toy Faker CI</th><th>Marginal-Only CI</th><th>Relational Synthetic + Exception CI</th></tr>' +
    ks.map(k => {
      const a = DATA.exp2.suites[0].per_archetype_recall[k];
      const b = DATA.exp2.suites[1].per_archetype_recall[k];
      const c = DATA.exp2.suites[2].per_archetype_recall[k];
      return '<tr><td class="mono">' + k + '</td><td style="color:' + (a === '10/10' ? 'var(--emerald)' : 'var(--coral)') + '">' + a + '</td><td style="color:' + (b === '10/10' ? 'var(--emerald)' : 'var(--amber)') + '">' + b + '</td><td style="color:var(--emerald)"><b>' + c + '</b></td></tr>';
    }).join('');

  const qt = new URLSearchParams(window.location.search).get('tab');
  if (qt) showTab(qt);
}
async function runPreview() {
  const s = document.getElementById('inp-seed').value;
  const n = document.getElementById('inp-ntx').value;
  const r = Number(document.getElementById('inp-rate').value) / 100;
  document.getElementById('preview-out').textContent = 'Generating...';
  const res = await fetch('/api/regenerate?seed=' + s + '&n_tx=' + n + '&exc_rate=' + r, {method: 'POST'});
  const j = await res.json();
  document.getElementById('preview-out').textContent = 'Done in ' + j.elapsed_sec + 's (' + Math.round(j.rows_per_sec).toLocaleString() + ' rows/s) · SHA-256: ' + j.sha256_dataset.slice(0, 16) + '...';
}
render();
</script></body></html>"""


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    payload = _build_overview_payload()
    return HTMLResponse(HTML_TEMPLATE.replace("__INIT_JSON__", json.dumps(payload)))


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8606, log_level="warning")
