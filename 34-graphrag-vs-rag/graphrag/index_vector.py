#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Traditional (vector) RAG index: chunk the documents, embed each chunk locally, store in LanceDB."""
from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BLUE, EMBED_MODEL, INDEX, SLATE, embed_passages, load_chunks  # noqa: E402
from rich.console import Console  # noqa: E402

console = Console(width=132, highlight=False)


def main() -> int:
    import lancedb
    t0 = time.time()
    chunks = load_chunks()
    vecs = embed_passages([c["text"] for c in chunks])
    INDEX.mkdir(exist_ok=True)
    path = INDEX / "vector.lance"
    if path.exists():
        shutil.rmtree(path)
    db = lancedb.connect(str(path))
    db.create_table("chunks", data=[{**c, "vector": v} for c, v in zip(chunks, vecs)])
    dt = time.time() - t0
    stats = {"documents": len({c["doc"] for c in chunks}), "chunks": len(chunks), "embedding_model": EMBED_MODEL,
             "dimensions": len(vecs[0]), "llm_calls": 0, "tokens": 0, "seconds": round(dt, 2)}
    (INDEX / "vector_stats.json").write_text(json.dumps(stats, indent=2) + "\n")
    console.print(f"[bold {BLUE}]vector RAG index[/]  {stats['documents']} documents → {stats['chunks']} chunks → "
                  f"{stats['dimensions']}-d embeddings ({EMBED_MODEL}) in LanceDB")
    console.print(f"[{SLATE}]  cost: 0 LLM calls · 0 tokens · {dt:.1f} s[/]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
