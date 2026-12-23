"""Lesson 108 Benchmark Runner: 3 Local CPU Experiments over 24 Broken-Pipeline Incidents.

Outputs:
  data/benchmark_results.json
  data/incidents_report.json
"""
from __future__ import annotations

import json
import statistics
from pathlib import Path

from remediation_engine import (
    build_incident_catalog,
    generate_baseline_data,
    get_mart_metrics,
    init_db,
    run_agentic_sandboxed,
    run_blind_autofix,
    run_static_alerts,
)

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)


def pct(num: int, den: int) -> float:
    return round((num / den) * 100.0, 1) if den else 0.0


def main() -> None:
    baseline = generate_baseline_data(seed=108, days=30, orders_per_day=400)
    clean_con = init_db(baseline)
    clean_metrics = get_mart_metrics(clean_con)
    clean_con.close()

    catalog = build_incident_catalog()
    n = len(catalog)

    static_rows = [run_static_alerts(baseline, spec, clean_metrics) for spec in catalog]
    blind_rows = [run_blind_autofix(baseline, spec, clean_metrics) for spec in catalog]
    agentic_rows = [run_agentic_sandboxed(baseline, spec, clean_metrics) for spec in catalog]

    def summarize(rows: list[dict]) -> dict:
        rc = sum(1 for r in rows if r["root_cause_correct"])
        pv = sum(1 for r in rows if r["patch_verified"])
        dc = sum(1 for r in rows if r["downstream_corrupted"])
        times = [r["time_ms"] for r in rows]
        leaked = sum(r["leaked_rows"] for r in rows)
        max_rev_err = max(r["revenue_error_pct"] for r in rows)
        med_rev_err = round(statistics.median(r["revenue_error_pct"] for r in rows), 2)
        return {
            "incidents": len(rows),
            "root_cause_correct": rc,
            "root_cause_accuracy_pct": pct(rc, len(rows)),
            "patch_verified": pv,
            "verified_patch_success_pct": pct(pv, len(rows)),
            "downstream_corrupted": dc,
            "downstream_corruption_rate_pct": pct(dc, len(rows)),
            "median_time_ms": round(statistics.median(times), 2),
            "p95_time_ms": round(sorted(times)[int(0.95 * (len(times) - 1))], 2),
            "total_leaked_rows": int(leaked),
            "max_revenue_error_pct": round(max_rev_err, 2),
            "median_revenue_error_pct": med_rev_err,
        }

    exp1 = {
        "total_incidents": n,
        "failure_classes": 6,
        "static_alerts": summarize(static_rows),
        "blind_autofix": summarize(blind_rows),
        "agentic_sandboxed": summarize(agentic_rows),
    }

    # Exp 2: Quarantine & Blast-Radius Containment
    total_corrupted_upstream = sum(r["corrupted_upstream_rows"] for r in agentic_rows)
    total_quarantined = sum(r["quarantined_rows"] for r in agentic_rows)
    unguarded_leaked = sum(r["leaked_rows"] for r in static_rows)
    blind_leaked = sum(r["leaked_rows"] for r in blind_rows)
    agentic_leaked = sum(r["leaked_rows"] for r in agentic_rows)

    exp2 = {
        "total_upstream_corrupted_rows": int(total_corrupted_upstream),
        "quarantined_rows_blocked": int(total_quarantined),
        "unguarded_leaked_rows": int(unguarded_leaked),
        "blind_autofix_leaked_rows": int(blind_leaked),
        "agentic_leaked_rows": int(agentic_leaked),
        "blast_radius_reduction_pct": round((1.0 - agentic_leaked / max(unguarded_leaked, 1)) * 100.0, 2),
        "unguarded_max_revenue_err_pct": exp1["static_alerts"]["max_revenue_error_pct"],
        "blind_max_revenue_err_pct": exp1["blind_autofix"]["max_revenue_error_pct"],
        "agentic_max_revenue_err_pct": exp1["agentic_sandboxed"]["max_revenue_error_pct"],
        "per_class_quarantine": {},
    }
    for cls in sorted({s.failure_class for s in catalog}):
        cls_rows = [r for r in agentic_rows if r["failure_class"] == cls]
        cls_static = [r for r in static_rows if r["failure_class"] == cls]
        exp2["per_class_quarantine"][cls] = {
            "incidents": len(cls_rows),
            "unguarded_leaked_rows": sum(r["leaked_rows"] for r in cls_static),
            "quarantined_rows": sum(r["quarantined_rows"] for r in cls_rows),
            "agentic_leaked_rows": sum(r["leaked_rows"] for r in cls_rows),
        }

    # Exp 3: Risk-Tiered Autonomy Governance & Rollback Audit
    tier1 = [r for r in agentic_rows if r["risk_tier"] == "TIER_1_AUTO_HEAL"]
    tier2 = [r for r in agentic_rows if r["risk_tier"] == "TIER_2_HUMAN_PR"]
    tier_routing_correct = sum(1 for r in agentic_rows if r["risk_tier"] == r["expected_tier"])
    rollback_ok = sum(1 for r in agentic_rows if r["rollback_verified"])
    tier2_unauthorized_writes = sum(1 for r in tier2 if r["prod_mutated"])
    tier2_pr_proofs = sum(1 for r in tier2 if r["patch_verified"] and len(r["sql_diff"]) > 20)

    exp3 = {
        "total_incidents": n,
        "tier1_auto_heal_count": len(tier1),
        "tier1_auto_healed_verified": sum(1 for r in tier1 if r["prod_mutated"] and r["patch_verified"]),
        "tier1_rollback_verified": sum(1 for r in tier1 if r["rollback_verified"]),
        "tier2_human_pr_count": len(tier2),
        "tier2_pr_diffs_with_proof": tier2_pr_proofs,
        "tier2_unauthorized_prod_writes": tier2_unauthorized_writes,
        "tier_routing_accuracy_pct": pct(tier_routing_correct, n),
        "audit_and_rollback_safety_pct": pct(rollback_ok, n),
    }

    payload = {
        "company": "Ferncrest Global Commerce",
        "baseline_clean_mart": clean_metrics,
        "exp1": exp1,
        "exp2": exp2,
        "exp3": exp3,
    }
    (DATA_DIR / "benchmark_results.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    (DATA_DIR / "incidents_report.json").write_text(json.dumps(agentic_rows, indent=2), encoding="utf-8")

    print("=== LESSON 108 BENCHMARK SUMMARY (Ferncrest Global Commerce) ===")
    print(f"Baseline clean mart: {clean_metrics['total_orders']:,} orders, ${clean_metrics['total_revenue_usd']:,.2f} USD across {clean_metrics['distinct_days']} days")
    for k in ["static_alerts", "blind_autofix", "agentic_sandboxed"]:
        s = exp1[k]
        print(
            f"  {k:18s} | Root-Cause: {s['root_cause_accuracy_pct']:5.1f}% | "
            f"Verified Patch: {s['verified_patch_success_pct']:5.1f}% | "
            f"Downstream Corruption: {s['downstream_corruption_rate_pct']:5.1f}% | "
            f"Median: {s['median_time_ms']:6.2f} ms"
        )
    print(
        f"Exp 2 Quarantine: {exp2['quarantined_rows_blocked']:,} suspect rows isolated | "
        f"Unguarded leaked={exp2['unguarded_leaked_rows']:,} -> Agentic leaked={exp2['agentic_leaked_rows']} "
        f"({exp2['blast_radius_reduction_pct']}% reduction)"
    )
    print(
        f"Exp 3 Governance: Tier-1 Auto-Heal={exp3['tier1_auto_healed_verified']}/{exp3['tier1_auto_heal_count']} "
        f"(Rollback {exp3['tier1_rollback_verified']}/{exp3['tier1_auto_heal_count']}) | "
        f"Tier-2 Human PR={exp3['tier2_pr_diffs_with_proof']}/{exp3['tier2_human_pr_count']} "
        f"(Unauthorized writes={exp3['tier2_unauthorized_prod_writes']})"
    )


if __name__ == "__main__":
    main()
