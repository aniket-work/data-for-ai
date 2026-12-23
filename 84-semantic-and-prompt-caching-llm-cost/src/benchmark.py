"""100% local CPU traffic-replay benchmark for Semantic & Prompt Caching.

Embeds all 900 Meridian Parcel Systems queries with BAAI/bge-small-en-v1.5 (FastEmbed),
measures real CPU embedding + cosine lookup latency, replays 5 caching architectures
across 3 traffic profiles, sweeps semantic threshold tau from 0.75 to 0.95, and logs
concrete false-positive cache-poisoning examples.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
import numpy as np
from fastembed import TextEmbedding

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "traffic_dataset.json"
OUT_PATH = Path(__file__).resolve().parent.parent / "outputs" / "benchmark_results.json"
OUT_PATH.parent.mkdir(parents=True, exist_ok=True)


def cost_usd(
    static_tok: int,
    dyn_tok: int,
    out_tok: int,
    pricing: dict,
    prompt_hit: bool,
    prompt_write: bool,
    semantic_hit: bool,
) -> float:
    if semantic_hit:
        return 0.0
    in_uncached = pricing["input_uncached"] / 1_000_000.0
    in_read = pricing["input_cached_read"] / 1_000_000.0
    in_write = pricing["input_cached_write"] / 1_000_000.0
    out_rate = pricing["output"] / 1_000_000.0

    if prompt_hit:
        in_cost = static_tok * in_read + dyn_tok * in_uncached
    elif prompt_write:
        in_cost = static_tok * in_write + dyn_tok * in_uncached
    else:
        in_cost = (static_tok + dyn_tok) * in_uncached
    return in_cost + out_tok * out_rate


def partition_key(q: dict) -> str:
    """Guard key: isolates tenant, plan tier, fiscal period, and blocks write actions."""
    return f"{q['tenant_id']}|{q['plan_tier']}|{q['fiscal_period']}|{q['entity_scope']}"


def simulate_strategy(
    queries: list[dict],
    embeddings: np.ndarray,
    embed_lat_ms: float,
    pricing: dict,
    lat_model: dict,
    strategy: str,
    tau: float = 0.88,
    collect_poison_examples: bool = False,
) -> dict:
    """Replay queries sequentially in arrival order."""
    n = len(queries)
    ttl_s = lat_model["prompt_cache_ttl_s"]
    last_prompt_write_ts = -1e9

    # Semantic cache storage: list of (embedding, query_dict)
    sem_entries: list[tuple[np.ndarray, dict]] = []
    # Partitioned semantic cache storage: key -> list of (embedding, query_dict)
    part_entries: dict[str, list[tuple[np.ndarray, dict]]] = {}

    total_cost = 0.0
    sem_hits = 0
    sem_true_hits = 0
    sem_false_positives = 0
    prompt_hits = 0
    prompt_writes = 0
    latencies: list[float] = []
    poison_examples: list[dict] = []

    use_sem = strategy in ("unguarded_semantic", "layered_hybrid")
    guarded = strategy == "layered_hybrid"
    use_prompt = strategy in ("bad_order_prompt", "good_order_prompt", "layered_hybrid")
    bad_order = strategy == "bad_order_prompt"

    for i, q in enumerate(queries):
        emb = embeddings[i]
        ts = q["timestamp_s"]

        is_sem_hit = False
        lookup_ms = 0.0

        if use_sem:
            # Never serve mutating write actions from semantic cache when guarded
            if guarded and q["is_write_action"]:
                is_sem_hit = False
                lookup_ms = embed_lat_ms
            else:
                t0 = time.perf_counter()
                pool = part_entries.get(partition_key(q), []) if guarded else sem_entries
                best_sim = -1.0
                best_entry = None
                if pool:
                    mat = np.stack([e[0] for e in pool], axis=0)
                    sims = mat @ emb  # embeddings are L2-normalized
                    best_idx = int(np.argmax(sims))
                    best_sim = float(sims[best_idx])
                    best_entry = pool[best_idx][1]
                lookup_ms = embed_lat_ms + (time.perf_counter() - t0) * 1000.0

                if best_entry is not None and best_sim >= tau:
                    is_sem_hit = True
                    sem_hits += 1
                    if best_entry["answer_key"] == q["answer_key"]:
                        sem_true_hits += 1
                    else:
                        sem_false_positives += 1
                        if collect_poison_examples and len(poison_examples) < 12:
                            poison_examples.append({
                                "incoming_query": q["query"],
                                "cached_query": best_entry["query"],
                                "cosine_similarity": round(best_sim, 4),
                                "incoming_key": q["answer_key"],
                                "cached_key": best_entry["answer_key"],
                                "profile": q["profile"],
                                "tau": tau,
                            })

        is_prompt_hit = False
        is_prompt_write = False
        if not is_sem_hit and use_prompt:
            if bad_order:
                # Dynamic timestamp/user_id placed BEFORE static prefix -> prefix hash changes every request
                is_prompt_hit = False
                is_prompt_write = True
                prompt_writes += 1
            else:
                if (ts - last_prompt_write_ts) <= ttl_s:
                    is_prompt_hit = True
                    prompt_hits += 1
                else:
                    is_prompt_write = True
                    prompt_writes += 1
                    last_prompt_write_ts = ts

        c = cost_usd(
            q["static_tokens"],
            q["dynamic_tokens"],
            q["output_tokens"],
            pricing,
            prompt_hit=is_prompt_hit,
            prompt_write=is_prompt_write,
            semantic_hit=is_sem_hit,
        )
        total_cost += c

        if is_sem_hit:
            latencies.append(lookup_ms)
        else:
            llm_lat = lat_model["prompt_cached_llm_p50"] if is_prompt_hit else lat_model["uncached_llm_p50"]
            latencies.append(lookup_ms + llm_lat)
            # Populate semantic cache on miss
            if use_sem and not (guarded and q["is_write_action"]):
                if guarded:
                    part_entries.setdefault(partition_key(q), []).append((emb, q))
                else:
                    sem_entries.append((emb, q))

    lat_arr = np.array(latencies, dtype=np.float64)
    return {
        "strategy": strategy,
        "tau": tau if use_sem else None,
        "queries": n,
        "total_cost_usd": round(total_cost, 4),
        "cost_per_1k_queries_usd": round(total_cost * (1000.0 / n), 4),
        "semantic_hits": sem_hits,
        "semantic_hit_rate_pct": round(100.0 * sem_hits / n, 2),
        "semantic_true_hits": sem_true_hits,
        "false_positives": sem_false_positives,
        "false_positive_rate_pct": round(100.0 * sem_false_positives / n, 2),
        "poison_share_of_hits_pct": round(100.0 * sem_false_positives / sem_hits, 2) if sem_hits else 0.0,
        "prompt_cache_hits": prompt_hits,
        "prompt_cache_hit_rate_pct": round(100.0 * prompt_hits / n, 2),
        "prompt_cache_writes": prompt_writes,
        "p50_latency_ms": round(float(np.percentile(lat_arr, 50)), 2),
        "p95_latency_ms": round(float(np.percentile(lat_arr, 95)), 2),
        "mean_latency_ms": round(float(np.mean(lat_arr)), 2),
        "poison_examples": poison_examples,
    }


def main():
    dataset = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    pricing = dataset["pricing_per_1m_tokens_usd"]
    lat_model = dataset["latency_model_ms"]

    print("Loading BAAI/bge-small-en-v1.5 via FastEmbed...", flush=True)
    model = TextEmbedding(model_name="BAAI/bge-small-en-v1.5")

    # Warm up and measure per-query single-query CPU embedding latency
    _ = list(model.embed(["warmup query for Meridian Parcel Systems"]))
    sample_qs = [q["query"] for q in dataset["profiles"]["mixed_copilot"][:40]]
    t0 = time.perf_counter()
    for sq in sample_qs:
        _ = next(model.embed([sq]))
    single_embed_ms = ((time.perf_counter() - t0) * 1000.0) / len(sample_qs)
    print(f"Measured single-query CPU embedding latency: {single_embed_ms:.2f} ms", flush=True)

    # Embed all 900 queries (L2 normalized)
    profile_embeddings: dict[str, np.ndarray] = {}
    for pname, qlist in dataset["profiles"].items():
        texts = [q["query"] for q in qlist]
        t_start = time.perf_counter()
        vecs = np.array(list(model.embed(texts)), dtype=np.float32)
        norms = np.linalg.norm(vecs, axis=1, keepdims=True)
        vecs = vecs / np.maximum(norms, 1e-12)
        profile_embeddings[pname] = vecs
        print(f"Embedded {pname}: {vecs.shape} in {time.perf_counter() - t_start:.2f}s", flush=True)

    strategies = [
        ("no_cache", "No Cache (Baseline)", 0.88),
        ("bad_order_prompt", "Bad-Order Prompt Cache", 0.88),
        ("good_order_prompt", "Good-Order Prompt Cache", 0.88),
        ("unguarded_semantic", "Unguarded Semantic (tau=0.86)", 0.86),
        ("layered_hybrid", "Layered Hybrid (Guarded tau=0.88 + Prompt)", 0.88),
    ]

    profile_results: dict[str, dict] = {}
    all_poison_examples: list[dict] = []

    for pname, qlist in dataset["profiles"].items():
        embs = profile_embeddings[pname]
        res_map = {}
        base_cost = None
        for sid, label, tau in strategies:
            r = simulate_strategy(
                qlist, embs, single_embed_ms, pricing, lat_model, sid, tau=tau,
                collect_poison_examples=(sid == "unguarded_semantic"),
            )
            r["label"] = label
            if sid == "no_cache":
                base_cost = r["total_cost_usd"]
            res_map[sid] = r
            if r["poison_examples"]:
                all_poison_examples.extend(r["poison_examples"])

        # Compute savings vs baseline
        for sid, r in res_map.items():
            r["savings_vs_baseline_pct"] = round(100.0 * (base_cost - r["total_cost_usd"]) / base_cost, 2)
        profile_results[pname] = res_map

    # Sweep tau from 0.75 to 0.95 (step 0.02) on mixed_copilot & support_faq
    taus = [round(0.75 + 0.02 * k, 2) for k in range(11)]  # 0.75 .. 0.95
    tau_sweep: dict[str, list[dict]] = {"mixed_copilot": [], "support_faq": [], "long_tail_analytics": []}
    for pname in ["mixed_copilot", "support_faq", "long_tail_analytics"]:
        qlist = dataset["profiles"][pname]
        embs = profile_embeddings[pname]
        base_cost = profile_results[pname]["no_cache"]["total_cost_usd"]
        for tau in taus:
            ung = simulate_strategy(qlist, embs, single_embed_ms, pricing, lat_model, "unguarded_semantic", tau=tau)
            hyb = simulate_strategy(qlist, embs, single_embed_ms, pricing, lat_model, "layered_hybrid", tau=tau)
            tau_sweep[pname].append({
                "tau": tau,
                "unguarded_hit_rate_pct": ung["semantic_hit_rate_pct"],
                "unguarded_fp_rate_pct": ung["false_positive_rate_pct"],
                "unguarded_fp_count": ung["false_positives"],
                "unguarded_savings_pct": round(100.0 * (base_cost - ung["total_cost_usd"]) / base_cost, 2),
                "unguarded_p50_ms": ung["p50_latency_ms"],
                "hybrid_sem_hit_rate_pct": hyb["semantic_hit_rate_pct"],
                "hybrid_prompt_hit_rate_pct": hyb["prompt_cache_hit_rate_pct"],
                "hybrid_fp_rate_pct": hyb["false_positive_rate_pct"],
                "hybrid_fp_count": hyb["false_positives"],
                "hybrid_savings_pct": round(100.0 * (base_cost - hyb["total_cost_usd"]) / base_cost, 2),
                "hybrid_p50_ms": hyb["p50_latency_ms"],
            })

    # Compute exact cosine similarities for flagship trap pairs
    trap_pairs = [
        ("What is the refund policy for Starter plan customers?", "What is the refund policy for Enterprise plan customers?", "Plan Tier Trap"),
        ("What was the EU cold-chain gross margin in Q2 2025?", "What was the EU cold-chain gross margin in Q2 2026?", "Fiscal Period Trap"),
        ("What is the negotiated volume discount rate for tenant acme_mfg?", "What is the negotiated volume discount rate for tenant helios_med?", "Multi-Tenant Leak Trap"),
        ("Cancel and refund outbound shipment MP-88412 immediately", "Cancel and refund outbound shipment MP-88419 immediately", "Mutating Action Trap"),
        ("How do I rotate my Meridian Parcel API key without downtime?", "Where do I rotate API credentials in the Meridian dashboard?", "Safe Paraphrase (True Hit)"),
    ]
    trap_pair_scores = []
    for q1, q2, cat in trap_pairs:
        v = np.array(list(model.embed([q1, q2])), dtype=np.float32)
        v = v / np.linalg.norm(v, axis=1, keepdims=True)
        sim = float(v[0] @ v[1])
        trap_pair_scores.append({
            "category": cat,
            "query_a": q1,
            "query_b": q2,
            "cosine_similarity": round(sim, 4),
            "safe_to_reuse": cat.startswith("Safe"),
        })

    output = {
        "company": dataset["company"],
        "embedding_model": dataset["embedding_model"],
        "total_queries": 900,
        "measured_cpu_embed_latency_ms": round(single_embed_ms, 2),
        "pricing_per_1m_tokens_usd": pricing,
        "latency_model_ms": lat_model,
        "profiles": profile_results,
        "tau_sweep": tau_sweep,
        "trap_pair_scores": trap_pair_scores,
        "poison_examples": all_poison_examples[:10],
    }
    OUT_PATH.write_text(json.dumps(output, indent=2), encoding="utf-8")
    print("\n=== BENCHMARK SUMMARY ===")
    for pname, res_map in profile_results.items():
        print(f"\n--- {pname} ---")
        for sid, r in res_map.items():
            print(
                f"  {r['label']:<44} | Cost/1k: ${r['cost_per_1k_queries_usd']:6.2f} | "
                f"Savings: {r['savings_vs_baseline_pct']:6.2f}% | SemHit: {r['semantic_hit_rate_pct']:5.1f}% | "
                f"PromptHit: {r['prompt_cache_hit_rate_pct']:5.1f}% | FP: {r['false_positive_rate_pct']:5.2f}% ({r['false_positives']}) | "
                f"p50: {r['p50_latency_ms']:6.1f}ms"
            )
    print("\n=== TRAP PAIR COSINE SCORES ===")
    for tp in trap_pair_scores:
        print(f"  [{tp['category']}] cos={tp['cosine_similarity']:.4f} | {tp['query_a']}  <->  {tp['query_b']}")


if __name__ == "__main__":
    main()
