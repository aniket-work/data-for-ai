"""Run the 3-experiment local CPU benchmark for Silveroak Context Compression Engine."""
from __future__ import annotations

import json
from pathlib import Path
import numpy as np

from compression_engine import (
    TOKEN_BUDGET,
    generate_trajectories,
    run_strategy_raw,
    run_strategy_head_tail,
    run_strategy_generic_tfidf,
    run_strategy_four_stage,
    evaluate_output,
    persist_to_sqlite,
)

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)


def run_benchmark() -> dict:
    trajectories = generate_trajectories(seed=115)
    strategies = [
        ("raw_uncompressed", run_strategy_raw),
        ("naive_head_tail", run_strategy_head_tail),
        ("generic_extractive_tfidf", run_strategy_generic_tfidf),
        ("four_stage_fact_anchored", run_strategy_four_stage),
    ]

    all_evals: list[dict] = []
    by_strategy: dict[str, list[dict]] = {name: [] for name, _ in strategies}

    for trj in trajectories:
        for name, fn in strategies:
            res = fn(trj)
            ev = evaluate_output(trj, res)
            all_evals.append(ev)
            by_strategy[name].append(ev)

    persist_to_sqlite(DATA_DIR / "silveroak_context.db", trajectories, all_evals)

    exp1_summary = {}
    exp2_summary = {}
    for name, rows in by_strategy.items():
        avg_raw = float(np.mean([r["raw_tokens"] for r in rows]))
        avg_comp = float(np.mean([r["compressed_tokens"] for r in rows]))
        avg_red = float(np.mean([r["token_reduction_pct"] for r in rows]))
        avg_ratio = float(np.mean([r["compression_ratio"] for r in rows]))
        avg_ret = float(np.mean([r["fact_retention_pct"] for r in rows]))
        avg_snr = float(np.mean([r["snr_pct"] for r in rows]))
        avg_dist = float(np.mean([r["distractor_elimination_pct"] for r in rows]))
        fit_cnt = sum(1 for r in rows if r["fits_4096_budget"])
        fit_intact_cnt = sum(1 for r in rows if r["fits_4096_budget_intact"])
        total_facts = sum(r["facts_total"] for r in rows)
        kept_facts = sum(r["facts_kept"] for r in rows)

        exp1_summary[name] = {
            "avg_raw_tokens": round(avg_raw, 1),
            "avg_compressed_tokens": round(avg_comp, 1),
            "token_reduction_pct": round(avg_red, 2),
            "compression_ratio": round(avg_ratio, 2),
            "fact_retention_pct": round(avg_ret, 2),
            "facts_kept_total": kept_facts,
            "facts_total": total_facts,
            "avg_snr_pct": round(avg_snr, 2),
        }
        exp2_summary[name] = {
            "distractor_elimination_pct": round(avg_dist, 2),
            "budget_fit_count": fit_cnt,
            "budget_fit_pct": round(fit_cnt / len(rows) * 100.0, 2),
            "budget_fit_intact_count": fit_intact_cnt,
            "budget_fit_intact_pct": round(fit_intact_cnt / len(rows) * 100.0, 2),
        }

    d_rows = by_strategy["four_stage_fact_anchored"]
    stage_funnel = {
        "raw": round(float(np.mean([r["stage_tokens"]["raw"] for r in d_rows])), 1),
        "stage1_schema_proj": round(float(np.mean([r["stage_tokens"]["stage1_schema_proj"] for r in d_rows])), 1),
        "stage2_dedup_fold": round(float(np.mean([r["stage_tokens"]["stage2_dedup_fold"] for r in d_rows])), 1),
        "stage3_tfidf_salience": round(float(np.mean([r["stage_tokens"]["stage3_tfidf_salience"] for r in d_rows])), 1),
        "stage4_fact_anchored": round(float(np.mean([r["stage_tokens"]["stage4_fact_anchored"] for r in d_rows])), 1),
    }

    latency_summary = {}
    for name, fn in strategies:
        times_ms = []
        for _ in range(5):
            for trj in trajectories:
                res = fn(trj)
                times_ms.append(res["latency_ms"])
        arr = np.array(times_ms, dtype=float)
        latency_summary[name] = {
            "runs": len(times_ms),
            "p50_ms": round(float(np.percentile(arr, 50)), 3),
            "p95_ms": round(float(np.percentile(arr, 95)), 3),
            "mean_ms": round(float(np.mean(arr)), 3),
        }

    runs_per_day = 10_000
    price_per_1m_input_tokens_usd = 3.00
    raw_avg = exp1_summary["raw_uncompressed"]["avg_compressed_tokens"]
    d_avg = exp1_summary["four_stage_fact_anchored"]["avg_compressed_tokens"]
    daily_raw_tokens = int(round(raw_avg * runs_per_day))
    daily_comp_tokens = int(round(d_avg * runs_per_day))
    daily_saved_tokens = daily_raw_tokens - daily_comp_tokens
    daily_raw_cost_usd = round((daily_raw_tokens / 1_000_000) * price_per_1m_input_tokens_usd, 2)
    daily_comp_cost_usd = round((daily_comp_tokens / 1_000_000) * price_per_1m_input_tokens_usd, 2)
    daily_savings_usd = round(daily_raw_cost_usd - daily_comp_cost_usd, 2)
    monthly_savings_usd = round(daily_savings_usd * 30, 2)
    annual_savings_usd = round(daily_savings_usd * 365, 2)

    cost_projection = {
        "runs_per_day": runs_per_day,
        "price_per_1m_input_tokens_usd": price_per_1m_input_tokens_usd,
        "daily_raw_tokens": daily_raw_tokens,
        "daily_compressed_tokens": daily_comp_tokens,
        "daily_saved_tokens": daily_saved_tokens,
        "daily_raw_cost_usd": daily_raw_cost_usd,
        "daily_compressed_cost_usd": daily_comp_cost_usd,
        "daily_savings_usd": daily_savings_usd,
        "monthly_savings_usd": monthly_savings_usd,
        "annual_savings_usd": annual_savings_usd,
    }

    report = {
        "enterprise": "Silveroak Industrial Supply",
        "trajectory_count": len(trajectories),
        "token_budget": TOKEN_BUDGET,
        "exp1_compression_and_retention": exp1_summary,
        "exp2_distractors_and_budget": exp2_summary,
        "stage_funnel_avg_tokens": stage_funnel,
        "exp3_latency_ms": latency_summary,
        "exp3_cost_projection_10k_runs_day": cost_projection,
    }

    (DATA_DIR / "benchmark_results.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    sample_out = [
        {
            "trajectory_id": t.trajectory_id,
            "workflow": t.workflow,
            "account_name": t.account_name,
            "account_id": t.account_id,
            "query": t.query,
            "critical_facts": t.critical_facts,
        }
        for t in trajectories
    ]
    (DATA_DIR / "trajectories_manifest.json").write_text(json.dumps(sample_out, indent=2), encoding="utf-8")

    lines = [
        "=== Silveroak Industrial Supply — Context Compression Benchmark (30 Trajectories) ===",
        f"Token Budget: {TOKEN_BUDGET:,} tokens | Total Ground-Truth Critical Facts: {exp1_summary['raw_uncompressed']['facts_total']}",
        "",
        "Exp 1 — Token Reduction, Compression Ratio, Critical Fact Retention & SNR:",
    ]
    for name in ["raw_uncompressed", "naive_head_tail", "generic_extractive_tfidf", "four_stage_fact_anchored"]:
        e1 = exp1_summary[name]
        e2 = exp2_summary[name]
        l3 = latency_summary[name]
        lines.append(
            f"  {name:26s} | {e1['avg_compressed_tokens']:7.1f} tok ({e1['token_reduction_pct']:5.1f}% red, {e1['compression_ratio']:4.2f}x) "
            f"| Fact Ret: {e1['fact_retention_pct']:5.1f}% ({e1['facts_kept_total']}/{e1['facts_total']}) "
            f"| SNR: {e1['avg_snr_pct']:5.1f}% | Dist Elim: {e2['distractor_elimination_pct']:5.1f}% "
            f"| <=4096 Intact: {e2['budget_fit_intact_count']:2d}/30 ({e2['budget_fit_intact_pct']:5.1f}%) "
            f"| p50: {l3['p50_ms']:5.2f}ms p95: {l3['p95_ms']:5.2f}ms"
        )
    lines += [
        "",
        f"Stage Funnel (avg tokens): Raw {stage_funnel['raw']} -> S1 Schema {stage_funnel['stage1_schema_proj']} "
        f"-> S2 Dedup {stage_funnel['stage2_dedup_fold']} -> S3 TF-IDF {stage_funnel['stage3_tfidf_salience']} "
        f"-> S4 Fact-Anchored {stage_funnel['stage4_fact_anchored']}",
        f"10k Runs/Day Projection ($3/1M input): {daily_raw_tokens:,} -> {daily_comp_tokens:,} tok/day "
        f"(saves {daily_saved_tokens:,} tok/day | $" + f"{daily_savings_usd}/day | "
        f"$" + f"{monthly_savings_usd:,.2f}/mo | $" + f"{annual_savings_usd:,.2f}/yr)",
    ]
    stdout_txt = "\n".join(lines) + "\n"
    (DATA_DIR / "bench_stdout.txt").write_text(stdout_txt, encoding="utf-8")
    print(stdout_txt)
    return report


if __name__ == "__main__":
    run_benchmark()
