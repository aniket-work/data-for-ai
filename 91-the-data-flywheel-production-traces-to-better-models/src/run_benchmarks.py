"""Run all 3 Data Flywheel CPU benchmarks and save results to SQLite + JSON."""
from __future__ import annotations

import json
import random
import sqlite3
import time
from pathlib import Path

import numpy as np
from sklearn.metrics import accuracy_score

from dataset import LABELS, generate_dataset
from flywheel_engine import (
    Embedder,
    eval_router,
    load_traces,
    predict_v0_heuristic,
    select_diverse_indices,
    train_specialist_router,
)

BASE = Path(__file__).resolve().parent.parent
DB_PATH = BASE / "data" / "flywheel.db"
OUT_JSON = BASE / "data" / "benchmark_results.json"


def main():
    t_start = time.perf_counter()
    ds_info = generate_dataset(DB_PATH, seed=91)
    train_rows, test_rows = load_traces(DB_PATH)

    embedder = Embedder()

    single_lats = []
    for r in test_rows[:40]:
        t0 = time.perf_counter()
        _ = list(embedder.model.embed([r["text"]]))
        single_lats.append((time.perf_counter() - t0) * 1000.0)
    embed_p50_ms = float(np.median(single_lats))

    train_texts = [r["text"] for r in train_rows]
    test_texts = [r["text"] for r in test_rows]
    y_train_true = [r["true_label"] for r in train_rows]
    y_train_teacher = [r["teacher_70b_label"] for r in train_rows]
    y_test = [r["true_label"] for r in test_rows]
    test_teacher = [r["teacher_70b_label"] for r in test_rows]
    test_teacher_lat = [r["teacher_70b_latency_ms"] for r in test_rows]
    test_teacher_cost = [r["teacher_70b_cost_usd"] for r in test_rows]
    test_diffs = [r["difficulty"] for r in test_rows]

    X_train = embedder.encode(train_texts)
    X_test = embedder.encode(test_texts)

    res_teacher = eval_router(
        None, X_test, test_texts, y_test, test_teacher, test_teacher_lat, test_teacher_cost, test_diffs,
        mode="teacher_70b", embed_p50_ms=embed_p50_ms,
    )
    res_v0 = eval_router(
        None, X_test, test_texts, y_test, test_teacher, test_teacher_lat, test_teacher_cost, test_diffs,
        mode="v0_heuristic", embed_p50_ms=embed_p50_ms,
    )

    rng = random.Random(91)
    v1_idxs = rng.sample(range(len(train_rows)), 80)
    clf_v1 = train_specialist_router(X_train[v1_idxs], [y_train_true[i] for i in v1_idxs], reg_strength=4.0)
    res_v1 = eval_router(
        clf_v1, X_test, test_texts, y_test, test_teacher, test_teacher_lat, test_teacher_cost, test_diffs,
        mode="specialist", escalate_threshold=0.0, embed_p50_ms=embed_p50_ms,
    )

    v0_train_unc = []
    for i, text in enumerate(train_texts):
        lbl0, conf0 = predict_v0_heuristic(text)
        disagree = 1.0 if lbl0 != y_train_teacher[i] else 0.0
        v0_train_unc.append(0.6 * disagree + 0.4 * (1.0 - conf0))
    v0_train_unc_arr = np.asarray(v0_train_unc, dtype=np.float32)

    v2_idxs = select_diverse_indices(X_train, budget=80, prior_uncertainties=v0_train_unc_arr, seed=91)
    clf_v2 = train_specialist_router(X_train[v2_idxs], [y_train_true[i] for i in v2_idxs], reg_strength=6.0)
    res_v2 = eval_router(
        clf_v2, X_test, test_texts, y_test, test_teacher, test_teacher_lat, test_teacher_cost, test_diffs,
        mode="specialist", escalate_threshold=0.0, embed_p50_ms=embed_p50_ms,
    )

    v2_train_probs = clf_v2.predict_proba(X_train)
    v2_train_maxp = v2_train_probs.max(axis=1)
    v2_train_preds = [clf_v2.classes_[int(np.argmax(p))] for p in v2_train_probs]
    remaining = [i for i in range(len(train_rows)) if i not in set(v2_idxs)]
    remaining.sort(key=lambda i: (0 if v2_train_preds[i] != y_train_teacher[i] else 1, v2_train_maxp[i]))
    distill_idxs = remaining[:320]

    v3_idxs = v2_idxs + distill_idxs
    v3_labels = [y_train_true[i] for i in v2_idxs] + [y_train_teacher[i] for i in distill_idxs]
    clf_v3 = train_specialist_router(X_train[v3_idxs], v3_labels, reg_strength=10.0)

    res_v3_local = eval_router(
        clf_v3, X_test, test_texts, y_test, test_teacher, test_teacher_lat, test_teacher_cost, test_diffs,
        mode="specialist", escalate_threshold=0.0, embed_p50_ms=embed_p50_ms,
    )
    res_v3_hybrid = eval_router(
        clf_v3, X_test, test_texts, y_test, test_teacher, test_teacher_lat, test_teacher_cost, test_diffs,
        mode="specialist", escalate_threshold=0.62, embed_p50_ms=embed_p50_ms,
    )

    exp1 = [
        {"variant": "v0_heuristic", "label": "v0 Zero-Shot Heuristic", "human_labels": 0, "distilled_traces": 0, **{k: v for k, v in res_v0.items() if k not in ("preds", "confs")}},
        {"variant": "v1_random_80", "label": "v1 Random 80 Expert", "human_labels": 80, "distilled_traces": 0, **{k: v for k, v in res_v1.items() if k not in ("preds", "confs")}},
        {"variant": "v2_diverse_80", "label": "v2 Diverse 80 Expert", "human_labels": 80, "distilled_traces": 0, **{k: v for k, v in res_v2.items() if k not in ("preds", "confs")}},
        {"variant": "v3_distilled_local", "label": "v3 Distilled Specialist (100% Local)", "human_labels": 80, "distilled_traces": 320, **{k: v for k, v in res_v3_local.items() if k not in ("preds", "confs")}},
        {"variant": "v3_distilled_hybrid", "label": "v3 Distilled + Selective Escalation", "human_labels": 80, "distilled_traces": 320, **{k: v for k, v in res_v3_hybrid.items() if k not in ("preds", "confs")}},
        {"variant": "teacher_70b", "label": "70B Teacher Only (Reference)", "human_labels": 0, "distilled_traces": 0, **{k: v for k, v in res_teacher.items() if k not in ("preds", "confs")}},
    ]

    budgets = [20, 50, 80, 100, 200]
    exp2 = []
    for b in budgets:
        rand_accs = []
        for s in range(8):
            r_local = random.Random(100 + s * 17 + b)
            idxs = r_local.sample(range(len(train_rows)), b)
            clf_r = train_specialist_router(X_train[idxs], [y_train_true[i] for i in idxs], reg_strength=5.0)
            preds_r = clf_r.predict(X_test)
            rand_accs.append(accuracy_score(y_test, preds_r) * 100.0)

        div_idxs = select_diverse_indices(X_train, budget=b, prior_uncertainties=v0_train_unc_arr, seed=91)
        clf_d = train_specialist_router(X_train[div_idxs], [y_train_true[i] for i in div_idxs], reg_strength=6.0)
        div_acc = accuracy_score(y_test, clf_d.predict(X_test)) * 100.0

        exp2.append({
            "budget": b,
            "random_mean_acc_pct": round(float(np.mean(rand_accs)), 2),
            "random_std_pct": round(float(np.std(rand_accs)), 2),
            "diverse_acc_pct": round(float(div_acc), 2),
            "gain_pts": round(float(div_acc - np.mean(rand_accs)), 2),
        })

    reg_candidates = []
    for i, r in enumerate(test_rows):
        v0_wrong = res_v0["preds"][i] != r["true_label"]
        v1_wrong = res_v1["preds"][i] != r["true_label"]
        if v0_wrong or v1_wrong:
            mode = "edge_case_ambiguity" if r["difficulty"] == "edge_case" else ("production_drift" if r["is_drift"] else "standard_miss")
            sev = "P0_critical" if r["true_label"] in ("cold_chain_alert", "customs_hold") else "P1_high"
            reg_candidates.append((i, r, mode, sev))

    golden_tests = []
    per_label = {lbl: [] for lbl in LABELS}
    for item in reg_candidates:
        per_label[item[1]["true_label"]].append(item)
    while len(golden_tests) < 50:
        progressed = False
        for lbl in LABELS:
            if per_label[lbl] and len(golden_tests) < 50:
                golden_tests.append(per_label[lbl].pop(0))
                progressed = True
        if not progressed:
            break

    g_idxs = [g[0] for g in golden_tests]
    g_y = [g[1]["true_label"] for g in golden_tests]

    v3_bad_idxs = [i for i in v3_idxs if (y_train_true[i] if i in set(v2_idxs) else y_train_teacher[i]) != "edi_api_sync" or (i % 4 == 0)]
    v3_bad_labels = [y_train_true[i] if i in set(v2_idxs) else y_train_teacher[i] for i in v3_bad_idxs]
    for k, idx_val in enumerate(v3_bad_idxs):
        if v3_bad_labels[k] == "cold_chain_alert" and k % 2 == 0:
            v3_bad_labels[k] = "customs_hold"
    clf_v3_bad = train_specialist_router(X_train[v3_bad_idxs], v3_bad_labels, reg_strength=10.0)
    res_v3_bad = eval_router(
        clf_v3_bad, X_test, test_texts, y_test, test_teacher, test_teacher_lat, test_teacher_cost, test_diffs,
        mode="specialist", escalate_threshold=0.0, embed_p50_ms=embed_p50_ms,
    )

    CI_THRESHOLD = 92.0

    def score_ci(name: str, preds_all: list[str], overall_acc: float) -> dict:
        passed = sum(1 for idx_t, exp in zip(g_idxs, g_y) if preds_all[idx_t] == exp)
        pass_rate = round((passed / len(g_idxs)) * 100.0, 2)
        p0_items = [(idx_t, exp) for (idx_t, _, _, sev), exp in zip(golden_tests, g_y) if sev == "P0_critical"]
        p0_passed = sum(1 for idx_t, exp in p0_items if preds_all[idx_t] == exp)
        p0_rate = round((p0_passed / max(1, len(p0_items))) * 100.0, 2)
        decision = "PASS_DEPLOY" if (pass_rate >= CI_THRESHOLD and p0_rate >= 90.0) else "BLOCK_DEPLOY"
        return {
            "candidate": name,
            "overall_test_acc_pct": overall_acc,
            "golden_passed": passed,
            "golden_total": len(g_idxs),
            "golden_pass_rate_pct": pass_rate,
            "p0_pass_rate_pct": p0_rate,
            "ci_gate_decision": decision,
        }

    exp3 = [
        score_ci("v0 Zero-Shot Heuristic", res_v0["preds"], res_v0["accuracy_pct"]),
        score_ci("v1 Random 80 Expert", res_v1["preds"], res_v1["accuracy_pct"]),
        score_ci("v2 Diverse 80 Expert", res_v2["preds"], res_v2["accuracy_pct"]),
        score_ci("v3 Distilled Specialist", res_v3_local["preds"], res_v3_local["accuracy_pct"]),
        score_ci("v3 + Selective Escalation", res_v3_hybrid["preds"], res_v3_hybrid["accuracy_pct"]),
        score_ci("v3-BadDeploy (Silent Regression)", res_v3_bad["preds"], res_v3_bad["accuracy_pct"]),
    ]

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    for idx_v in v2_idxs:
        cur.execute(
            "INSERT OR REPLACE INTO expert_labels VALUES (?, ?, ?, ?, ?)",
            (train_rows[idx_v]["trace_id"], "diverse_failure_mined", 80, train_rows[idx_v]["true_label"], "ops_sme_lead"),
        )
    for k, (idx_t, r, mode, sev) in enumerate(golden_tests, start=1):
        cur.execute(
            "INSERT OR REPLACE INTO regression_suite VALUES (?, ?, ?, ?, ?, ?, ?)",
            (f"reg_{k:03d}", r["trace_id"], r["text"], r["true_label"], mode, sev, "v2->v3"),
        )
    for row in exp1:
        cur.execute("INSERT INTO benchmark_runs (experiment, variant, metrics_json) VALUES (?, ?, ?)", ("exp1_progression", row["variant"], json.dumps(row)))
    for row in exp2:
        cur.execute("INSERT INTO benchmark_runs (experiment, variant, metrics_json) VALUES (?, ?, ?)", ("exp2_curation_curve", f"budget_{row['budget']}", json.dumps(row)))
    for row in exp3:
        cur.execute("INSERT INTO benchmark_runs (experiment, variant, metrics_json) VALUES (?, ?, ?)", ("exp3_ci_gate", row["candidate"], json.dumps(row)))
    conn.commit()
    conn.close()

    sample_traces = []
    for i in range(40):
        r = test_rows[i]
        sample_traces.append({
            "trace_id": r["trace_id"],
            "account_tier": r["account_tier"],
            "channel": r["channel"],
            "difficulty": r["difficulty"],
            "is_drift": bool(r["is_drift"]),
            "text": r["text"],
            "true_label": r["true_label"],
            "v0_pred": res_v0["preds"][i],
            "v2_pred": res_v2["preds"][i],
            "v3_pred": res_v3_hybrid["preds"][i],
            "v3_conf": res_v3_local["confs"][i],
            "escalated": res_v3_local["confs"][i] < 0.62,
        })

    payload = {
        "company": "BeaconPort Logistics",
        "embedder": "BAAI/bge-small-en-v1.5 (fastembed ONNX CPU)",
        "embed_p50_ms": round(embed_p50_ms, 2),
        "dataset": ds_info,
        "runtime_seconds": round(time.perf_counter() - t_start, 2),
        "ci_threshold_pct": CI_THRESHOLD,
        "exp1_progression": exp1,
        "exp2_curation_curve": exp2,
        "exp3_ci_gate": exp3,
        "sample_traces": sample_traces,
        "golden_regression_samples": [
            {
                "test_id": f"reg_{k:03d}",
                "trace_id": r["trace_id"],
                "expected_label": r["true_label"],
                "failure_mode": mode,
                "severity": sev,
                "v0_pred": res_v0["preds"][idx_t],
                "v3_pred": res_v3_hybrid["preds"][idx_t],
                "v3_bad_pred": res_v3_bad["preds"][idx_t],
                "text": r["text"],
            }
            for k, (idx_t, r, mode, sev) in enumerate(golden_tests[:20], start=1)
        ],
    }

    OUT_JSON.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    print("=== EXPERIMENT 1: FLYWHEEL PROGRESSION ===")
    for row in exp1:
        print(
            f"{row['label']:38s} | Acc {row['accuracy_pct']:5.2f}% | F1 {row['macro_f1_pct']:5.2f}% "
            f"| p50 {row['p50_latency_ms']:6.2f}ms | USD/10k {row['cost_per_10k_usd']:5.2f} "
            f"| Esc {row['escalation_rate_pct']:5.1f}% | Edge {row['by_difficulty_pct']['edge_case']:5.1f}% "
            f"| Drift {row['by_difficulty_pct']['drift']:5.1f}%"
        )

    print("\n=== EXPERIMENT 2: CURATION CURVE (RANDOM vs DIVERSE+FAILURE-MINED) ===")
    for row in exp2:
        print(
            f"n={row['budget']:3d} | Random {row['random_mean_acc_pct']:5.2f}% (+/-{row['random_std_pct']:.2f}) "
            f"| Diverse+Mined {row['diverse_acc_pct']:5.2f}% | Gain {row['gain_pts']:+.2f} pts"
        )

    print("\n=== EXPERIMENT 3: FAILURE-TO-REGRESSION-TEST CI GATE (50 Golden Tests) ===")
    for row in exp3:
        print(
            f"{row['candidate']:34s} | Overall {row['overall_test_acc_pct']:5.2f}% "
            f"| Golden {row['golden_passed']:2d}/{row['golden_total']} ({row['golden_pass_rate_pct']:5.1f}%) "
            f"| P0 {row['p0_pass_rate_pct']:5.1f}% | {row['ci_gate_decision']}"
        )

    print(f"\nTotal runtime: {payload['runtime_seconds']}s | Single-query embed p50: {payload['embed_p50_ms']}ms")


if __name__ == "__main__":
    main()
