"""Solstice ColdChain — Streamlit Business Reporting & AI Triage Dashboard."""
from __future__ import annotations

import sys
from pathlib import Path

import plotly.express as px
import streamlit as st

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

st.set_page_config(
    page_title="Solstice ColdChain — Streamlit Dashboard",
    layout="wide",
    initial_sidebar_state="expanded",
)

if "rerun_count" not in st.session_state:
    st.session_state.rerun_count = 0
st.session_state.rerun_count += 1


@st.cache_data
def get_data():
    return load_shipments()


@st.cache_resource
def get_model_and_scored():
    df = get_data()
    pipe, metrics = train_model(df)
    scored = score_dataframe(pipe, df)
    return pipe, metrics, scored


pipe, metrics, scored_df = get_model_and_scored()

with st.sidebar:
    st.title("Solstice ColdChain")
    st.caption(f"Streamlit Top-to-Bottom Script · Rerun #{st.session_state.rerun_count}")
    route_sel = st.selectbox("Route", ["All Routes"] + ROUTES)
    cargo_sel = st.multiselect("Cargo Type", CARGO_TYPES, default=CARGO_TYPES)
    threshold = st.slider("Alert Risk Threshold", 0.20, 0.90, 0.65, 0.05)
    st.divider()
    st.metric("Model ROC-AUC", f"{metrics['roc_auc']:.3f}")
    st.metric("Model F1 Score", f"{metrics['f1']:.3f}")

fdf = scored_df.copy()
if route_sel != "All Routes":
    fdf = fdf[fdf["route"] == route_sel]
if cargo_sel:
    fdf = fdf[fdf["cargo_type"].isin(cargo_sel)]

flagged = fdf[fdf["risk_prob"] >= threshold]

st.title("Solstice ColdChain — Executive Operations & AI Triage")
st.caption("Streamlit Dashboard · Cached Data & Model · Multi-Tab Business Reporting")

c1, c2, c3, c4 = st.columns(4)
c1.metric("Active Shipments", f"{len(fdf):,}")
c2.metric("Flagged High Risk", f"{len(flagged):,}", delta=f"{(len(flagged)/max(len(fdf),1))*100:.1f}% of fleet")
c3.metric("Avg Temp Excursion", f"{fdf['temp_excursion_c'].mean():.2f} C")
c4.metric("Avg Door Open", f"{fdf['door_open_mins'].mean():.1f} mins")

tab_fleet, tab_routes, tab_predict = st.tabs(["Fleet Overview", "Route Risk Breakdown", "Live AI Predictor"])

with tab_fleet:
    fig = px.scatter(
        fdf.head(450),
        x="temp_excursion_c",
        y="door_open_mins",
        color="risk_tier",
        color_discrete_map={"Critical": "#F59E0B", "Elevated": "#38BDF8", "Low": "#475569"},
        hover_data=["shipment_id", "route", "cargo_type", "risk_prob"],
        title="Temperature Excursion vs Door-Open Minutes",
        template="plotly_dark",
        height=380,
    )
    st.plotly_chart(fig, use_container_width=True)
    st.subheader("Top Flagged Shipments")
    st.dataframe(
        flagged.sort_values("risk_prob", ascending=False)[
            ["shipment_id", "route", "cargo_type", "carrier", "temp_excursion_c", "door_open_mins", "risk_prob", "risk_tier"]
        ].head(10),
        use_container_width=True,
    )

with tab_routes:
    by_route = (
        fdf.groupby("route", as_index=False)
        .agg(shipments=("shipment_id", "count"), avg_risk=("risk_prob", "mean"))
        .sort_values("avg_risk", ascending=False)
    )
    fig_r = px.bar(
        by_route,
        x="route",
        y="avg_risk",
        color="avg_risk",
        color_continuous_scale=["#38BDF8", "#F59E0B"],
        title="Mean Predicted Spoilage Risk by Route",
        template="plotly_dark",
        height=360,
    )
    st.plotly_chart(fig_r, use_container_width=True)

with tab_predict:
    p1, p2, p3 = st.columns(3)
    p_temp = p1.slider("Temp Excursion (C)", 0.0, 9.0, 3.4, 0.2)
    p_door = p2.slider("Door Open (mins)", 0.0, 45.0, 16.0, 1.0)
    p_hum = p3.slider("Humidity (%)", 20.0, 95.0, 64.0, 1.0)
    p4, p5, p6 = st.columns(3)
    p_vib = p4.slider("Compressor Vib (mm/s)", 0.2, 9.5, 3.8, 0.2)
    p_route = p5.selectbox("Shipment Route", ROUTES)
    p_cargo = p6.selectbox("Payload Cargo", CARGO_TYPES)

    res = predict_single(
        pipe, p_temp, p_hum, p_door, 30.0, p_vib, 24.0, p_route, p_cargo, CARRIERS[3], threshold
    )
    if res["flagged"]:
        st.warning(f"Predicted Spoilage Risk: {res['risk_pct']:.1f}% — {res['tier']} | Drivers: {', '.join(res['drivers'])}")
    else:
        st.success(f"Predicted Spoilage Risk: {res['risk_pct']:.1f}% — {res['tier']} | Drivers: {', '.join(res['drivers'])}")
