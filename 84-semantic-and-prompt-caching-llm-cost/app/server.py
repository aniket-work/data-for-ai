"""FastAPI LLM Caching Cost & Threshold Lab (Port 8586) — Meridian Parcel Systems.

Serves three interactive views (selectable via ?tab=profiles|traps|prefix):
  1. 3-Profile Cost & Savings Breakdown (Support/FAQ, Mixed Copilot, Long-Tail Analytics)
  2. Threshold (tau) Sweep & False-Positive Poison Trap Inspector
  3. Prompt-Prefix Order Debugger (Bad Order vs Good Order KV Prefix Reuse)
"""
from __future__ import annotations

import json
from pathlib import Path
from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse, JSONResponse

RES_PATH = Path(__file__).resolve().parent.parent / "outputs" / "benchmark_results.json"
DATA = json.loads(RES_PATH.read_text(encoding="utf-8"))

app = FastAPI(title="Meridian Parcel Systems — LLM Caching Cost & Threshold Lab")


@app.get("/api/benchmark")
def get_benchmark():
    return JSONResponse(DATA)


@app.get("/", response_class=HTMLResponse)
def index(tab: str = Query("profiles")):
    profiles = DATA["profiles"]
    sweep = DATA["tau_sweep"]["mixed_copilot"]
    traps = DATA["trap_pair_scores"]
    poisons = DATA["poison_examples"][:6]

    def tab_btn(key: str, label: str) -> str:
        active = "active" if tab == key else ""
        return f'<a href="/?tab={key}" class="tab-btn {active}">{label}</a>'

    # Build Tab 1: 3-Profile Breakdown
    prof_cards = []
    meta_names = {
        "support_faq": ("High-Repetition Support / FAQ", "300 queries · 84% recurring paraphrases · 18 tier traps"),
        "mixed_copilot": ("Mixed Enterprise Copilot", "300 queries · 40% recurring · 60 traps · 40% unique"),
        "long_tail_analytics": ("Long-Tail Ad-Hoc Analytics", "300 queries · 92% unique analytical · 8% repeated KPIs"),
    }
    for pk, (ptitle, psub) in meta_names.items():
        rows_html = ""
        for sk in ["no_cache", "bad_order_prompt", "good_order_prompt", "unguarded_semantic", "layered_hybrid"]:
            r = profiles[pk][sk]
            sav = r["savings_vs_baseline_pct"]
            fp = r["false_positive_rate_pct"]
            sav_cls = "neg" if sav < 0 else ("good" if sav >= 50 else "mid")
            fp_cls = "bad" if fp > 1.5 else ("warn" if fp > 0 else "ok")
            rows_html += (
                f"<tr>"
                f"<td><strong>{r['label']}</strong></td>"
                f"<td class='num'>${r['cost_per_1k_queries_usd']:.2f}</td>"
                f"<td class='num {sav_cls}'>{sav:+.1f}%</td>"
                f"<td class='num'>{r['semantic_hit_rate_pct']:.1f}%</td>"
                f"<td class='num'>{r['prompt_cache_hit_rate_pct']:.1f}%</td>"
                f"<td class='num {fp_cls}'>{fp:.1f}% ({r['false_positives']})</td>"
                f"<td class='num'>{r['p50_latency_ms']:.1f} ms</td>"
                f"</tr>"
            )
        prof_cards.append(
            f"<div class='card'>"
            f"<div class='card-head'><h3>{ptitle}</h3><span class='sub'>{psub}</span></div>"
            f"<table><thead><tr>"
            f"<th>Strategy</th><th class='num'>Cost / 1k</th><th class='num'>Net Savings</th>"
            f"<th class='num'>Sem Hit</th><th class='num'>Prompt Hit</th><th class='num'>FP Poison</th><th class='num'>p50 Lat</th>"
            f"</tr></thead><tbody>{rows_html}</tbody></table>"
            f"</div>"
        )

    tab1_html = (
        "<div class='kpi-row'>"
        f"<div class='kpi'><div class='kl'>Support/FAQ Hybrid Savings</div><div class='kv cyan'>{profiles['support_faq']['layered_hybrid']['savings_vs_baseline_pct']:.1f}%</div><div class='ks'>0.0% FP · 29.5 ms p50</div></div>"
        f"<div class='kpi'><div class='kl'>Mixed Copilot Hybrid Savings</div><div class='kv amber'>{profiles['mixed_copilot']['layered_hybrid']['savings_vs_baseline_pct']:.1f}%</div><div class='ks'>vs 42.0% FP when unguarded</div></div>"
        f"<div class='kpi'><div class='kl'>Long-Tail Analytics Savings</div><div class='kv emerald'>{profiles['long_tail_analytics']['layered_hybrid']['savings_vs_baseline_pct']:.1f}%</div><div class='ks'>91.0% Prompt Hit · 0.0% FP</div></div>"
        f"<div class='kpi'><div class='kl'>Bad Prefix Order Penalty</div><div class='kv rose'>-15.4%</div><div class='ks'>0% hits + 25% write premium</div></div>"
        "</div>"
        + "".join(prof_cards)
    )

    # Build Tab 2: Threshold Sweep & Trap Inspector
    trap_rows = ""
    for tp in traps:
        badge = "<span class='pill ok'>SAFE PARAPHRASE</span>" if tp["safe_to_reuse"] else "<span class='pill bad'>POISON TRAP</span>"
        trap_rows += (
            f"<tr>"
            f"<td><strong>{tp['category']}</strong><br>{badge}</td>"
            f"<td class='mono'>{tp['query_a']}</td>"
            f"<td class='mono'>{tp['query_b']}</td>"
            f"<td class='num strong'>{tp['cosine_similarity']:.4f}</td>"
            f"</tr>"
        )

    sweep_rows = ""
    for r in sweep:
        hl = " class='highlight-row'" if r["tau"] in (0.87, 0.93) else ""
        sweep_rows += (
            f"<tr{hl}>"
            f"<td class='num'><strong>{r['tau']:.2f}</strong></td>"
            f"<td class='num'>{r['unguarded_hit_rate_pct']:.1f}%</td>"
            f"<td class='num bad'>{r['unguarded_fp_rate_pct']:.1f}% ({r['unguarded_fp_count']})</td>"
            f"<td class='num'>{r['hybrid_sem_hit_rate_pct']:.1f}%</td>"
            f"<td class='num'>{r['hybrid_prompt_hit_rate_pct']:.1f}%</td>"
            f"<td class='num {'ok' if r['hybrid_fp_count']==0 else 'warn'}'>{r['hybrid_fp_rate_pct']:.1f}% ({r['hybrid_fp_count']})</td>"
            f"<td class='num good'>{r['hybrid_savings_pct']:.1f}%</td>"
            f"</tr>"
        )

    tab2_html = (
        "<div class='card'>"
        "<div class='card-head'><h3>Real BAAI/bge-small-en-v1.5 Cosine Similarity: Production Trap Pairs vs Safe Paraphrase</h3>"
        "<span class='sub'>All 4 traps score HIGHER than the safe paraphrase (0.8230) — proving why global tau alone fails</span></div>"
        "<table><thead><tr><th>Trap Category</th><th>Incoming Query</th><th>Cached Query</th><th class='num'>Cosine</th></tr></thead>"
        f"<tbody>{trap_rows}</tbody></table></div>"
        "<div class='card'>"
        "<div class='card-head'><h3>Mixed Enterprise Copilot: Threshold Sweep (tau = 0.75 to 0.95)</h3>"
        "<span class='sub'>Partition Key = tenant_id | plan_tier | fiscal_period | entity_scope (+ bypass writes)</span></div>"
        "<table><thead><tr>"
        "<th class='num'>tau</th><th class='num'>Unguarded Hit</th><th class='num'>Unguarded FP</th>"
        "<th class='num'>Hybrid Sem Hit</th><th class='num'>Hybrid Prompt Hit</th><th class='num'>Hybrid FP</th><th class='num'>Hybrid Savings</th>"
        "</tr></thead><tbody>" + sweep_rows + "</tbody></table></div>"
    )

    # Build Tab 3: Prompt-Prefix Order Debugger
    tab3_html = """
    <div class="grid2">
      <div class="card border-rose">
        <div class="card-head">
          <h3 class="rose">BAD Prefix Order (0.0% KV Cache Hit · -15.4% Net Savings)</h3>
          <span class="sub">Dynamic fields placed BEFORE static context break byte-for-byte prefix hash</span>
        </div>
        <pre class="codeblock"><span class="tok-bad">[0001] SYSTEM: Current UTC timestamp: 2026-12-23T05:14:09Z   &lt;-- CHANGES EVERY CALL!</span>
<span class="tok-bad">[0018] SYSTEM: Request ID: req_98a4f1 · User: ops_412       &lt;-- BREAKS KV PREFIX!</span>
<span class="tok-miss">[0034] SYSTEM: Meridian Parcel Systems Policy Handbook (2,100 tokens)  [CACHE MISS]</span>
<span class="tok-miss">[2134] TOOLS:  12 JSON carrier/customs/billing schemas (1,100 tokens)  [CACHE MISS]</span>
<span class="tok-miss">[3234] USER:   "What is the retry backoff schedule for failed webhooks?"</span></pre>
        <div class="metric-strip">
          <div><span>Cached Input Read:</span> <strong class="rose">0 tokens</strong></div>
          <div><span>Cold Prefix Write:</span> <strong class="rose">3,200 tokens (+25% fee)</strong></div>
          <div><span>Cost / 1k Support Queries:</span> <strong class="rose">$18.01 (+15.4% WORSE)</strong></div>
        </div>
      </div>

      <div class="card border-cyan">
        <div class="card-head">
          <h3 class="cyan">GOOD Prefix Order (98.7% KV Cache Hit · +54.4% Net Savings)</h3>
          <span class="sub">Static system prompt + tool schemas + handbook pinned FIRST; dynamic fields LAST</span>
        </div>
        <pre class="codeblock"><span class="tok-hit">[0001] SYSTEM: Meridian Parcel Systems Policy Handbook (2,100 tokens)  [KV CACHE HIT]</span>
<span class="tok-hit">[2101] TOOLS:  12 JSON carrier/customs/billing schemas (1,100 tokens)  [KV CACHE HIT]</span>
<span class="tok-sep">------------------------ CACHE BREAKPOINT (3,200 static tokens) ------------------------</span>
<span class="tok-dyn">[3201] CONTEXT: Timestamp: 2026-12-23T05:14:09Z · User: ops_412       [UNCACHED SUFFIX]</span>
<span class="tok-dyn">[3234] USER:    "What is the retry backoff schedule for failed webhooks?"</span></pre>
        <div class="metric-strip">
          <div><span>Cached Input Read:</span> <strong class="cyan">3,200 tokens (-90% cost)</strong></div>
          <div><span>Warm TTL Window:</span> <strong class="cyan">5 min (98.7% hit rate)</strong></div>
          <div><span>Cost / 1k Support Queries:</span> <strong class="cyan">$7.12 (+54.4% SAVED)</strong></div>
        </div>
      </div>
    </div>
    <div class="card">
      <div class="card-head"><h3>Production Layered Architecture Checklist (Meridian Parcel Systems)</h3><span class="sub">Order of operations on every incoming request</span></div>
      <div class="flow-row">
        <div class="flow-box"><strong>1. Request Guard</strong><br>Extract tenant, plan, fiscal period, entity ID; bypass writes</div>
        <div class="flow-arrow">&rarr;</div>
        <div class="flow-box"><strong>2. Guarded Semantic Cache</strong><br>BGE-small (29.5 ms CPU) + partition key + tau &ge; 0.88</div>
        <div class="flow-arrow">&rarr;</div>
        <div class="flow-box"><strong>3. Stable-Prefix Prompt Cache</strong><br>On miss: static handbook + tools FIRST, dynamic suffix LAST</div>
        <div class="flow-arrow">&rarr;</div>
        <div class="flow-box"><strong>4. Telemetry &amp; Audit</strong><br>Log hit rate, FP audits, TTL churn &amp; net $/1k queries</div>
      </div>
    </div>
    """

    body_content = tab1_html if tab == "profiles" else (tab2_html if tab == "traps" else tab3_html)

    html_doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Meridian Parcel Systems — LLM Caching Cost &amp; Threshold Lab</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #0B1120; color: #F8FAFC; }}
  .wrap {{ max-width: 1380px; margin: 0 auto; padding: 20px 26px 32px; }}
  header {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #1E293B; padding-bottom: 14px; margin-bottom: 18px; }}
  .brand h1 {{ margin: 0; font-size: 22px; color: #F8FAFC; }}
  .brand p {{ margin: 4px 0 0; font-size: 13px; color: #94A3B8; }}
  .badge {{ background: #13213C; border: 1px solid #06B6D4; color: #06B6D4; padding: 6px 12px; border-radius: 999px; font-size: 12px; font-weight: 700; }}
  .tabs {{ display: flex; gap: 10px; margin-bottom: 18px; }}
  .tab-btn {{ text-decoration: none; padding: 9px 16px; border-radius: 8px; font-size: 13px; font-weight: 700; background: #111A2E; color: #94A3B8; border: 1px solid #1E293B; }}
  .tab-btn.active {{ background: #0E293D; color: #06B6D4; border-color: #06B6D4; }}
  .kpi-row {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin-bottom: 18px; }}
  .kpi {{ background: #111A2E; border: 1px solid #1E293B; border-radius: 10px; padding: 14px 16px; }}
  .kl {{ font-size: 12px; color: #94A3B8; font-weight: 600; }}
  .kv {{ font-size: 28px; font-weight: 800; margin: 4px 0; }}
  .ks {{ font-size: 12px; color: #CBD5E1; }}
  .cyan {{ color: #06B6D4; }} .amber {{ color: #F59E0B; }} .emerald {{ color: #10B981; }} .rose {{ color: #F43F5E; }}
  .card {{ background: #111A2E; border: 1px solid #1E293B; border-radius: 10px; padding: 14px 18px; margin-bottom: 14px; }}
  .border-rose {{ border-color: #F43F5E; }} .border-cyan {{ border-color: #06B6D4; }}
  .card-head {{ display: flex; justify-content: space-between; align-items: baseline; margin-bottom: 10px; }}
  .card-head h3 {{ margin: 0; font-size: 15px; }}
  .sub {{ font-size: 12px; color: #94A3B8; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12.5px; }}
  th, td {{ padding: 7px 10px; border-bottom: 1px solid #1E293B; text-align: left; }}
  th {{ color: #94A3B8; font-weight: 700; background: #0E1629; }}
  .num {{ text-align: right; font-variant-numeric: tabular-nums; }}
  .good, .ok {{ color: #10B981; font-weight: 700; }}
  .neg, .bad {{ color: #F43F5E; font-weight: 700; }}
  .warn, .mid {{ color: #F59E0B; font-weight: 700; }}
  .strong {{ font-weight: 800; color: #F8FAFC; }}
  .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; color: #E2E8F0; }}
  .pill {{ display: inline-block; margin-top: 3px; padding: 2px 7px; border-radius: 999px; font-size: 10px; font-weight: 800; }}
  .pill.bad {{ background: rgba(244,63,94,0.18); color: #FB7185; border: 1px solid #F43F5E; }}
  .pill.ok {{ background: rgba(16,185,129,0.18); color: #34D399; border: 1px solid #10B981; }}
  .highlight-row {{ background: rgba(6,182,212,0.12); }}
  .grid2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-bottom: 14px; }}
  .codeblock {{ background: #080E1B; border: 1px solid #1E293B; border-radius: 8px; padding: 12px; font-size: 12px; line-height: 1.55; overflow-x: auto; margin: 8px 0 12px; }}
  .tok-bad {{ color: #FB7185; font-weight: 700; }}
  .tok-miss {{ color: #94A3B8; }}
  .tok-hit {{ color: #34D399; font-weight: 700; }}
  .tok-sep {{ color: #F59E0B; font-weight: 700; }}
  .tok-dyn {{ color: #38BDF8; }}
  .metric-strip {{ display: flex; justify-content: space-between; font-size: 12.5px; padding-top: 8px; border-top: 1px solid #1E293B; }}
  .flow-row {{ display: flex; align-items: center; gap: 10px; margin-top: 8px; }}
  .flow-box {{ flex: 1; background: #0B1324; border: 1px solid #1E293B; border-radius: 8px; padding: 10px 12px; font-size: 12px; line-height: 1.45; }}
  .flow-arrow {{ font-size: 20px; color: #06B6D4; font-weight: 800; }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div class="brand">
      <h1>LLM Caching Cost &amp; Threshold Lab — Meridian Parcel Systems</h1>
      <p>900-Query Local CPU Traffic Replay · BAAI/bge-small-en-v1.5 (29.5 ms CPU) · Semantic vs KV Prompt Caching</p>
    </div>
    <div class="badge">PORT 8586 · LOCAL BENCHMARK</div>
  </header>
  <nav class="tabs">
    {tab_btn("profiles", "1. 3-Profile Cost Breakdown")}
    {tab_btn("traps", "2. Tau Sweep & Trap Inspector")}
    {tab_btn("prefix", "3. Prompt-Prefix Order Debugger")}
  </nav>
  {body_content}
</div>
</body>
</html>"""
    return HTMLResponse(html_doc)
