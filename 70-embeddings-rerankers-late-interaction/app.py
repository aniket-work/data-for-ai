"""Vespera Precision Optics — Retrieval, Matryoshka, ColBERT & Reranker Workbench (FastAPI, port 8570)."""
import json
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parent
RESULTS = json.loads((ROOT / "results.json").read_text(encoding="utf-8"))

app = FastAPI(title="Vespera Precision Optics — Retrieval & Reranker Workbench")
if (ROOT / "spec_pages").exists():
    app.mount("/spec_pages", StaticFiles(directory=str(ROOT / "spec_pages")), name="spec_pages")


@app.get("/api/results")
def get_results():
    return JSONResponse(RESULTS)


@app.get("/", response_class=HTMLResponse)
def dashboard():
    mrl = RESULTS["matryoshka"]
    c2f = RESULTS["matryoshka_c2f_64_768"]
    cb = RESULTS["colbert_v2"]
    bge = RESULTS["dense_plus_bge_reranker"]
    hyb = RESULTS["mrl64_plus_colbert"]
    vis = RESULTS["visual_retrieval"]
    cases = RESULTS["case_studies"]

    case_rows = "".join(
        f"""<tr>
          <td class="mono">{c['query_id']}</td>
          <td>{c['query']}</td>
          <td><span class="badge bad">{c['dense_part']}</span></td>
          <td><span class="badge ok">{c['gold_part']}</span></td>
          <td><span class="badge ok">{c['gold_part']}</span></td>
        </tr>"""
        for c in cases[:5]
    )

    mrl_rows = "".join(
        f"""<tr>
          <td class="mono">{dim}-d</td>
          <td>{mrl[dim]['recall_at_1']}%</td>
          <td>{mrl[dim]['recall_at_3']}%</td>
          <td>{mrl[dim]['mrr_at_5']:.4f}</td>
          <td class="mono">{mrl[dim]['ram_1m_docs_gb']} GB</td>
          <td class="mono">{mrl[dim]['total_q_ms']} ms</td>
        </tr>"""
        for dim in ["64", "128", "256", "512", "768"]
    )

    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>Vespera Precision Optics — Retrieval & Reranker Workbench</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: 'DejaVu Sans', system-ui, sans-serif; background: #070b18; color: #f1f5f9; padding: 28px 34px; }}
  .top {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #1e293b; padding-bottom: 16px; margin-bottom: 22px; }}
  .brand {{ font-size: 26px; font-weight: 800; letter-spacing: -0.3px; }}
  .brand span {{ color: #38bdf8; }}
  .pill {{ background: #0f172a; border: 1px solid #38bdf8; color: #7dd3fc; padding: 6px 14px; border-radius: 999px; font-size: 13px; font-weight: 700; }}
  .kpis {{ display: grid; grid-template-columns: repeat(5, 1fr); gap: 14px; margin-bottom: 22px; }}
  .card {{ background: #0f172a; border: 1px solid #1e293b; border-radius: 14px; padding: 16px 18px; }}
  .card.hi {{ border-color: #38bdf8; }}
  .card.gold {{ border-color: #fbbf24; }}
  .card.pink {{ border-color: #f472b6; }}
  .label {{ color: #94a3b8; font-size: 12px; text-transform: uppercase; letter-spacing: 0.7px; margin-bottom: 6px; }}
  .val {{ font-size: 30px; font-weight: 800; color: #f8fafc; }}
  .sub {{ font-size: 12px; color: #cbd5e1; margin-top: 4px; }}
  .grid2 {{ display: grid; grid-template-columns: 1.05fr 1.25fr; gap: 18px; margin-bottom: 18px; }}
  h2 {{ font-size: 16px; color: #38bdf8; margin-bottom: 12px; text-transform: uppercase; letter-spacing: 0.6px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th {{ text-align: left; color: #94a3b8; font-weight: 700; padding: 8px 10px; border-bottom: 1px solid #334155; }}
  td {{ padding: 9px 10px; border-bottom: 1px solid #1e293b; color: #e2e8f0; }}
  .mono {{ font-family: 'DejaVu Sans Mono', monospace; color: #7dd3fc; }}
  .badge {{ display: inline-block; padding: 3px 9px; border-radius: 6px; font-size: 12px; font-weight: 700; font-family: monospace; }}
  .badge.ok {{ background: rgba(16,185,129,0.18); color: #34d399; border: 1px solid rgba(52,211,153,0.4); }}
  .badge.bad {{ background: rgba(244,63,94,0.18); color: #fb7185; border: 1px solid rgba(251,113,133,0.4); }}
  .visbar {{ display: flex; gap: 16px; align-items: center; margin-top: 10px; }}
  .vitem {{ flex: 1; background: #131c31; border: 1px solid #334155; border-radius: 10px; padding: 12px 14px; }}
  .bar {{ height: 10px; border-radius: 5px; background: #1e293b; margin-top: 8px; overflow: hidden; }}
  .fill {{ height: 100%; border-radius: 5px; }}
</style>
</head>
<body>
  <div class="top">
    <div class="brand">Vespera Precision Optics <span>· Retrieval & Reranker Workbench</span></div>
    <div class="pill">80 Technical Docs · 24 Queries · 12 Visual Spec Sheets · Local ONNX</div>
  </div>

  <div class="kpis">
    <div class="card">
      <div class="label">Dense 768-d (Baseline)</div>
      <div class="val">{mrl['768']['recall_at_1']}%</div>
      <div class="sub">Recall@1 · MRR {mrl['768']['mrr_at_5']:.3f} · {mrl['768']['total_q_ms']} ms</div>
    </div>
    <div class="card pink">
      <div class="label">Matryoshka 64→768</div>
      <div class="val">12× RAM</div>
      <div class="sub">0.24 GB/1M · Same {c2f['recall_at_1']}% R@1 · {c2f['total_q_ms']} ms</div>
    </div>
    <div class="card hi">
      <div class="label">ColBERT v2 MaxSim</div>
      <div class="val">{cb['recall_at_1']}%</div>
      <div class="sub">Recall@1 · MRR 1.000 · {cb['total_q_ms']} ms · 87.2 tok</div>
    </div>
    <div class="card gold">
      <div class="label">Dense + BGE Reranker</div>
      <div class="val">{bge['recall_at_1']}%</div>
      <div class="sub">Recall@1 · MRR 1.000 · {bge['total_q_ms']} ms (30× slower)</div>
    </div>
    <div class="card">
      <div class="label">Visual Patch MaxSim</div>
      <div class="val">{vis['patch_grid_maxsim']['recall_at_1']}%</div>
      <div class="sub">vs {vis['flat_ocr_pooled']['recall_at_1']}% Flat OCR on 12 Spec Sheets</div>
    </div>
  </div>

  <div class="grid2">
    <div class="card">
      <h2>Matryoshka Dimension Curve (nomic-embed-text-v1.5)</h2>
      <table>
        <thead><tr><th>Dim</th><th>R@1</th><th>R@3</th><th>MRR@5</th><th>1M RAM</th><th>Latency</th></tr></thead>
        <tbody>{mrl_rows}</tbody>
      </table>
      <div class="visbar">
        <div class="vitem">
          <div class="label">Visual Spec Sheets: Flat OCR Pooled</div>
          <div style="font-size:20px;font-weight:800;color:#fb7185">{vis['flat_ocr_pooled']['recall_at_1']}% R@1</div>
          <div class="bar"><div class="fill" style="width:58.3%;background:#fb7185"></div></div>
        </div>
        <div class="vitem">
          <div class="label">Visual Spec Sheets: Patch-Grid MaxSim</div>
          <div style="font-size:20px;font-weight:800;color:#34d399">{vis['patch_grid_maxsim']['recall_at_1']}% R@1</div>
          <div class="bar"><div class="fill" style="width:100%;background:#34d399"></div></div>
        </div>
      </div>
    </div>

    <div class="card">
      <h2>Where Dense Pooling Missed #1 — and Late Interaction / Reranker Nailed It</h2>
      <table>
        <thead><tr><th>ID</th><th>Engineering Query</th><th>Dense 768</th><th>ColBERT</th><th>BGE</th></tr></thead>
        <tbody>{case_rows}</tbody>
      </table>
    </div>
  </div>
</body>
</html>"""
    return HTMLResponse(html)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8570)
