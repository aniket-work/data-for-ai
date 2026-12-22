"""Solstice ColdChain — Shared dataset generator and local scikit-learn spoilage-risk model.
100% local CPU, deterministic, zero paid API keys.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.metrics import f1_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

ROUTES = [
    "Toronto-Montreal",
    "Chicago-Boston",
    "Seattle-Denver",
    "Dallas-Atlanta",
    "Vancouver-Calgary",
]
CARGO_TYPES = ["mRNA Vaccine", "Monoclonal Antibody", "Insulin Biologic"]
CARRIERS = ["PolarLine", "CryoFleet", "AlpineCold", "NorthStar Cargo"]

FEATURE_COLS = [
    "temp_excursion_c",
    "humidity_pct",
    "door_open_mins",
    "transit_hours",
    "compressor_vib_mm_s",
    "ambient_temp_c",
    "route",
    "cargo_type",
    "carrier",
]


def data_dir() -> Path:
    here = Path(__file__).resolve()
    for p in [here.parent.parent / "data", Path.cwd() / "data"]:
        if p.exists():
            return p
    d = here.parent.parent / "data"
    d.mkdir(parents=True, exist_ok=True)
    return d


def generate_shipments(n: int = 1200, seed: int = 78) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    routes = rng.choice(ROUTES, size=n, p=[0.24, 0.22, 0.20, 0.19, 0.15])
    cargos = rng.choice(CARGO_TYPES, size=n, p=[0.42, 0.33, 0.25])
    carriers = rng.choice(CARRIERS, size=n, p=[0.28, 0.26, 0.24, 0.22])

    temp_exc = np.round(np.clip(rng.gamma(shape=1.6, scale=1.35, size=n), 0.0, 9.5), 2)
    humidity = np.round(np.clip(rng.normal(52.0, 12.5, size=n), 20.0, 95.0), 1)
    door_mins = np.round(np.clip(rng.exponential(scale=8.5, size=n), 0.0, 48.0), 1)
    transit_hrs = np.round(np.clip(rng.normal(26.0, 9.5, size=n), 6.0, 72.0), 1)
    comp_vib = np.round(np.clip(rng.gamma(shape=2.0, scale=1.15, size=n), 0.2, 10.0), 2)
    ambient = np.round(np.clip(rng.normal(21.0, 9.0, size=n), -10.0, 42.0), 1)

    cargo_sens = np.where(cargos == "mRNA Vaccine", 0.75, np.where(cargos == "Monoclonal Antibody", 0.30, 0.0))
    carrier_pen = np.where(carriers == "NorthStar Cargo", 0.45, np.where(carriers == "CryoFleet", -0.25, 0.0))

    logit = (
        -4.15
        + 0.72 * temp_exc
        + 0.045 * np.maximum(0.0, humidity - 58.0)
        + 0.095 * door_mins
        + 0.025 * np.maximum(0.0, transit_hrs - 24.0)
        + 0.34 * np.maximum(0.0, comp_vib - 2.6)
        + 0.025 * np.maximum(0.0, ambient - 24.0)
        + cargo_sens
        + carrier_pen
        + rng.normal(0.0, 0.48, size=n)
    )
    prob = 1.0 / (1.0 + np.exp(-logit))
    spoiled = (rng.random(n) < prob).astype(int)

    df = pd.DataFrame({
        "shipment_id": [f"SC-{78000 + i}" for i in range(n)],
        "route": routes,
        "cargo_type": cargos,
        "carrier": carriers,
        "temp_excursion_c": temp_exc,
        "humidity_pct": humidity,
        "door_open_mins": door_mins,
        "transit_hours": transit_hrs,
        "compressor_vib_mm_s": comp_vib,
        "ambient_temp_c": ambient,
        "spoiled_flag": spoiled,
    })
    return df


def load_shipments() -> pd.DataFrame:
    csv_path = data_dir() / "shipments.csv"
    if csv_path.exists():
        return pd.read_csv(csv_path)
    df = generate_shipments()
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(csv_path, index=False)
    return df


def train_model(df: pd.DataFrame | None = None) -> tuple[Pipeline, dict[str, Any]]:
    if df is None:
        df = load_shipments()
    X = df[FEATURE_COLS]
    y = df["spoiled_flag"]
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.22, random_state=78, stratify=y
    )
    cat_cols = ["route", "cargo_type", "carrier"]
    num_cols = [c for c in FEATURE_COLS if c not in cat_cols]

    pre = ColumnTransformer([
        ("num", "passthrough", num_cols),
        ("cat", OneHotEncoder(handle_unknown="ignore"), cat_cols),
    ])
    pipe = Pipeline([
        ("pre", pre),
        ("clf", GradientBoostingClassifier(
            n_estimators=110, max_depth=3, learning_rate=0.08, random_state=78
        )),
    ])
    pipe.fit(X_train, y_train)
    probs = pipe.predict_proba(X_test)[:, 1]
    preds = (probs >= 0.5).astype(int)

    metrics = {
        "rows": int(len(df)),
        "positive_rate": round(float(y.mean()), 4),
        "roc_auc": round(float(roc_auc_score(y_test, probs)), 4),
        "f1": round(float(f1_score(y_test, preds)), 4),
        "precision": round(float(precision_score(y_test, preds)), 4),
        "recall": round(float(recall_score(y_test, preds)), 4),
    }
    return pipe, metrics


def score_dataframe(pipe: Pipeline, df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    probs = pipe.predict_proba(out[FEATURE_COLS])[:, 1]
    out["risk_prob"] = np.round(probs, 4)
    out["risk_tier"] = np.where(
        probs >= 0.70, "Critical", np.where(probs >= 0.40, "Elevated", "Low")
    )
    return out


def predict_single(
    pipe: Pipeline,
    temp_excursion_c: float,
    humidity_pct: float,
    door_open_mins: float,
    transit_hours: float,
    compressor_vib_mm_s: float,
    ambient_temp_c: float,
    route: str,
    cargo_type: str,
    carrier: str,
    threshold: float = 0.65,
) -> dict[str, Any]:
    row = pd.DataFrame([{
        "temp_excursion_c": float(temp_excursion_c),
        "humidity_pct": float(humidity_pct),
        "door_open_mins": float(door_open_mins),
        "transit_hours": float(transit_hours),
        "compressor_vib_mm_s": float(compressor_vib_mm_s),
        "ambient_temp_c": float(ambient_temp_c),
        "route": route,
        "cargo_type": cargo_type,
        "carrier": carrier,
    }])
    prob = float(pipe.predict_proba(row)[0, 1])
    if prob >= threshold:
        tier = "Critical — Quarantine & QA Inspect"
    elif prob >= threshold * 0.6:
        tier = "Elevated — Priority Cold-Check"
    else:
        tier = "Low — Release to Clinic"

    drivers = []
    if temp_excursion_c >= 2.5:
        drivers.append(f"Temp excursion +{temp_excursion_c:.1f} C")
    if door_open_mins >= 12.0:
        drivers.append(f"Door open {door_open_mins:.0f} mins")
    if compressor_vib_mm_s >= 3.5:
        drivers.append(f"High compressor vib {compressor_vib_mm_s:.1f} mm/s")
    if humidity_pct >= 68.0:
        drivers.append(f"Humidity {humidity_pct:.0f}%")
    if cargo_type == "mRNA Vaccine":
        drivers.append("High-sensitivity mRNA payload")
    if not drivers:
        drivers.append("All telemetry sensors within nominal band")

    return {
        "risk_prob": round(prob, 4),
        "risk_pct": round(prob * 100.0, 1),
        "tier": tier,
        "flagged": prob >= threshold,
        "drivers": drivers,
    }


if __name__ == "__main__":
    df = load_shipments()
    pipe, m = train_model(df)
    (data_dir() / "model_metrics.json").write_text(json.dumps(m, indent=2), encoding="utf-8")
    print("Solstice ColdChain dataset & model ready:", json.dumps(m))
