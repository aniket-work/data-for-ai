"""Public datasets + Harborline ColdChain domain datasets for Lesson 76."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.datasets import load_breast_cancer, load_digits, load_wine
import statsmodels.api as sm


def load_harborline_spoilage(n_rows: int = 1200, seed: int = 42) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """Fictional Harborline ColdChain depot spoilage-risk tabular dataset.
    Nonlinear interactions between temperature excursions, door openings,
    compressor vibration, transit duration, and cargo sensitivity.
    """
    rng = np.random.default_rng(seed)
    transit_hours = rng.uniform(2.0, 48.0, n_rows)
    max_temp_c = rng.normal(3.2, 2.1, n_rows)
    excursion_mins = np.clip(rng.exponential(18.0, n_rows) * (max_temp_c > 4.0) + rng.normal(0, 3, n_rows), 0, 240)
    door_opens = rng.poisson(4.5, n_rows).astype(float)
    ambient_temp_c = rng.uniform(12.0, 39.0, n_rows)
    humidity_pct = rng.uniform(35.0, 92.0, n_rows)
    compressor_vib = rng.gamma(2.2, 1.1, n_rows)
    unit_age_yrs = rng.uniform(0.5, 11.0, n_rows)
    cargo_tier = rng.integers(0, 3, n_rows).astype(float)  # 0=frozen, 1=chilled dairy, 2=fresh produce
    load_fill_pct = rng.uniform(40.0, 100.0, n_rows)
    precool_ok = rng.binomial(1, 0.84, n_rows).astype(float)
    route_stops = rng.integers(1, 12, n_rows).astype(float)

    # Nonlinear ground-truth spoilage logit
    logit = (
        -3.6
        + 0.045 * excursion_mins * (1.0 + 0.35 * cargo_tier)
        + 0.42 * np.maximum(0.0, max_temp_c - 4.5) ** 1.3
        + 0.14 * door_opens * (ambient_temp_c / 30.0)
        + 0.38 * (compressor_vib > 3.8) * (unit_age_yrs / 5.0)
        - 0.95 * precool_ok
        + 0.025 * transit_hours * (load_fill_pct / 85.0)
        + 0.08 * route_stops
        + rng.normal(0, 0.65, n_rows)
    )
    prob = 1.0 / (1.0 + np.exp(-logit))
    y = (prob > 0.5).astype(int)

    cols = [
        "transit_hours", "max_temp_c", "excursion_mins", "door_opens",
        "ambient_temp_c", "humidity_pct", "compressor_vib", "unit_age_yrs",
        "cargo_tier", "load_fill_pct", "precool_ok", "route_stops",
    ]
    X = np.column_stack([
        transit_hours, max_temp_c, excursion_mins, door_opens,
        ambient_temp_c, humidity_pct, compressor_vib, unit_age_yrs,
        cargo_tier, load_fill_pct, precool_ok, route_stops,
    ])
    return X, y, cols


def get_tabular_datasets() -> list[dict]:
    bc = load_breast_cancer()
    wine = load_wine()
    digits = load_digits()
    hl_X, hl_y, hl_cols = load_harborline_spoilage(n_rows=1200, seed=42)

    return [
        {
            "id": "wine",
            "name": "Wine (Public)",
            "source": "sklearn / UCI",
            "X": wine.data,
            "y": wine.target,
            "n_classes": 3,
            "features": list(wine.feature_names),
        },
        {
            "id": "breast_cancer",
            "name": "Breast Cancer (Public)",
            "source": "sklearn / UCI",
            "X": bc.data,
            "y": bc.target,
            "n_classes": 2,
            "features": list(bc.feature_names),
        },
        {
            "id": "harborline_spoilage",
            "name": "Harborline Spoilage",
            "source": "ColdChain Domain",
            "X": hl_X,
            "y": hl_y,
            "n_classes": 2,
            "features": hl_cols,
        },
        {
            "id": "digits",
            "name": "Digits (Public)",
            "source": "sklearn / UCI",
            "X": digits.data,
            "y": digits.target,
            "n_classes": 10,
            "features": [f"px_{i}" for i in range(digits.data.shape[1])],
        },
    ]


# Classic Box-Jenkins International Airline Passengers (1949-01 to 1960-12, thousands)
AIRLINE_PASSENGERS = np.array([
    112,118,132,129,121,135,148,148,136,119,104,118,
    115,126,141,135,125,149,170,170,158,133,114,140,
    145,150,178,163,172,178,199,199,184,162,146,166,
    171,180,193,181,183,218,230,242,209,191,172,194,
    196,196,236,235,229,243,264,272,237,211,180,201,
    204,188,235,227,234,264,302,293,259,229,203,229,
    242,233,267,269,270,315,364,347,312,274,237,278,
    284,277,317,313,318,374,413,405,355,306,271,306,
    315,301,356,348,355,422,465,467,404,347,305,336,
    340,318,362,348,363,435,491,505,404,359,310,337,
    360,342,406,396,420,472,548,559,463,407,362,405,
    417,391,419,461,472,535,622,606,508,461,390,432,
], dtype=float)


def get_timeseries_datasets() -> list[dict]:
    # 1. Classic Airline Passengers (monthly, period=12, horizon=24)
    airline = AIRLINE_PASSENGERS

    # 2. Mauna Loa Atmospheric CO2 (public statsmodels dataset, resampled monthly, last 144 months)
    co2_df = sm.datasets.co2.load_pandas().data
    co2_monthly = co2_df["co2"].resample("ME").mean().interpolate().values[-144:]

    # 3. Harborline ColdChain — New Depot Weekly Pallet Demand (144 weeks, period=52, horizon=24)
    rng = np.random.default_rng(76)
    t = np.arange(144, dtype=float)
    trend = 420.0 + 1.85 * t + 0.004 * (t ** 2)
    annual = 68.0 * np.sin(2 * np.pi * t / 52.0 - 0.6) + 28.0 * np.cos(4 * np.pi * t / 52.0)
    quarterly = 16.0 * np.sin(2 * np.pi * t / 13.0)
    noise = rng.normal(0.0, 9.5, len(t))
    harborline_pallets = np.round(trend + annual + quarterly + noise, 1)

    return [
        {
            "id": "airline_passengers",
            "name": "Airline Passengers (Public)",
            "source": "Box-Jenkins Monthly",
            "unit": "k pax",
            "period": 12,
            "horizon": 24,
            "values": airline,
        },
        {
            "id": "mauna_loa_co2",
            "name": "Mauna Loa CO2 (Public)",
            "source": "NOAA / statsmodels Monthly",
            "unit": "ppm",
            "period": 12,
            "horizon": 24,
            "values": co2_monthly,
        },
        {
            "id": "harborline_pallets",
            "name": "Harborline Depot Pallets",
            "source": "ColdChain Weekly",
            "unit": "pallets/wk",
            "period": 52,
            "horizon": 24,
            "values": harborline_pallets,
        },
    ]
