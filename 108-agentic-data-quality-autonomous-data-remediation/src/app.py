"""Lesson 108: Agentic Data Remediation Workbench (FastAPI on port 8610).

Server-renders the full initial snapshot state so headless screenshots and live users
immediately see the Incident Feed, Upstream Lineage Trace, Sandbox Patch Diff +
Before/After Metric Proof, and Tiered Approval Queue.
"""
from __future__ import annotations

import html
import json
from pathlib import Path
from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse, JSONResponse

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"

app = FastAPI(title="Agentic Data Remediation Workbench · Ferncrest Global Commerce")


def load_data() -> tuple[dict, list[dict]]:
    bench = json.loads((DATA_DIR / "benchmark_results.json").read_text(encoding="utf-8"))
    incidents = json.loads((DATA_DIR / "incidents_report.json").read_text(encoding="utf-8"))
    return bench, incidents


@app.get("/api/summary")
def api_summary() -> JSONResponse:
    bench, _ = load_data()
    return JSONResponse(bench)


@app.get("/api/incidents")
def api_incidents() -> JSONResponse:
    _, incidents = load_data()
    return JSONResponse(incidents)


@app.get("/", response_class=HTMLResponse)
def index(incident_id: str = Query(default="INC-17")) -> HTMLResponse:
    bench, incidents = load_data()
    selected = next((i for i in incidents if i["incident_id"] == incident_id), incidents[0])
    e1 = bench["exp1"]
    e2 = bench["exp2"]
    e3 = bench["exp3"]
    base = bench["baseline_clean_mart"]

    # Build Incident Feed rows (show diverse mix of 10 key incidents across all 6 classes)
    showcase_ids = ["INC-01", "INC-05", "INC-07", "INC-09", "INC-13", "INC-16", "INC-17", "INC-18", "INC-21", "INC-23"]
    feed_items = [i for i in incidents if i["incident_id"] in showcase_ids]
    feed_html_parts = []
    for inc in feed_items:
        active = "active" if inc["incident_id"] == selected["incident_id"] else ""
        tier_badge = (
            '<span class="badge tier1">TIER-1 AUTO-HEAL</span>'
            if inc["risk_tier"] == "TIER_1_AUTO_HEAL"
            else '<span class="badge tier2">TIER-2 PR APPROVAL</span>'
        )
        feed_html_parts.append(
            f'<a class="feed-item {active}" href="/?incident_id={inc["incident_id"]}">'
            f'<div class="feed-top"><strong>{inc["incident_id"]}</strong>{tier_badge}</div>'
            f'<div class="feed-title">{html.escape(inc["title"])}</div>'
            f'<div class="feed-meta">{inc["failure_class"]} · {inc["time_ms"]} ms · Sandbox OK</div>'
            f'</a>'
        )

    # Tiered approval queue (Tier-2 PRs awaiting sign-off + Tier-1 auto-healed)
    tier2_prs = [i for i in incidents if i["risk_tier"] == "TIER_2_HUMAN_PR"][:5]
    pr_rows = []
    for pr in tier2_prs:
        bm = pr["before_metrics"]
        am = pr["after_metrics"]
        before_rev = f"${bm.get('total_revenue_usd', 0):,.0f}" if pr["before_status"] == "OK" else pr["before_status"]
        after_rev = f"${am.get('total_revenue_usd', 0):,.0f}"
        pr_rows.append(
            f"<tr>"
            f"<td><strong>{pr['incident_id']}</strong></td>"
            f"<td>{html.escape(pr['failure_class'])}</td>"
            f"<td class='rose'>{html.escape(before_rev)}</td>"
            f"<td class='emerald'>{after_rev}</td>"
            f"<td><span class='badge tier2'>AWAITING SIGN-OFF</span></td>"
            f"</tr>"
        )

    # Colorized unified SQL diff
    diff_html_lines = []
    for ln in selected["sql_diff"].splitlines()[:18]:
        esc = html.escape(ln)
        if ln.startswith("+") and not ln.startswith("+++"):
            diff_html_lines.append(f'<div class="diff-add">{esc}</div>')
        elif ln.startswith("-") and not ln.startswith("---"):
            diff_html_lines.append(f'<div class="diff-del">{esc}</div>')
        elif ln.startswith("@@"):
            diff_html_lines.append(f'<div class="diff-hunk">{esc}</div>')
        else:
            diff_html_lines.append(f'<div class="diff-ctx">{esc}</div>')

    sel_bm = selected["before_metrics"]
    sel_am = selected["after_metrics"]
    sel_before_rev = (
        f"${sel_bm.get('total_revenue_usd', 0):,.2f}"
        if selected["before_status"] == "OK"
        else selected["before_status"]
    )
    sel_after_rev = f"${sel_am.get('total_revenue_usd', 0):,.2f}"
    sel_clean_rev = f"${base['total_revenue_usd']:,.2f}"

    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>Agentic Data Remediation Workbench · Ferncrest Global Commerce</title>
<style>
  :root {{
    --bg: #0B1120; --panel: #11192E; --panel2: #17223B; --border: #253456;
    --text: #E2E8F0; --muted: #94A3B8; --white: #F8FAFC;
    --emerald: #10B981; --amber: #F59E0B; --cyan: #38BDF8; --rose: #F43F5E;
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ background: var(--bg); color: var(--text); font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; padding: 18px 22px; }}
  .topbar {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid var(--border); padding-bottom: 12px; margin-bottom: 14px; }}
  .brand {{ font-size: 20px; font-weight: 800; color: var(--white); letter-spacing: 0.2px; }}
  .brand span {{ color: var(--emerald); }}
  .subtitle {{ font-size: 13px; color: var(--muted); margin-top: 2px; }}
  .pill-row {{ display: flex; gap: 10px; }}
  .pill {{ background: var(--panel2); border: 1px solid var(--border); border-radius: 999px; padding: 6px 12px; font-size: 12px; font-weight: 700; }}
  .pill.emerald {{ border-color: var(--emerald); color: var(--emerald); }}
  .pill.amber {{ border-color: var(--amber); color: var(--amber); }}
  .pill.cyan {{ border-color: var(--cyan); color: var(--cyan); }}
  .kpi-grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 14px; }}
  .kpi {{ background: var(--panel); border: 1px solid var(--border); border-radius: 10px; padding: 12px 14px; }}
  .kpi-label {{ font-size: 11px; text-transform: uppercase; letter-spacing: 0.7px; color: var(--muted); }}
  .kpi-val {{ font-size: 24px; font-weight: 800; color: var(--white); margin: 4px 0 2px; }}
  .kpi-val.emerald {{ color: var(--emerald); }}
  .kpi-val.amber {{ color: var(--amber); }}
  .kpi-val.cyan {{ color: var(--cyan); }}
  .kpi-sub {{ font-size: 12px; color: var(--muted); }}
  .main-grid {{ display: grid; grid-template-columns: 330px 1fr; gap: 14px; }}
  .card {{ background: var(--panel); border: 1px solid var(--border); border-radius: 10px; padding: 14px; }}
  .card h2 {{ font-size: 14px; font-weight: 700; color: var(--cyan); text-transform: uppercase; letter-spacing: 0.6px; margin-bottom: 10px; }}
  .feed-item {{ display: block; text-decoration: none; color: inherit; background: var(--panel2); border: 1px solid var(--border); border-radius: 8px; padding: 8px 10px; margin-bottom: 7px; }}
  .feed-item.active {{ border-color: var(--emerald); background: #0E2929; }}
  .feed-top {{ display: flex; justify-content: space-between; align-items: center; font-size: 12px; margin-bottom: 3px; }}
  .feed-title {{ font-size: 12.5px; font-weight: 600; color: var(--white); }}
  .feed-meta {{ font-size: 11px; color: var(--muted); margin-top: 2px; }}
  .badge {{ font-size: 10px; font-weight: 800; padding: 2px 7px; border-radius: 999px; }}
  .badge.tier1 {{ background: rgba(16,185,129,0.16); color: var(--emerald); border: 1px solid var(--emerald); }}
  .badge.tier2 {{ background: rgba(245,158,11,0.16); color: var(--amber); border: 1px solid var(--amber); }}
  .right-col {{ display: grid; grid-template-rows: auto auto auto; gap: 12px; }}
  .lineage {{ display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 8px; }}
  .node {{ background: var(--panel2); border: 1px solid var(--border); border-radius: 6px; padding: 5px 10px; font-size: 12px; font-weight: 700; }}
  .node.root {{ border-color: var(--rose); color: var(--rose); }}
  .node.safe {{ border-color: var(--emerald); color: var(--emerald); }}
  .arrow {{ color: var(--muted); font-weight: 700; }}
  .trace-note {{ font-size: 12.5px; color: var(--amber); background: rgba(245,158,11,0.1); border-left: 3px solid var(--amber); padding: 7px 10px; border-radius: 4px; }}
  .proof-grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin-bottom: 10px; }}
  .proof-box {{ background: var(--panel2); border: 1px solid var(--border); border-radius: 8px; padding: 9px 12px; }}
  .proof-box .lbl {{ font-size: 11px; color: var(--muted); text-transform: uppercase; }}
  .proof-box .val {{ font-size: 17px; font-weight: 800; margin-top: 3px; }}
  .rose {{ color: var(--rose); }} .emerald {{ color: var(--emerald); }} .cyan {{ color: var(--cyan); }}
  .diff-box {{ background: #070C18; border: 1px solid var(--border); border-radius: 8px; padding: 10px 12px; font-family: "DejaVu Sans Mono", monospace; font-size: 11.5px; line-height: 1.45; overflow-x: auto; }}
  .diff-add {{ color: #34D399; background: rgba(16,185,129,0.12); }}
  .diff-del {{ color: #FB7185; background: rgba(244,63,94,0.12); }}
  .diff-hunk {{ color: #38BDF8; }}
  .diff-ctx {{ color: #94A3B8; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12px; }}
  th, td {{ text-align: left; padding: 6px 8px; border-bottom: 1px solid var(--border); }}
  th {{ color: var(--muted); font-size: 11px; text-transform: uppercase; }}
</style>
</head>
<body>
  <div class="topbar">
    <div>
      <div class="brand"><span>Agentic Data Remediation</span> Workbench · Ferncrest Global Commerce</div>
      <div class="subtitle">4-Stage DuckDB ELT Pipeline · Detect → Quarantine → Trace → Sandbox SQL Patch → Risk-Tiered Action</div>
    </div>
    <div class="pill-row">
      <div class="pill emerald">0.0% Prod Corruption</div>
      <div class="pill cyan">{e1['agentic_sandboxed']['root_cause_accuracy_pct']}% Root-Cause Accuracy</div>
      <div class="pill amber">12 Auto-Heal · 12 PR Diffs</div>
    </div>
  </div>

  <div class="kpi-grid">
    <div class="kpi">
      <div class="kpi-label">Verified Patch Success (24 Incidents)</div>
      <div class="kpi-val emerald">{e1['agentic_sandboxed']['verified_patch_success_pct']}%</div>
      <div class="kpi-sub">vs {e1['blind_autofix']['verified_patch_success_pct']}% Blind Auto-Fix · 0.0% Static Alerts</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Quarantine Blast-Radius Containment</div>
      <div class="kpi-val cyan">{e2['blast_radius_reduction_pct']}%</div>
      <div class="kpi-sub">{e2['quarantined_rows_blocked']:,} suspect rows isolated · 0 leaked to mart</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Median Time to Verified Patch</div>
      <div class="kpi-val amber">{e1['agentic_sandboxed']['median_time_ms']} ms</div>
      <div class="kpi-sub">p95 {e1['agentic_sandboxed']['p95_time_ms']} ms · 100% local DuckDB sandbox</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Tiered Governance & Rollback</div>
      <div class="kpi-val emerald">{e3['audit_and_rollback_safety_pct']}%</div>
      <div class="kpi-sub">{e3['tier2_unauthorized_prod_writes']} unauthorized Tier-2 prod writes</div>
    </div>
  </div>

  <div class="main-grid">
    <div class="card">
      <h2>Incident Feed (24 Broken-Pipeline Runs)</h2>
      {''.join(feed_html_parts)}
    </div>
    <div class="right-col">
      <div class="card">
        <h2>Upstream Lineage Root-Cause Trace · {selected['incident_id']}</h2>
        <div class="lineage">
          <div class="node root">raw_orders (Anomaly Source)</div>
          <div class="arrow">→</div>
          <div class="node">raw_fx_rates</div>
          <div class="arrow">→</div>
          <div class="node">stg_orders_enriched (Quarantine Guard)</div>
          <div class="arrow">→</div>
          <div class="node safe">mart_daily_revenue (Protected LKG)</div>
        </div>
        <div class="trace-note"><strong>Diagnosed Root Cause ({selected['detected_class']}):</strong> {html.escape(selected['lineage_trace'][-1])} · Action: <strong>{selected['action_taken']}</strong></div>
      </div>

      <div class="card">
        <h2>Sandbox SQL Patch Diff & Before/After Metric Proof</h2>
        <div class="proof-grid">
          <div class="proof-box">
            <div class="lbl">Before Patch (Broken Sandbox)</div>
            <div class="val rose">{html.escape(sel_before_rev)}</div>
          </div>
          <div class="proof-box">
            <div class="lbl">After Patch (Verified Sandbox)</div>
            <div class="val emerald">{sel_after_rev}</div>
          </div>
          <div class="proof-box">
            <div class="lbl">Expected Clean Baseline</div>
            <div class="val cyan">{sel_clean_rev} (Δ {selected['sandbox_revenue_error_pct']}%)</div>
          </div>
        </div>
        <div class="diff-box">{''.join(diff_html_lines)}</div>
      </div>

      <div class="card">
        <h2>Tier-2 Human Approval Queue (Verified PR Diffs Holding Prod Write)</h2>
        <table>
          <thead>
            <tr><th>Incident</th><th>Failure Class</th><th>Broken Metric</th><th>Sandbox Proof</th><th>Governance State</th></tr>
          </thead>
          <tbody>
            {''.join(pr_rows)}
          </tbody>
        </table>
      </div>
    </div>
  </div>
</body>
</html>
"""
    return HTMLResponse(page)
