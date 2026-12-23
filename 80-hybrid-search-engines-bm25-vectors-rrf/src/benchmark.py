"""Run 100% local CPU benchmark across 5 hybrid/single-track search backends on Kestrel MedTech."""
from __future__ import annotations

import json
import math
import time
from pathlib import Path
from typing import Any

import numpy as np
from engines import HybridSearchSuite

BASE = Path(__file__).resolve().parent.parent
DATA_DIR = BASE / "data"
OUT_DIR = BASE / "outputs"


def compute_metrics(ranked_ids: list[str], relevant: set[str], k: int = 10) -> dict[str, float]:
    top = ranked_ids[:k]
    mrr = 0.0
    for idx, did in enumerate(top, start=1):
        if did in relevant:
            mrr = 1.0 / idx
            break
    hits = sum(1 for did in top if did in relevant)
    recall = hits / max(1, len(relevant))
    dcg = sum(1.0 / math.log2(idx + 1) for idx, did in enumerate(top, start=1) if did in relevant)
    idcg = sum(1.0 / math.log2(idx + 1) for idx in range(1, min(len(relevant), k) + 1))
    ndcg = dcg / idcg if idcg > 0 else 0.0
    return {"mrr10": mrr, "recall10": recall, "ndcg10": ndcg, "top1": 1.0 if (top and top[0] in relevant) else 0.0}


def aggregate(rows: list[dict[str, float]], latencies_ms: list[float]) -> dict[str, float]:
    return {
        "mrr10": round(float(np.mean([r["mrr10"] for r in rows])), 4),
        "recall10": round(float(np.mean([r["recall10"] for r in rows])), 4),
        "ndcg10": round(float(np.mean([r["ndcg10"] for r in rows])), 4),
        "top1_acc": round(float(np.mean([r["top1"] for r in rows])), 4),
        "p50_ms": round(float(np.percentile(latencies_ms, 50)), 2),
        "p95_ms": round(float(np.percentile(latencies_ms, 95)), 2),
    }


def main():
    queries = json.loads((DATA_DIR / "queries.json").read_text(encoding="utf-8"))
    suite = HybridSearchSuite(DATA_DIR, OUT_DIR, rebuild=True)

    # Warm up encoder & backends
    _ = suite.encode_query("warmup KMT-4820-B7")

    backends = [
        "pure_bm25",
        "pure_dense_qdrant",
        "sqlite_fts5_hybrid_rrf",
        "qdrant_native_hybrid_rrf",
        "typo_tolerant_hybrid_rrf",
    ]
    buckets = ["exact_code", "semantic_paraphrase", "typo_noisy", "mixed_multi"]

    results: dict[str, Any] = {
        "corpus_docs": len(suite.docs),
        "queries_total": len(queries),
        "buckets": buckets,
        "build_stats": suite.build_stats,
        "backends": {},
        "rrf_k_ablation": {},
        "case_studies": [],
    }

    # Measure end-to-end query latency (including query embedding for dense/hybrid backends)
    per_backend_rows: dict[str, list[dict[str, Any]]] = {b: [] for b in backends}

    for q in queries:
        qtext = q["query"]
        rel = set(q["relevant"])
        bucket = q["bucket"]

        # 1. Pure BM25
        t0 = time.perf_counter()
        res_bm25 = suite.search_pure_bm25(qtext, top_k=10)
        lat = (time.perf_counter() - t0) * 1000.0
        per_backend_rows["pure_bm25"].append({
            "qid": q["qid"], "bucket": bucket, "lat_ms": lat,
            "top_ids": [r["doc_id"] for r in res_bm25],
            "metrics": compute_metrics([r["doc_id"] for r in res_bm25], rel),
        })

        # 2. Pure Dense (Qdrant)
        t0 = time.perf_counter()
        qv = suite.encode_query(qtext)
        res_dense = suite.search_pure_dense(qtext, top_k=10, qvec=qv)
        lat = (time.perf_counter() - t0) * 1000.0
        per_backend_rows["pure_dense_qdrant"].append({
            "qid": q["qid"], "bucket": bucket, "lat_ms": lat,
            "top_ids": [r["doc_id"] for r in res_dense],
            "metrics": compute_metrics([r["doc_id"] for r in res_dense], rel),
        })

        # 3. SQLite FTS5 + Dense RRF (zero-infra)
        t0 = time.perf_counter()
        qv_sq = suite.encode_query(qtext)
        res_sqlite = suite.search_sqlite_hybrid(qtext, top_k=10, rrf_k=60, qvec=qv_sq)
        lat = (time.perf_counter() - t0) * 1000.0
        per_backend_rows["sqlite_fts5_hybrid_rrf"].append({
            "qid": q["qid"], "bucket": bucket, "lat_ms": lat,
            "top_ids": [r["doc_id"] for r in res_sqlite],
            "metrics": compute_metrics([r["doc_id"] for r in res_sqlite], rel),
        })

        # 4. Qdrant Native Hybrid RRF
        t0 = time.perf_counter()
        qv_qd = suite.encode_query(qtext)
        res_qdrant = suite.search_qdrant_hybrid(qtext, top_k=10, qvec=qv_qd)
        lat = (time.perf_counter() - t0) * 1000.0
        per_backend_rows["qdrant_native_hybrid_rrf"].append({
            "qid": q["qid"], "bucket": bucket, "lat_ms": lat,
            "top_ids": [r["doc_id"] for r in res_qdrant],
            "metrics": compute_metrics([r["doc_id"] for r in res_qdrant], rel),
        })

        # 5. Typo-Tolerant Fuzzy + Hybrid RRF
        t0 = time.perf_counter()
        res_typo, repaired_q, fixes = suite.search_typo_hybrid(qtext, top_k=10, rrf_k=60)
        lat = (time.perf_counter() - t0) * 1000.0
        per_backend_rows["typo_tolerant_hybrid_rrf"].append({
            "qid": q["qid"], "bucket": bucket, "lat_ms": lat,
            "top_ids": [r["doc_id"] for r in res_typo],
            "repaired_query": repaired_q,
            "fixes": fixes,
            "metrics": compute_metrics([r["doc_id"] for r in res_typo], rel),
        })

    for b in backends:
        rows = per_backend_rows[b]
        overall = aggregate([r["metrics"] for r in rows], [r["lat_ms"] for r in rows])
        by_bucket = {}
        for bk in buckets:
            brows = [r for r in rows if r["bucket"] == bk]
            by_bucket[bk] = aggregate([r["metrics"] for r in brows], [r["lat_ms"] for r in brows])
        results["backends"][b] = {"overall": overall, "by_bucket": by_bucket}

    # Also measure pure retrieval latency WITHOUT query-embedding overhead (pre-embedded query)
    retrieval_only_ms: dict[str, list[float]] = {b: [] for b in backends}
    for q in queries:
        qv = suite.encode_query(q["query"])
        t0 = time.perf_counter(); suite.search_pure_bm25(q["query"], 10); retrieval_only_ms["pure_bm25"].append((time.perf_counter()-t0)*1000)
        t0 = time.perf_counter(); suite.search_pure_dense(q["query"], 10, qvec=qv); retrieval_only_ms["pure_dense_qdrant"].append((time.perf_counter()-t0)*1000)
        t0 = time.perf_counter(); suite.search_sqlite_hybrid(q["query"], 10, 60, qvec=qv); retrieval_only_ms["sqlite_fts5_hybrid_rrf"].append((time.perf_counter()-t0)*1000)
        t0 = time.perf_counter(); suite.search_qdrant_hybrid(q["query"], 10, qvec=qv); retrieval_only_ms["qdrant_native_hybrid_rrf"].append((time.perf_counter()-t0)*1000)
    for b in backends[:4]:
        results["backends"][b]["retrieval_only_p50_ms"] = round(float(np.percentile(retrieval_only_ms[b], 50)), 2)
        results["backends"][b]["retrieval_only_p95_ms"] = round(float(np.percentile(retrieval_only_ms[b], 95)), 2)

    # RRF k-sensitivity sweep on SQLite FTS5 + Dense Hybrid
    for k_val in [10, 30, 60, 100]:
        k_rows = []
        for q in queries:
            res = suite.search_sqlite_hybrid(q["query"], top_k=10, rrf_k=k_val)
            k_rows.append(compute_metrics([r["doc_id"] for r in res], set(q["relevant"])))
        results["rrf_k_ablation"][str(k_val)] = {
            "mrr10": round(float(np.mean([r["mrr10"] for r in k_rows])), 4),
            "recall10": round(float(np.mean([r["recall10"] for r in k_rows])), 4),
            "ndcg10": round(float(np.mean([r["ndcg10"] for r in k_rows])), 4),
        }

    # Capture 4 illustrative case studies (one per bucket)
    sample_qids = ["Q01", "Q13", "Q25", "Q38"]
    for qid in sample_qids:
        q = next(x for x in queries if x["qid"] == qid)
        cs = {"qid": qid, "bucket": q["bucket"], "query": q["query"], "relevant": q["relevant"], "top1": {}}
        for b in backends:
            row = next(r for r in per_backend_rows[b] if r["qid"] == qid)
            top1_id = row["top_ids"][0] if row["top_ids"] else None
            cs["top1"][b] = {
                "doc_id": top1_id,
                "hit": top1_id in q["relevant"],
                "mrr10": round(row["metrics"]["mrr10"], 3),
            }
            if b == "typo_tolerant_hybrid_rrf":
                cs["repaired_query"] = row["repaired_query"]
        results["case_studies"].append(cs)

    suite.close()
    out_file = OUT_DIR / "benchmark_results.json"
    out_file.write_text(json.dumps(results, indent=2), encoding="utf-8")

    # Compact summary printout
    print("=== BUILD STATS ===", json.dumps(results["build_stats"]))
    print("\n=== OVERALL METRICS ===")
    print(f"{'Backend':<28} {'MRR@10':>7} {'Rec@10':>7} {'nDCG@10':>8} {'Top1':>7} {'p50ms':>7} {'p95ms':>7} {'IdxOnly50':>10}")
    for b in backends:
        ov = results["backends"][b]["overall"]
        ro = results["backends"][b].get("retrieval_only_p50_ms", "-")
        print(f"{b:<28} {ov['mrr10']:>7.4f} {ov['recall10']:>7.4f} {ov['ndcg10']:>8.4f} {ov['top1_acc']:>7.4f} {ov['p50_ms']:>7.2f} {ov['p95_ms']:>7.2f} {str(ro):>10}")

    print("\n=== MRR@10 BY BUCKET ===")
    print(f"{'Backend':<28} {'exact_code':>11} {'semantic':>11} {'typo_noisy':>11} {'mixed_multi':>12}")
    for b in backends:
        bb = results["backends"][b]["by_bucket"]
        print(f"{b:<28} {bb['exact_code']['mrr10']:>11.4f} {bb['semantic_paraphrase']['mrr10']:>11.4f} {bb['typo_noisy']['mrr10']:>11.4f} {bb['mixed_multi']['mrr10']:>12.4f}")

    print("\n=== RRF K-ABLATION ===")
    print(json.dumps(results["rrf_k_ablation"], indent=2))
    print("\n=== CASE STUDIES ===")
    for cs in results["case_studies"]:
        print(cs["qid"], cs["bucket"], repr(cs["query"]), "->", {k: v["hit"] for k, v in cs["top1"].items()})


if __name__ == "__main__":
    main()
