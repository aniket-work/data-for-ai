"""Run local CPU RAG chunking, embedding-swap, BM25 hybrid, and cross-encoder reranker benchmarks."""
import json
import math
import re
import time
from pathlib import Path
from typing import Dict, List, Tuple
import numpy as np
from rank_bm25 import BM25Okapi
from sentence_transformers import CrossEncoder, SentenceTransformer

from chunkers import (
    Chunk,
    chunk_contextual_paragraph_group,
    chunk_fixed_char,
    chunk_paragraph_group,
    chunk_recursive,
    chunk_semantic_cosine,
)

BASE = Path(__file__).resolve().parent.parent
CORPUS_DIR = BASE / "data" / "corpus"
QUERIES = json.loads((BASE / "data" / "eval_queries.json").read_text(encoding="utf-8"))
OUT_DIR = BASE / "outputs"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def tokenize_bm25(text: str) -> List[str]:
    # Preserve hyphenated equipment/valve/interlock codes like VGP-INT-104, CHK-RVS-08
    return re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", text.lower())


def is_chunk_relevant(chunk: Chunk, query_obj: dict) -> bool:
    if chunk.doc_id != query_obj["doc"]:
        return False
    low = chunk.text.lower()
    return all(p.lower() in low for p in query_obj["evidence"])


def compute_metrics(ranked_chunks_per_q: List[List[Chunk]], queries: List[dict]) -> dict:
    mrr10_list, r5_list, r10_list, ndcg10_list, top20_fail = [], [], [], [], []
    by_cat: Dict[str, Dict[str, List[float]]] = {}

    for ranked, q in zip(ranked_chunks_per_q, queries):
        cat = q["category"]
        if cat not in by_cat:
            by_cat[cat] = {"mrr10": [], "r5": [], "r10": [], "fail20": []}

        rels = [1 if is_chunk_relevant(c, q) else 0 for c in ranked[:20]]
        # MRR@10
        rr = 0.0
        for rank_idx, r in enumerate(rels[:10], start=1):
            if r == 1:
                rr = 1.0 / rank_idx
                break
        hit5 = 1.0 if any(rels[:5]) else 0.0
        hit10 = 1.0 if any(rels[:10]) else 0.0
        fail20 = 0.0 if any(rels[:20]) else 1.0

        # Binary nDCG@10 (1 relevant target ideal)
        dcg = sum(r / math.log2(i + 2) for i, r in enumerate(rels[:10]))
        ideal_hits = sum(rels[:10])
        idcg = sum(1.0 / math.log2(i + 2) for i in range(max(1, ideal_hits))) if ideal_hits > 0 else 1.0
        ndcg = (dcg / idcg) if ideal_hits > 0 else 0.0

        mrr10_list.append(rr)
        r5_list.append(hit5)
        r10_list.append(hit10)
        ndcg10_list.append(ndcg)
        top20_fail.append(fail20)

        by_cat[cat]["mrr10"].append(rr)
        by_cat[cat]["r5"].append(hit5)
        by_cat[cat]["r10"].append(hit10)
        by_cat[cat]["fail20"].append(fail20)

    cat_summary = {
        cat: {
            "mrr10": round(float(np.mean(v["mrr10"])), 4),
            "recall5": round(float(np.mean(v["r5"])), 4),
            "recall10": round(float(np.mean(v["r10"])), 4),
            "top20_fail_pct": round(100.0 * float(np.mean(v["fail20"])), 1),
        }
        for cat, v in by_cat.items()
    }
    return {
        "mrr10": round(float(np.mean(mrr10_list)), 4),
        "recall5": round(float(np.mean(r5_list)), 4),
        "recall10": round(float(np.mean(r10_list)), 4),
        "ndcg10": round(float(np.mean(ndcg10_list)), 4),
        "top20_fail_pct": round(100.0 * float(np.mean(top20_fail)), 1),
        "by_category": cat_summary,
    }


def load_corpus() -> List[Tuple[str, str]]:
    docs = []
    for fp in sorted(CORPUS_DIR.glob("*.md")):
        docs.append((fp.name, fp.read_text(encoding="utf-8")))
    return docs


def evaluate_dense(chunks: List[Chunk], model: SentenceTransformer, query_embs: np.ndarray) -> Tuple[dict, float, float, np.ndarray]:
    t0 = time.perf_counter()
    c_embs = model.encode([c.text for c in chunks], normalize_embeddings=True, show_progress_bar=False, batch_size=32)
    embed_sec = time.perf_counter() - t0

    tq0 = time.perf_counter()
    sims = query_embs @ c_embs.T
    ranked_all = []
    for i in range(len(QUERIES)):
        order = np.argsort(-sims[i])[:20]
        ranked_all.append([chunks[idx] for idx in order])
    q_ms = (time.perf_counter() - tq0) * 1000.0 / len(QUERIES)
    metrics = compute_metrics(ranked_all, QUERIES)
    return metrics, embed_sec, q_ms, c_embs


def main():
    docs = load_corpus()
    print(f"Loaded {len(docs)} documents, {len(QUERIES)} queries.", flush=True)

    models_spec = [
        ("all-MiniLM-L6-v2", "sentence-transformers/all-MiniLM-L6-v2"),
        ("bge-small-en-v1.5", "BAAI/bge-small-en-v1.5"),
    ]
    loaded_models: Dict[str, SentenceTransformer] = {}
    for short_name, hf_id in models_spec:
        t0 = time.perf_counter()
        print(f"Loading embedding model {hf_id}...", flush=True)
        loaded_models[short_name] = SentenceTransformer(hf_id, device="cpu")
        print(f"  Loaded {short_name} in {time.perf_counter() - t0:.2f}s", flush=True)

    print("Loading local cross-encoder reranker cross-encoder/ms-marco-MiniLM-L-6-v2...", flush=True)
    reranker = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2", device="cpu")

    def build_chunks_for(strategy: str, sem_model: SentenceTransformer) -> Tuple[List[Chunk], float]:
        t0 = time.perf_counter()
        all_chunks: List[Chunk] = []
        for doc_id, text in docs:
            if strategy == "fixed_char_256":
                all_chunks.extend(chunk_fixed_char(doc_id, text, size=256, overlap=0, name=strategy))
            elif strategy == "fixed_char_512_ov50":
                all_chunks.extend(chunk_fixed_char(doc_id, text, size=512, overlap=50, name=strategy))
            elif strategy == "recursive_512_ov64":
                all_chunks.extend(chunk_recursive(doc_id, text, size=512, overlap=64, name=strategy))
            elif strategy == "paragraph_group_750":
                all_chunks.extend(chunk_paragraph_group(doc_id, text, max_chars=750, name=strategy))
            elif strategy == "semantic_cosine":
                embed_fn = lambda sents: sem_model.encode(sents, normalize_embeddings=True, show_progress_bar=False, batch_size=32)
                all_chunks.extend(chunk_semantic_cosine(doc_id, text, embed_fn=embed_fn, percentile=25.0, max_chars=750, name=strategy))
            elif strategy == "contextual_para_group":
                all_chunks.extend(chunk_contextual_paragraph_group(doc_id, text, max_chars=750, name=strategy))
            else:
                raise ValueError(strategy)
        return all_chunks, time.perf_counter() - t0

    strategies = [
        "fixed_char_256",
        "fixed_char_512_ov50",
        "recursive_512_ov64",
        "paragraph_group_750",
        "semantic_cosine",
        "contextual_para_group",
    ]

    results = {
        "corpus_docs": len(docs),
        "corpus_chars": sum(len(t) for _, t in docs),
        "query_count": len(QUERIES),
        "chunking_by_model": {},
        "pipeline_ablation": [],
        "cost_model_10m_tokens": {
            "assumptions": "10M-token enterprise corpus (~16,000 chunks at 625 tokens/chunk); local CPU embedding + structural headers vs LLM contextualization",
            "structural_header_cost_usd": 0.0,
            "llm_contextual_cached_usd": 10.20,
            "llm_contextual_uncached_usd": 118.00,
            "proposition_extraction_hours_ref": 15.0,
        },
    }

    saved_chunks_cache: Dict[str, List[Chunk]] = {}
    saved_embs_cache: Dict[str, np.ndarray] = {}

    for short_name, model in loaded_models.items():
        q_texts = [q["query"] for q in QUERIES]
        if "bge" in short_name:
            q_texts = [f"Represent this sentence for searching relevant passages: {qt}" for qt in q_texts]
        q_embs = model.encode(q_texts, normalize_embeddings=True, show_progress_bar=False, batch_size=32)

        model_rows = []
        for strat in strategies:
            chunks, split_sec = build_chunks_for(strat, model)
            metrics, embed_sec, q_ms, c_embs = evaluate_dense(chunks, model, q_embs)
            total_index_sec = split_sec + embed_sec
            row = {
                "model": short_name,
                "strategy": strat,
                "chunk_count": len(chunks),
                "avg_chunk_chars": round(float(np.mean([len(c.text) for c in chunks])), 1),
                "split_sec": round(split_sec, 3),
                "embed_sec": round(embed_sec, 3),
                "index_total_sec": round(total_index_sec, 3),
                "query_latency_ms": round(q_ms, 2),
                **metrics,
            }
            model_rows.append(row)
            print(
                f"[{short_name:18s} | {strat:22s}] chunks={len(chunks):3d} MRR@10={row['mrr10']:.3f} "
                f"R@5={row['recall5']:.3f} R@10={row['recall10']:.3f} Fail@20={row['top20_fail_pct']:4.1f}% "
                f"idx={row['index_total_sec']:.2f}s",
                flush=True,
            )
            if short_name == "bge-small-en-v1.5" and strat in ("paragraph_group_750", "contextual_para_group"):
                saved_chunks_cache[strat] = chunks
                saved_embs_cache[strat] = c_embs
        results["chunking_by_model"][short_name] = model_rows

    # --- Pipeline Ablation on bge-small-en-v1.5 ---
    bge = loaded_models["bge-small-en-v1.5"]
    q_texts_bge = [f"Represent this sentence for searching relevant passages: {q['query']}" for q in QUERIES]
    q_embs_bge = bge.encode(q_texts_bge, normalize_embeddings=True, show_progress_bar=False, batch_size=32)

    # 1. Paragraph-group Dense only
    pg_chunks = saved_chunks_cache["paragraph_group_750"]
    pg_embs = saved_embs_cache["paragraph_group_750"]
    pg_row = [r for r in results["chunking_by_model"]["bge-small-en-v1.5"] if r["strategy"] == "paragraph_group_750"][0]
    results["pipeline_ablation"].append({
        "stage": "1. Paragraph-Group + Dense (bge-small)",
        "query_latency_ms": pg_row["query_latency_ms"],
        "mrr10": pg_row["mrr10"],
        "recall5": pg_row["recall5"],
        "recall10": pg_row["recall10"],
        "ndcg10": pg_row["ndcg10"],
        "top20_fail_pct": pg_row["top20_fail_pct"],
        "by_category": pg_row["by_category"],
    })

    # 2. Contextual Paragraph-Group Dense
    ctx_chunks = saved_chunks_cache["contextual_para_group"]
    ctx_embs = saved_embs_cache["contextual_para_group"]
    ctx_row = [r for r in results["chunking_by_model"]["bge-small-en-v1.5"] if r["strategy"] == "contextual_para_group"][0]
    results["pipeline_ablation"].append({
        "stage": "2. + Contextual Headers (Dense)",
        "query_latency_ms": ctx_row["query_latency_ms"],
        "mrr10": ctx_row["mrr10"],
        "recall5": ctx_row["recall5"],
        "recall10": ctx_row["recall10"],
        "ndcg10": ctx_row["ndcg10"],
        "top20_fail_pct": ctx_row["top20_fail_pct"],
        "by_category": ctx_row["by_category"],
    })

    # 3. Contextual Dense + BM25 Hybrid (RRF k=60)
    bm25 = BM25Okapi([tokenize_bm25(c.text) for c in ctx_chunks])
    tq0 = time.perf_counter()
    dense_sims = q_embs_bge @ ctx_embs.T
    hybrid_ranked_all: List[List[Chunk]] = []
    for i, q in enumerate(QUERIES):
        d_order = np.argsort(-dense_sims[i])
        b_scores = bm25.get_scores(tokenize_bm25(q["query"]))
        b_order = np.argsort(-b_scores)
        rrf: Dict[int, float] = {}
        for r_idx, cid in enumerate(d_order[:30], start=1):
            rrf[int(cid)] = rrf.get(int(cid), 0.0) + 1.0 / (60.0 + r_idx)
        for r_idx, cid in enumerate(b_order[:30], start=1):
            rrf[int(cid)] = rrf.get(int(cid), 0.0) + 1.0 / (60.0 + r_idx)
        fused = sorted(rrf.items(), key=lambda kv: -kv[1])[:20]
        hybrid_ranked_all.append([ctx_chunks[cid] for cid, _ in fused])
    hybrid_ms = (time.perf_counter() - tq0) * 1000.0 / len(QUERIES)
    hybrid_metrics = compute_metrics(hybrid_ranked_all, QUERIES)
    results["pipeline_ablation"].append({
        "stage": "3. + BM25 Hybrid (RRF)",
        "query_latency_ms": round(hybrid_ms, 2),
        **hybrid_metrics,
    })

    # 4. Contextual Dense + BM25 Hybrid + Local Cross-Encoder Reranker (top-20 -> top-10)
    tr0 = time.perf_counter()
    reranked_all: List[List[Chunk]] = []
    for i, q in enumerate(QUERIES):
        cands = hybrid_ranked_all[i][:20]
        pairs = [(q["query"], c.text) for c in cands]
        scores = reranker.predict(pairs, show_progress_bar=False)
        order = np.argsort(-scores)
        reranked_all.append([cands[int(idx)] for idx in order])
    rerank_ms = hybrid_ms + (time.perf_counter() - tr0) * 1000.0 / len(QUERIES)
    rerank_metrics = compute_metrics(reranked_all, QUERIES)
    results["pipeline_ablation"].append({
        "stage": "4. + Cross-Encoder Reranker",
        "query_latency_ms": round(rerank_ms, 2),
        **rerank_metrics,
    })

    print("\n=== PIPELINE ABLATION (bge-small-en-v1.5) ===", flush=True)
    for st in results["pipeline_ablation"]:
        print(
            f"{st['stage']:38s} | MRR@10={st['mrr10']:.3f} R@5={st['recall5']:.3f} R@10={st['recall10']:.3f} "
            f"nDCG@10={st['ndcg10']:.3f} Fail@20={st['top20_fail_pct']:4.1f}% lat={st['query_latency_ms']:.1f}ms",
            flush=True,
        )

    out_path = OUT_DIR / "benchmark_results.json"
    out_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nSaved benchmark results to {out_path}", flush=True)


if __name__ == "__main__":
    main()
