"""Interactive FastAPI Open Dataset License & Provenance Auditor (port 8594)."""
from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel
import yaml

from license_auditor import audit_catalog, audit_dataset, POLICIES

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
CARDS = yaml.safe_load((DATA_DIR / "dataset_cards.yaml").read_text(encoding="utf-8"))["datasets"]
BENCH = json.loads((DATA_DIR / "benchmark_results.json").read_text(encoding="utf-8"))

app = FastAPI(title="CopperFolio Labs — Open Dataset License & Provenance Auditor")


class ScanRequest(BaseModel):
    yaml_card: str
    policy: str = "commercial_pretraining"


@app.get("/api/audit")
def api_audit(policy: str = Query("commercial_pretraining"), only_traps: bool = Query(False)):
    results = audit_catalog(CARDS, policy)
    if only_traps:
        results = [r for r in results if r.is_license_laundered]
    summary = {
        "policy": policy,
        "policy_label": POLICIES.get(policy, {}).get("label", policy),
        "total": len(CARDS),
        "shown": len(results),
        "pass": sum(1 for r in results if r.verdict == "PASS"),
        "review": sum(1 for r in results if r.verdict == "REVIEW"),
        "block": sum(1 for r in results if r.verdict == "BLOCK"),
        "traps": sum(1 for r in results if r.is_license_laundered),
        "scan_ms": BENCH["experiment_1_hub_vs_auditor"]["automated_auditor"]["avg_full_catalog_scan_ms"],
    }
    return {"summary": summary, "datasets": [asdict(r) for r in results]}


@app.post("/api/scan")
def api_scan(req: ScanRequest):
    try:
        card = yaml.safe_load(req.yaml_card)
        if not isinstance(card, dict):
            return JSONResponse({"error": "YAML must parse to a dataset card mapping."}, status_code=400)
        res = audit_dataset(card, req.policy)
        return asdict(res)
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)


@app.get("/", response_class=HTMLResponse)
def index(policy: str = Query("commercial_pretraining"), tab: str = Query("catalog"), inspect: str = Query("CF-LT-01")):
    all_res = audit_catalog(CARDS, policy)
    inspected = next((r for r in all_res if r.id == inspect), all_res[0])
    pass_c = sum(1 for r in all_res if r.verdict == "PASS")
    rev_c = sum(1 for r in all_res if r.verdict == "REVIEW")
    blk_c = sum(1 for r in all_res if r.verdict == "BLOCK")
    trap_c = sum(1 for r in all_res if r.is_license_laundered)
    scan_ms = BENCH["experiment_1_hub_vs_auditor"]["automated_auditor"]["avg_full_catalog_scan_ms"]

    rows_html = []
    display_list = [r for r in all_res if r.is_license_laundered] if tab == "traps" else all_res[:18]
    for r in display_list:
        v_cls = "badge-pass" if r.verdict == "PASS" else ("badge-review" if r.verdict == "REVIEW" else "badge-block")
        n_cls = "badge-pass" if r.naive_verdict == "PASS" else ("badge-review" if r.naive_verdict == "REVIEW" else "badge-block")
        trap_badge = '<span class="trap-pill">LAUNDERED TRAP</span>' if r.is_license_laundered else '<span class="clean-pill">Direct</span>'
        active = "row-active" if r.id == inspected.id else ""
        rows_html.append(f"""
        <tr class="{active}" onclick="window.location='/?policy={policy}&tab={tab}&inspect={r.id}'">
          <td class="mono">{r.id}</td>
          <td><b>{r.name}</b><br><span class="muted">{r.hub} · {r.domain} · {r.size_gb} GB</span></td>
          <td class="mono">{r.hub_declared_license}</td>
          <td class="mono {('trap-text' if r.is_license_laundered else '')}">{r.effective_license}</td>
          <td>{trap_badge}</td>
          <td><span class="badge {n_cls}">{r.naive_verdict}</span></td>
          <td><span class="badge {v_cls}">{r.verdict}</span></td>
        </tr>""")

    up_html = "".join(
        f'<div class="up-card"><div class="up-title">{u["name"]}</div>'
        f'<div class="up-meta">SPDX: <span class="mono">{u["spdx_license"]}</span> · ToS: <span class="mono">{u["tos_restriction"]}</span> · Attribution: {"Yes" if u["attribution_required"] else "No"}</div></div>'
        for u in inspected.upstream_chain
    )
    reasons_html = "".join(f"<li>{rsn}</li>" for rsn in inspected.reasons)

    pol_btns = ""
    for pk, pi in POLICIES.items():
        act = "pol-active" if pk == policy else ""
        pol_btns += f'<a class="pol-btn {act}" href="/?policy={pk}&tab={tab}&inspect={inspected.id}">{pi["label"]}</a>'

    html_doc = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>CopperFolio Labs · Open Dataset License & Provenance Auditor</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{ margin:0; font-family: 'DejaVu Sans', system-ui, sans-serif; background:#0B1120; color:#F8FAFC; }}
  .topbar {{ background:#111A2E; border-bottom:2px solid #1E293B; padding:16px 28px; display:flex; justify-content:space-between; align-items:center; }}
  .brand {{ font-size:20px; font-weight:800; color:#14B8A6; letter-spacing:0.3px; }}
  .brand span {{ color:#F8FAFC; font-weight:600; }}
  .sub {{ font-size:12px; color:#94A3B8; margin-top:2px; }}
  .pol-bar {{ display:flex; gap:10px; }}
  .pol-btn {{ text-decoration:none; padding:8px 14px; border-radius:8px; background:#0F172A; border:1px solid #334155; color:#CBD5E1; font-size:12.5px; font-weight:700; }}
  .pol-active {{ background:#14B8A6; color:#0B1120; border-color:#14B8A6; }}
  .wrap {{ padding:20px 28px; }}
  .kpis {{ display:grid; grid-template-columns:repeat(5, 1fr); gap:14px; margin-bottom:18px; }}
  .kpi {{ background:#111A2E; border:1px solid #1E293B; border-radius:12px; padding:14px 16px; }}
  .kpi-lbl {{ font-size:11.5px; text-transform:uppercase; color:#94A3B8; font-weight:700; }}
  .kpi-val {{ font-size:28px; font-weight:800; margin-top:4px; }}
  .c-teal {{ color:#14B8A6; }} .c-gold {{ color:#F59E0B; }} .c-coral {{ color:#F43F5E; }} .c-sky {{ color:#38BDF8; }}
  .tabs {{ display:flex; gap:10px; margin-bottom:14px; }}
  .tab {{ text-decoration:none; padding:8px 16px; border-radius:8px; font-weight:700; font-size:13px; background:#111A2E; color:#94A3B8; border:1px solid #1E293B; }}
  .tab-on {{ background:#1E293B; color:#F8FAFC; border-color:#14B8A6; }}
  .grid {{ display:grid; grid-template-columns:1.65fr 1fr; gap:18px; }}
  .panel {{ background:#111A2E; border:1px solid #1E293B; border-radius:12px; padding:16px; }}
  table {{ width:100%; border-collapse:collapse; font-size:12.5px; }}
  th {{ text-align:left; color:#94A3B8; font-size:11px; text-transform:uppercase; padding:8px 8px; border-bottom:1px solid #1E293B; }}
  td {{ padding:9px 8px; border-bottom:1px solid #1E293B; vertical-align:middle; cursor:pointer; }}
  tr:hover {{ background:#16223B; }}
  .row-active {{ background:#172A45 !important; border-left:3px solid #14B8A6; }}
  .mono {{ font-family:'DejaVu Sans Mono', monospace; font-size:12px; }}
  .muted {{ color:#94A3B8; font-size:11px; }}
  .badge {{ padding:3px 9px; border-radius:6px; font-weight:800; font-size:11px; display:inline-block; }}
  .badge-pass {{ background:#0D3B36; color:#14B8A6; border:1px solid #14B8A6; }}
  .badge-review {{ background:#3F2E0E; color:#F59E0B; border:1px solid #F59E0B; }}
  .badge-block {{ background:#3E1220; color:#F43F5E; border:1px solid #F43F5E; }}
  .trap-pill {{ background:#3E1220; color:#FDA4AF; border:1px solid #F43F5E; padding:2px 7px; border-radius:999px; font-size:10.5px; font-weight:800; }}
  .clean-pill {{ background:#0F172A; color:#94A3B8; border:1px solid #334155; padding:2px 7px; border-radius:999px; font-size:10.5px; }}
  .trap-text {{ color:#FDA4AF; font-weight:800; }}
  .insp-h {{ font-size:16px; font-weight:800; color:#14B8A6; margin:0 0 6px 0; }}
  .up-card {{ background:#0B1120; border:1px solid #334155; border-radius:8px; padding:10px 12px; margin-bottom:8px; }}
  .up-title {{ font-weight:700; font-size:13px; color:#F8FAFC; }}
  .up-meta {{ font-size:11.5px; color:#94A3B8; margin-top:4px; }}
  .rem {{ background:#0D2438; border-left:4px solid #38BDF8; padding:10px 12px; border-radius:6px; font-size:12.5px; color:#E2E8F0; margin-top:10px; }}
  ul {{ padding-left:18px; margin:8px 0; font-size:12.5px; line-height:1.5; color:#E2E8F0; }}
</style></head><body>
<div class="topbar">
  <div>
    <div class="brand">CopperFolio Labs · <span>Open Dataset License &amp; Provenance Auditor</span></div>
    <div class="sub">SPDX Normalization · OSI Tier Classification · Upstream Provenance Graph · Automated Data-BOM CI Gate</div>
  </div>
  <div class="pol-bar">{pol_btns}</div>
</div>
<div class="wrap">
  <div class="kpis">
    <div class="kpi"><div class="kpi-lbl">Datasets Audited</div><div class="kpi-val c-sky">60</div></div>
    <div class="kpi"><div class="kpi-lbl">PASS ({POLICIES[policy]['label'].split('/')[0].strip()})</div><div class="kpi-val c-teal">{pass_c}</div></div>
    <div class="kpi"><div class="kpi-lbl">REVIEW Required</div><div class="kpi-val c-gold">{rev_c}</div></div>
    <div class="kpi"><div class="kpi-lbl">BLOCKED</div><div class="kpi-val c-coral">{blk_c}</div></div>
    <div class="kpi"><div class="kpi-lbl">Laundered Traps Caught</div><div class="kpi-val c-coral">{trap_c}/16 <span style="font-size:13px;color:#94A3B8">({scan_ms:.2f}ms)</span></div></div>
  </div>
  <div class="tabs">
    <a class="tab {('tab-on' if tab=='catalog' else '')}" href="/?policy={policy}&tab=catalog&inspect={inspected.id}">Catalog Overview (60 Datasets)</a>
    <a class="tab {('tab-on' if tab=='traps' else '')}" href="/?policy={policy}&tab=traps&inspect=CF-LT-01">License-Laundering Traps (16 Caught)</a>
  </div>
  <div class="grid">
    <div class="panel">
      <table>
        <thead><tr><th>ID</th><th>Dataset</th><th>Hub Tag</th><th>Effective SPDX</th><th>Provenance</th><th>Hub Only</th><th>Audited</th></tr></thead>
        <tbody>{''.join(rows_html)}</tbody>
      </table>
    </div>
    <div class="panel">
      <div class="insp-h">Provenance Inspector · {inspected.id}</div>
      <div style="font-size:15px;font-weight:700;margin-bottom:8px;">{inspected.name}</div>
      <div style="margin-bottom:10px;font-size:12.5px;">
        OSI Tier: <b class="c-gold">{inspected.osi_tier}</b><br>
        Hub Declared: <span class="mono">{inspected.hub_declared_license}</span> → Effective: <span class="mono trap-text">{inspected.effective_license}</span>
      </div>
      <div style="font-size:11.5px;text-transform:uppercase;color:#94A3B8;font-weight:700;margin:10px 0 6px 0;">Upstream Provenance Chain</div>
      {up_html}
      <div style="font-size:11.5px;text-transform:uppercase;color:#94A3B8;font-weight:700;margin:12px 0 4px 0;">Audit Findings</div>
      <ul>{reasons_html}</ul>
      <div class="rem"><b>Remediation:</b> {inspected.remediation}</div>
    </div>
  </div>
</div></body></html>"""
    return HTMLResponse(html_doc)
