"""BeaconPort Logistics — Interactive Data Flywheel & Regression Gate Workbench (FastAPI, port 8593)."""
from __future__ import annotations

import html
import json
from pathlib import Path

from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse, JSONResponse
import uvicorn

BASE = Path(__file__).resolve().parent.parent
DATA = json.loads((BASE / "data" / "benchmark_results.json").read_text(encoding="utf-8"))

app = FastAPI(title="BeaconPort Data Flywheel Workbench")


def badge(text: str, color: str) -> str:
    return f'<span class="badge badge-{color}">{html.escape(text)}</span>'


@app.get("/api/summary")
def api_summary():
    return JSONResponse(DATA)


@app.get("/", response_class=HTMLResponse)
def index(tab: str = Query("overview")):
    exp1 = DATA["exp1_progression"]
    exp2 = DATA["exp2_curation_curve"]
    exp3 = DATA["exp3_ci_gate"]
    traces = DATA["sample_traces"]
    reg_samples = DATA["golden_regression_samples"]

    v3_local = exp1[3]
    v3_hyb = exp1[4]
    teacher = exp1[5]
    speedup = round(teacher["p50_latency_ms"] / v3_local["p50_latency_ms"], 1)
    savings = round((1.0 - v3_local["cost_per_10k_usd"] / teacher["cost_per_10k_usd"]) * 100.0, 1)

    if tab == "overview":
        exp1_rows = ""
        for r in exp1:
            is_best = r["variant"].startswith("v3_")
            cls = ' class="row-hi"' if is_best else ""
            exp1_rows += f"""
            <tr{cls}>
              <td><strong>{html.escape(r['label'])}</strong></td>
              <td>{r['human_labels']}</td>
              <td>{r['distilled_traces']}</td>
              <td><strong>{r['accuracy_pct']:.2f}%</strong></td>
              <td>{r['macro_f1_pct']:.2f}%</td>
              <td>{r['by_difficulty_pct']['edge_case']:.1f}%</td>
              <td>{r['p50_latency_ms']:.2f} ms</td>
              <td>${r['cost_per_10k_usd']:.2f}</td>
              <td>{r['escalation_rate_pct']:.1f}%</td>
            </tr>"""

        trace_rows = ""
        for t in traces[:8]:
            v0_ok = t["v0_pred"] == t["true_label"]
            v3_ok = t["v3_pred"] == t["true_label"]
            trace_rows += f"""
            <tr>
              <td class="mono">{t['trace_id']}</td>
              <td>{badge(t['difficulty'], 'amber' if t['difficulty']!='standard' else 'slate')}</td>
              <td class="trace-txt">{html.escape(t['text'][:118])}...</td>
              <td>{badge(t['v0_pred'], 'mint' if v0_ok else 'coral')}</td>
              <td>{badge(t['v3_pred'], 'mint' if v3_ok else 'coral')}</td>
              <td class="mono">{t['v3_conf']:.2f}{' (esc)' if t['escalated'] else ''}</td>
            </tr>"""

        body = f"""
        <div class="kpi-grid">
          <div class="kpi"><div class="kpi-k">v3 Distilled Accuracy</div><div class="kpi-v mint">{v3_local['accuracy_pct']:.2f}%</div><div class="kpi-s">vs 84.0% v0 · 96.8% 70B Teacher</div></div>
          <div class="kpi"><div class="kpi-k">p50 Latency Speedup</div><div class="kpi-v cyan">{speedup}× faster</div><div class="kpi-s">{v3_local['p50_latency_ms']} ms local vs {teacher['p50_latency_ms']} ms 70B</div></div>
          <div class="kpi"><div class="kpi-k">Inference Cost Drop</div><div class="kpi-v amber">-{savings}%</div><div class="kpi-s">${v3_local['cost_per_10k_usd']:.2f} vs ${teacher['cost_per_10k_usd']:.2f} per 10k reqs</div></div>
          <div class="kpi"><div class="kpi-k">v3 + Escalation (13.5%)</div><div class="kpi-v mint">{v3_hyb['accuracy_pct']:.2f}%</div><div class="kpi-s">${v3_hyb['cost_per_10k_usd']:.2f} / 10k · 100% Edge Cases</div></div>
        </div>
        <div class="card">
          <h2>Experiment 1 · Flywheel Progression (v0 → v3 vs 70B Teacher · 400 Held-Out Traces)</h2>
          <table>
            <thead><tr><th>Router Variant</th><th>Expert Labels</th><th>Distilled</th><th>Accuracy</th><th>Macro-F1</th><th>Edge Cases</th><th>p50 Latency</th><th>Cost / 10k</th><th>Escalation</th></tr></thead>
            <tbody>{exp1_rows}</tbody>
          </table>
        </div>
        <div class="card">
          <h2>Live Production Trace Inspector (v0 Heuristic Failures → v3 Distilled Specialist Fixes)</h2>
          <table>
            <thead><tr><th>Trace</th><th>Slice</th><th>Production Ticket Excerpt</th><th>v0 Pred</th><th>v3 Pred</th><th>Confidence</th></tr></thead>
            <tbody>{trace_rows}</tbody>
          </table>
        </div>"""

    elif tab == "curation":
        exp2_rows = ""
        for r in exp2:
            hi = ' class="row-hi"' if r["budget"] in (50, 80, 100) else ""
            bar_w = int(r["diverse_acc_pct"])
            exp2_rows += f"""
            <tr{hi}>
              <td><strong>{r['budget']} expert labels</strong></td>
              <td>{r['random_mean_acc_pct']:.2f}% (±{r['random_std_pct']:.2f})</td>
              <td><strong class="mint">{r['diverse_acc_pct']:.2f}%</strong></td>
              <td>{badge(f"+{r['gain_pts']:.2f} pts", "mint")}</td>
              <td style="width:32%"><div class="bar-bg"><div class="bar-fg" style="width:{bar_w}%"></div></div></td>
            </tr>"""

        body = f"""
        <div class="kpi-grid">
          <div class="kpi"><div class="kpi-k">50 Diverse Expert Labels</div><div class="kpi-v mint">96.25%</div><div class="kpi-s">Beats 200 random labels (95.50%)</div></div>
          <div class="kpi"><div class="kpi-k">80 Diverse Expert Labels</div><div class="kpi-v cyan">97.50%</div><div class="kpi-s">+5.69 pts over Random 80 (91.81%)</div></div>
          <div class="kpi"><div class="kpi-k">Human Labeling Saved</div><div class="kpi-v amber">4× less</div><div class="kpi-s">K-Means medoids + uncertainty mining</div></div>
          <div class="kpi"><div class="kpi-k">Embedder (Local CPU)</div><div class="kpi-v">bge-small</div><div class="kpi-s">{DATA['embed_p50_ms']} ms p50 ONNX inference</div></div>
        </div>
        <div class="card">
          <h2>Experiment 2 · Random Sampling vs Embedding-Cluster Diversity + Failure-Mining (20 → 200 Labels)</h2>
          <table>
            <thead><tr><th>Curation Budget</th><th>Random Sampling (8-seed mean)</th><th>Diverse + Failure-Mined</th><th>Gain</th><th>Held-Out Accuracy</th></tr></thead>
            <tbody>{exp2_rows}</tbody>
          </table>
        </div>
        <div class="card">
          <h2>Why 50–100 Diverse Examples Punch Above Their Weight</h2>
          <div class="two-col">
            <div class="box-note">
              <h3 class="coral">Why Random Sampling Wastes SME Time</h3>
              <p>Real production traffic is Zipfian (76% repetitive boilerplate). Random sampling labels the same easy customs &amp; billing phrasing dozens of times while missing rare cross-domain edge cases and new slang drift.</p>
            </div>
            <div class="box-note">
              <h3 class="mint">How Cluster Medoids + Uncertainty Mining Fix It</h3>
              <p>Embed all 800 production traces with <code>bge-small-en-v1.5</code>, partition into <em>k</em> semantic clusters, and pick each cluster's highest-leverage medoid weighted by baseline disagreement. Every failure mode gets covered fast.</p>
            </div>
          </div>
        </div>"""

    else:
        exp3_rows = ""
        for r in exp3:
            is_pass = r["ci_gate_decision"] == "PASS_DEPLOY"
            exp3_rows += f"""
            <tr class="{'row-hi' if is_pass else ''}">
              <td><strong>{html.escape(r['candidate'])}</strong></td>
              <td>{r['overall_test_acc_pct']:.2f}%</td>
              <td><strong>{r['golden_passed']} / {r['golden_total']} ({r['golden_pass_rate_pct']:.1f}%)</strong></td>
              <td>{r['p0_pass_rate_pct']:.1f}%</td>
              <td>{badge(r['ci_gate_decision'], 'mint' if is_pass else 'coral')}</td>
            </tr>"""

        reg_rows = ""
        for g in reg_samples[:7]:
            reg_rows += f"""
            <tr>
              <td class="mono">{g['test_id']}</td>
              <td>{badge(g['severity'], 'coral' if g['severity']=='P0_critical' else 'amber')}</td>
              <td>{badge(g['expected_label'], 'cyan')}</td>
              <td class="trace-txt">{html.escape(g['text'][:105])}...</td>
              <td>{badge(g['v3_pred'], 'mint' if g['v3_pred']==g['expected_label'] else 'coral')}</td>
              <td>{badge(g['v3_bad_pred'], 'mint' if g['v3_bad_pred']==g['expected_label'] else 'coral')}</td>
            </tr>"""

        body = f"""
        <div class="kpi-grid">
          <div class="kpi"><div class="kpi-k">Locked Golden Suite</div><div class="kpi-v cyan">50 tests</div><div class="kpi-s">Promoted from real v0/v1 failures</div></div>
          <div class="kpi"><div class="kpi-k">v3 Distilled Gate</div><div class="kpi-v mint">50 / 50</div><div class="kpi-s">100% pass · PASS_DEPLOY</div></div>
          <div class="kpi"><div class="kpi-k">Silent Regression Test</div><div class="kpi-v coral">41 / 50</div><div class="kpi-s">82.0% &lt; 92% gate · BLOCK_DEPLOY</div></div>
          <div class="kpi"><div class="kpi-k">CI Gate Policy</div><div class="kpi-v amber">≥92% / ≥90%</div><div class="kpi-s">Golden suite floor + P0 critical floor</div></div>
        </div>
        <div class="card">
          <h2>Experiment 3 · Failure-to-Regression-Test CI Gate (Blocking Silent Regressions Before Deploy)</h2>
          <table>
            <thead><tr><th>Deployment Candidate</th><th>Overall Test Acc</th><th>Golden Regression Suite</th><th>P0 Critical Floor</th><th>CI Gate Decision</th></tr></thead>
            <tbody>{exp3_rows}</tbody>
          </table>
        </div>
        <div class="card">
          <h2>Promoted Production Failures → Permanent Golden Regression Tests</h2>
          <table>
            <thead><tr><th>Test ID</th><th>Severity</th><th>Expected Queue</th><th>Captured Production Failure</th><th>v3 Good</th><th>v3 BadDeploy</th></tr></thead>
            <tbody>{reg_rows}</tbody>
          </table>
        </div>"""

    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>BeaconPort Logistics · Data Flywheel & Regression Gate Workbench</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: 'DejaVu Sans', system-ui, sans-serif; background: #0B1120; color: #F8FAFC; }}
  .topbar {{ background: #111A2E; border-bottom: 2px solid #1E293B; padding: 16px 28px; display: flex; justify-content: space-between; align-items: center; }}
  .brand {{ font-size: 20px; font-weight: 700; color: #F8FAFC; }}
  .brand span {{ color: #10E5B2; }}
  .sub {{ font-size: 13px; color: #94A3B8; margin-top: 2px; }}
  .tabs {{ display: flex; gap: 10px; }}
  .tab {{ text-decoration: none; color: #94A3B8; background: #0B1120; border: 1px solid #334155; padding: 8px 16px; border-radius: 8px; font-size: 13px; font-weight: 600; }}
  .tab.active {{ color: #0B1120; background: #10E5B2; border-color: #10E5B2; }}
  .wrap {{ max-width: 1380px; margin: 20px auto; padding: 0 24px 28px; }}
  .kpi-grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin-bottom: 18px; }}
  .kpi {{ background: #111A2E; border: 1px solid #1E293B; border-radius: 12px; padding: 16px 18px; }}
  .kpi-k {{ font-size: 12px; text-transform: uppercase; letter-spacing: 0.6px; color: #94A3B8; }}
  .kpi-v {{ font-size: 30px; font-weight: 800; margin: 6px 0 4px; }}
  .kpi-s {{ font-size: 12px; color: #94A3B8; }}
  .mint {{ color: #10E5B2; }} .coral {{ color: #FF5A36; }} .cyan {{ color: #38BDF8; }} .amber {{ color: #F59E0B; }}
  .card {{ background: #111A2E; border: 1px solid #1E293B; border-radius: 12px; padding: 18px 20px; margin-bottom: 16px; }}
  h2 {{ margin: 0 0 12px; font-size: 16px; color: #F8FAFC; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th {{ text-align: left; color: #94A3B8; font-weight: 700; padding: 9px 10px; border-bottom: 1px solid #334155; font-size: 12px; text-transform: uppercase; }}
  td {{ padding: 9px 10px; border-bottom: 1px solid #1E293B; vertical-align: middle; }}
  .row-hi {{ background: rgba(16, 229, 178, 0.08); }}
  .mono {{ font-family: 'DejaVu Sans Mono', monospace; font-size: 12px; color: #CBD5E1; }}
  .trace-txt {{ color: #CBD5E1; font-size: 12.5px; }}
  .badge {{ display: inline-block; padding: 3px 9px; border-radius: 999px; font-size: 11.5px; font-weight: 700; }}
  .badge-mint {{ background: rgba(16, 229, 178, 0.16); color: #10E5B2; border: 1px solid rgba(16, 229, 178, 0.4); }}
  .badge-coral {{ background: rgba(255, 90, 54, 0.16); color: #FF5A36; border: 1px solid rgba(255, 90, 54, 0.4); }}
  .badge-amber {{ background: rgba(245, 158, 11, 0.16); color: #F59E0B; border: 1px solid rgba(245, 158, 11, 0.4); }}
  .badge-cyan {{ background: rgba(56, 189, 248, 0.16); color: #38BDF8; border: 1px solid rgba(56, 189, 248, 0.4); }}
  .badge-slate {{ background: rgba(148, 163, 184, 0.16); color: #CBD5E1; border: 1px solid rgba(148, 163, 184, 0.3); }}
  .bar-bg {{ background: #0B1120; height: 12px; border-radius: 6px; overflow: hidden; border: 1px solid #334155; }}
  .bar-fg {{ background: linear-gradient(90deg, #38BDF8, #10E5B2); height: 100%; }}
  .two-col {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }}
  .box-note {{ background: #0B1120; border: 1px solid #1E293B; border-radius: 10px; padding: 14px 16px; }}
  .box-note h3 {{ margin: 0 0 8px; font-size: 14px; }}
  .box-note p {{ margin: 0; font-size: 13px; color: #CBD5E1; line-height: 1.55; }}
  code {{ background: #1E293B; padding: 2px 6px; border-radius: 4px; color: #10E5B2; }}
</style>
</head>
<body>
  <div class="topbar">
    <div>
      <div class="brand">BeaconPort Logistics · <span>Data Flywheel &amp; Regression Gate Workbench</span></div>
      <div class="sub">SQLite Production Traces (1,200) · fastembed bge-small-en-v1.5 (Local CPU) · FastAPI Port 8593</div>
    </div>
    <div class="tabs">
      <a class="tab {'active' if tab=='overview' else ''}" href="/?tab=overview">1. Flywheel &amp; Traces</a>
      <a class="tab {'active' if tab=='curation' else ''}" href="/?tab=curation">2. Diversity Curation</a>
      <a class="tab {'active' if tab=='ci_gate' else ''}" href="/?tab=ci_gate">3. Regression CI Gate</a>
    </div>
  </div>
  <div class="wrap">{body}</div>
</body>
</html>"""
    return HTMLResponse(page)


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8593, log_level="warning")
