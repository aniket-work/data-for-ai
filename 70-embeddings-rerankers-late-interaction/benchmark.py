"""Run real local ONNX benchmarks for Lesson 70:
1. Dense Single-Vector (nomic-embed-text-v1.5, 768-d)
2. Matryoshka Representation Learning (MRL: 64-d, 128-d, 256-d, 512-d, 768-d + 64-d->768-d coarse-to-fine)
3. ColBERT Late Interaction (colbert-ir/colbertv2.0, 128-d token vectors + MaxSim)
4. Two-Stage Cross-Encoder Reranking (Dense Top-15 -> BAAI/bge-reranker-base)
5. Visual Spec-Sheet Retrieval (Flat OCR Pooled vs Patch-Grid Late-Interaction MaxSim)
"""
import json, time
from pathlib import Path
import numpy as np
from fastembed import TextEmbedding, LateInteractionTextEmbedding
from fastembed.rerank.cross_encoder import TextCrossEncoder

from corpus import build_corpus, build_queries
from visual_pages import SPEC_PAGES, VISUAL_QUERIES, render_spec_pages, page_to_naive_ocr_text, page_to_patch_texts

ROOT = Path(__file__).resolve().parent


def l2_norm(x: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(x, axis=-1, keepdims=True)
    return x / np.clip(norms, 1e-12, None)


def eval_rankings(rankings: list[list[str]], gold: list[str]) -> dict:
    r1 = sum(1 for r, g in zip(rankings, gold) if r[0] == g) / len(gold)
    r3 = sum(1 for r, g in zip(rankings, gold) if g in r[:3]) / len(gold)
    r5 = sum(1 for r, g in zip(rankings, gold) if g in r[:5]) / len(gold)
    mrr5 = 0.0
    for r, g in zip(rankings, gold):
        if g in r[:5]:
            mrr5 += 1.0 / (r[:5].index(g) + 1)
    mrr5 /= len(gold)
    return {
        "recall_at_1": round(r1 * 100, 1),
        "recall_at_3": round(r3 * 100, 1),
        "recall_at_5": round(r5 * 100, 1),
        "mrr_at_5": round(mrr5, 4),
    }


def maxsim_score(q_toks: np.ndarray, d_toks: np.ndarray) -> float:
    # q_toks: (Nq, D), d_toks: (Nd, D)
    sim = q_toks @ d_toks.T
    return float(sim.max(axis=1).sum())


def main():
    docs = build_corpus()
    queries = build_queries()
    doc_ids = [d.doc_id for d in docs]
    doc_texts = [d.full_text() for d in docs]
    gold = [q.relevant_id for q in queries]

    print(f"Loaded {len(docs)} docs and {len(queries)} queries.")

    # ------------------------------------------------------------------
    # 1. Dense + Matryoshka (nomic-ai/nomic-embed-text-v1.5)
    # ------------------------------------------------------------------
    print("\n[1/5] Loading nomic-ai/nomic-embed-text-v1.5 (Matryoshka 768-d)...")
    dense_model = TextEmbedding("nomic-ai/nomic-embed-text-v1.5")
    t0 = time.perf_counter()
    doc_vecs_768 = np.vstack(list(dense_model.embed([f"search_document: {t}" for t in doc_texts]))).astype(np.float32)
    doc_vecs_768 = l2_norm(doc_vecs_768)
    dense_index_ms = (time.perf_counter() - t0) * 1000

    t0 = time.perf_counter()
    q_vecs_768 = np.vstack(list(dense_model.embed([f"search_query: {q.text}" for q in queries]))).astype(np.float32)
    q_vecs_768 = l2_norm(q_vecs_768)
    dense_q_encode_ms = ((time.perf_counter() - t0) * 1000) / len(queries)

    mrl_results = {}
    for dim in [64, 128, 256, 512, 768]:
        d_sub = l2_norm(doc_vecs_768[:, :dim])
        q_sub = l2_norm(q_vecs_768[:, :dim])
        t0 = time.perf_counter()
        scores = q_sub @ d_sub.T
        order = np.argsort(-scores, axis=1)
        search_ms = ((time.perf_counter() - t0) * 1000) / len(queries)
        rankings = [[doc_ids[i] for i in row] for row in order]
        metrics = eval_rankings(rankings, gold)
        ram_kb = round((d_sub.nbytes) / 1024.0, 2)
        ram_1m_gb = round((1_000_000 * dim * 4) / (1024**3), 2)
        mrl_results[str(dim)] = {
            **metrics,
            "search_ms": round(search_ms, 3),
            "total_q_ms": round(dense_q_encode_ms + search_ms, 2),
            "index_kb": ram_kb,
            "ram_1m_docs_gb": ram_1m_gb,
        }
        print(f"  MRL {dim:>3d}-d: R@1={metrics['recall_at_1']:5.1f}%  R@3={metrics['recall_at_3']:5.1f}%  MRR@5={metrics['mrr_at_5']:.4f}  1M-RAM={ram_1m_gb:.2f} GB")

    # Coarse-to-fine Matryoshka: 64-d Top-20 -> 768-d rescore
    d_64 = l2_norm(doc_vecs_768[:, :64])
    q_64 = l2_norm(q_vecs_768[:, :64])
    t0 = time.perf_counter()
    coarse_scores = q_64 @ d_64.T
    c2f_rankings = []
    for qi in range(len(queries)):
        top20 = np.argsort(-coarse_scores[qi])[:20]
        fine_scores = q_vecs_768[qi] @ doc_vecs_768[top20].T
        reranked = [doc_ids[top20[i]] for i in np.argsort(-fine_scores)]
        c2f_rankings.append(reranked)
    c2f_search_ms = ((time.perf_counter() - t0) * 1000) / len(queries)
    c2f_metrics = {
        **eval_rankings(c2f_rankings, gold),
        "search_ms": round(c2f_search_ms, 3),
        "total_q_ms": round(dense_q_encode_ms + c2f_search_ms, 2),
        "hot_index_kb": round(d_64.nbytes / 1024.0, 2),
        "hot_ram_1m_docs_gb": round((1_000_000 * 64 * 4) / (1024**3), 2),
        "ram_reduction_x": 12.0,
    }
    print(f"  MRL 64->768 Coarse-to-Fine: R@1={c2f_metrics['recall_at_1']}%  R@3={c2f_metrics['recall_at_3']}%  MRR@5={c2f_metrics['mrr_at_5']:.4f}  Hot RAM=12x smaller")

    # ------------------------------------------------------------------
    # 2. ColBERT Late Interaction (colbert-ir/colbertv2.0, 128-d/token)
    # ------------------------------------------------------------------
    print("\n[2/5] Loading colbert-ir/colbertv2.0 (Late Interaction MaxSim)...")
    colbert = LateInteractionTextEmbedding("colbert-ir/colbertv2.0")
    t0 = time.perf_counter()
    doc_toks = [np.asarray(v, dtype=np.float32) for v in colbert.embed(doc_texts)]
    colbert_index_ms = (time.perf_counter() - t0) * 1000
    avg_doc_tokens = float(np.mean([v.shape[0] for v in doc_toks]))
    colbert_kb = round(sum(v.nbytes for v in doc_toks) / 1024.0, 2)
    colbert_1m_gb = round((1_000_000 * avg_doc_tokens * 128 * 2) / (1024**3), 2)  # fp16 typical

    t0 = time.perf_counter()
    q_toks = [np.asarray(v, dtype=np.float32) for v in colbert.query_embed([q.text for q in queries])]
    colbert_q_encode_ms = ((time.perf_counter() - t0) * 1000) / len(queries)

    t0 = time.perf_counter()
    colbert_rankings = []
    for qt in q_toks:
        sc = [maxsim_score(qt, dt) for dt in doc_toks]
        order = np.argsort(-np.array(sc))
        colbert_rankings.append([doc_ids[i] for i in order])
    colbert_search_ms = ((time.perf_counter() - t0) * 1000) / len(queries)
    colbert_metrics = {
        **eval_rankings(colbert_rankings, gold),
        "avg_doc_tokens": round(avg_doc_tokens, 1),
        "search_ms": round(colbert_search_ms, 2),
        "total_q_ms": round(colbert_q_encode_ms + colbert_search_ms, 2),
        "index_kb": colbert_kb,
        "ram_1m_docs_gb_fp16": colbert_1m_gb,
    }
    print(f"  ColBERT v2.0 MaxSim: R@1={colbert_metrics['recall_at_1']}%  R@3={colbert_metrics['recall_at_3']}%  MRR@5={colbert_metrics['mrr_at_5']:.4f}  avg_toks={colbert_metrics['avg_doc_tokens']}  q_ms={colbert_metrics['total_q_ms']}")

    # ------------------------------------------------------------------
    # 3. Cross-Encoder Reranker (Dense Top-15 -> BAAI/bge-reranker-base)
    # ------------------------------------------------------------------
    print("\n[3/5] Loading BAAI/bge-reranker-base (Cross-Encoder Reranker)...")
    reranker = TextCrossEncoder("BAAI/bge-reranker-base")
    dense_scores_768 = q_vecs_768 @ doc_vecs_768.T
    t0 = time.perf_counter()
    ce_rankings = []
    for qi, q in enumerate(queries):
        top15_idx = np.argsort(-dense_scores_768[qi])[:15]
        cand_texts = [doc_texts[i] for i in top15_idx]
        ce_scores = list(reranker.rerank(q.text, cand_texts))
        reranked = [doc_ids[top15_idx[i]] for i in np.argsort(-np.array(ce_scores))]
        ce_rankings.append(reranked)
    ce_rerank_ms = ((time.perf_counter() - t0) * 1000) / len(queries)
    ce_metrics = {
        **eval_rankings(ce_rankings, gold),
        "top_k_candidates": 15,
        "rerank_ms": round(ce_rerank_ms, 2),
        "total_q_ms": round(dense_q_encode_ms + mrl_results["768"]["search_ms"] + ce_rerank_ms, 2),
    }
    print(f"  Dense + BGE-Reranker: R@1={ce_metrics['recall_at_1']}%  R@3={ce_metrics['recall_at_3']}%  MRR@5={ce_metrics['mrr_at_5']:.4f}  rerank_ms={ce_metrics['rerank_ms']}")

    # ------------------------------------------------------------------
    # 4. Hybrid Two-Stage: Matryoshka 64-d Top-15 -> ColBERT MaxSim Rerank
    # ------------------------------------------------------------------
    t0 = time.perf_counter()
    mrl_colbert_rankings = []
    for qi, qt in enumerate(q_toks):
        top15_idx = np.argsort(-coarse_scores[qi])[:15]
        sc = [maxsim_score(qt, doc_toks[i]) for i in top15_idx]
        reranked = [doc_ids[top15_idx[i]] for i in np.argsort(-np.array(sc))]
        mrl_colbert_rankings.append(reranked)
    mrl_cb_search_ms = ((time.perf_counter() - t0) * 1000) / len(queries)
    mrl_cb_metrics = {
        **eval_rankings(mrl_colbert_rankings, gold),
        "top_k_candidates": 15,
        "rerank_ms": round(mrl_cb_search_ms, 2),
        "total_q_ms": round(dense_q_encode_ms + colbert_q_encode_ms + mrl_cb_search_ms, 2),
    }
    print(f"  MRL-64 + ColBERT Rerank: R@1={mrl_cb_metrics['recall_at_1']}%  R@3={mrl_cb_metrics['recall_at_3']}%  MRR@5={mrl_cb_metrics['mrr_at_5']:.4f}  q_ms={mrl_cb_metrics['total_q_ms']}")

    # ------------------------------------------------------------------
    # 5. Visual Spec-Sheet Retrieval (Flat OCR vs Patch-Grid Late Interaction)
    # ------------------------------------------------------------------
    print("\n[4/5] Rendering 12 Vespera visual spec sheets & benchmarking OCR vs Patch-Grid MaxSim...")
    spec_dir = ROOT / "spec_pages"
    render_spec_pages(spec_dir)
    page_ids = [sp["id"] for sp in SPEC_PAGES]
    vq_gold = [g for _, _, g in VISUAL_QUERIES]
    vq_texts = [t for _, t, _ in VISUAL_QUERIES]

    # Baseline: Flat OCR text embedded into a single pooled dense vector
    ocr_texts = [page_to_naive_ocr_text(sp) for sp in SPEC_PAGES]
    ocr_vecs = l2_norm(np.vstack(list(dense_model.embed([f"search_document: {t}" for t in ocr_texts]))).astype(np.float32))
    vq_dense = l2_norm(np.vstack(list(dense_model.embed([f"search_query: {t}" for t in vq_texts]))).astype(np.float32))
    ocr_scores = vq_dense @ ocr_vecs.T
    ocr_rankings = [[page_ids[i] for i in row] for row in np.argsort(-ocr_scores, axis=1)]
    ocr_metrics = eval_rankings(ocr_rankings, vq_gold)

    # ColPali-style Patch-Grid Late Interaction: each spatial patch encoded with token vectors, scored via MaxSim
    patch_vecs_per_page = []
    for sp in SPEC_PAGES:
        p_texts = page_to_patch_texts(sp)
        tok_blocks = [np.asarray(v, dtype=np.float32) for v in colbert.embed(p_texts)]
        patch_vecs_per_page.append(np.vstack(tok_blocks))
    vq_toks = [np.asarray(v, dtype=np.float32) for v in colbert.query_embed(vq_texts)]
    patch_rankings = []
    for qt in vq_toks:
        sc = [maxsim_score(qt, pv) for pv in patch_vecs_per_page]
        patch_rankings.append([page_ids[i] for i in np.argsort(-np.array(sc))])
    patch_metrics = eval_rankings(patch_rankings, vq_gold)
    print(f"  Visual Flat-OCR Pooled : R@1={ocr_metrics['recall_at_1']}%  R@3={ocr_metrics['recall_at_3']}%  MRR@5={ocr_metrics['mrr_at_5']:.4f}")
    print(f"  Visual Patch MaxSim    : R@1={patch_metrics['recall_at_1']}%  R@3={patch_metrics['recall_at_3']}%  MRR@5={patch_metrics['mrr_at_5']:.4f}")

    # Find concrete failure-to-win case studies (where Dense-768 failed R@1 but ColBERT & BGE won!)
    dense_768_rankings = [[doc_ids[i] for i in row] for row in np.argsort(-dense_scores_768, axis=1)]
    case_studies = []
    doc_map = {d.doc_id: d for d in docs}
    for qi, q in enumerate(queries):
        d_top = dense_768_rankings[qi][0]
        c_top = colbert_rankings[qi][0]
        b_top = ce_rankings[qi][0]
        if d_top != q.relevant_id and (c_top == q.relevant_id or b_top == q.relevant_id):
            case_studies.append({
                "query_id": q.query_id,
                "category": q.category,
                "query": q.text,
                "gold_id": q.relevant_id,
                "gold_part": doc_map[q.relevant_id].part_code,
                "dense_top1": d_top,
                "dense_part": doc_map[d_top].part_code,
                "colbert_top1": c_top,
                "bge_top1": b_top,
            })

    summary = {
        "company": "Vespera Precision Optics",
        "corpus_docs": len(docs),
        "eval_queries": len(queries),
        "visual_pages": len(SPEC_PAGES),
        "visual_queries": len(VISUAL_QUERIES),
        "models": {
            "dense_mrl": "nomic-ai/nomic-embed-text-v1.5",
            "late_interaction": "colbert-ir/colbertv2.0",
            "cross_encoder": "BAAI/bge-reranker-base",
        },
        "matryoshka": mrl_results,
        "matryoshka_c2f_64_768": c2f_metrics,
        "colbert_v2": colbert_metrics,
        "dense_plus_bge_reranker": ce_metrics,
        "mrl64_plus_colbert": mrl_cb_metrics,
        "visual_retrieval": {
            "flat_ocr_pooled": ocr_metrics,
            "patch_grid_maxsim": patch_metrics,
        },
        "case_studies": case_studies[:6],
    }

    out_path = ROOT / "results.json"
    out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"\n[5/5] Saved verified results to {out_path}")
    print(f"Found {len(case_studies)} concrete queries where Dense-768 missed #1 and Late-Interaction/Reranker nailed #1:")
    for cs in case_studies[:5]:
        print(f"  {cs['query_id']} ({cs['category']}): '{cs['query']}' -> Dense got {cs['dense_part']}, ColBERT got {cs['colbert_top1']}, BGE got {cs['bge_top1']} (Gold={cs['gold_part']})")


if __name__ == "__main__":
    main()
