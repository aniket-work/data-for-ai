"""FastAPI Hybrid Search Workbench on port 8582 for Kestrel MedTech Diagnostics."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE / "src"))
from engines import HybridSearchSuite

app = FastAPI(title="Kestrel MedTech Hybrid Search Workbench")
suite = HybridSearchSuite(BASE / "data", BASE / "outputs", rebuild=False)
BENCH = json.loads((BASE / "outputs" / "benchmark_results.json").read_text(encoding="utf-8"))


@app.on_event("shutdown")
def _shutdown():
    suite.close()


@app.get("/api/search")
def api_search(q: str = Query("KMT-4820-B7"), top_k: int = Query(5, ge=1, le=10), rrf_k: int = Query(60, ge=1, le=200)):
    t0 = time.perf_counter()
    qv = suite.encode_query(q)
    enc_ms = (time.perf_counter() - t0) * 1000.0

    def enrich(items):
        out = []
        for idx, it in enumerate(items, start=1):
            d = suite.doc_map[it["doc_id"]]
            out.append({
                "rank": idx,
                "doc_id": it["doc_id"],
                "code": d["code"],
                "title": d["title"],
                "instrument": d["instrument"],
                "category": d["category"],
                "score": it["score"],
                "component_ranks": it.get("component_ranks"),
            })
        return out

    t1 = time.perf_counter(); bm25 = suite.search_pure_bm25(q, top_k); bm25_ms = (time.perf_counter() - t1) * 1000
    t1 = time.perf_counter(); dense = suite.search_pure_dense(q, top_k, qvec=qv); dense_ms = (time.perf_counter() - t1) * 1000
    t1 = time.perf_counter(); sqlite_h = suite.search_sqlite_hybrid(q, top_k, rrf_k=rrf_k, qvec=qv); sqlite_ms = (time.perf_counter() - t1) * 1000
    t1 = time.perf_counter(); qdrant_h = suite.search_qdrant_hybrid(q, top_k, qvec=qv); qdrant_ms = (time.perf_counter() - t1) * 1000
    t1 = time.perf_counter(); typo_h, repaired, fixes = suite.search_typo_hybrid(q, top_k, rrf_k=rrf_k); typo_ms = (time.perf_counter() - t1) * 1000

    return {
        "query": q,
        "rrf_k": rrf_k,
        "embed_ms": round(enc_ms, 2),
        "repaired_query": repaired,
        "fixes": fixes,
        "backends": {
            "pure_bm25": {"ms": round(bm25_ms, 2), "hits": enrich(bm25)},
            "pure_dense_qdrant": {"ms": round(dense_ms, 2), "hits": enrich(dense)},
            "sqlite_fts5_hybrid_rrf": {"ms": round(sqlite_ms, 2), "hits": enrich(sqlite_h)},
            "qdrant_native_hybrid_rrf": {"ms": round(qdrant_ms, 2), "hits": enrich(qdrant_h)},
            "typo_tolerant_hybrid_rrf": {"ms": round(typo_ms, 2), "hits": enrich(typo_h)},
        },
    }


@app.get("/", response_class=HTMLResponse)
def index(q: str = Query("KMT-4820-B7")):
    data = api_search(q=q, top_k=5, rrf_k=60)
    ov = BENCH["backends"]

    def render_col(title: str, badge: str, key: str, accent: str):
        bdata = data["backends"][key]
        rows_html = []
        for h in bdata["hits"]:
            cr = ""
            if h["component_ranks"]:
                r_lex, r_vec = h["component_ranks"]
                cr = f'<div class="ranks">BM25 rank: {r_lex or "-"} · Vector rank: {r_vec or "-"}</div>'
            rows_html.append(f"""
              <div class="hit">
                <div class="hit-top">
                  <span class="rank" style="background:{accent}">#{h['rank']}</span>
                  <span class="code">{h['code']}</span>
                  <span class="score">{h['score']}</span>
                </div>
                <div class="hit-title">{h['title']}</div>
                <div class="hit-meta">{h['instrument']} · {h['category']}</div>
                {cr}
              </div>
            """)
        if not rows_html:
            rows_html.append('<div class="empty">No lexical hits returned</div>')
        return f"""
          <div class="col" style="border-top: 3px solid {accent}">
            <div class="col-head">
              <div>
                <div class="col-title">{title}</div>
                <div class="col-sub">{badge}</div>
              </div>
              <div class="lat">{bdata['ms']:.2f} ms</div>
            </div>
            {''.join(rows_html)}
          </div>
        """

    fixes_html = ""
    if data["fixes"]:
        chips = " ".join(
            f'<span class="fix-chip">{f["from"]} &rarr; <b>{f["to"]}</b></span>'
            for f in data["fixes"]
        )
        fixes_html = f'<div class="repair-bar"><b>Typo-Tolerant Query Repair:</b> {chips}</div>'

    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Kestrel MedTech — Hybrid Search Workbench (Port 8582)</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ background: #0B1120; color: #F8FAFC; font-family: -apple-system, BlinkMacSystemFont, "DejaVu Sans", sans-serif; padding: 24px 32px; }}
  .header {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #24324D; padding-bottom: 16px; margin-bottom: 18px; }}
  .brand {{ font-size: 26px; font-weight: 800; letter-spacing: -0.3px; }}
  .brand span {{ color: #2DD4BF; }}
  .sub {{ color: #94A3B8; font-size: 14px; margin-top: 4px; }}
  .kpi-row {{ display: flex; gap: 14px; }}
  .kpi {{ background: #131C31; border: 1px solid #24324D; border-radius: 10px; padding: 10px 16px; text-align: center; }}
  .kpi .v {{ font-size: 20px; font-weight: 800; color: #2DD4BF; }}
  .kpi .v.v2 {{ color: #A78BFA; }}
  .kpi .l {{ font-size: 11px; color: #94A3B8; text-transform: uppercase; letter-spacing: 0.6px; margin-top: 2px; }}
  .search-bar {{ display: flex; gap: 12px; align-items: center; background: #131C31; border: 1px solid #2DD4BF; border-radius: 12px; padding: 12px 18px; margin-bottom: 14px; }}
  .search-bar input {{ flex: 1; background: transparent; border: none; color: #F8FAFC; font-size: 20px; font-weight: 700; outline: none; }}
  .search-bar button {{ background: #2DD4BF; color: #0B1120; border: none; border-radius: 8px; padding: 10px 22px; font-size: 15px; font-weight: 800; cursor: pointer; }}
  .presets {{ display: flex; gap: 8px; margin-bottom: 14px; flex-wrap: wrap; }}
  .preset {{ background: #131C31; border: 1px solid #24324D; color: #CBD5E1; padding: 6px 12px; border-radius: 999px; font-size: 12px; text-decoration: none; }}
  .preset:hover {{ border-color: #A78BFA; color: #F8FAFC; }}
  .repair-bar {{ background: #162238; border: 1px solid #A78BFA; border-radius: 10px; padding: 10px 16px; margin-bottom: 14px; font-size: 14px; color: #E2E8F0; }}
  .fix-chip {{ display: inline-block; background: #0B1120; border: 1px solid #2DD4BF; color: #2DD4BF; border-radius: 6px; padding: 2px 8px; margin-left: 8px; font-family: monospace; font-size: 13px; }}
  .grid {{ display: grid; grid-template-columns: repeat(5, 1fr); gap: 14px; }}
  .col {{ background: #131C31; border: 1px solid #24324D; border-radius: 12px; padding: 14px; }}
  .col-head {{ display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 12px; padding-bottom: 10px; border-bottom: 1px solid #24324D; }}
  .col-title {{ font-size: 15px; font-weight: 800; }}
  .col-sub {{ font-size: 11px; color: #94A3B8; margin-top: 2px; }}
  .lat {{ background: #0B1120; color: #2DD4BF; font-family: monospace; font-size: 12px; font-weight: 700; padding: 4px 8px; border-radius: 6px; }}
  .hit {{ background: #0E1629; border: 1px solid #1E293B; border-radius: 8px; padding: 10px; margin-bottom: 9px; }}
  .hit-top {{ display: flex; align-items: center; gap: 6px; margin-bottom: 5px; }}
  .rank {{ color: #0B1120; font-size: 11px; font-weight: 900; padding: 2px 6px; border-radius: 4px; }}
  .code {{ font-family: monospace; font-size: 12px; font-weight: 700; color: #F8FAFC; }}
  .score {{ margin-left: auto; font-family: monospace; font-size: 11px; color: #94A3B8; }}
  .hit-title {{ font-size: 12.5px; font-weight: 600; color: #E2E8F0; line-height: 1.3; margin-bottom: 4px; }}
  .hit-meta {{ font-size: 11px; color: #64748B; }}
  .ranks {{ font-size: 10.5px; color: #2DD4BF; margin-top: 4px; font-family: monospace; }}
  .empty {{ color: #FB7185; font-size: 13px; padding: 18px 8px; text-align: center; }}
</style>
</head>
<body>
  <div class="header">
    <div>
      <div class="brand">Kestrel MedTech <span>Hybrid Search Workbench</span></div>
      <div class="sub">320 Clinical &amp; Hardware Docs · BAAI/bge-small-en-v1.5 (CPU) · RRF k=60 · Port 8582</div>
    </div>
    <div class="kpi-row">
      <div class="kpi"><div class="v">{ov['pure_bm25']['overall']['mrr10']:.3f}</div><div class="l">Pure BM25</div></div>
      <div class="kpi"><div class="v v2">{ov['pure_dense_qdrant']['overall']['mrr10']:.3f}</div><div class="l">Pure Dense</div></div>
      <div class="kpi"><div class="v">{ov['sqlite_fts5_hybrid_rrf']['overall']['mrr10']:.3f}</div><div class="l">SQLite Hybrid</div></div>
      <div class="kpi"><div class="v v2">{ov['qdrant_native_hybrid_rrf']['overall']['mrr10']:.3f}</div><div class="l">Qdrant Hybrid</div></div>
      <div class="kpi"><div class="v">{ov['typo_tolerant_hybrid_rrf']['overall']['mrr10']:.3f}</div><div class="l">Typo + Hybrid</div></div>
    </div>
  </div>

  <form class="search-bar" method="get" action="/">
    <input type="text" name="q" value="{q}" placeholder="Enter SKU, error code, symptom, or noisy query...">
    <button type="submit">Compare 5 Backends</button>
  </form>

  <div class="presets">
    <a class="preset" href="/?q=KMT-4820-B7">Exact SKU: KMT-4820-B7</a>
    <a class="preset" href="/?q=ERR-4092-CAL">Error Code: ERR-4092-CAL</a>
    <a class="preset" href="/?q=blood+cell+counter+giving+wildly+inconsistent+white+count+readings">Semantic Paraphrase</a>
    <a class="preset" href="/?q=KMT4820B7+viton+oring+seel">Typo Query: KMT4820B7 viton oring seel</a>
    <a class="preset" href="/?q=flurophore+spectrl+crosstlk+calibraton">Typo Technical: flurophore crosstlk</a>
  </div>

  {fixes_html}

  <div class="grid">
    {render_col("1. Pure BM25", "Lexical only (rank_bm25)", "pure_bm25", "#64748B")}
    {render_col("2. Pure Dense Vector", "Qdrant Cosine HNSW", "pure_dense_qdrant", "#FB7185")}
    {render_col("3. SQLite FTS5 + RRF", "Single 1.1 MB .db file", "sqlite_fts5_hybrid_rrf", "#2DD4BF")}
    {render_col("4. Qdrant Native RRF", "Sparse BM25 + Dense", "qdrant_native_hybrid_rrf", "#A78BFA")}
    {render_col("5. Typo + Hybrid RRF", "RapidFuzz + BM25 + Vec", "typo_tolerant_hybrid_rrf", "#38BDF8")}
  </div>
</body>
</html>"""
    return HTMLResponse(html)
