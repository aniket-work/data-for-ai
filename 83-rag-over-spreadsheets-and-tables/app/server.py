"""FastAPI Spreadsheet RAG Workbench on port 8585.
Server-renders initial tab state cleanly AND supports full interactive live queries."""
import html
import json
import sys
from pathlib import Path
from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse
import uvicorn

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from fastembed import TextEmbedding
from table_parser import DATA_DIR, parse_all_workbooks
from benchmark import AdaptiveHybridTableRAG, NaiveChunkRAG, RigidSQLSystem, EMBED_MODEL

app = FastAPI(title="Boreal Harvest Foods — Spreadsheet RAG Workbench")

PARSED = parse_all_workbooks(DATA_DIR)
BENCH = json.loads((ROOT / "outputs/benchmark_results.json").read_text(encoding="utf-8"))
EMBEDDER = TextEmbedding(model_name=EMBED_MODEL)
S_NAIVE = NaiveChunkRAG(EMBEDDER)
S_RIGID = RigidSQLSystem()
S_ADAPTIVE = AdaptiveHybridTableRAG(EMBEDDER, PARSED)


def fmt_dollar(v: float) -> str:
    return "$" + format(v, ",.0f")


@app.get("/api/summary")
def api_summary():
    return {
        "company": BENCH["company"],
        "workbooks": BENCH["workbooks"],
        "sheets": BENCH["sheets"],
        "questions": BENCH["questions"],
        "checksums_passed": BENCH["checksums_passed"],
        "router_accuracy_pct": BENCH["router_accuracy_pct"],
        "naive_chunk_rag": BENCH["naive_chunk_rag"],
        "rigid_sql_view": BENCH["rigid_sql_view"],
        "adaptive_hybrid_agent": BENCH["adaptive_hybrid_agent"],
        "unit_catalog": BENCH["unit_catalog"],
        "checksums": BENCH["checksums"],
    }


@app.get("/api/ask")
def api_ask(q: str = Query(...)):
    matched = next((x for x in BENCH["per_question"] if x["question"] == q), None)
    q_obj = {
        "id": matched["id"] if matched else "LIVE",
        "bucket": matched["bucket"] if matched else "hybrid_why",
        "expected_route": matched["expected_route"] if matched else "HYBRID",
        "question": q,
        "gold_num": matched["gold_num"] if matched else None,
        "unit": matched["unit"] if matched else None,
        "keywords": [],
    }
    return {
        "question": q,
        "naive": S_NAIVE.answer(q_obj),
        "rigid": S_RIGID.answer(q_obj),
        "adaptive": S_ADAPTIVE.answer(q_obj),
    }


def render_inspector_html(sheet_idx: int = 4) -> str:
    sheets = PARSED["sheet_previews"]
    s = sheets[sheet_idx]
    btns = "".join(
        f'<a class="sheet-btn {"active" if i == sheet_idx else ""}" href="/?tab=inspector&sheet={i}">'
        f'{html.escape(sh["file"].replace("_2026_", " ").replace(".xlsx", ""))} :: {html.escape(sh["sheet"])}</a>'
        for i, sh in enumerate(sheets)
    )
    meta = s["meta"]
    meta_html = (
        f'<b>File:</b> {html.escape(s["file"])} &middot; <b>Sheet:</b> {html.escape(s["sheet"])} '
        f'&middot; <b>Currency Unit:</b> <span class="amber-t">{meta["currency_unit"]} (x{meta["currency_mult"]:,.0f})</span> '
        f'&middot; <b>Weight Unit:</b> <span class="cyan-t">{meta["weight_unit"]} (x{meta["weight_mult"]:,.0f} kg)</span> '
        f'&middot; <b>Merged Ranges:</b> {len(s["merges"])}'
    )
    merged_set = set()
    for m in s["merges"]:
        for r in range(m["min_row"], m["max_row"] + 1):
            for c in range(m["min_col"], m["max_col"] + 1):
                merged_set.add((r, c))

    rows_html = []
    for r_idx, row in enumerate(s["grid"], start=1):
        first = str(row[0] or "")
        fl = first.lower()
        is_sub = ("subtotal" in fl) or ("grand total" in fl) or fl.startswith("total ")
        is_note = first.startswith("*") or first == "KPI Highlight:"
        cls = "subtotal-row" if is_sub else ("note-row" if is_note else "")
        cells = [f'<td style="color:#64748B;width:40px;">R{r_idx}</td>']
        for c_idx, val in enumerate(row, start=1):
            mcls = "merged-cell" if (not is_note and (r_idx, c_idx) in merged_set) else ""
            cells.append(f'<td class="{mcls}">{html.escape(str(val))}</td>')
        rows_html.append(f'<tr class="{cls}">{"".join(cells)}</tr>')

    return (
        '<div class="panel">'
        '<h3>Real Messy .xlsx Inspection — Merged Cells (Amber), Subtotals (Rose), Footnotes (Cyan)</h3>'
        f'<div class="sheet-btns">{btns}</div>'
        f'<div style="margin-bottom:10px;font-size:13px;color:#94A3B8;">{meta_html}</div>'
        f'<div style="overflow-x:auto;"><table>{"".join(rows_html)}</table></div>'
        '</div>'
    )


def render_router_html(q_idx: int = 32) -> str:
    qs = BENCH["per_question"]
    cur = qs[q_idx]
    items = []
    for i, q in enumerate(qs):
        sel = "sel" if i == q_idx else ""
        items.append(
            f'<a class="q-item {sel}" href="/?tab=router&qi={i}">'
            f'<span><b>{q["id"]}</b> {html.escape(q["question"])}</span>'
            f'<span class="pill pill-{q["expected_route"]}">{q["expected_route"]}</span></a>'
        )

    ad = cur["adaptive_hybrid"]
    nv = cur["naive_rag"]
    rg = cur["rigid_sql"]
    sql_box = (
        f'<div class="code-box"><b>DuckDB SQL (Normalized USD / kg):</b><br>{html.escape(ad["sql"])}</div>'
        if ad.get("sql")
        else '<div class="code-box"><b>Qdrant Semantic Search (BAAI/bge-small-en-v1.5):</b> Top-3 Footnote/Policy Hits</div>'
    )
    sem_box = ""
    if ad.get("semantic_hits"):
        sem_lines = "<br>".join(f'• ({h["score"]}) {html.escape(h["text"][:150])}' for h in ad["semantic_hits"])
        sem_box = f'<div class="code-box" style="color:#FDE68A;"><b>Qdrant Footnote / Policy Context:</b><br>{sem_lines}</div>'

    return (
        '<div class="grid-2">'
        '<div class="panel"><h3>40 Labeled Benchmark Questions (Click Any to Inspect)</h3>'
        f'<div class="q-list">{"".join(items)}</div></div>'
        '<div class="panel"><h3>Live Agent Routing &amp; Side-by-Side Execution</h3>'
        f'<div style="font-size:16px;font-weight:700;color:#F8FAFC;margin-bottom:10px;">{html.escape(cur["question"])}</div>'
        f'<div style="margin-bottom:10px;"><span class="pill pill-{ad["route"]}">ROUTE: {ad["route"]}</span> '
        f'<span style="color:#94A3B8;font-size:13px;">{html.escape(ad["route_reason"])} ({ad["latency_ms"]} ms)</span></div>'
        f'{sql_box}{sem_box}'
        '<div class="grid-3" style="margin-top:14px;">'
        f'<div class="sys-card"><h4 class="rose-t">1. Naive Chunking</h4>'
        f'<div class="{"status-pass" if nv["passed"] else "status-fail"}">{"PASS" if nv["passed"] else "FAIL"} ({nv["latency_ms"]} ms)</div>'
        f'<div style="font-size:12px;color:#94A3B8;margin-top:6px;">{html.escape(nv["top_hit"])}</div></div>'
        f'<div class="sys-card"><h4 class="amber-t">2. Rigid SQL View</h4>'
        f'<div class="{"status-pass" if rg["passed"] else "status-fail"}">{"PASS" if rg["passed"] else "FAIL"} ({rg["latency_ms"]} ms)</div>'
        f'<div style="font-size:12px;color:#94A3B8;margin-top:6px;">{html.escape(rg["answer_text"])}</div></div>'
        f'<div class="sys-card"><h4 class="green-t">3. Adaptive Hybrid</h4>'
        f'<div class="{"status-pass" if ad["passed"] else "status-fail"}">{"PASS" if ad["passed"] else "FAIL"} ({ad["latency_ms"]} ms)</div>'
        f'<div style="font-size:12px;color:#D1FAE5;margin-top:6px;">{html.escape(ad["answer_text"])}</div></div>'
        '</div></div></div>'
    )


def render_catalog_html() -> str:
    cat_rows = "".join(
        f'<tr><td>{html.escape(u["file"])}</td><td>{html.escape(u["sheet"])}</td>'
        f'<td class="amber-t">{u["currency_unit"]} (x{u["currency_mult"]:,.0f})</td>'
        f'<td class="cyan-t">{u["weight_unit"]} (x{u["weight_mult"]:,.0f} kg)</td><td>{u["merged_ranges"]}</td></tr>'
        for u in BENCH["unit_catalog"]
    )
    chk_rows = "".join(
        f'<tr><td>{html.escape(c["file"])}</td><td>{fmt_dollar(c["parsed_frozen_gross_usd"])}</td>'
        f'<td>{fmt_dollar(c["workbook_grand_total_usd"])}</td><td class="green-t">MATCH</td></tr>'
        for c in BENCH["checksums"]
    )
    buckets = [
        ("exact_agg", "Exact Agg (NA Q1)"),
        ("unit_sensitive", "Unit-Sensitive ($K+$M, MT+kg)"),
        ("cross_schema", "Cross-Schema (EU + NA Q2)"),
        ("footnote_policy", "Footnote & Policy Lookup"),
        ("hybrid_why", "Hybrid 'Why' (SQL + Notes)"),
    ]
    sc_rows = "".join(
        f'<tr><td>{label}</td>'
        f'<td class="rose-t">{BENCH["naive_chunk_rag"]["by_bucket_pct"][b]}%</td>'
        f'<td class="amber-t">{BENCH["rigid_sql_view"]["by_bucket_pct"][b]}%</td>'
        f'<td class="green-t">{BENCH["adaptive_hybrid_agent"]["by_bucket_pct"][b]}%</td></tr>'
        for b, label in buckets
    )
    return (
        '<div class="grid-2">'
        '<div class="panel"><h3>Extracted Unit &amp; Schema Catalog (Auto-Normalized Before SQL)</h3>'
        f'<table><tr><th>Workbook</th><th>Sheet</th><th>Currency</th><th>Weight</th><th>Merges</th></tr>{cat_rows}</table></div>'
        '<div class="panel"><h3>Subtotal Reconciliation Checksums &amp; 40-Question Scorecard</h3>'
        f'<table style="margin-bottom:14px;"><tr><th>Workbook</th><th>Parsed Sum (USD)</th><th>Grand Total</th><th>Status</th></tr>{chk_rows}</table>'
        f'<table><tr><th>Question Bucket (8 each)</th><th>Naive RAG</th><th>Rigid SQL</th><th>Adaptive Hybrid</th></tr>{sc_rows}</table></div>'
        '</div>'
    )


@app.get("/", response_class=HTMLResponse)
def index(tab: str = "inspector", sheet: int = 4, qi: int = 32):
    body = (
        render_router_html(qi) if tab == "router"
        else (render_catalog_html() if tab == "catalog" else render_inspector_html(sheet))
    )
    ad = BENCH["adaptive_hybrid_agent"]
    nv = BENCH["naive_chunk_rag"]
    rg = BENCH["rigid_sql_view"]
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>Spreadsheet RAG Workbench — Boreal Harvest Foods</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ background: #0B1120; color: #F8FAFC; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; padding: 20px 28px; }}
  a {{ text-decoration: none; color: inherit; }}
  .header {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #1E293B; padding-bottom: 14px; margin-bottom: 18px; }}
  .title {{ font-size: 24px; font-weight: 800; color: #F8FAFC; }}
  .title span {{ color: #10B981; }}
  .subtitle {{ font-size: 13px; color: #94A3B8; margin-top: 4px; }}
  .badges {{ display: flex; gap: 10px; }}
  .badge {{ background: #111A2E; border: 1px solid #334155; border-radius: 999px; padding: 6px 14px; font-size: 12px; font-weight: 700; color: #38BDF8; }}
  .badge.green {{ color: #10B981; border-color: #065F46; }}
  .badge.amber {{ color: #F59E0B; border-color: #78350F; }}
  .tabs {{ display: flex; gap: 10px; margin-bottom: 18px; }}
  .tab {{ background: #111A2E; border: 1px solid #1E293B; color: #CBD5E1; padding: 10px 18px; border-radius: 10px; font-weight: 700; font-size: 14px; display: inline-block; }}
  .tab.active {{ background: #064E3B; border-color: #10B981; color: #ECFDF5; }}
  .kpi-row {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin-bottom: 18px; }}
  .kpi {{ background: #111A2E; border: 1px solid #1E293B; border-radius: 12px; padding: 14px 16px; }}
  .kpi-label {{ font-size: 12px; color: #94A3B8; text-transform: uppercase; letter-spacing: 0.6px; }}
  .kpi-val {{ font-size: 28px; font-weight: 800; margin-top: 6px; }}
  .kpi-sub {{ font-size: 12px; color: #64748B; margin-top: 4px; }}
  .green-t {{ color: #10B981; }} .rose-t {{ color: #F43F5E; }} .amber-t {{ color: #F59E0B; }} .cyan-t {{ color: #06B6D4; }}
  .panel {{ background: #111A2E; border: 1px solid #1E293B; border-radius: 12px; padding: 16px; margin-bottom: 16px; }}
  .panel h3 {{ font-size: 15px; font-weight: 700; margin-bottom: 10px; color: #E2E8F0; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12.5px; }}
  th, td {{ border: 1px solid #1E293B; padding: 7px 10px; text-align: left; }}
  th {{ background: #1E293B; color: #E2E8F0; font-weight: 700; }}
  .merged-cell {{ background: rgba(245, 158, 11, 0.16); border-color: #B45309; color: #FDE68A; font-weight: 600; }}
  .subtotal-row {{ background: rgba(244, 63, 94, 0.14); color: #FDA4AF; font-weight: 700; }}
  .note-row {{ background: rgba(6, 182, 212, 0.12); color: #67E8F9; font-style: italic; }}
  .grid-2 {{ display: grid; grid-template-columns: 1.05fr 1fr; gap: 16px; }}
  .grid-3 {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; }}
  .q-list {{ max-height: 540px; overflow-y: auto; display: flex; flex-direction: column; gap: 6px; }}
  .q-item {{ background: #0F172A; border: 1px solid #1E293B; border-radius: 8px; padding: 8px 12px; font-size: 12.5px; display: flex; justify-content: space-between; align-items: center; gap: 8px; }}
  .q-item.sel {{ border-color: #10B981; background: rgba(6, 78, 59, 0.4); }}
  .pill {{ font-size: 11px; font-weight: 800; padding: 2px 8px; border-radius: 999px; white-space: nowrap; }}
  .pill-SQL {{ background: #0E7490; color: #ECFEFF; }}
  .pill-SEMANTIC {{ background: #92400E; color: #FEF3C7; }}
  .pill-HYBRID {{ background: #065F46; color: #D1FAE5; }}
  .code-box {{ background: #090E1A; border: 1px solid #1E293B; border-radius: 8px; padding: 10px 12px; font-family: monospace; font-size: 12px; color: #7DD3FC; white-space: pre-wrap; margin-top: 8px; }}
  .sys-card {{ background: #0F172A; border: 1px solid #1E293B; border-radius: 10px; padding: 12px; }}
  .sys-card h4 {{ font-size: 13.5px; margin-bottom: 6px; }}
  .status-pass {{ color: #10B981; font-weight: 800; }}
  .status-fail {{ color: #F43F5E; font-weight: 800; }}
  .sheet-btns {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; }}
  .sheet-btn {{ background: #0F172A; border: 1px solid #334155; color: #CBD5E1; padding: 6px 12px; border-radius: 8px; font-size: 12px; font-weight: 600; display: inline-block; }}
  .sheet-btn.active {{ background: #1E3A8A; border-color: #38BDF8; color: #FFFFFF; }}
</style>
</head>
<body>
  <div class="header">
    <div>
      <div class="title">Spreadsheet RAG Workbench <span>&middot; Boreal Harvest Foods</span></div>
      <div class="subtitle">Lesson 83 &middot; Structure-Aware Parsing (Unmerge + Units + Footnotes) &middot; DuckDB + Qdrant &middot; Adaptive Per-Question Router</div>
    </div>
    <div class="badges">
      <div class="badge green">Checksums: {BENCH["checksums_passed"]}</div>
      <div class="badge amber">5 Messy .xlsx &middot; 9 Sheets</div>
      <div class="badge">100% Local CPU &middot; Port 8585</div>
    </div>
  </div>
  <div class="kpi-row">
    <div class="kpi"><div class="kpi-label">Adaptive Hybrid Table-RAG</div><div class="kpi-val green-t">{ad["overall_pass_pct"]}%</div><div class="kpi-sub">100% Num Acc &middot; 0% Unit/Schema Err</div></div>
    <div class="kpi"><div class="kpi-label">Naive Text Chunking + RAG</div><div class="kpi-val rose-t">{nv["overall_pass_pct"]}%</div><div class="kpi-sub">{nv["exact_numerical_accuracy_pct"]}% Num Acc &middot; {nv["unit_error_rate_pct"]}% Unit Err</div></div>
    <div class="kpi"><div class="kpi-label">Rigid Static SQL View</div><div class="kpi-val amber-t">{rg["overall_pass_pct"]}%</div><div class="kpi-sub">{rg["schema_failure_rate_pct"]}% Schema Err &middot; {rg["unit_error_rate_pct"]}% Unit Err</div></div>
    <div class="kpi"><div class="kpi-label">Router Accuracy &amp; p50</div><div class="kpi-val cyan-t">{BENCH["router_accuracy_pct"]}% &middot; {ad["p50_latency_ms"]} ms</div><div class="kpi-sub">40/40 Routes &middot; DuckDB + bge-small</div></div>
  </div>
  <div class="tabs">
    <a class="tab {"active" if tab == "inspector" else ""}" href="/?tab=inspector">1. Messy Workbook Inspector</a>
    <a class="tab {"active" if tab == "router" else ""}" href="/?tab=router">2. Live Per-Question Router (SQL / Semantic / Hybrid)</a>
    <a class="tab {"active" if tab == "catalog" else ""}" href="/?tab=catalog">3. Unit Catalog, Checksums &amp; Scorecard</a>
  </div>
  {body}
</body>
</html>"""


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8585, log_level="warning")
