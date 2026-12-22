"""Part B: Zero-Shot Time-Series Forecasting — Chronos-Bolt-Tiny vs TabPFN-TS vs XGBoost vs Seasonal Naive."""
from __future__ import annotations

import json
import os
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from chronos import BaseChronosPipeline
from tabpfn import TabPFNRegressor
from tabpfn.constants import ModelVersion
from xgboost import XGBRegressor

from datasets import get_timeseries_datasets

warnings.filterwarnings("ignore")
os.environ["HF_HUB_DISABLE_XET"] = "1"

OUT_DIR = Path(__file__).resolve().parent.parent / "outputs"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    mae = float(np.mean(np.abs(y_true - y_pred)))
    rmse = float(np.sqrt(np.mean((y_true - y_pred) ** 2)))
    smape = float(100.0 * np.mean(2.0 * np.abs(y_true - y_pred) / (np.abs(y_true) + np.abs(y_pred) + 1e-8)))
    return {"mae": round(mae, 3), "rmse": round(rmse, 3), "smape_pct": round(smape, 2)}


def make_ts_features(indices: np.ndarray, period: int, n_total: int) -> np.ndarray:
    """TabPFN-TS style calendar + running-index + Fourier harmonic tabular features."""
    t_norm = indices / float(n_total)
    feats = [
        t_norm,
        t_norm ** 2,
        indices % period,
        np.sin(2 * np.pi * indices / period),
        np.cos(2 * np.pi * indices / period),
        np.sin(4 * np.pi * indices / period),
        np.cos(4 * np.pi * indices / period),
        np.sin(6 * np.pi * indices / period),
        np.cos(6 * np.pi * indices / period),
    ]
    if period >= 52:
        feats.extend([
            np.sin(2 * np.pi * indices / 13.0),
            np.cos(2 * np.pi * indices / 13.0),
        ])
    return np.column_stack(feats)


def run_timeseries_benchmark() -> dict:
    series_list = get_timeseries_datasets()

    print("Loading amazon/chronos-bolt-tiny (ungated, CPU)...", flush=True)
    t_load0 = time.perf_counter()
    chronos_pipe = BaseChronosPipeline.from_pretrained(
        "amazon/chronos-bolt-tiny", device_map="cpu", dtype=torch.float32
    )
    chronos_load_sec = round(time.perf_counter() - t_load0, 3)
    print(f"Loaded Chronos-Bolt-Tiny in {chronos_load_sec}s", flush=True)

    summary_rows = []
    forecasts_payload = {}

    for ds in series_list:
        vals = ds["values"]
        h = ds["horizon"]
        period = ds["period"]
        y_train = vals[:-h]
        y_test = vals[-h:]
        n_train = len(y_train)
        n_total = len(vals)

        print(f"\n=== Series: {ds['name']} (train={n_train}, horizon={h}, period={period}) ===", flush=True)

        # 1. Seasonal Naive
        t0 = time.perf_counter()
        last_season = y_train[-period:]
        pred_naive = np.resize(last_season, h)
        dt_naive = time.perf_counter() - t0

        # Tabular features for TabPFN-TS & XGBoost
        X_tr = make_ts_features(np.arange(n_train, dtype=float), period, n_total)
        X_te = make_ts_features(np.arange(n_train, n_total, dtype=float), period, n_total)

        # 2. XGBoost (Calendar + Fourier features)
        t0 = time.perf_counter()
        xgb_reg = XGBRegressor(n_estimators=200, max_depth=4, learning_rate=0.06, random_state=42, n_jobs=4)
        xgb_reg.fit(X_tr, y_train)
        pred_xgb = xgb_reg.predict(X_te)
        dt_xgb = time.perf_counter() - t0

        # 3. Chronos-Bolt-Tiny (True Zero-Shot)
        t0 = time.perf_counter()
        ctx = torch.tensor(y_train, dtype=torch.float32)
        q, _mean = chronos_pipe.predict_quantiles(
            inputs=ctx, prediction_length=h, quantile_levels=[0.1, 0.5, 0.9]
        )
        q_np = q[0].detach().cpu().numpy()  # shape (h, 3)
        pred_chronos_p10 = q_np[:, 0]
        pred_chronos_p50 = q_np[:, 1]
        pred_chronos_p90 = q_np[:, 2]
        dt_chronos = time.perf_counter() - t0
        cov_80 = float(np.mean((y_test >= pred_chronos_p10) & (y_test <= pred_chronos_p90)) * 100.0)

        # 4. TabPFN-TS (Time Series Reframed as Tabular -> Zero-Tune TabPFNRegressor v2)
        t0 = time.perf_counter()
        tab_reg = TabPFNRegressor.create_default_for_version(
            ModelVersion.V2, device="cpu", n_estimators=4
        )
        tab_reg.fit(X_tr, y_train)
        pred_tabpfn = tab_reg.predict(X_te)
        dt_tabpfn = time.perf_counter() - t0

        entries = [
            ("Seasonal Naive", pred_naive, dt_naive, None),
            ("XGBoost (Calendar/Fourier)", pred_xgb, dt_xgb, None),
            ("Chronos-Bolt-Tiny (Zero-Shot)", pred_chronos_p50, dt_chronos, round(cov_80, 1)),
            ("TabPFN-TS (Tabular Reframe)", pred_tabpfn, dt_tabpfn, None),
        ]

        for mname, preds, dt, cov in entries:
            m = metrics(y_test, preds)
            rec = {
                "series_id": ds["id"],
                "series": ds["name"],
                "source": ds["source"],
                "unit": ds["unit"],
                "horizon": h,
                "model": mname,
                **m,
                "latency_sec": round(dt, 3),
                "pi80_coverage_pct": cov,
            }
            summary_rows.append(rec)
            cov_str = f" | PI80={cov:.1f}%" if cov is not None else ""
            print(
                f"  {mname:30s} | MAE={rec['mae']:7.3f} | RMSE={rec['rmse']:7.3f} | sMAPE={rec['smape_pct']:5.2f}% | {rec['latency_sec']:.3f}s{cov_str}",
                flush=True,
            )

        forecasts_payload[ds["id"]] = {
            "name": ds["name"],
            "source": ds["source"],
            "unit": ds["unit"],
            "period": period,
            "horizon": h,
            "history": [round(float(x), 2) for x in y_train[-48:]],
            "actual": [round(float(x), 2) for x in y_test],
            "seasonal_naive": [round(float(x), 2) for x in pred_naive],
            "xgboost": [round(float(x), 2) for x in pred_xgb],
            "chronos_p10": [round(float(x), 2) for x in pred_chronos_p10],
            "chronos_p50": [round(float(x), 2) for x in pred_chronos_p50],
            "chronos_p90": [round(float(x), 2) for x in pred_chronos_p90],
            "tabpfn_ts": [round(float(x), 2) for x in pred_tabpfn],
        }

    result = {
        "chronos_load_sec": chronos_load_sec,
        "benchmarks": summary_rows,
    }
    (OUT_DIR / "timeseries_benchmark.json").write_text(json.dumps(result, indent=2))
    (OUT_DIR / "timeseries_forecasts.json").write_text(json.dumps(forecasts_payload, indent=2))
    pd.DataFrame(summary_rows).to_csv(OUT_DIR / "timeseries_benchmark.csv", index=False)
    print("\nSaved outputs/timeseries_benchmark.json, timeseries_forecasts.json, and .csv", flush=True)
    return result


if __name__ == "__main__":
    run_timeseries_benchmark()
