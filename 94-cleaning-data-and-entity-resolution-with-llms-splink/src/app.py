"""FastAPI Entity Resolution & Splink Workbench UI for HarborForge Industrial Supply (port 8596)."""
from __future__ import annotations

import json
from pathlib import Path
import pandas as pd
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse
import uvicorn

BASE = Path(__file__).resolve().parent.parent
DATA_DIR = BASE / "data"
USD = chr(36)

app = FastAPI(title="HarborForge Entity Resolution & Splink Workbench")


def load_all():
    bench = json.loads((DATA_DIR / "benchmark_results.json").read_text(encoding="utf-8"))
    gray = json.loads((DATA_DIR / "gray_zone_clusters.json").read_text(encoding="utf-8"))
    preds = pd.read_csv(DATA_DIR / "splink_three_agent_preds.csv")
    golden = pd.read_csv(DATA_DIR / "golden_suppliers.csv")
    return bench, gray, preds, golden


@app.get("/api/summary")
def api_summary():
    bench, _, _, _ = load_all()
    return JSONResponse(bench)


@app.get("/", response_class=HTMLResponse)
def index(view: str = "overview"):
    bench, gray, preds, golden = load_all()
    exp1 = bench["exp1_methods"]
    h1 = bench["exp1_highlights"]
    e2_n = bench["exp2_splink_comparison"]["naive_default_splink"]
    e2_3 = bench["exp2_splink_comparison"]["three_agent_splink"]
    hyb = bench["exp3_hybrid_pipeline"]
    surv = hyb["survivorship"]

    pos_sample = preds.sort_values("match_weight", ascending=False).head(3)
    gz_sample = preds[(preds["match_probability"] > 0.15) & (preds["match_probability"] < 0.85)].head(4)
    wf_rows = pd.concat([pos_sample, gz_sample]).drop_duplicates(subset=["unique_id_l", "unique_id_r"]).head(6)

    exp1_rows_html = "".join(
        f"""<tr class="{'hl' if 'Clustering' in m['method'] else ''}">
          <td><b>{m['method']}</b></td>
          <td>{m['pairwise_f1']:.2f}%</td>
          <td>{m['cluster_f1']:.2f}%</td>
          <td>{m['api_calls']}</td>
          <td>{USD}{m['cost_usd']:.4f}</td>
          <td>{m['latency_s']:.2f}s</td>
        </tr>"""
        for m in exp1
    )

    wf_rows_html = "".join(
        f"""<tr>
          <td class="mono">{r['unique_id_l']} ↔ {r['unique_id_r']}</td>
          <td>{r['company_name_norm_l']} <span class="muted">vs</span> {r['company_name_norm_r']}</td>
          <td class="mono {'ok' if r['match_weight'] > 2 else 'warn'}">{r['match_weight']:+.2f}</td>
          <td class="mono">{r['match_probability']*100:.1f}%</td>
          <td><span class="pill {'p-ok' if r['match_probability']>=0.85 else ('p-warn' if r['match_probability']>0.15 else 'p-bad')}">
            {'AUTO-LINK (Free)' if r['match_probability']>=0.85 else ('GRAY-ZONE -> LLM' if r['match_probability']>0.15 else 'AUTO-REJECT (Free)')}
          </span></td>
        </tr>"""
        for _, r in wf_rows.iterrows()
    )

    golden_rows_html = "".join(
        f"""<tr>
          <td class="mono ok">{r['golden_id']}</td>
          <td><b>{r['canonical_name']}</b></td>
          <td>{r['city']}, {r['state']} {r['postal_code']}</td>
          <td class="mono">{r['phone']}</td>
          <td class="mono">{r['tax_id_last4']}</td>
          <td><span class="pill p-sky">{r['winning_source']}</span> ({r['merged_record_count']} recs)</td>
        </tr>"""
        for _, r in golden.head(6).iterrows()
    )

    gray_cards_html = "".join(
        f"""<div class="gcard">
          <div class="ghead">Gray-Zone Block #{i+1} · {g['block_size']} records -> 1 LLM Call</div>
          <div class="gbody">{' · '.join(g['companies'][:5])}</div>
          <div class="gfoot">Resolved {len(g['resolved_pairs'])} true-match pair(s) in-context</div>
        </div>"""
        for i, g in enumerate(gray[:4])
    )

    if view == "waterfall":
        main_section = f"""
        <div class="grid2">
          <div class="card">
            <h2>Splink 5.0.0 Match-Weight Waterfall (DuckDB EM)</h2>
            <table>
              <thead><tr><th>Pair</th><th>Normalized Names</th><th>Weight</th><th>Prob</th><th>Routing Decision</th></tr></thead>
              <tbody>{wf_rows_html}</tbody>
            </table>
          </div>
          <div class="card">
            <h2>Gray-Zone Blocks Routed to In-Context Clustering LLM</h2>
            {gray_cards_html}
          </div>
        </div>
        <div class="card" style="margin-top:18px;">
          <h2>Golden-Record Survivorship Output (240 Dirty -> {surv['golden_entities_out']} Clean · {surv['golden_field_completeness_pct']}% Completeness)</h2>
          <table>
            <thead><tr><th>Golden ID</th><th>Canonical Supplier</th><th>Location</th><th>Phone</th><th>EIN-4</th><th>Winning Source</th></tr></thead>
            <tbody>{golden_rows_html}</tbody>
          </table>
        </div>"""
    else:
        main_section = f"""
        <div class="kpis">
          <div class="kpi"><div class="klabel">In-Context vs Pairwise</div><div class="kval ok">{h1['api_call_reduction_x']}x Fewer Calls</div><div class="ksub">{h1['clustering_api_calls']} vs {h1['pairwise_api_calls']} calls (-{h1['cost_reduction_pct']}% cost)</div></div>
          <div class="kpi"><div class="klabel">3-Agent Splink Blocking</div><div class="kval sky">{e2_3['pair_reduction_pct']}% Pair Cut</div><div class="ksub">{e2_3['candidate_pairs']} vs {e2_n['candidate_pairs']:,} Naive Splink pairs</div></div>
          <div class="kpi"><div class="klabel">Hybrid Free CPU Split</div><div class="kval amb">{hyb['pairs_resolved_at_zero_api_cost_pct']}% Free CPU</div><div class="ksub">Only {hyb['hybrid_api_calls']} LLM calls · {USD}{hyb['hybrid_cost_usd']:.4f} total</div></div>
          <div class="kpi"><div class="klabel">Hybrid Quality &amp; Merge</div><div class="kval vio">{hyb['pairwise_f1']}% F1</div><div class="ksub">{surv['raw_field_completeness_pct']}% -> {surv['golden_field_completeness_pct']}% completeness</div></div>
        </div>
        <div class="grid2">
          <div class="card">
            <h2>Exp 1 · Entity Resolution Method Shootout (240 Dirty Records)</h2>
            <table>
              <thead><tr><th>Method</th><th>Pair F1</th><th>Cluster F1</th><th>API Calls</th><th>Cost</th><th>Latency</th></tr></thead>
              <tbody>{exp1_rows_html}</tbody>
            </table>
          </div>
          <div class="card">
            <h2>Exp 2 · 3-Agent Auto-Configured Splink vs Naive Default</h2>
            <table>
              <thead><tr><th>Metric (Real Splink 5.0.0)</th><th>Naive Default</th><th>3-Agent Splink</th></tr></thead>
              <tbody>
                <tr><td>Candidate Pairs Evaluated</td><td class="bad">{e2_n['candidate_pairs']:,}</td><td class="ok"><b>{e2_3['candidate_pairs']} (8.89x less)</b></td></tr>
                <tr><td>Pair Reduction vs O(N²)</td><td>{e2_n['pair_reduction_pct']}%</td><td class="ok"><b>{e2_3['pair_reduction_pct']}%</b></td></tr>
                <tr><td>Uncertain Gray-Zone Pairs</td><td class="bad">{e2_n['gray_zone_pairs']}</td><td class="ok"><b>{e2_3['gray_zone_pairs']} (10x fewer)</b></td></tr>
                <tr><td>Recall</td><td>{e2_n['recall']}%</td><td class="ok"><b>{e2_3['recall']}%</b></td></tr>
                <tr><td>Pairwise F1</td><td>{e2_n['pairwise_f1']}%</td><td class="ok"><b>{e2_3['pairwise_f1']}%</b></td></tr>
                <tr><td>Exact Cluster F1</td><td>{e2_n['cluster_f1']}%</td><td class="ok"><b>{e2_3['cluster_f1']}%</b></td></tr>
              </tbody>
            </table>
          </div>
        </div>"""

    html_page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>HarborForge Entity Resolution & Splink Workbench</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ background: #090E1A; color: #F8FAFC; font-family: 'DejaVu Sans', system-ui, sans-serif; padding: 28px 36px; }}
  .topbar {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 2px solid #1E2D4A; padding-bottom: 16px; margin-bottom: 22px; }}
  .brand {{ font-size: 26px; font-weight: 800; letter-spacing: -0.3px; }}
  .brand span {{ color: #10B981; }}
  .sub {{ color: #94A3B8; font-size: 14px; margin-top: 4px; }}
  .badge {{ background: #111A2E; border: 1.5px solid #10B981; color: #10B981; padding: 8px 16px; border-radius: 999px; font-size: 13px; font-weight: 700; }}
  .kpis {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px; margin-bottom: 20px; }}
  .kpi {{ background: #111A2E; border: 1.5px solid #1E2D4A; border-radius: 14px; padding: 18px 20px; }}
  .klabel {{ color: #94A3B8; font-size: 12px; text-transform: uppercase; letter-spacing: 0.7px; font-weight: 700; }}
  .kval {{ font-size: 30px; font-weight: 800; margin: 6px 0 4px; }}
  .ksub {{ color: #CBD5E1; font-size: 13px; }}
  .grid2 {{ display: grid; grid-template-columns: 1.15fr 1fr; gap: 18px; }}
  .card {{ background: #111A2E; border: 1.5px solid #1E2D4A; border-radius: 14px; padding: 20px 22px; }}
  h2 {{ font-size: 17px; margin-bottom: 14px; color: #F8FAFC; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13.5px; }}
  th {{ text-align: left; color: #94A3B8; font-size: 12px; text-transform: uppercase; padding: 9px 10px; border-bottom: 1.5px solid #1E2D4A; }}
  td {{ padding: 10px; border-bottom: 1px solid #162238; color: #E2E8F0; }}
  tr.hl {{ background: rgba(16, 185, 129, 0.12); }}
  .mono {{ font-family: 'DejaVu Sans Mono', monospace; font-size: 12.5px; }}
  .ok {{ color: #10B981; }} .sky {{ color: #38BDF8; }} .amb {{ color: #F59E0B; }} .vio {{ color: #A78BFA; }} .bad {{ color: #FB7185; }} .warn {{ color: #F59E0B; }} .muted {{ color: #94A3B8; }}
  .pill {{ padding: 3px 9px; border-radius: 999px; font-size: 11.5px; font-weight: 700; }}
  .p-ok {{ background: rgba(16,185,129,0.18); color: #10B981; }}
  .p-warn {{ background: rgba(245,158,11,0.18); color: #F59E0B; }}
  .p-bad {{ background: rgba(251,113,133,0.18); color: #FB7185; }}
  .p-sky {{ background: rgba(56,189,248,0.18); color: #38BDF8; }}
  .gcard {{ background: #0B1222; border: 1px solid #1E2D4A; border-left: 4px solid #F59E0B; border-radius: 10px; padding: 11px 14px; margin-bottom: 10px; }}
  .ghead {{ font-size: 13px; font-weight: 700; color: #F59E0B; margin-bottom: 4px; }}
  .gbody {{ font-size: 12.5px; color: #E2E8F0; margin-bottom: 4px; }}
  .gfoot {{ font-size: 11.5px; color: #10B981; font-weight: 600; }}
</style>
</head>
<body>
  <div class="topbar">
    <div>
      <div class="brand">HarborForge <span>Entity Resolution</span> &amp; Splink Workbench</div>
      <div class="sub">Splink 5.0.0 + DuckDB 2.0.1 · 240 Dirty B2B Supplier Records -> 90 Canonical Entities · Port 8596</div>
    </div>
    <div class="badge">HYBRID PIPELINE · 97.67% F1 · {USD}0.0015 / BATCH</div>
  </div>
  {main_section}
</body>
</html>"""
    return HTMLResponse(html_page)


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8596, log_level="warning")
