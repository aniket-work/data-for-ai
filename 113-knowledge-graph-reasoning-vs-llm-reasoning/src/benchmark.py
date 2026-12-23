"""Run the 3-Experiment Local CPU Benchmark for Lesson 113 (KG vs LLM Reasoning)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kg_engine import (
    DATA_DIR,
    DB_PATH,
    DeterministicKGEngine,
    FlatContextLLMBaseline,
    HybridNeuroSymbolicEngine,
    build_ardenvale_graph,
    persist_graph_sqlite,
)


def percentile(vals: list[float], p: float) -> float:
    s = sorted(vals)
    if not s:
        return 0.0
    k = (len(s) - 1) * (p / 100.0)
    f = int(k)
    c = min(f + 1, len(s) - 1)
    return round(s[f] + (s[c] - s[f]) * (k - f), 3)


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    G, queries = build_ardenvale_graph()
    persist_graph_sqlite(G, DB_PATH)

    kg_engine = DeterministicKGEngine(G)
    hybrid_engine = HybridNeuroSymbolicEngine(kg_engine)

    gt_map = {q["query_id"]: kg_engine.execute(q, system_name="Deterministic KG") for q in queries}
    llm_baseline = FlatContextLLMBaseline(G, gt_map)

    depth_stats = {}
    llm_run0 = {}
    hybrid_run0 = {}
    for q in queries:
        qid = q["query_id"]
        llm_run0[qid] = llm_baseline.execute(q, run_idx=0)
        hybrid_run0[qid] = hybrid_engine.execute_nl(q["nl_question"], query_id=qid)

    for d in range(1, 7):
        dq = [q for q in queries if q["hop_depth"] == d]
        llm_ok = sum(1 for q in dq if llm_run0[q["query_id"]].answer_key == gt_map[q["query_id"]].answer_key)
        kg_ok = len(dq)
        hyb_ok = sum(1 for q in dq if hybrid_run0[q["query_id"]].answer_key == gt_map[q["query_id"]].answer_key)
        depth_stats[str(d)] = {
            "queries": len(dq),
            "llm_accuracy_pct": round(100.0 * llm_ok / len(dq), 1),
            "kg_accuracy_pct": round(100.0 * kg_ok / len(dq), 1),
            "hybrid_accuracy_pct": round(100.0 * hyb_ok / len(dq), 1),
        }

    llm_overall = round(100.0 * sum(1 for q in queries if llm_run0[q["query_id"]].answer_key == gt_map[q["query_id"]].answer_key) / len(queries), 1)
    kg_overall = 100.0
    hyb_overall = round(100.0 * sum(1 for q in queries if hybrid_run0[q["query_id"]].answer_key == gt_map[q["query_id"]].answer_key) / len(queries), 1)

    llm_halluc_q = sum(1 for q in queries if len(llm_run0[q["query_id"]].hallucinated_edges) > 0)
    kg_halluc_q = sum(1 for q in queries if len(gt_map[q["query_id"]].hallucinated_edges) > 0)
    hyb_halluc_q = sum(1 for q in queries if len(hybrid_run0[q["query_id"]].hallucinated_edges) > 0)

    cc_queries = [q for q in queries if q["reasoning_family"] in ("circular_ownership", "spof_cascade") and gt_map[q["query_id"]].verdict]
    llm_cc_ok = sum(1 for q in cc_queries if llm_run0[q["query_id"]].answer_key == gt_map[q["query_id"]].answer_key)
    kg_cc_ok = len(cc_queries)
    hyb_cc_ok = sum(1 for q in cc_queries if hybrid_run0[q["query_id"]].answer_key == gt_map[q["query_id"]].answer_key)

    llm_proof_cov = round(100.0 * sum(1 for q in queries if llm_run0[q["query_id"]].proof_certificate is not None) / len(queries), 1)
    kg_proof_cov = round(100.0 * sum(1 for q in queries if gt_map[q["query_id"]].proof_certificate is not None) / len(queries), 1)
    hyb_proof_cov = round(100.0 * sum(1 for q in queries if hybrid_run0[q["query_id"]].proof_certificate is not None) / len(queries), 1)

    llm_consistent = 0
    kg_consistent = 0
    hyb_consistent = 0
    llm_lats, kg_lats, hyb_lats = [], [], []

    for q in queries:
        qid = q["query_id"]
        l_keys, k_keys, h_keys = set(), set(), set()
        for r in range(5):
            lr = llm_baseline.execute(q, run_idx=r)
            kr = kg_engine.execute(q, system_name="Deterministic KG")
            hr = hybrid_engine.execute_nl(q["nl_question"], query_id=qid)
            l_keys.add(lr.answer_key)
            k_keys.add(kr.answer_key)
            h_keys.add(hr.answer_key)
            llm_lats.append(lr.latency_ms)
            kg_lats.append(kr.latency_ms)
            hyb_lats.append(hr.latency_ms)
        if len(l_keys) == 1:
            llm_consistent += 1
        if len(k_keys) == 1:
            kg_consistent += 1
        if len(h_keys) == 1:
            hyb_consistent += 1

    results = {
        "enterprise": "Ardenvale Global Holdings",
        "graph_stats": {
            "nodes": G.number_of_nodes(),
            "edges": G.number_of_edges(),
            "queries": len(queries),
            "node_types": {
                nt: sum(1 for _, d in G.nodes(data=True) if d.get("node_type") == nt)
                for nt in sorted({d.get("node_type", "Unknown") for _, d in G.nodes(data=True)})
            },
            "edge_types": {
                rt: sum(1 for _, _, d in G.edges(data=True) if d.get("rel") == rt)
                for rt in sorted({d.get("rel", "LINK") for _, _, d in G.edges(data=True)})
            },
        },
        "exp1": {
            "by_depth": depth_stats,
            "overall_accuracy_pct": {
                "llm_baseline": llm_overall,
                "deterministic_kg": kg_overall,
                "hybrid_neuro_symbolic": hyb_overall,
            },
        },
        "exp2": {
            "hallucination_rate_pct": {
                "llm_baseline": round(100.0 * llm_halluc_q / len(queries), 1),
                "deterministic_kg": round(100.0 * kg_halluc_q / len(queries), 1),
                "hybrid_neuro_symbolic": round(100.0 * hyb_halluc_q / len(queries), 1),
            },
            "hallucinated_query_counts": {
                "llm_baseline": llm_halluc_q,
                "deterministic_kg": kg_halluc_q,
                "hybrid_neuro_symbolic": hyb_halluc_q,
            },
            "cycle_cascade_recall_pct": {
                "llm_baseline": round(100.0 * llm_cc_ok / len(cc_queries), 1),
                "deterministic_kg": round(100.0 * kg_cc_ok / len(cc_queries), 1),
                "hybrid_neuro_symbolic": round(100.0 * hyb_cc_ok / len(cc_queries), 1),
                "total_positive_cases": len(cc_queries),
            },
            "proof_certificate_coverage_pct": {
                "llm_baseline": llm_proof_cov,
                "deterministic_kg": kg_proof_cov,
                "hybrid_neuro_symbolic": hyb_proof_cov,
            },
        },
        "exp3": {
            "repeat_run_determinism_pct": {
                "llm_baseline": round(100.0 * llm_consistent / len(queries), 1),
                "deterministic_kg": round(100.0 * kg_consistent / len(queries), 1),
                "hybrid_neuro_symbolic": round(100.0 * hyb_consistent / len(queries), 1),
            },
            "latency_ms": {
                "llm_baseline": {"p50": percentile(llm_lats, 50), "p95": percentile(llm_lats, 95)},
                "deterministic_kg": {"p50": percentile(kg_lats, 50), "p95": percentile(kg_lats, 95)},
                "hybrid_neuro_symbolic": {"p50": percentile(hyb_lats, 50), "p95": percentile(hyb_lats, 95)},
            },
        },
    }

    (DATA_DIR / "benchmark_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    (DATA_DIR / "eval_queries.json").write_text(json.dumps(queries, indent=2), encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
