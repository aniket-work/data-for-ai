"""FastAPI Chunking & Retrieval Debugger Workbench (port 8581) for Vespera Geothermal Power."""
import json
import sys
import time
from pathlib import Path
from typing import Dict, List
import numpy as np
from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse
from rank_bm25 import BM25Okapi
from sentence_transformers import CrossEncoder, SentenceTransformer

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE / "src"))
from chunkers import (
    Chunk,
    chunk_contextual_paragraph_group,
    chunk_fixed_char,
    chunk_paragraph_group,
    chunk_recursive,
)
from run_benchmarks import tokenize_bm25

CORPUS_DIR = BASE / "data" / "corpus"
BENCH = json.loads((BASE / "outputs/benchmark_results.json").read_text(encoding="utf-8"))
DOCS = [(fp.name, fp.read_text(encoding="utf-8")) for fp in sorted(CORPUS_DIR.glob("*.md"))]

app = FastAPI(title="Vespera RAG Chunking & Retrieval Debugger")

# Load bge-small-en-v1.5 + pre-index strategies for instant interactive debugging
EMBEDDER = SentenceTransformer("BAAI/bge-small-en-v1.5", device="cpu")
RERANKER = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2", device="cpu")

INDEX: Dict[str, dict] = {}

def _build_index():
    builders = {
        "fixed_char_256": lambda d, t: chunk_fixed_char(d, t, 256, 0, "fixed_char_256"),
        "fixed_char_512_ov50": lambda d, t: chunk_fixed_char(d, t, 512, 50, "fixed_char_512_ov50"),
        "recursive_512_ov64": lambda d, t: chunk_recursive(d, t, 512, 64, "recursive_512_ov64"),
        "paragraph_group_750": lambda d, t: chunk_paragraph_group(d, t, 750, "paragraph_group_750"),
        "contextual_para_group": lambda d, t: chunk_contextual_paragraph_group(d, t, 750, "contextual_para_group"),
    }
    for name, fn in builders.items():
        chunks: List[Chunk] = []
        for doc_id, text in DOCS:
            chunks.extend(fn(doc_id, text))
        embs = EMBEDDER.encode([c.text for c in chunks], normalize_embeddings=True, show_progress_bar=False, batch_size=32)
        bm25 = BM25Okapi([tokenize_bm25(c.text) for c in chunks])
        INDEX[name] = {"chunks": chunks, "embs": embs, "bm25": bm25}

_build_index()


@app.get("/api/search")
def api_search(
    q: str = Query("In Q1 2026, by how much did Caldera North's quarterly maintenance reserve increase and why?"),
    strategy: str = Query("contextual_para_group"),
    mode: str = Query("hybrid"),  # dense | hybrid | hybrid_rerank
    top_k: int = Query(5, ge=1, le=10),
):
    if strategy not in INDEX:
        strategy = "contextual_para_group"
    pack = INDEX[strategy]
    chunks: List[Chunk] = pack["chunks"]
    embs = pack["embs"]
    bm25 = pack["bm25"]

    t0 = time.perf_counter()
    q_emb = EMBEDDER.encode([f"Represent this sentence for searching relevant passages: {q}"], normalize_embeddings=True, show_progress_bar=False)[0]
    d_sims = embs @ q_emb
    d_order = np.argsort(-d_sims)

    if mode == "dense":
        top_idx = [int(i) for i in d_order[:top_k]]
        scores = [float(d_sims[i]) for i in top_idx]
    else:
        b_scores = bm25.get_scores(tokenize_bm25(q))
        b_order = np.argsort(-b_scores)
        rrf: Dict[int, float] = {}
        for r, cid in enumerate(d_order[:25], start=1):
            rrf[int(cid)] = rrf.get(int(cid), 0.0) + 1.0 / (60.0 + r)
        for r, cid in enumerate(b_order[:25], start=1):
            rrf[int(cid)] = rrf.get(int(cid), 0.0) + 1.0 / (60.0 + r)
        fused = [cid for cid, _ in sorted(rrf.items(), key=lambda kv: -kv[1])[:15]]
        if mode == "hybrid_rerank":
            pairs = [(q, chunks[cid].text) for cid in fused]
            ce_scores = RERANKER.predict(pairs, show_progress_bar=False)
            ord_ce = np.argsort(-ce_scores)[:top_k]
            top_idx = [fused[int(i)] for i in ord_ce]
            scores = [float(ce_scores[int(i)]) for i in ord_ce]
        else:
            top_idx = fused[:top_k]
            scores = [float(rrf[cid]) for cid in top_idx]

    lat_ms = (time.perf_counter() - t0) * 1000.0
    return {
        "query": q,
        "strategy": strategy,
        "mode": mode,
        "latency_ms": round(lat_ms, 2),
        "chunk_count": len(chunks),
        "results": [
            {
                "rank": r + 1,
                "score": round(sc, 4),
                "doc_id": chunks[cid].doc_id,
                "section": chunks[cid].section,
                "chars": len(chunks[cid].text),
                "text": chunks[cid].text,
            }
            for r, (cid, sc) in enumerate(zip(top_idx, scores))
        ],
    }


@app.get("/api/benchmarks")
def api_benchmarks():
    return BENCH


@app.get("/", response_class=HTMLResponse)
def home(
    q: str = Query("In Q1 2026, by how much did Caldera North's quarterly maintenance reserve increase and why?"),
    left: str = Query("fixed_char_256"),
    right: str = Query("contextual_para_group"),
    mode: str = Query("hybrid"),
):
    res_l = api_search(q=q, strategy=left, mode="dense", top_k=3)
    res_r = api_search(q=q, strategy=right, mode=mode, top_k=3)
    bge_rows = {r["strategy"]: r for r in BENCH["chunking_by_model"]["bge-small-en-v1.5"]}
    ablation = BENCH["pipeline_ablation"]

    def render_cards(res_obj, accent):
        cards = []
        for item in res_obj["results"]:
            txt = item["text"].replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            cards.append(f"""
            <div class="chunk-card" style="border-left: 4px solid {accent};">
              <div class="chunk-meta">
                <span class="badge" style="background:{accent}22;color:{accent};">Rank #{item['rank']}</span>
                <span class="doc-name">{item['doc_id']}</span>
                <span class="muted">{item['chars']} chars · score {item['score']}</span>
              </div>
              <pre class="chunk-body">{txt}</pre>
            </div>""")
        return "\n".join(cards)

    q_esc = q.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;")
    left_mrr = bge_rows.get(left, {}).get("mrr10", 0)
    right_mrr = ablation[2]["mrr10"] if mode == "hybrid" else bge_rows.get(right, {}).get("mrr10", 0)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Vespera RAG Chunking & Retrieval Debugger</title>
<style>
  body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #0B1120; color: #F1F5F9; }}
  .wrap {{ max-width: 1520px; margin: 0 auto; padding: 22px 28px; }}
  .header {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #1E293B; padding-bottom: 14px; margin-bottom: 18px; }}
  .title {{ font-size: 24px; font-weight: 800; color: #F8FAFC; letter-spacing: -0.3px; }}
  .subtitle {{ font-size: 13px; color: #94A3B8; margin-top: 4px; }}
  .pill {{ background: #132238; border: 1px solid #38E8C6; color: #38E8C6; padding: 6px 12px; border-radius: 999px; font-size: 12px; font-weight: 700; }}
  .query-bar {{ background: #111A2E; border: 1px solid #1E293B; border-radius: 12px; padding: 14px 18px; margin-bottom: 18px; display: flex; gap: 12px; align-items: center; }}
  .query-input {{ flex: 1; background: #0B1120; border: 1px solid #334155; color: #F8FAFC; padding: 10px 14px; border-radius: 8px; font-size: 14px; }}
  .btn {{ background: #38E8C6; color: #0B1120; font-weight: 700; border: none; padding: 10px 18px; border-radius: 8px; cursor: pointer; font-size: 14px; }}
  .kpis {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin-bottom: 18px; }}
  .kpi {{ background: #111A2E; border: 1px solid #1E293B; border-radius: 12px; padding: 14px 16px; }}
  .kpi-label {{ font-size: 12px; color: #94A3B8; text-transform: uppercase; letter-spacing: 0.6px; }}
  .kpi-val {{ font-size: 24px; font-weight: 800; margin-top: 4px; }}
  .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }}
  .col {{ background: #111A2E; border: 1px solid #1E293B; border-radius: 14px; padding: 16px 18px; }}
  .col-head {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }}
  .col-title {{ font-size: 16px; font-weight: 800; }}
  .chunk-card {{ background: #0B1120; border: 1px solid #1E293B; border-radius: 10px; padding: 12px 14px; margin-bottom: 12px; }}
  .chunk-meta {{ display: flex; align-items: center; gap: 10px; margin-bottom: 8px; font-size: 12px; }}
  .badge {{ padding: 2px 8px; border-radius: 6px; font-weight: 700; }}
  .doc-name {{ font-weight: 700; color: #E2E8F0; }}
  .muted {{ color: #94A3B8; margin-left: auto; }}
  .chunk-body {{ margin: 0; white-space: pre-wrap; font-family: 'DejaVu Sans Mono', monospace; font-size: 12px; line-height: 1.48; color: #CBD5E1; }}
</style>
</head>
<body>
<div class="wrap">
  <div class="header">
    <div>
      <div class="title">Vespera Geothermal — RAG Chunking &amp; Retrieval Debugger</div>
      <div class="subtitle">Side-by-Side Chunk Boundary Inspection · Local CPU (BAAI/bge-small-en-v1.5 + BM25 RRF + Cross-Encoder)</div>
    </div>
    <span class="pill">Port 8581 · 100% Local CPU · Fully Offline</span>
  </div>

  <form class="query-bar" method="get" action="/">
    <input class="query-input" name="q" value="{q_esc}" />
    <input type="hidden" name="left" value="{left}" />
    <input type="hidden" name="right" value="{right}" />
    <input type="hidden" name="mode" value="{mode}" />
    <button class="btn" type="submit">Compare Retrieval</button>
  </form>

  <div class="kpis">
    <div class="kpi"><div class="kpi-label">Left: {left} (Dense)</div><div class="kpi-val" style="color:#FF6B4A;">MRR@10 {left_mrr:.3f}</div></div>
    <div class="kpi"><div class="kpi-label">Right: {right} ({mode})</div><div class="kpi-val" style="color:#38E8C6;">MRR@10 {right_mrr:.3f}</div></div>
    <div class="kpi"><div class="kpi-label">Left Latency / Chunks</div><div class="kpi-val" style="color:#FBBF24;">{res_l['latency_ms']} ms · {res_l['chunk_count']} ch</div></div>
    <div class="kpi"><div class="kpi-label">Right Latency / Chunks</div><div class="kpi-val" style="color:#38BDF8;">{res_r['latency_ms']} ms · {res_r['chunk_count']} ch</div></div>
  </div>

  <div class="grid">
    <div class="col">
      <div class="col-head">
        <div class="col-title" style="color:#FF6B4A;">Naive Baseline: {left} (Dense Only)</div>
        <span class="muted">Top-3 Retrieved Chunks</span>
      </div>
      {render_cards(res_l, "#FF6B4A")}
    </div>
    <div class="col">
      <div class="col-head">
        <div class="col-title" style="color:#38E8C6;">Production Stack: {right} + BM25 Hybrid</div>
        <span class="muted">Top-3 Retrieved Chunks</span>
      </div>
      {render_cards(res_r, "#38E8C6")}
    </div>
  </div>
</div>
</body>
</html>"""
