"""Solstice ColdChain — Gradio AI Model Playground & Auto-Generated REST API."""
from __future__ import annotations

import sys
from pathlib import Path

import gradio as gr
import plotly.express as px

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from core_model import (
    CARGO_TYPES,
    CARRIERS,
    ROUTES,
    load_shipments,
    predict_single,
    score_dataframe,
    train_model,
)

RAW_DF = load_shipments()
PIPE, METRICS = train_model(RAW_DF)
SCORED_DF = score_dataframe(PIPE, RAW_DF)


def run_prediction(
    temp_exc: float,
    door_mins: float,
    humidity: float,
    comp_vib: float,
    transit_hrs: float,
    route: str,
    cargo: str,
    carrier: str,
    threshold: float,
):
    res = predict_single(
        PIPE,
        temp_excursion_c=temp_exc,
        humidity_pct=humidity,
        door_open_mins=door_mins,
        transit_hours=transit_hrs,
        compressor_vib_mm_s=comp_vib,
        ambient_temp_c=24.0,
        route=route,
        cargo_type=cargo,
        carrier=carrier,
        threshold=threshold,
    )
    probs = {
        "Spoilage Risk": res["risk_prob"],
        "Safe Delivery": round(1.0 - res["risk_prob"], 4),
    }
    summary = (
        f"### {res['tier']}\n"
        f"- **Predicted Risk:** {res['risk_pct']:.1f}% (threshold {threshold*100:.0f}%)\n"
        f"- **Key Risk Drivers:** {', '.join(res['drivers'])}"
    )
    return probs, summary


def explore_fleet(route: str, threshold: float):
    fdf = SCORED_DF if route == "All Routes" else SCORED_DF[SCORED_DF["route"] == route]
    flagged = fdf[fdf["risk_prob"] >= threshold]
    kpi_md = (
        f"**Shipments:** {len(fdf):,} | **Flagged High Risk:** {len(flagged):,} "
        f"({len(flagged)/max(len(fdf),1)*100:.1f}%) | **Avg Temp Excursion:** {fdf['temp_excursion_c'].mean():.2f} C"
    )
    fig = px.scatter(
        fdf.head(350),
        x="temp_excursion_c",
        y="door_open_mins",
        color="risk_tier",
        color_discrete_map={"Critical": "#F59E0B", "Elevated": "#38BDF8", "Low": "#475569"},
        title=f"Fleet Risk Explorer — {route}",
        template="plotly_dark",
        height=340,
    )
    top_tbl = flagged.sort_values("risk_prob", ascending=False)[
        ["shipment_id", "route", "cargo_type", "temp_excursion_c", "door_open_mins", "risk_prob"]
    ].head(8)
    return kpi_md, fig, top_tbl


with gr.Blocks(title="Solstice ColdChain — Gradio AI Playground") as demo:
    gr.Markdown(
        f"# Solstice ColdChain — Gradio AI Model Playground\n"
        f"Local GradientBoosting (**ROC-AUC {METRICS['roc_auc']:.3f}**, **F1 {METRICS['f1']:.3f}**) · "
        f"Instant UI + Auto-Generated REST API + Hugging Face Spaces Ready"
    )
    with gr.Tab("Live AI Predictor"):
        with gr.Row():
            with gr.Column(scale=1):
                temp_in = gr.Slider(0.0, 9.0, value=3.4, step=0.2, label="Temp Excursion (C)")
                door_in = gr.Slider(0.0, 45.0, value=16.0, step=1.0, label="Door Open (mins)")
                hum_in = gr.Slider(20.0, 95.0, value=64.0, step=1.0, label="Humidity (%)")
                vib_in = gr.Slider(0.2, 9.5, value=3.8, step=0.2, label="Compressor Vib (mm/s)")
                hrs_in = gr.Slider(6.0, 72.0, value=30.0, step=1.0, label="Transit Hours")
                route_in = gr.Dropdown(ROUTES, value=ROUTES[0], label="Route")
                cargo_in = gr.Dropdown(CARGO_TYPES, value=CARGO_TYPES[0], label="Cargo Type")
                carrier_in = gr.Dropdown(CARRIERS, value=CARRIERS[3], label="Carrier")
                thresh_in = gr.Slider(0.20, 0.90, value=0.65, step=0.05, label="Alert Threshold")
                btn = gr.Button("Score Shipment Risk", variant="primary")
            with gr.Column(scale=1):
                out_label = gr.Label(num_top_classes=2, label="Model Confidence")
                out_md = gr.Markdown()
                gr.Examples(
                    examples=[
                        [0.8, 3.0, 46.0, 1.4, 18.0, "Toronto-Montreal", "Insulin Biologic", "CryoFleet", 0.65],
                        [4.8, 22.0, 74.0, 4.9, 38.0, "Dallas-Atlanta", "mRNA Vaccine", "NorthStar Cargo", 0.65],
                    ],
                    inputs=[temp_in, door_in, hum_in, vib_in, hrs_in, route_in, cargo_in, carrier_in, thresh_in],
                )
        btn.click(
            fn=run_prediction,
            inputs=[temp_in, door_in, hum_in, vib_in, hrs_in, route_in, cargo_in, carrier_in, thresh_in],
            outputs=[out_label, out_md],
            api_name="predict_spoilage",
        )
        demo.load(
            fn=run_prediction,
            inputs=[temp_in, door_in, hum_in, vib_in, hrs_in, route_in, cargo_in, carrier_in, thresh_in],
            outputs=[out_label, out_md],
        )

    with gr.Tab("Fleet Batch Explorer"):
        with gr.Row():
            f_route = gr.Dropdown(["All Routes"] + ROUTES, value="All Routes", label="Route")
            f_thresh = gr.Slider(0.20, 0.90, value=0.65, step=0.05, label="Risk Threshold")
            f_btn = gr.Button("Refresh Fleet View")
        f_kpi = gr.Markdown()
        f_plot = gr.Plot()
        f_tbl = gr.Dataframe(label="Top Flagged Shipments")
        f_btn.click(fn=explore_fleet, inputs=[f_route, f_thresh], outputs=[f_kpi, f_plot, f_tbl])


if __name__ == "__main__":
    demo.launch(server_name="127.0.0.1", server_port=8580, show_error=True)
