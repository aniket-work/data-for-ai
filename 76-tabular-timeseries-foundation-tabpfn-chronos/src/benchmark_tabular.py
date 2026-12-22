"""Part A: Candid TabPFN v2 vs XGBoost (Default & Tuned) vs Random Forest benchmark."""
from __future__ import annotations

import json
import os
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, f1_score, roc_auc_score
from sklearn.model_selection import GridSearchCV, StratifiedKFold, train_test_split
from tabpfn import TabPFNClassifier
from tabpfn.constants import ModelVersion
from xgboost import XGBClassifier

from datasets import get_tabular_datasets, load_harborline_spoilage

warnings.filterwarnings("ignore")
os.environ["HF_HUB_DISABLE_XET"] = "1"

OUT_DIR = Path(__file__).resolve().parent.parent / "outputs"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def compute_auc(y_true: np.ndarray, probs: np.ndarray, n_classes: int) -> float:
    if n_classes == 2:
        return float(roc_auc_score(y_true, probs[:, 1]))
    return float(roc_auc_score(y_true, probs, multi_class="ovr", average="macro"))


def run_tabular_benchmark() -> dict:
    datasets = get_tabular_datasets()
    rows = []

    for ds in datasets:
        X, y, n_classes = ds["X"], ds["y"], ds["n_classes"]
        n_splits = 3 if len(y) > 1000 else 5
        skf = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=42)

        print(f"\n=== Dataset: {ds['name']} ({X.shape[0]} rows x {X.shape[1]} cols, {n_classes} classes, {n_splits}-fold CV) ===", flush=True)

        models = {
            "TabPFN v2 (Zero-Tune)": lambda: TabPFNClassifier.create_default_for_version(
                ModelVersion.V2, device="cpu", n_estimators=2 if len(y) > 1200 else 4, ignore_pretraining_limits=True
            ),
            "XGBoost (Default)": lambda: XGBClassifier(
                random_state=42, eval_metric="logloss", n_jobs=4
            ),
            "XGBoost (Tuned GridCV)": lambda: GridSearchCV(
                XGBClassifier(random_state=42, eval_metric="logloss", n_jobs=4),
                param_grid={
                    "max_depth": [3, 5, 7],
                    "learning_rate": [0.05, 0.15],
                    "n_estimators": [100, 200],
                },
                cv=3,
                scoring="roc_auc" if n_classes == 2 else "roc_auc_ovr",
                n_jobs=1,
            ),
            "Random Forest": lambda: RandomForestClassifier(
                n_estimators=200, random_state=42, n_jobs=4
            ),
        }

        for mname, factory in models.items():
            aucs, accs, f1s, times = [], [], [], []
            for tr_idx, te_idx in skf.split(X, y):
                X_tr, X_te = X[tr_idx], X[te_idx]
                y_tr, y_te = y[tr_idx], y[te_idx]
                clf = factory()
                t0 = time.perf_counter()
                clf.fit(X_tr, y_tr)
                probs = clf.predict_proba(X_te)
                preds = np.argmax(probs, axis=1)
                dt = time.perf_counter() - t0
                aucs.append(compute_auc(y_te, probs, n_classes))
                accs.append(float(accuracy_score(y_te, preds)))
                f1s.append(float(f1_score(y_te, preds, average="macro")))
                times.append(dt)

            rec = {
                "dataset_id": ds["id"],
                "dataset": ds["name"],
                "source": ds["source"],
                "n_rows": int(X.shape[0]),
                "n_cols": int(X.shape[1]),
                "n_classes": int(n_classes),
                "model": mname,
                "roc_auc": round(float(np.mean(aucs)), 4),
                "accuracy": round(float(np.mean(accs)), 4),
                "f1_macro": round(float(np.mean(f1s)), 4),
                "avg_fold_sec": round(float(np.mean(times)), 3),
            }
            rows.append(rec)
            print(
                f"  {mname:24s} | AUC={rec['roc_auc']:.4f} | Acc={rec['accuracy']:.4f} | F1={rec['f1_macro']:.4f} | {rec['avg_fold_sec']:.3f}s/fold",
                flush=True,
            )

    # Scaling Stress Test: 20,000 rows Harborline ColdChain
    print("\n=== Scaling Stress Test: 20,000 rows (Harborline ColdChain) ===", flush=True)
    X_big, y_big, _ = load_harborline_spoilage(n_rows=20000, seed=99)
    X_tr, X_te, y_tr, y_te = train_test_split(X_big, y_big, test_size=0.2, random_state=42, stratify=y_big)

    # XGBoost on full 16,000 train rows
    t0 = time.perf_counter()
    xgb_big = XGBClassifier(max_depth=5, learning_rate=0.1, n_estimators=200, random_state=42, eval_metric="logloss", n_jobs=4)
    xgb_big.fit(X_tr, y_tr)
    t_fit_xgb = time.perf_counter() - t0
    t1 = time.perf_counter()
    probs_xgb = xgb_big.predict_proba(X_te)[:, 1]
    t_pred_xgb = time.perf_counter() - t1
    auc_xgb = float(roc_auc_score(y_te, probs_xgb))

    # TabPFN v2 on 1,500-row subsample (honest CPU & context-window cap)
    sub_idx = np.random.default_rng(42).choice(len(X_tr), size=1500, replace=False)
    t0 = time.perf_counter()
    tab_sub = TabPFNClassifier.create_default_for_version(ModelVersion.V2, device="cpu", n_estimators=2, ignore_pretraining_limits=True)
    tab_sub.fit(X_tr[sub_idx], y_tr[sub_idx])
    t_fit_tab = time.perf_counter() - t0
    t1 = time.perf_counter()
    probs_tab = tab_sub.predict_proba(X_te[:1000])[:, 1]
    t_pred_tab = time.perf_counter() - t1
    auc_tab = float(roc_auc_score(y_te[:1000], probs_tab))

    scaling = {
        "total_rows": 20000,
        "train_rows": int(len(X_tr)),
        "test_rows": int(len(X_te)),
        "xgboost_full": {
            "train_used": int(len(X_tr)),
            "test_scored": int(len(X_te)),
            "roc_auc": round(auc_xgb, 4),
            "fit_sec": round(t_fit_xgb, 3),
            "predict_sec": round(t_pred_xgb, 4),
            "ms_per_1k_rows": round(t_pred_xgb / (len(X_te) / 1000.0) * 1000.0, 2),
        },
        "tabpfn_subsampled_cpu": {
            "train_used": 1500,
            "test_scored": 1000,
            "roc_auc": round(auc_tab, 4),
            "fit_sec": round(t_fit_tab, 3),
            "predict_sec": round(t_pred_tab, 3),
            "ms_per_1k_rows": round(t_pred_tab * 1000.0, 1),
        },
    }
    print("  XGBoost Full (16k train, 4k test):", scaling["xgboost_full"], flush=True)
    print("  TabPFN Subsampled (1.5k train, 1k test CPU):", scaling["tabpfn_subsampled_cpu"], flush=True)

    result = {"benchmarks": rows, "scaling_20k": scaling}
    (OUT_DIR / "tabular_benchmark.json").write_text(json.dumps(result, indent=2))
    pd.DataFrame(rows).to_csv(OUT_DIR / "tabular_benchmark.csv", index=False)
    print("\nSaved outputs/tabular_benchmark.json and .csv", flush=True)
    return result


if __name__ == "__main__":
    run_tabular_benchmark()
