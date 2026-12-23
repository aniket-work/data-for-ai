"""Run the 4-mode Permission-Aware RAG benchmark on Helios Orbital Logistics (local CPU)."""
from __future__ import annotations

import json
from pathlib import Path
import numpy as np

from policy_engine import HeliosRAGStack, PERSONAS, get_subject

BASE = Path(__file__).resolve().parent.parent
DATA = BASE / "data"
OUT = BASE / "outputs"
OUT.mkdir(parents=True, exist_ok=True)


def eval_hits(hits, expected_ids: list[str], subject, policy) -> dict:
    doc_ids = [h.id for h in hits]
    unauthorized = [h.id for h in hits if not policy.is_allowed(subject, h.metadata)]
    authorized_hits = [h.id for h in hits if policy.is_allowed(subject, h.metadata)]

    # Recall@5 over authorized expected docs
    exp_set = set(expected_ids)
    matched = [d for d in authorized_hits[:5] if d in exp_set]
    recall_at_5 = len(matched) / max(len(exp_set), 1)

    # MRR@10 over authorized expected docs
    mrr = 0.0
    for rank, d in enumerate(authorized_hits[:10], start=1):
        if d in exp_set:
            mrr = 1.0 / rank
            break

    return {
        "returned_k": len(hits),
        "unauthorized_count": len(unauthorized),
        "unauthorized_ids": unauthorized,
        "has_leak": len(unauthorized) > 0,
        "empty_context": len(authorized_hits) == 0,
        "starved_context": len(authorized_hits) < 3,
        "recall_at_5": recall_at_5,
        "mrr_at_10": mrr,
        "top_ids": doc_ids[:5],
    }


def summarize(records: list[dict], latencies: list[float]) -> dict:
    n = len(records)
    total_chunks = sum(r["returned_k"] for r in records)
    total_unauth = sum(r["unauthorized_count"] for r in records)
    return {
        "queries": n,
        "query_leak_rate_pct": round(100.0 * sum(1 for r in records if r["has_leak"]) / n, 1),
        "chunk_leak_rate_pct": round(100.0 * total_unauth / max(total_chunks, 1), 1),
        "total_leaked_chunks": total_unauth,
        "empty_context_rate_pct": round(100.0 * sum(1 for r in records if r["empty_context"]) / n, 1),
        "starved_context_rate_pct": round(100.0 * sum(1 for r in records if r["starved_context"]) / n, 1),
        "avg_authorized_chunks": round(sum(r["returned_k"] - r["unauthorized_count"] for r in records) / n, 2),
        "recall_at_5": round(float(np.mean([r["recall_at_5"] for r in records])), 3),
        "mrr_at_10": round(float(np.mean([r["mrr_at_10"] for r in records])), 3),
        "p50_ms": round(float(np.percentile(latencies, 50)), 2),
        "p95_ms": round(float(np.percentile(latencies, 95)), 2),
    }


def main():
    audit_log = OUT / "wardowl_audit.jsonl"
    if audit_log.exists():
        audit_log.unlink()

    stack = HeliosRAGStack(DATA / "corpus.json", audit_path=audit_log)
    queries = json.loads((DATA / "queries.json").read_text(encoding="utf-8"))

    # Pre-warm query embedding cache so latency measures retrieval + ACL overhead cleanly
    for q in queries:
        stack.embed_query(q["query"])

    # Split 39 steady-state queries vs 6 revocation queries
    steady = [q for q in queries if q["bucket"] != "revocation_stale"]
    rev_qs = [q for q in queries if q["bucket"] == "revocation_stale"]

    modes = ["naive_no_acl", "post_filter_k5", "pre_filter_wardowl"]
    results = {m: [] for m in modes}
    latencies = {m: [] for m in modes}
    per_bucket = {m: {} for m in modes}
    case_examples = []

    # Run steady-state benchmark (39 queries, K=5)
    for q in steady:
        subj = get_subject(q["user_id"])
        row = {"query_id": q["query_id"], "user_id": q["user_id"], "bucket": q["bucket"], "query": q["query"]}
        for m, fn in [
            ("naive_no_acl", stack.search_naive),
            ("post_filter_k5", stack.search_postfilter),
            ("pre_filter_wardowl", stack.search_prefilter),
        ]:
            # Average over 3 repeats for stable CPU latency
            ms_runs = []
            hits = []
            for _ in range(3):
                hits, ms = fn(q["query"], q["user_id"], k=5)
                ms_runs.append(ms)
            ev = eval_hits(hits, q["expected_authorized_doc_ids"], subj, stack.policy)
            results[m].append(ev)
            latencies[m].append(float(np.median(ms_runs)))
            per_bucket[m].setdefault(q["bucket"], []).append(ev)
            row[m] = ev
        case_examples.append(row)

    # Run Test 4: Permission Revocation / Stale Index Test (6 queries)
    # Revoke maya_eng from team:aurora in the LIVE ReBAC store WITHOUT re-indexing Qdrant!
    stack.rebac.revoke("user:maya_eng", "member", "team:aurora")
    rev_static, rev_static_ms = [], []
    rev_dynamic, rev_dynamic_ms = [], []
    rev_cases = []

    for q in rev_qs:
        subj = get_subject(q["user_id"])
        hits_st, ms_st = stack.search_static_tag(q["query"], q["user_id"], k=5)
        hits_dy, ms_dy = stack.search_prefilter(q["query"], q["user_id"], k=5)
        ev_st = eval_hits(hits_st, q["expected_authorized_doc_ids"], subj, stack.policy)
        ev_dy = eval_hits(hits_dy, q["expected_authorized_doc_ids"], subj, stack.policy)
        rev_static.append(ev_st)
        rev_static_ms.append(ms_st)
        rev_dynamic.append(ev_dy)
        rev_dynamic_ms.append(ms_dy)
        rev_cases.append({
            "query_id": q["query_id"],
            "query": q["query"],
            "static_tag_acl": ev_st,
            "dynamic_rebac_pushdown": ev_dy,
        })

    # Restore tuple for clean state
    stack.rebac.grant("user:maya_eng", "member", "team:aurora")

    summary = {
        "corpus_docs": len(stack.docs_raw),
        "embed_model": "BAAI/bge-small-en-v1.5",
        "embed_corpus_s": round(stack.embed_corpus_s, 2),
        "steady_queries": len(steady),
        "revocation_queries": len(rev_qs),
        "total_queries": len(queries),
        "overall": {m: summarize(results[m], latencies[m]) for m in modes},
        "by_bucket": {
            b: {
                m: summarize(per_bucket[m][b], [1.0] * len(per_bucket[m][b]))
                for m in modes
            }
            for b in ["cross_tier_public", "regional_abac", "rebac_project", "privileged_legal_hr"]
        },
        "revocation_test": {
            "revoked_tuple": "user:maya_eng -> member -> team:aurora (proj:aurora)",
            "static_doc_tag_acl": summarize(rev_static, rev_static_ms),
            "dynamic_rebac_pushdown": summarize(rev_dynamic, rev_dynamic_ms),
            "cases": rev_cases,
        },
        "notable_examples": [
            c for c in case_examples
            if c["naive_no_acl"]["has_leak"] and (c["post_filter_k5"]["empty_context"] or c["post_filter_k5"]["starved_context"])
        ][:8],
    }

    (OUT / "benchmark_results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("=== OVERALL STEADY-STATE BENCHMARK (39 Queries, K=5) ===")
    for m, s in summary["overall"].items():
        print(f"  {m:20s} | QueryLeak={s['query_leak_rate_pct']:5.1f}% | ChunkLeak={s['chunk_leak_rate_pct']:5.1f}% | "
              f"EmptyCtx={s['empty_context_rate_pct']:5.1f}% | Starved(<3)={s['starved_context_rate_pct']:5.1f}% | "
              f"R@5={s['recall_at_5']:.3f} | MRR@10={s['mrr_at_10']:.3f} | p50={s['p50_ms']:.2f}ms | p95={s['p95_ms']:.2f}ms")
    print("\n=== REVOCATION / STALE-INDEX TEST (6 Queries after revoking maya_eng from proj:aurora) ===")
    for k_name in ["static_doc_tag_acl", "dynamic_rebac_pushdown"]:
        s = summary["revocation_test"][k_name]
        print(f"  {k_name:24s} | QueryLeak={s['query_leak_rate_pct']:5.1f}% | ChunkLeak={s['chunk_leak_rate_pct']:5.1f}% | "
              f"R@5={s['recall_at_5']:.3f} | MRR@10={s['mrr_at_10']:.3f}")
    print(f"\nNotable leak+starvation examples: {len(summary['notable_examples'])}")
    print(f"Audit log lines written: {sum(1 for _ in audit_log.open())}")


if __name__ == "__main__":
    main()
