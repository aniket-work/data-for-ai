"""Self-contained Hugging Face Spaces Gradio app for Solstice ColdChain."""
from __future__ import annotations

import gradio as gr
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

ROUTES = ["Toronto-Montreal", "Chicago-Boston", "Seattle-Denver", "Dallas-Atlanta", "Vancouver-Calgary"]
CARGO_TYPES = ["mRNA Vaccine", "Monoclonal Antibody", "Insulin Biologic"]
CARRIERS = ["PolarLine", "CryoFleet", "AlpineCold", "NorthStar Cargo"]
FEATURES = [
    "temp_excursion_c", "humidity_pct", "door_open_mins", "transit_hours",
    "compressor_vib_mm_s", "ambient_temp_c", "route", "cargo_type", "carrier",
]


def build_model() -> Pipeline:
    rng = np.random.default_rng(78)
    n = 1200
    df = pd.DataFrame({
        "route": rng.choice(ROUTES, size=n),
        "cargo_type": rng.choice(CARGO_TYPES, size=n),
        "carrier": rng.choice(CARRIERS, size=n),
        "temp_excursion_c": np.clip(rng.gamma(1.6, 1.35, n), 0.0, 9.5),
        "humidity_pct": np.clip(rng.normal(52.0, 12.5, n), 20.0, 95.0),
        "door_open_mins": np.clip(rng.exponential(8.5, n), 0.0, 48.0),
        "transit_hours": np.clip(rng.normal(26.0, 9.5, n), 6.0, 72.0),
        "compressor_vib_mm_s": np.clip(rng.gamma(2.0, 1.15, n), 0.2, 10.0),
        "ambient_temp_c": np.clip(rng.normal(21.0, 9.0, n), -10.0, 42.0),
    })
    logit = (
        -4.15 + 0.72 * df["temp_excursion_c"] + 0.095 * df["door_open_mins"]
        + 0.34 * np.maximum(0.0, df["compressor_vib_mm_s"] - 2.6)
        + np.where(df["cargo_type"] == "mRNA Vaccine", 0.75, 0.0)
        + rng.normal(0.0, 0.48, n)
    )
    y = (rng.random(n) < (1.0 / (1.0 + np.exp(-logit)))).astype(int)
    pre = ColumnTransformer([
        ("num", "passthrough", FEATURES[:6]),
        ("cat", OneHotEncoder(handle_unknown="ignore"), FEATURES[6:]),
    ])
    pipe = Pipeline([("pre", pre), ("clf", GradientBoostingClassifier(n_estimators=100, max_depth=3, random_state=78))])
    pipe.fit(df[FEATURES], y)
    return pipe


PIPE = build_model()


def predict_spoilage(temp_exc, door_mins, humidity, comp_vib, transit_hrs, route, cargo, carrier, threshold):
    row = pd.DataFrame([{
        "temp_excursion_c": float(temp_exc), "humidity_pct": float(humidity),
        "door_open_mins": float(door_mins), "transit_hours": float(transit_hrs),
        "compressor_vib_mm_s": float(comp_vib), "ambient_temp_c": 24.0,
        "route": route, "cargo_type": cargo, "carrier": carrier,
    }])
    prob = float(PIPE.predict_proba(row)[0, 1])
    verdict = "Critical — Quarantine & QA Inspect" if prob >= threshold else "Low — Release to Clinic"
    return {"Spoilage Risk": round(prob, 4), "Safe Delivery": round(1.0 - prob, 4)}, f"**{verdict}** ({prob*100:.1f}%)"


with gr.Blocks(title="Solstice ColdChain — HF Space") as demo:
    gr.Markdown("# Solstice ColdChain — AI Spoilage Risk Playground")
    with gr.Row():
        with gr.Column():
            t = gr.Slider(0.0, 9.0, 3.4, step=0.2, label="Temp Excursion (C)")
            d = gr.Slider(0.0, 45.0, 16.0, step=1.0, label="Door Open (mins)")
            h = gr.Slider(20.0, 95.0, 64.0, step=1.0, label="Humidity (%)")
            v = gr.Slider(0.2, 9.5, 3.8, step=0.2, label="Compressor Vib (mm/s)")
            tr = gr.Slider(6.0, 72.0, 30.0, step=1.0, label="Transit Hours")
            r = gr.Dropdown(ROUTES, value=ROUTES[0], label="Route")
            c = gr.Dropdown(CARGO_TYPES, value=CARGO_TYPES[0], label="Cargo")
            ca = gr.Dropdown(CARRIERS, value=CARRIERS[3], label="Carrier")
            th = gr.Slider(0.20, 0.90, 0.65, step=0.05, label="Alert Threshold")
            b = gr.Button("Predict", variant="primary")
        with gr.Column():
            lbl = gr.Label(num_top_classes=2)
            md = gr.Markdown()
    b.click(predict_spoilage, [t, d, h, v, tr, r, c, ca, th], [lbl, md], api_name="predict_spoilage")

if __name__ == "__main__":
    demo.launch()
