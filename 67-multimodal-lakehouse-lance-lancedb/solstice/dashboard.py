"""Live FastAPI Multimodal Lakehouse Console for Solstice Reef Observatory (port 8567)."""
from __future__ import annotations

import base64
import json
import struct
import wave
import io
from pathlib import Path

import lancedb
import numpy as np
from fastapi import FastAPI
from fastapi.responses import HTMLResponse

ROOT = Path(__file__).resolve().parent.parent
app = FastAPI(title="Solstice Reef Observatory — Multimodal Lakehouse Console")


def wav_to_svg_polyline(wav_bytes: bytes, w: int = 160, h: int = 34) -> str:
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        raw = wf.readframes(wf.getnframes())
    samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    step = max(1, len(samples) // 64)
    pts = []
    for i, s in enumerate(samples[::step][:64]):
        x = round(i * (w / 63.0), 1)
        y = round((h / 2.0) - s * (h * 0.44), 1)
        pts.append(f"{x},{y}")
    return f'<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}"><polyline fill="none" stroke="#2CEAA3" stroke-width="1.6" points="{" ".join(pts)}"/></svg>'


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    res = json.loads((ROOT / "results" / "benchmark_results.json").read_text(encoding="utf-8"))
    db = lancedb.connect(str(ROOT / "data" / "solstice_lancedb"))
    tbl = db.open_table("reef_surveys")

    top_ids = [r["record_id"] for r in res["search"]["hybrid_top5"][:4]]
    cards_html = []
    for item in res["search"]["hybrid_top5"][:4]:
        rid = item["record_id"]
        rec = tbl.search().where(f"record_id = '{rid}'").limit(1).to_list()[0]
        img_b64 = base64.b64encode(rec["image_png"]).decode("ascii")
        wf_svg = wav_to_svg_polyline(rec["audio_wav"])
        cards_html.append(f"""
        <div class="mm-card">
          <img src="data:image/png;base64,{img_b64}" class="thumb" />
          <div class="mm-meta">
            <div class="mm-id">{rid} · <span>{item['site_id']}</span></div>
            <div class="mm-sub">{item['habitat_class']} · {item['water_temp_c']}°C · <b class="risk">{item['bleaching_risk']}</b></div>
            <div class="mm-sub">Audio: {item['acoustic_event']} ({item['wav_kb']} KB WAV) · RRF {item['rrf_score']}</div>
            <div class="wf">{wf_svg}</div>
          </div>
        </div>
        """)

    ra = res["random_access"]
    sr = res["search"]
    an = res["analytics"]
    vr = res["versioning"]

    duck_rows = "".join(
        f"<tr><td>{r['region']}</td><td>{r['habitat_class']}</td><td>{r['survey_count']}</td><td>{r['avg_temp_c']}°C</td><td class='hi'>{r['high_risk_cnt']}</td></tr>"
        for r in an["duckdb_top_rows"][:5]
    )

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Solstice Reef Observatory — Multimodal Lakehouse</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; font-family: 'Inter', system-ui, sans-serif; }}
  body {{ background: #0B1120; color: #F1F5F9; padding: 28px 36px; width: 1920px; height: 1080px; overflow: hidden; }}
  .top {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #1E293B; padding-bottom: 16px; margin-bottom: 22px; }}
  .title {{ font-size: 30px; font-weight: 800; letter-spacing: -0.02em; }}
  .title span {{ color: #2CEAA3; }}
  .badge {{ background: #132038; border: 1px solid #2CEAA3; color: #2CEAA3; padding: 7px 16px; border-radius: 999px; font-size: 15px; font-weight: 700; }}
  .kpis {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 18px; margin-bottom: 22px; }}
  .kpi {{ background: #111A2E; border: 1px solid #1E293B; border-radius: 14px; padding: 18px 22px; }}
  .kpi .lbl {{ font-size: 13px; text-transform: uppercase; letter-spacing: 0.08em; color: #94A3B8; margin-bottom: 6px; }}
  .kpi .val {{ font-size: 34px; font-weight: 800; color: #2CEAA3; }}
  .kpi .val.gold {{ color: #FFB703; }}
  .kpi .sub {{ font-size: 14px; color: #CBD5E1; margin-top: 4px; }}
  .grid {{ display: grid; grid-template-columns: 1.15fr 0.85fr; gap: 22px; }}
  .panel {{ background: #111A2E; border: 1px solid #1E293B; border-radius: 16px; padding: 20px 24px; }}
  .panel h2 {{ font-size: 18px; font-weight: 700; margin-bottom: 14px; color: #F8FAFC; display: flex; justify-content: space-between; }}
  .panel h2 span {{ font-size: 13px; color: #FFB703; font-weight: 600; }}
  .mm-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }}
  .mm-card {{ display: flex; gap: 14px; background: #0B1324; border: 1px solid #24324D; border-radius: 12px; padding: 12px; align-items: center; }}
  .thumb {{ width: 92px; height: 92px; border-radius: 8px; border: 1px solid #334155; }}
  .mm-id {{ font-size: 15px; font-weight: 700; color: #2CEAA3; }}
  .mm-id span {{ color: #CBD5E1; font-weight: 600; }}
  .mm-sub {{ font-size: 13px; color: #CBD5E1; margin-top: 3px; }}
  .risk {{ color: #FF5F78; }}
  .wf {{ margin-top: 6px; background: #080E1C; border-radius: 6px; padding: 3px 6px; display: inline-block; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 14px; }}
  th {{ text-align: left; color: #94A3B8; font-weight: 600; padding: 8px 10px; border-bottom: 1px solid #1E293B; }}
  td {{ padding: 9px 10px; border-bottom: 1px solid #162033; color: #E2E8F0; }}
  td.hi {{ color: #FFB703; font-weight: 700; }}
  .bar-row {{ margin-bottom: 14px; }}
  .bar-lbl {{ display: flex; justify-content: space-between; font-size: 14px; margin-bottom: 5px; color: #E2E8F0; }}
  .bar-track {{ background: #080E1C; border-radius: 8px; height: 14px; overflow: hidden; }}
  .bar-fill {{ height: 100%; border-radius: 8px; }}
  .ver-row {{ display: flex; gap: 12px; margin-top: 14px; }}
  .ver-box {{ flex: 1; background: #0B1324; border: 1px solid #24324D; border-radius: 10px; padding: 12px 14px; }}
  .ver-box.bad {{ border-color: #FF5F78; }}
  .ver-box.ok {{ border-color: #2CEAA3; }}
  .ver-t {{ font-size: 13px; color: #94A3B8; }}
  .ver-v {{ font-size: 20px; font-weight: 800; margin-top: 2px; }}
</style></head>
<body>
  <div class="top">
    <div class="title">Solstice Reef Observatory · <span>Multimodal Lakehouse Console</span></div>
    <div class="badge">Lance v2 + LanceDB · 2,000 Surveys · 82.2 MB (PNG + WAV + 128-d Vectors)</div>
  </div>
  <div class="kpis">
    <div class="kpi"><div class="lbl">Point Lookup (PNG+WAV)</div><div class="val">{ra['lance_point_p50_ms']} ms</div><div class="sub">vs Parquet {ra['parquet_point_p50_ms']} ms ({ra['point_speedup_x']}× faster)</div></div>
    <div class="kpi"><div class="lbl">64-Row Training Batch</div><div class="val">{ra['lance_batch_p50_ms']} ms</div><div class="sub">vs Parquet {ra['parquet_batch_p50_ms']} ms ({ra['batch_speedup_x']}× faster)</div></div>
    <div class="kpi"><div class="lbl">Hybrid Search + Filter</div><div class="val gold">{sr['hybrid_ms']} ms</div><div class="sub">Vector + BM25 + RRF + SQL prefilter</div></div>
    <div class="kpi"><div class="lbl">Zero-Copy Analytics</div><div class="val gold">{an['polars_ms']} ms</div><div class="sub">Polars · DuckDB {an['duckdb_ms']} ms · Pandas {an['pandas_ms']} ms</div></div>
  </div>
  <div class="grid">
    <div class="panel">
      <h2>Live Hybrid Search: "bleaching thermal stress propeller" <span>temp &ge; 29.5°C &amp; HIGH risk</span></h2>
      <div class="mm-grid">{''.join(cards_html)}</div>
      <h2 style="margin-top:20px;">ACID Versioning &amp; Time Travel (REEF-SOUTH-03) <span>Zero Blob Re-Ingestion</span></h2>
      <div class="ver-row">
        <div class="ver-box ok"><div class="ver-t">v{vr['clean_version']} · Clean Ingest</div><div class="ver-v" style="color:#2CEAA3">{vr['high_risk_clean']} HIGH risk</div></div>
        <div class="ver-box bad"><div class="ver-t">v{vr['corrupt_version']} · Bad Label Batch</div><div class="ver-v" style="color:#FF5F78">{vr['high_risk_corrupt']} HIGH risk</div></div>
        <div class="ver-box ok"><div class="ver-t">v{vr['restored_version']} · ACID Restore(v{vr['clean_version']})</div><div class="ver-v" style="color:#2CEAA3">{vr['high_risk_restored']} HIGH risk</div></div>
      </div>
    </div>
    <div class="panel">
      <h2>Lance vs Parquet Random Access (p50 ms) <span>Lower is Better</span></h2>
      <div class="bar-row">
        <div class="bar-lbl"><span>1-Row Point Lookup · Lance</span><b>{ra['lance_point_p50_ms']} ms</b></div>
        <div class="bar-track"><div class="bar-fill" style="width:3%; background:#2CEAA3;"></div></div>
      </div>
      <div class="bar-row">
        <div class="bar-lbl"><span>1-Row Point Lookup · Parquet</span><b>{ra['parquet_point_p50_ms']} ms</b></div>
        <div class="bar-track"><div class="bar-fill" style="width:42%; background:#FF5F78;"></div></div>
      </div>
      <div class="bar-row">
        <div class="bar-lbl"><span>64-Row Batch · Lance</span><b>{ra['lance_batch_p50_ms']} ms</b></div>
        <div class="bar-track"><div class="bar-fill" style="width:9%; background:#2CEAA3;"></div></div>
      </div>
      <div class="bar-row">
        <div class="bar-lbl"><span>64-Row Batch · Parquet</span><b>{ra['parquet_batch_p50_ms']} ms</b></div>
        <div class="bar-track"><div class="bar-fill" style="width:100%; background:#FF5F78;"></div></div>
      </div>
      <h2 style="margin-top:22px;">DuckDB SQL on Same Lance Table <span>{an['duckdb_ms']} ms · Zero Copy</span></h2>
      <table>
        <thead><tr><th>Region</th><th>Habitat</th><th>Surveys</th><th>Avg Temp</th><th>High Risk</th></tr></thead>
        <tbody>{duck_rows}</tbody>
      </table>
    </div>
  </div>
</body></html>"""
