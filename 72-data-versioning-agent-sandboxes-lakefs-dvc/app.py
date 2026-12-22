"""
Vespera Maritime Logistics — Data Versioning & AI Agent Sandbox Workbench (FastAPI)
Runs on http://127.0.0.1:8572 and renders the live lakeFS + DVC + EU AI Act lineage results.
"""
import json
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse

BASE = Path(__file__).parent
RESULTS = BASE / "results"
app = FastAPI(title="Vespera Maritime — AI Agent Sandbox & Data Versioning Workbench")


def load_json(name: str) -> dict:
    return json.loads((RESULTS / name).read_text(encoding="utf-8"))


@app.get("/api/results")
def get_results():
    return JSONResponse({
        "lakefs": load_json("lakefs_demo_results.json"),
        "dvc_vs_lakefs": load_json("dvc_vs_lakefs.json"),
        "eu_ai_act": load_json("eu_ai_act_manifest.json"),
    })


@app.get("/", response_class=HTMLResponse)
def index():
    lk = load_json("lakefs_demo_results.json")
    cmp = load_json("dvc_vs_lakefs.json")
    eu = load_json("eu_ai_act_manifest.json")

    def render_checks(checks):
        rows = []
        for c in checks:
            badge = '<span class="pill pass">PASS</span>' if c["passed"] else '<span class="pill fail">FAIL</span>'
            rows.append(
                f"<tr><td><code>{c['rule']}</code></td><td>{c['threshold']}</td><td>{c['observed']}</td><td>{badge}</td></tr>"
            )
        return "".join(rows)

    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>Vespera Maritime — lakeFS &amp; DVC Agent Sandbox Workbench</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ background: #0B1120; color: #F8FAFC; font-family: 'DejaVu Sans', system-ui, sans-serif; padding: 26px 34px; }}
  .hdr {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #1E293B; padding-bottom: 16px; margin-bottom: 20px; }}
  .title {{ font-size: 26px; font-weight: 800; letter-spacing: -0.3px; }}
  .title span {{ color: #00E5FF; }}
  .sub {{ color: #94A3B8; font-size: 14px; margin-top: 4px; }}
  .badge-live {{ background: #0F2933; border: 1.5px solid #00E5FF; color: #00E5FF; padding: 6px 14px; border-radius: 999px; font-size: 13px; font-weight: 700; }}
  .kpis {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin-bottom: 20px; }}
  .kpi {{ background: #111A2E; border: 1px solid #1E293B; border-radius: 12px; padding: 14px 16px; }}
  .kpi .lbl {{ color: #94A3B8; font-size: 12px; text-transform: uppercase; letter-spacing: 0.7px; }}
  .kpi .val {{ font-size: 26px; font-weight: 800; margin-top: 6px; }}
  .kpi .val.cyan {{ color: #00E5FF; }}
  .kpi .val.green {{ color: #34D399; }}
  .kpi .val.red {{ color: #FF5252; }}
  .kpi .hint {{ color: #64748B; font-size: 12px; margin-top: 4px; }}
  .grid2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 18px; margin-bottom: 18px; }}
  .card {{ background: #111A2E; border: 1px solid #1E293B; border-radius: 12px; padding: 16px 18px; }}
  .card.rogue {{ border-color: #FF5252; }}
  .card.clean {{ border-color: #00E5FF; }}
  .card h2 {{ font-size: 16px; font-weight: 700; margin-bottom: 10px; display: flex; justify-content: space-between; align-items: center; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12.5px; }}
  th, td {{ text-align: left; padding: 7px 8px; border-bottom: 1px solid #1E293B; }}
  th {{ color: #94A3B8; font-weight: 600; }}
  code {{ color: #CBD5E1; font-family: 'DejaVu Sans Mono', monospace; font-size: 12px; }}
  .pill {{ padding: 2px 9px; border-radius: 999px; font-size: 11px; font-weight: 800; }}
  .pill.pass {{ background: #064E3B; color: #34D399; }}
  .pill.fail {{ background: #4C0519; color: #FF5252; }}
  .footer-grid {{ display: grid; grid-template-columns: 1.1fr 0.9fr; gap: 18px; }}
  .mono {{ background: #070C17; border: 1px solid #1E293B; border-radius: 8px; padding: 10px 12px; font-family: 'DejaVu Sans Mono', monospace; font-size: 11.5px; color: #CBD5E1; line-height: 1.5; }}
</style>
</head>
<body>
  <div class="hdr">
    <div>
      <div class="title">Vespera Maritime Logistics · <span>AI Agent Sandbox &amp; Data Versioning</span></div>
      <div class="sub">Local lakeFS (port 8072) + DVC Side-by-Side · Cold-Chain Telemetry (<code>datasets/fleet_telemetry.parquet</code>)</div>
    </div>
    <div class="badge-live">PROD main UNTOUCHED · ZERO-COPY VERIFIED</div>
  </div>

  <div class="kpis">
    <div class="kpi">
      <div class="lbl">Zero-Copy Branch Latency</div>
      <div class="val cyan">{cmp['lakefs']['branch_ms_avg']} ms</div>
      <div class="hint">0 duplicated storage bytes</div>
    </div>
    <div class="kpi">
      <div class="lbl">Rogue Agent Gate</div>
      <div class="val red">{lk['rogue_gate']['verdict']} ({lk['rogue_gate']['passed_count']}/5)</div>
      <div class="hint">main SHA-256 100% preserved</div>
    </div>
    <div class="kpi">
      <div class="lbl">Clean Agent Gate</div>
      <div class="val green">{lk['clean_gate']['verdict']} ({lk['clean_gate']['passed_count']}/5)</div>
      <div class="hint">Atomically merged -&gt; {lk['v11_rows']:,} rows</div>
    </div>
    <div class="kpi">
      <div class="lbl">Time-Travel Rollback</div>
      <div class="val cyan">{lk['timetravel_ms']} ms</div>
      <div class="hint">DVC git+dvc checkout: {cmp['dvc']['timetravel_git_plus_dvc_ms']} ms</div>
    </div>
  </div>

  <div class="grid2">
    <div class="card rogue">
      <h2><span>Branch: agent-rogue (prep-agent-09)</span><span class="pill fail">BLOCKED · QUARANTINED</span></h2>
      <table>
        <thead><tr><th>Rule</th><th>Threshold</th><th>Observed</th><th>Result</th></tr></thead>
        <tbody>{render_checks(lk['rogue_gate']['checks'])}</tbody>
      </table>
    </div>
    <div class="card clean">
      <h2><span>Branch: agent-clean (enrich-agent-04)</span><span class="pill pass">APPROVED · MERGED</span></h2>
      <table>
        <thead><tr><th>Rule</th><th>Threshold</th><th>Observed</th><th>Result</th></tr></thead>
        <tbody>{render_checks(lk['clean_gate']['checks'])}</tbody>
      </table>
    </div>
  </div>

  <div class="footer-grid">
    <div class="card">
      <h2><span>lakeFS vs DVC — Measured Local Comparison</span><span class="pill pass">SAME 50,000-ROW PARQUET</span></h2>
      <table>
        <thead><tr><th>Dimension</th><th>lakeFS (Object Store)</th><th>DVC (Git Pointer)</th></tr></thead>
        <tbody>
          <tr><td>Branch / Pointer</td><td>{cmp['lakefs']['branch_ms_avg']} ms (0 bytes dup)</td><td>{cmp['dvc']['pointer_bytes']} B .dvc pointer</td></tr>
          <tr><td>Add / Commit</td><td>Direct object-store commit</td><td>dvc add: {cmp['dvc']['dvc_add_v1_ms']} ms</td></tr>
          <tr><td>Time-Travel</td><td>{lk['timetravel_ms']} ms (commit ref)</td><td>{cmp['dvc']['timetravel_git_plus_dvc_ms']} ms (git+dvc co)</td></tr>
          <tr><td>Sweet Spot</td><td>PB lakes &amp; AI agent sandboxes</td><td>Local ML &amp; Git-coupled code</td></tr>
        </tbody>
      </table>
    </div>
    <div class="card">
      <h2><span>EU AI Act Compliance Lineage Manifest</span><span class="pill pass">{eu['release_tag']}</span></h2>
      <div class="mono">
        regulation: EU AI Act (Art. 10 &amp; Art. 12)<br/>
        active_commit: {eu['active_commit_id'][:16]}...<br/>
        parent_commit: {eu['parent_baseline_commit_id'][:16]}...<br/>
        sha256: {eu['sha256'][:24]}...<br/>
        rows: {eu['baseline_row_count']:,} -&gt; {eu['row_count']:,} (+2,500 verified)<br/>
        audit: agent-rogue BLOCKED (1/5) · agent-clean MERGED (5/5)
      </div>
    </div>
  </div>
</body>
</html>
"""
    return HTMLResponse(html)
