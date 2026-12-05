#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Index the unstructured documents into a LanceDB vector table in the lakehouse.

Each Markdown document in docs/source/ has a small front-matter header
(doc_id, title, doc_type, status, effective_date, products). Paragraphs are
embedded locally (BAAI/bge-small-en-v1.5 via fastembed, ONNX on CPU) and stored
with their metadata as columns in lakehouse/vectors/ (Lance format, Parquet-
like files on the same disk as the tables).

  python scripts/index_documents.py              build the index
  python scripts/index_documents.py --search "why E24 on DW-400" [--all]
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

os.environ.setdefault("RUST_LOG", "error")
import lancedb
import yaml
from fastembed import TextEmbedding

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "docs" / "source"
VEC = ROOT / "lakehouse" / "vectors"
CACHE = ROOT / ".runtime" / "models"
MODEL = "BAAI/bge-small-en-v1.5"
_EMB = None


def embedder() -> TextEmbedding:
    global _EMB
    if _EMB is None:
        _EMB = TextEmbedding(MODEL, cache_dir=str(CACHE))
    return _EMB


def parse(path: Path) -> tuple[dict, list[str]]:
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
    meta = yaml.safe_load(m.group(1))
    paras = [p.strip() for p in m.group(2).split("\n\n") if p.strip()]
    return meta, paras


def build() -> int:
    rows = []
    for path in sorted(SRC.glob("*.md")):
        meta, paras = parse(path)
        for i, para in enumerate(paras):
            rows.append({
                "chunk_id": f"{meta['doc_id']}#{i + 1}",
                "doc_id": meta["doc_id"],
                "title": meta["title"],
                "doc_type": meta["doc_type"],
                "status": meta["status"],
                "effective_date": str(meta["effective_date"]),
                "products": ",".join(meta.get("products") or []),
                "text": para,
            })
    vectors = list(embedder().embed([f"{r['title']}. {r['text']}" for r in rows]))
    for r, v in zip(rows, vectors):
        r["vector"] = v.tolist()
    db = lancedb.connect(str(VEC))
    db.drop_table("documents", ignore_missing=True)
    db.create_table("documents", data=rows)  # plain create: "overwrite" on a new path logs a noisy warning
    docs = len({r["doc_id"] for r in rows})
    print(f"lance    vectors.documents  {docs} documents, {len(rows)} chunks, {len(rows[0]['vector'])}-dim embeddings ({MODEL})")
    return 0


def search(query: str, k: int = 4, active_only: bool = True, product: str | None = None) -> list[dict]:
    db = lancedb.connect(str(VEC))
    tbl = db.open_table("documents")
    qv = next(iter(embedder().query_embed([query]))).tolist()
    q = tbl.search(qv).metric("cosine").limit(k)
    where = []
    if active_only:
        where.append("status = 'active'")
    if product:
        where.append(f"products LIKE '%{product.replace(chr(39), '')}%'")
    if where:
        q = q.where(" AND ".join(where), prefilter=True)
    out = []
    for r in q.to_list():
        out.append({k2: r[k2] for k2 in ("chunk_id", "doc_id", "title", "status", "effective_date", "text")}
                   | {"score": round(1 - float(r["_distance"]), 3)})
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--search")
    ap.add_argument("--all", action="store_true", help="include superseded documents")
    ap.add_argument("-k", type=int, default=3)
    args = ap.parse_args()
    os.chdir(ROOT)
    if not args.search:
        return build()
    for hit in search(args.search, k=args.k, active_only=not args.all):
        print(f"{hit['score']:.3f}  {hit['doc_id']:<12} [{hit['status']}]  {hit['text'][:90]}...")
    return 0


if __name__ == "__main__":
    sys.exit(main())
