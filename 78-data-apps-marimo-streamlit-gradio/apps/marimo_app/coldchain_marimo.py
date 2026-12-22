import marimo

__generated_with = "0.26.1"
app = marimo.App(width="medium", app_title="Solstice ColdChain — marimo Reactive App")


@app.cell
def _():
    import sys
    from pathlib import Path
    import marimo as mo
    import plotly.express as px

    root = Path(__file__).resolve().parents[2]
    if str(root / "src") not in sys.path:
        sys.path.insert(0, str(root / "src"))

    from core_model import (
        CARGO_TYPES,
        CARRIERS,
        ROUTES,
        load_shipments,
        predict_single,
        score_dataframe,
        train_model,
    )

    raw_df = load_shipments()
    model_pipe, model_metrics = train_model(raw_df)
    scored_df = score_dataframe(model_pipe, raw_df)
    return (
        CARGO_TYPES,
        CARRIERS,
        ROUTES,
        mo,
        model_metrics,
        model_pipe,
        predict_single,
        px,
        scored_df,
    )


@app.cell
def _(CARGO_TYPES, ROUTES, mo, model_metrics):
    route_dd = mo.ui.dropdown(options=["All Routes"] + ROUTES, value="All Routes", label="Route Filter")
    cargo_dd = mo.ui.dropdown(options=["All Cargo"] + CARGO_TYPES, value="All Cargo", label="Cargo Type")
    threshold_sl = mo.ui.slider(start=0.20, stop=0.90, step=0.05, value=0.65, label="Alert Risk Threshold")

    header = mo.md(
        f"""
        # Solstice ColdChain — marimo Reactive Data App
        **One Git-friendly .py file** · runs as a script, reactive notebook (marimo edit), or web app (marimo run) with **zero migration**.
        Local GradientBoosting ROC-AUC: **{model_metrics['roc_auc']:.3f}** | F1: **{model_metrics['f1']:.3f}** | Shipments: **{model_metrics['rows']:,}**
        """
    )
    mo.vstack([header, mo.hstack([route_dd, cargo_dd, threshold_sl], widths="equal")])
    return cargo_dd, route_dd, threshold_sl


@app.cell
def _(cargo_dd, mo, px, route_dd, scored_df, threshold_sl):
    fdf = scored_df.copy()
    if route_dd.value != "All Routes":
        fdf = fdf[fdf["route"] == route_dd.value]
    if cargo_dd.value != "All Cargo":
        fdf = fdf[fdf["cargo_type"] == cargo_dd.value]

    flagged = fdf[fdf["risk_prob"] >= threshold_sl.value]
    kpis = mo.hstack(
        [
            mo.stat(label="Filtered Shipments", value=f"{len(fdf):,}", bordered=True),
            mo.stat(label="Flagged High Risk", value=f"{len(flagged):,}", bordered=True),
            mo.stat(label="Flag Rate", value=f"{(len(flagged)/max(len(fdf),1))*100:.1f}%", bordered=True),
            mo.stat(label="Avg Temp Excursion", value=f"{fdf['temp_excursion_c'].mean():.2f} C", bordered=True),
        ],
        widths="equal",
    )

    fig = px.scatter(
        fdf.head(400),
        x="temp_excursion_c",
        y="door_open_mins",
        color="risk_tier",
        color_discrete_map={"Critical": "#F59E0B", "Elevated": "#38BDF8", "Low": "#334155"},
        hover_data=["shipment_id", "route", "cargo_type", "risk_prob"],
        title="Temperature Excursion vs Door-Open Minutes (Reactive DAG Cell)",
        template="plotly_dark",
        height=360,
    )
    fig.update_layout(paper_bgcolor="#0F172A", plot_bgcolor="#0F172A", margin=dict(l=20, r=20, t=44, b=20))
    mo.vstack([kpis, mo.ui.plotly(fig)])
    return fdf, flagged


@app.cell
def _(CARGO_TYPES, CARRIERS, ROUTES, mo):
    p_temp = mo.ui.slider(0.0, 9.0, 0.2, value=3.4, label="Temp Excursion (C)")
    p_door = mo.ui.slider(0.0, 45.0, 1.0, value=16.0, label="Door Open (mins)")
    p_hum = mo.ui.slider(20.0, 95.0, 1.0, value=64.0, label="Humidity (%)")
    p_vib = mo.ui.slider(0.2, 9.5, 0.2, value=3.8, label="Compressor Vib (mm/s)")
    p_hrs = mo.ui.slider(6.0, 72.0, 1.0, value=30.0, label="Transit Hours")
    p_route = mo.ui.dropdown(ROUTES, value=ROUTES[0], label="Route")
    p_cargo = mo.ui.dropdown(CARGO_TYPES, value=CARGO_TYPES[0], label="Cargo")
    p_carrier = mo.ui.dropdown(CARRIERS, value=CARRIERS[3], label="Carrier")

    mo.vstack([
        mo.md("### Live AI Spoilage Predictor (Isolated Downstream Cell — Moving Sliders Never Reruns Fleet Charts)"),
        mo.hstack([p_temp, p_door, p_hum, p_vib], widths="equal"),
        mo.hstack([p_hrs, p_route, p_cargo, p_carrier], widths="equal"),
    ])
    return p_cargo, p_carrier, p_door, p_hrs, p_hum, p_route, p_temp, p_vib


@app.cell
def _(
    mo,
    model_pipe,
    p_cargo,
    p_carrier,
    p_door,
    p_hrs,
    p_hum,
    p_route,
    p_temp,
    p_vib,
    predict_single,
    threshold_sl,
):
    res = predict_single(
        model_pipe,
        temp_excursion_c=p_temp.value,
        humidity_pct=p_hum.value,
        door_open_mins=p_door.value,
        transit_hours=p_hrs.value,
        compressor_vib_mm_s=p_vib.value,
        ambient_temp_c=24.0,
        route=p_route.value,
        cargo_type=p_cargo.value,
        carrier=p_carrier.value,
        threshold=threshold_sl.value,
    )
    mo.callout(
        mo.md(
            f"**Predicted Spoilage Risk: {res['risk_pct']:.1f}%** — **{res['tier']}**  \n"
            f"Key drivers: {', '.join(res['drivers'])}"
        ),
        kind="warn" if res["flagged"] else "info",
    )
    return (res,)


if __name__ == "__main__":
    app.run()
