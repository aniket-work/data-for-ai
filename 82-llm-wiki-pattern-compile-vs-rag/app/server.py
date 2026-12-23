"""Vespera Maritime Systems — Obsidian-Style LLM Wiki Vault & Benchmark Explorer (FastAPI, port 8584)."""
from __future__ import annotations
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse, JSONResponse
from fastembed import TextEmbedding
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE / "src"))
from wiki_compiler import query_wiki, parse_frontmatter

VAULT = BASE / "vault"
RAW_DIR = VAULT / "raw"
WIKI_DIR = VAULT / "wiki"
DATA_DIR = BASE / "data"
HTML_PATH = Path(__file__).parent / "index.html"

app = FastAPI(title="Vespera LLM Wiki Explorer")
_RAG_STATE: dict = {}


def get_rag():
    if "client" not in _RAG_STATE:
        embedder = TextEmbedding(model_name="BAAI/bge-small-en-v1.5")
        chunks = []
        for p in sorted(RAW_DIR.glob("*.md")):
            txt = p.read_text(encoding="utf-8")
            meta, body = parse_frontmatter(txt)
            start = 0
            while start < len(body):
                piece = body[start:start + 520].strip()
                if piece:
                    chunks.append({
                        "file": p.name,
                        "date": meta.get("date", ""),
                        "status": meta.get("status", "current"),
                        "text": f"[{p.name} | {meta.get('date', '')}]\n{piece}",
                    })
                if start + 520 >= len(body):
                    break
                start += 440
        vecs = [v.tolist() for v in embedder.embed([c["text"] for c in chunks])]
        client = QdrantClient(":memory:")
        client.create_collection("vespera_raw", vectors_config=VectorParams(size=len(vecs[0]), distance=Distance.COSINE))
        client.upsert("vespera_raw", points=[PointStruct(id=i, vector=vecs[i], payload=chunks[i]) for i in range(len(chunks))])
        _RAG_STATE["embedder"] = embedder
        _RAG_STATE["client"] = client
    return _RAG_STATE["embedder"], _RAG_STATE["client"]


@app.get("/api/overview")
def api_overview():
    stats = json.loads((DATA_DIR / "wiki_compile_stats.json").read_text(encoding="utf-8"))
    lint = json.loads((DATA_DIR / "lint_report.json").read_text(encoding="utf-8"))
    bench = json.loads((DATA_DIR / "benchmark_results.json").read_text(encoding="utf-8"))

    nodes, edges = [], []
    backlinks = defaultdict(list)
    slugs = {p["slug"] for p in stats["pages"]}
    for p in stats["pages"]:
        nodes.append({"id": p["slug"], "title": p["title"], "category": p["category"], "sources": len(p["sources"]), "contradictions": len(p["contradictions"])})
        for tgt in p["links"]:
            if tgt in slugs and tgt != p["slug"]:
                edges.append({"source": p["slug"], "target": tgt})
                backlinks[tgt].append(p["slug"])

    return JSONResponse({
        "company": "Vespera Maritime Systems",
        "stats": stats,
        "lint": lint,
        "benchmark": bench,
        "graph": {"nodes": nodes, "edges": edges},
        "backlinks": dict(backlinks),
    })


@app.get("/api/page/{slug}")
def api_page(slug: str):
    p = WIKI_DIR / f"{slug}.md"
    if not p.exists():
        return JSONResponse({"error": "Not found"}, status_code=404)
    text = p.read_text(encoding="utf-8")
    meta, body = parse_frontmatter(text)
    incoming = []
    for other in sorted(WIKI_DIR.glob("*.md")):
        if other.stem != slug and f"[[{slug}" in other.read_text(encoding="utf-8"):
            incoming.append(other.stem)
    return JSONResponse({"slug": slug, "meta": meta, "body": body, "backlinks": incoming})


@app.get("/api/compare")
def api_compare(q: str = Query(..., min_length=3)):
    w = query_wiki(q, max_pages=3)
    embedder, client = get_rag()
    t0 = time.perf_counter()
    qv = next(embedder.embed([q])).tolist()
    pts = client.query_points("vespera_raw", query=qv, limit=5).points
    rag_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    rag_chunks = [{"file": pt.payload["file"], "date": pt.payload["date"], "status": pt.payload["status"], "score": round(float(pt.score), 3), "snippet": pt.payload["text"][:260]} for pt in pts]
    rag_tokens = sum(len(pt.payload["text"]) for pt in pts) // 4
    return JSONResponse({
        "question": q,
        "wiki": {"selected_pages": w["selected_pages"], "latency_ms": w["latency_ms"], "input_tokens": w["input_tokens_est"], "excerpt": w["context"][:880]},
        "rag": {"latency_ms": rag_ms, "input_tokens": rag_tokens, "chunks": rag_chunks},
    })


@app.get("/", response_class=HTMLResponse)
def index():
    return HTML_PATH.read_text(encoding="utf-8")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8584)
