"""FastAPI Live Benchmark Workbench for Lesson 76 (Port 8576)."""
from __future__ import annotations

import json
from pathlib import Path
from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs"
app = FastAPI(title="Harborline ColdChain — Tabular & Time-Series Foundation Benchmark")


def _load_all() -> dict:
    return {
        "tabular": json.loads((OUT / "tabular_benchmark.json").read_text()),
        "timeseries": json.loads((OUT / "timeseries_benchmark.json").read_text()),
        "forecasts": json.loads((OUT / "timeseries_forecasts.json").read_text()),
    }


@app.get("/api/results")
def get_results():
    return _load_all()


def _render_svg_chart(item: dict) -> str:
    hist = item["history"][-24:]
    act = item["actual"]
    ch = item["chronos_p50"]
    p10 = item["chronos_p10"]
    p90 = item["chronos_p90"]
    tp = item["tabpfn_ts"]
    xg = item["xgboost"]
    all_v = hist + act + p10 + p90 + tp + xg
    mn, mx = min(all_v) * 0.97, max(all_v) * 1.03
    W, H, padL, padR, padT, padB = 460, 215, 42, 12, 12, 24
    tot = len(hist) + len(act)

    def sx(i: int) -> float:
        return padL + (i / max(tot - 1, 1)) * (W - padL - padR)

    def sy(v: float) -> float:
        return padT + (1.0 - (v - mn) / (mx - mn or 1.0)) * (H - padT - padB)

    def lp(arr: list[float], off: int) -> str:
        return " ".join(f"{'M' if i == 0 else 'L'}{sx(off+i):.1f},{sy(v):.1f}" for i, v in enumerate(arr))

    sp_x = sx(len(hist) - 1)
    poly_pts = " ".join(f"{sx(len(hist)+i):.1f},{sy(v):.1f}" for i, v in enumerate(p90))
    poly_pts += " " + " ".join(
        f"{sx(len(hist)+len(p10)-1-i):.1f},{sy(v):.1f}" for i, v in enumerate(reversed(p10))
    )

    return f"""<div class="card">
      <h2>{item['name']} <span class="muted-sm">{item['unit']}</span></h2>
      <svg viewBox="0 0 {W} {H}">
        <line x1="{padL}" y1="{sy(mx):.1f}" x2="{W-padR}" y2="{sy(mx):.1f}" stroke="#1E293B" />
        <line x1="{padL}" y1="{sy((mn+mx)/2):.1f}" x2="{W-padR}" y2="{sy((mn+mx)/2):.1f}" stroke="#1E293B" />
        <line x1="{padL}" y1="{sy(mn):.1f}" x2="{W-padR}" y2="{sy(mn):.1f}" stroke="#1E293B" />
        <line x1="{sp_x:.1f}" y1="{padT}" x2="{sp_x:.1f}" y2="{H-padB}" stroke="#64748B" stroke-dasharray="4 4"/>
        <polygon points="{poly_pts}" fill="rgba(56,189,248,0.18)"/>
        <path d="{lp(hist, 0)}" fill="none" stroke="#94A3B8" stroke-width="2.2"/>
        <path d="{lp(act, len(hist))}" fill="none" stroke="#F8FAFC" stroke-width="2.8"/>
        <path d="{lp(ch, len(hist))}" fill="none" stroke="#38BDF8" stroke-width="2.6"/>
        <path d="{lp(tp, len(hist))}" fill="none" stroke="#F59E0B" stroke-width="2.6" stroke-dasharray="6 3"/>
        <path d="{lp(xg, len(hist))}" fill="none" stroke="#FB7185" stroke-width="1.8" stroke-dasharray="3 3"/>
        <text x="4" y="{sy(mx)+10:.1f}" fill="#64748B" font-size="10">{mx:.0f}</text>
        <text x="4" y="{sy(mn):.1f}" fill="#64748B" font-size="10">{mn:.0f}</text>
        <text x="{padL}" y="{H-5}" fill="#94A3B8" font-size="11">History (24 steps)</text>
        <text x="{sp_x+6:.1f}" y="{H-5}" fill="#38BDF8" font-size="11">24-Step Zero-Shot Horizon</text>
      </svg>
      <div class="legend">
        <span><i class="dot" style="background:#F8FAFC"></i>Actual</span>
        <span><i class="dot" style="background:#38BDF8"></i>Chronos-Bolt (80% PI)</span>
        <span><i class="dot" style="background:#F59E0B"></i>TabPFN-TS</span>
        <span><i class="dot" style="background:#FB7185"></i>XGBoost</span>
      </div>
    </div>"""


@app.get("/", response_class=HTMLResponse)
def index(view: str = Query(default="tab")):
    data = _load_all()
    tab_rows = []
    for r in data["tabular"]["benchmarks"]:
        is_tab = r["model"].startswith("TabPFN")
        cls = "win" if is_tab else ""
        tcol = "var(--green)" if r["avg_fold_sec"] < 0.5 else "var(--muted)"
        tab_rows.append(
            f"<tr><td>{r['dataset']}</td><td class='muted'>{r['n_rows']}</td>"
            f"<td class='{cls}'>{r['model']}</td><td class='{cls}'>{r['roc_auc']:.4f}</td>"
            f"<td>{r['accuracy']*100:.1f}%</td><td>{r['f1_macro']:.3f}</td>"
            f"<td style='color:{tcol};font-weight:600'>{r['avg_fold_sec']:.2f}s</td></tr>"
        )
    sc = data["tabular"]["scaling_20k"]

    ts_charts = "".join(_render_svg_chart(v) for v in data["forecasts"].values())
    ts_rows = []
    for r in data["timeseries"]["benchmarks"]:
        cls = "win" if r["model"].startswith("Chronos") else ("amber" if r["model"].startswith("TabPFN") else "")
        pi = f"{r['pi80_coverage_pct']}%" if r["pi80_coverage_pct"] is not None else "—"
        ts_rows.append(
            f"<tr><td>{r['series']}</td><td class='{cls}'>{r['model']}</td>"
            f"<td>{r['mae']:.3f}</td><td>{r['rmse']:.3f}</td>"
            f"<td class='{cls}'>{r['smape_pct']:.2f}%</td>"
            f"<td>{r['latency_sec']:.3f}s</td><td>{pi}</td></tr>"
        )

    tab_cls = "" if view == "tab" else "hidden"
    ts_cls = "" if view == "ts" else "hidden"
    btn_tab = "active" if view == "tab" else ""
    btn_ts = "active" if view == "ts" else ""

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8" />
<title>Harborline ColdChain — Foundation Model Benchmark Workbench</title>
<style>
  :root {{ --bg:#0B1120; --card:#111A2E; --border:#1E293B; --cyan:#38BDF8; --amber:#F59E0B; --green:#34D399; --rose:#FB7185; --text:#F8FAFC; --muted:#94A3B8; }}
  * {{ box-sizing:border-box; margin:0; padding:0; }}
  body {{ background:var(--bg); color:var(--text); font-family:Inter,-apple-system,BlinkMacSystemFont,sans-serif; padding:26px 36px; }}
  header {{ display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid var(--border); padding-bottom:14px; margin-bottom:18px; }}
  .brand {{ display:flex; align-items:center; gap:10px; }}
  .badge {{ background:rgba(56,189,248,0.14); color:var(--cyan); border:1px solid rgba(56,189,248,0.4); padding:4px 12px; border-radius:999px; font-size:13px; font-weight:700; }}
  .badge-amber {{ background:rgba(245,158,11,0.14); color:var(--amber); border:1px solid rgba(245,158,11,0.4); }}
  h1 {{ font-size:24px; font-weight:800; letter-spacing:-0.02em; margin-top:7px; }}
  .subtitle {{ color:var(--muted); font-size:14px; margin-top:3px; }}
  .tabs {{ display:flex; gap:10px; }}
  .tab {{ padding:9px 18px; border-radius:10px; background:var(--card); border:1px solid var(--border); color:var(--muted); text-decoration:none; font-weight:600; font-size:14px; }}
  .tab.active {{ background:rgba(56,189,248,0.16); border-color:var(--cyan); color:var(--cyan); }}
  .grid-2 {{ display:grid; grid-template-columns:1.45fr 1fr; gap:18px; }}
  .grid-3 {{ display:grid; grid-template-columns:repeat(3,1fr); gap:16px; margin-bottom:16px; }}
  .card {{ background:var(--card); border:1px solid var(--border); border-radius:14px; padding:16px 20px; }}
  .card h2 {{ font-size:16px; font-weight:700; margin-bottom:11px; display:flex; align-items:center; justify-content:space-between; }}
  .muted {{ color:var(--muted); }} .muted-sm {{ font-size:12px; color:var(--muted); font-weight:500; }}
  table {{ width:100%; border-collapse:collapse; font-size:13.5px; }}
  th {{ text-align:left; color:var(--muted); font-weight:600; padding:7px 9px; border-bottom:1px solid var(--border); }}
  td {{ padding:8px 9px; border-bottom:1px solid rgba(30,41,59,0.65); }}
  .win {{ color:var(--cyan); font-weight:700; }}
  .amber {{ color:var(--amber); font-weight:700; }}
  .kpi-row {{ display:grid; grid-template-columns:repeat(4,1fr); gap:14px; margin-bottom:18px; }}
  .kpi {{ background:var(--card); border:1px solid var(--border); border-radius:12px; padding:14px 16px; }}
  .kpi .lbl {{ font-size:12px; color:var(--muted); text-transform:uppercase; letter-spacing:0.06em; }}
  .kpi .val {{ font-size:28px; font-weight:800; margin-top:4px; color:var(--cyan); }}
  .kpi .sub {{ font-size:12.5px; color:var(--muted); margin-top:2px; }}
  .bar-row {{ display:flex; align-items:center; gap:10px; margin:11px 0; font-size:13.5px; }}
  .bar-lbl {{ width:185px; color:var(--muted); }}
  .bar-track {{ flex:1; height:16px; background:#0F172A; border-radius:8px; overflow:hidden; }}
  .bar-fill {{ height:100%; border-radius:8px; }}
  .bar-val {{ width:86px; text-align:right; font-weight:700; }}
  svg {{ width:100%; height:205px; display:block; }}
  .legend {{ display:flex; gap:12px; font-size:12px; color:var(--muted); margin-top:6px; flex-wrap:wrap; }}
  .dot {{ width:9px; height:9px; border-radius:50%; display:inline-block; margin-right:5px; }}
  .hidden {{ display:none; }}
</style></head><body>
<header>
  <div>
    <div class="brand"><span class="badge">LESSON 76 · LIVE BENCHMARK</span><span class="badge badge-amber">HARBORLINE COLDCHAIN</span></div>
    <h1>Tabular &amp; Time-Series Foundation Models — Local CPU Workbench</h1>
    <div class="subtitle">Candid side-by-side: TabPFN v2 vs XGBoost (Default &amp; Tuned) vs Random Forest · Chronos-Bolt-Tiny vs TabPFN-TS</div>
  </div>
  <div class="tabs">
    <a class="tab {btn_tab}" href="/?view=tab">Part A: Tabular</a>
    <a class="tab {btn_ts}" href="/?view=ts">Part B: Time-Series</a>
  </div>
</header>

<div class="{tab_cls}">
  <div class="kpi-row">
    <div class="kpi"><div class="lbl">Small/Med Tables Won</div><div class="val">4 / 4</div><div class="sub">TabPFN v2 zero-tune ROC-AUC</div></div>
    <div class="kpi"><div class="lbl">Breast Cancer AUC</div><div class="val">0.9968</div><div class="sub">vs XGBoost Tuned 0.9938</div></div>
    <div class="kpi"><div class="lbl">20k-Row Winner</div><div class="val" style="color:var(--amber)">XGBoost</div><div class="sub">0.9855 AUC vs 0.9838 subsampled</div></div>
    <div class="kpi"><div class="lbl">20k Inference Speed</div><div class="val" style="color:var(--amber)">0.94 ms</div><div class="sub">per 1k rows (vs 4,897 ms CPU)</div></div>
  </div>
  <div class="grid-2">
    <div class="card">
      <h2>Cross-Validated Tabular Results <span class="muted-sm">Public UCI + Harborline ColdChain</span></h2>
      <table><tr><th>Dataset</th><th>Rows</th><th>Model</th><th>ROC-AUC</th><th>Acc</th><th>F1</th><th>Fold (s)</th></tr>{''.join(tab_rows)}</table>
    </div>
    <div class="card">
      <h2>20,000-Row Scaling Stress Test <span style="font-size:12px;color:var(--amber)">Where XGBoost Wins</span></h2>
      <div class="bar-row"><div class="bar-lbl">XGBoost (16k train) AUC</div><div class="bar-track"><div class="bar-fill" style="width:{sc['xgboost_full']['roc_auc']*100:.1f}%;background:var(--amber)"></div></div><div class="bar-val amber">{sc['xgboost_full']['roc_auc']:.4f}</div></div>
      <div class="bar-row"><div class="bar-lbl">TabPFN (1.5k sub) AUC</div><div class="bar-track"><div class="bar-fill" style="width:{sc['tabpfn_subsampled_cpu']['roc_auc']*100:.1f}%;background:var(--cyan)"></div></div><div class="bar-val win">{sc['tabpfn_subsampled_cpu']['roc_auc']:.4f}</div></div>
      <div style="height:10px"></div>
      <div class="bar-row"><div class="bar-lbl">XGBoost Predict / 1k</div><div class="bar-track"><div class="bar-fill" style="width:2%;background:var(--green)"></div></div><div class="bar-val" style="color:var(--green)">{sc['xgboost_full']['ms_per_1k_rows']} ms</div></div>
      <div class="bar-row"><div class="bar-lbl">TabPFN CPU Predict / 1k</div><div class="bar-track"><div class="bar-fill" style="width:100%;background:var(--rose)"></div></div><div class="bar-val" style="color:var(--rose)">{sc['tabpfn_subsampled_cpu']['ms_per_1k_rows']} ms</div></div>
      <div style="margin-top:20px;padding:15px;border-radius:10px;background:#0F172A;border-left:4px solid var(--amber);font-size:13.5px;line-height:1.55;color:#CBD5E1;">
        <strong style="color:var(--amber);">Honest Engineering Takeaway:</strong><br/>
        TabPFN v2 wins 4/4 tables up to ~2,000 rows with zero tuning. Above 10k rows or when you need sub-millisecond scoring and SHAP feature importance, XGBoost still dominates.
      </div>
    </div>
  </div>
</div>

<div class="{ts_cls}">
  <div class="kpi-row">
    <div class="kpi"><div class="lbl">Airline Passengers</div><div class="val">7.84%</div><div class="sub">Chronos-Bolt sMAPE (0.30s)</div></div>
    <div class="kpi"><div class="lbl">Mauna Loa CO2</div><div class="val" style="color:var(--amber)">0.10%</div><div class="sub">TabPFN-TS sMAPE (vs 0.17% Chronos)</div></div>
    <div class="kpi"><div class="lbl">Harborline Pallets</div><div class="val" style="color:var(--amber)">2.63%</div><div class="sub">TabPFN-TS sMAPE (vs 4.91% Chronos)</div></div>
    <div class="kpi"><div class="lbl">Chronos-Bolt Speed</div><div class="val">0.30–0.60s</div><div class="sub">Zero-shot + 80% quantile bands</div></div>
  </div>
  <div class="grid-3">{ts_charts}</div>
  <div class="card">
    <h2>24-Step Unseen Horizon Metrics (MAE · RMSE · sMAPE · CPU Latency)</h2>
    <table><tr><th>Series</th><th>Model</th><th>MAE</th><th>RMSE</th><th>sMAPE</th><th>Latency</th><th>80% PI Cov.</th></tr>{''.join(ts_rows)}</table>
  </div>
</div>
</body></html>"""
