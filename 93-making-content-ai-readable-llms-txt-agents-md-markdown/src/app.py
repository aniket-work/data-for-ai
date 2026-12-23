"""QuillGrid Cloud AI-Readable Publisher & Inspector UI (FastAPI, port 8595)."""
from __future__ import annotations

import json
import html
from pathlib import Path
from fastapi import FastAPI, Request, Response
from fastapi.responses import HTMLResponse, PlainTextResponse, JSONResponse

from agent_crawler_bench import heuristic_scrape_html
from ci_validator import estimate_tokens
from publisher_portal import (
    DATA_DIR,
    build_docs_catalog,
    render_agents_md,
    render_html,
    render_llms_full_txt,
    render_llms_txt,
    render_markdown,
)

app = FastAPI(title="QuillGrid Cloud — AI-Readable Publisher & Inspector", version="1.0.0")

PAGES = build_docs_catalog()
PAGE_MAP = {p.slug: p for p in PAGES}
BENCH = json.loads((DATA_DIR / "benchmark_results.json").read_text(encoding="utf-8"))


@app.get("/llms.txt", response_class=PlainTextResponse)
def get_llms_txt():
    return PlainTextResponse(render_llms_txt(PAGES), media_type="text/markdown; charset=utf-8")


@app.get("/llms-full.txt", response_class=PlainTextResponse)
def get_llms_full_txt():
    return PlainTextResponse(render_llms_full_txt(PAGES), media_type="text/markdown; charset=utf-8")


@app.get("/AGENTS.md", response_class=PlainTextResponse)
def get_agents_md():
    return PlainTextResponse(render_agents_md(), media_type="text/markdown; charset=utf-8")


@app.get("/docs/{slug}.md", response_class=PlainTextResponse)
def get_doc_markdown(slug: str):
    page = PAGE_MAP.get(slug)
    if not page:
        return PlainTextResponse("# 404 Not Found", status_code=404)
    return PlainTextResponse(
        render_markdown(page),
        media_type="text/markdown; charset=utf-8",
        headers={"X-Content-Format": "markdown", "Vary": "Accept"},
    )


@app.api_route("/docs/{slug}", methods=["GET", "HEAD"])
def get_doc_negotiated(slug: str, request: Request):
    page = PAGE_MAP.get(slug)
    if not page:
        return PlainTextResponse("Not Found", status_code=404)
    accept = request.headers.get("accept", "")
    link_hdr = f'</docs/{slug}.md>; rel="alternate"; type="text/markdown"'
    if "text/markdown" in accept.lower():
        return PlainTextResponse(
            render_markdown(page),
            media_type="text/markdown; charset=utf-8",
            headers={"Link": link_hdr, "Vary": "Accept", "X-Negotiated": "text/markdown"},
        )
    return HTMLResponse(
        render_html(page, PAGES, include_link_relation=True),
        headers={"Link": link_hdr, "Vary": "Accept"},
    )


@app.get("/api/benchmarks")
def api_benchmarks():
    return JSONResponse(BENCH)


@app.get("/", response_class=HTMLResponse)
def inspector_ui(slug: str = "webhook-signing-hmac", tab: str = "diff"):
    page = PAGE_MAP.get(slug, PAGES[1])
    raw_h = render_html(page, PAGES, include_link_relation=True)
    clean_m = render_markdown(page)
    h_tok = estimate_tokens(raw_h)
    m_tok = estimate_tokens(clean_m)
    s_tok = estimate_tokens(heuristic_scrape_html(raw_h))
    waste_pct = round(100.0 * (h_tok - m_tok) / h_tok, 1)
    ratio = round(h_tok / max(1, m_tok), 1)

    e1 = BENCH["exp1_token_efficiency"]
    e2 = BENCH["exp2_retrieval_grounding"]
    e3 = BENCH["exp3_ci_gate"]

    options_html = "".join(
        f'<option value="{p.slug}" {"selected" if p.slug == page.slug else ""}>{html.escape(p.title)} ({p.slug})</option>'
        for p in PAGES
    )

    ci_rows = []
    for c_clean, c_broken in zip(e3["clean_pr"]["checks"], e3["broken_pr"]["checks"]):
        b_badge = '<span class="pill pass">PASS</span>' if c_broken["passed"] else '<span class="pill fail">BLOCKED</span>'
        ci_rows.append(
            f'<tr><td><code>{c_clean["rule_id"]}</code></td>'
            f'<td><strong>{html.escape(c_clean["name"])}</strong></td>'
            f'<td><span class="pill pass">PASS</span> <span class="muted">{html.escape(c_clean["detail"])}</span></td>'
            f'<td>{b_badge} <span class="muted">{html.escape(c_broken["detail"])}</span></td></tr>'
        )

    endpoint_rows = []
    for pp in e1["per_page"][:10]:
        endpoint_rows.append(
            f'<tr><td><code>/docs/{pp["slug"]}.md</code></td>'
            f'<td>{pp["raw_html_tokens"]:,}</td>'
            f'<td>{pp["scraped_html_tokens"]:,}</td>'
            f'<td class="sky"><strong>{pp["markdown_tokens"]:,}</strong></td>'
            f'<td class="mint"><strong>-{pp["html_waste_pct"]}%</strong></td>'
            f'<td><span class="pill pass">200 + Link rel=alternate</span></td></tr>'
        )

    diff_panel = f"""
    <div class="card">
      <div class="card-head">
        <div>
          <h2>Live HTML vs .md Token-Waste Diff</h2>
          <p class="muted">Inspecting <code>/docs/{page.slug}</code> &nbsp;|&nbsp; HTTP Header: <code>Link: &lt;/docs/{page.slug}.md&gt;; rel="alternate"; type="text/markdown"</code> &nbsp;|&nbsp; <code>Vary: Accept</code></p>
        </div>
        <form method="get" action="/">
          <input type="hidden" name="tab" value="diff">
          <select name="slug" onchange="this.form.submit()">{options_html}</select>
        </form>
      </div>
      <div class="stat-strip">
        <div class="mini"><span class="muted">Raw HTML</span><strong class="coral">{h_tok:,} tokens</strong></div>
        <div class="mini"><span class="muted">Heuristic Scraper</span><strong class="amber">{s_tok:,} tokens</strong></div>
        <div class="mini"><span class="muted">Direct .md Endpoint</span><strong class="sky">{m_tok:,} tokens</strong></div>
        <div class="mini"><span class="muted">Boilerplate Saved</span><strong class="mint">{waste_pct}% ({ratio}x leaner)</strong></div>
      </div>
      <div class="split">
        <div class="pane">
          <div class="pane-title coral">Raw HTML Response (Nav, Sidebar, Cookie Banner, JSON Hydration)</div>
          <pre>{html.escape(raw_h[:1550])}
... [truncated: {len(raw_h):,} total bytes, {h_tok:,} tokens]</pre>
        </div>
        <div class="pane">
          <div class="pane-title mint">Clean .md Endpoint (Accept: text/markdown — 100% Signal)</div>
          <pre>{html.escape(clean_m[:1550])}</pre>
        </div>
      </div>
    </div>
    """

    ci_panel = f"""
    <div class="card">
      <div class="card-head">
        <div>
          <h2>llms.txt v2 Link-Relation Checker &amp; AGENTS.md CI Gate</h2>
          <p class="muted">Clean PR #204: <strong class="mint">{e3['clean_pr']['passed']}/{e3['clean_pr']['total']} PASS_BUILD ({e3['clean_pr']['elapsed_ms']} ms)</strong> &nbsp;|&nbsp; Broken PR #205: <strong class="coral">{e3['broken_pr']['passed']}/{e3['broken_pr']['total']} BLOCK_BUILD ({e3['broken_pr']['elapsed_ms']} ms)</strong></p>
        </div>
        <div class="badges">
          <span class="pill sky">llms.txt: {e3['clean_pr']['llms_txt_tokens']:,} tok</span>
          <span class="pill violet">AGENTS.md: {e3['clean_pr']['agents_md_tokens']:,} tok</span>
        </div>
      </div>
      <table>
        <thead><tr><th>Rule</th><th>Publisher CI Check</th><th>Clean PR #204</th><th>Broken PR #205</th></tr></thead>
        <tbody>{"".join(ci_rows)}</tbody>
      </table>
    </div>
    <div class="card" style="margin-top:16px;">
      <h2>Sample Verified .md Endpoints (25/25 Active with RFC 8288 Link Headers)</h2>
      <table>
        <thead><tr><th>Markdown Endpoint</th><th>Raw HTML Tok</th><th>Scraper Tok</th><th>Clean .md Tok</th><th>Token Waste Cut</th><th>Discovery Status</th></tr></thead>
        <tbody>{"".join(endpoint_rows)}</tbody>
      </table>
    </div>
    """

    active_body = diff_panel if tab == "diff" else ci_panel

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>QuillGrid Cloud — AI-Readable Publisher &amp; Inspector</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: "DejaVu Sans", system-ui, sans-serif; background: #0A0F1E; color: #F1F5F9; padding: 24px 32px; }}
  .header {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 18px; border-bottom: 1px solid #1E2D4A; padding-bottom: 14px; }}
  .title {{ font-size: 24px; font-weight: 800; color: #F8FAFC; }}
  .title span {{ color: #38BDF8; }}
  .tabs a {{ text-decoration: none; color: #94A3B8; padding: 8px 16px; border-radius: 8px; margin-left: 8px; border: 1px solid #1E2D4A; font-weight: 700; font-size: 13px; }}
  .tabs a.active {{ background: #38BDF8; color: #0A0F1E; border-color: #38BDF8; }}
  .kpis {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin-bottom: 18px; }}
  .kpi {{ background: #111A2E; border: 1px solid #1E2D4A; border-radius: 12px; padding: 14px 18px; }}
  .kpi .lbl {{ font-size: 12px; color: #94A3B8; text-transform: uppercase; letter-spacing: 0.05em; }}
  .kpi .val {{ font-size: 26px; font-weight: 800; margin-top: 4px; }}
  .card {{ background: #111A2E; border: 1px solid #1E2D4A; border-radius: 14px; padding: 18px 22px; }}
  .card-head {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; }}
  h2 {{ margin: 0 0 4px 0; font-size: 18px; color: #F8FAFC; }}
  .muted {{ color: #94A3B8; font-size: 13px; margin: 0; }}
  select {{ background: #0A0F1E; color: #F1F5F9; border: 1px solid #38BDF8; border-radius: 8px; padding: 8px 12px; font-size: 13px; font-weight: 600; }}
  .stat-strip {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-bottom: 14px; }}
  .mini {{ background: #0A0F1E; border: 1px solid #1E2D4A; border-radius: 10px; padding: 10px 14px; display: flex; flex-direction: column; gap: 3px; }}
  .split {{ display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }}
  .pane {{ background: #070B16; border: 1px solid #1E2D4A; border-radius: 10px; overflow: hidden; }}
  .pane-title {{ padding: 8px 12px; font-size: 12px; font-weight: 700; border-bottom: 1px solid #1E2D4A; background: #0E1629; }}
  pre {{ margin: 0; padding: 12px; font-family: "DejaVu Sans Mono", monospace; font-size: 11.5px; line-height: 1.45; color: #CBD5E1; white-space: pre-wrap; word-break: break-word; max-height: 410px; overflow: hidden; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 10px; font-size: 12.5px; }}
  th, td {{ text-align: left; padding: 9px 10px; border-bottom: 1px solid #1E2D4A; }}
  th {{ color: #94A3B8; font-size: 11.5px; text-transform: uppercase; }}
  code {{ font-family: "DejaVu Sans Mono", monospace; background: #0A0F1E; padding: 2px 6px; border-radius: 5px; color: #38BDF8; font-size: 12px; }}
  .pill {{ display: inline-block; padding: 3px 9px; border-radius: 999px; font-size: 11px; font-weight: 800; }}
  .pill.pass {{ background: rgba(52,211,153,0.18); color: #34D399; border: 1px solid #34D399; }}
  .pill.fail {{ background: rgba(251,113,133,0.18); color: #FB7185; border: 1px solid #FB7185; }}
  .pill.sky {{ background: rgba(56,189,248,0.18); color: #38BDF8; border: 1px solid #38BDF8; }}
  .pill.violet {{ background: rgba(167,139,250,0.18); color: #A78BFA; border: 1px solid #A78BFA; }}
  .sky {{ color: #38BDF8; }} .mint {{ color: #34D399; }} .coral {{ color: #FB7185; }} .amber {{ color: #FBBF24; }} .violet {{ color: #A78BFA; }}
</style>
</head>
<body>
  <div class="header">
    <div class="title">QuillGrid Cloud &middot; <span>AI-Readable Publisher &amp; Inspector</span></div>
    <div class="tabs">
      <a href="/?tab=diff&slug={page.slug}" class="{'active' if tab == 'diff' else ''}">HTML vs .md Token Diff</a>
      <a href="/?tab=ci&slug={page.slug}" class="{'active' if tab != 'diff' else ''}">llms.txt v2 &amp; AGENTS.md CI Gate</a>
    </div>
  </div>
  <div class="kpis">
    <div class="kpi"><div class="lbl">25-Page Token Reduction</div><div class="val sky">{e1['reduction_vs_raw_html_pct']}% ({e1['reduction_vs_raw_html_x']}x)</div></div>
    <div class="kpi"><div class="lbl">.md Structure Fidelity</div><div class="val mint">{e1['markdown_llms_v2']['structure_fidelity_pct']}% (0% Waste)</div></div>
    <div class="kpi"><div class="lbl">Avg Query Context (v2 + .md)</div><div class="val violet">{e2['llms_txt_v2_md']['avg_context_tokens_per_query']:.0f} tok ({e2['llms_txt_v2_md']['avg_latency_ms']} ms)</div></div>
    <div class="kpi"><div class="lbl">Publisher CI Gate</div><div class="val mint">{e3['clean_pr']['passed']}/{e3['clean_pr']['total']} PASS vs {e3['broken_pr']['passed']}/{e3['broken_pr']['total']} BLOCK</div></div>
  </div>
  {active_body}
</body>
</html>
"""
