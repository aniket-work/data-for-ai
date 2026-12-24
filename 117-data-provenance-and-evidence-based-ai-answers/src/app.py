"""Interactive Evidence-Based AI Answer & Provenance Inspector Workbench (Port 8619).

Provides:
  - Question selector across all 40 Kelmscott Holdings financial & compliance questions
  - Annotated executive answer with clickable Claim Chips ([C1]-[C4])
  - Provenance Lineage Graph (Source Rows -> Executable SQL Transforms -> Verification Gate -> Claim)
  - Live SHA-256 Replay Verifier with Tamper-Simulation toggle (edits a row or drops a credit memo in a sandbox copy)
"""
from __future__ import annotations

import json
import shutil
import sqlite3
from pathlib import Path
from typing import Any

import duckdb
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse

from provenance_engine import (
    AUDIT_DB_PATH,
    DATA_DIR,
    WAREHOUSE_PATH,
    build_question_suite,
    build_warehouse,
    generate_provenance_bundle,
    save_bundle,
    verify_bundle,
)

app = FastAPI(title="Kelmscott Holdings — Evidence-Based AI Answer & Provenance Inspector")
SANDBOX_PATH = DATA_DIR / "workbench_sandbox.duckdb"
TAMPER_STATE: dict[str, Any] = {"active": False, "description": None, "table": None, "row_id": None}


def _ensure_ready() -> None:
    if not WAREHOUSE_PATH.exists():
        build_warehouse(WAREHOUSE_PATH, force=False)
    if not SANDBOX_PATH.exists():
        shutil.copy2(WAREHOUSE_PATH, SANDBOX_PATH)


def _load_all_bundles() -> list[dict[str, Any]]:
    _ensure_ready()
    if not AUDIT_DB_PATH.exists():
        con = duckdb.connect(str(WAREHOUSE_PATH), read_only=True)
        for q in build_question_suite():
            save_bundle(generate_provenance_bundle(con, q), AUDIT_DB_PATH)
        con.close()
    con = sqlite3.connect(str(AUDIT_DB_PATH))
    rows = con.execute("SELECT bundle_json FROM provenance_bundles ORDER BY question_id").fetchall()
    con.close()
    return [json.loads(r[0]) for r in rows]


@app.get("/api/questions")
def list_questions() -> list[dict[str, Any]]:
    bundles = _load_all_bundles()
    return [
        {
            "question_id": b["question_id"],
            "category": b["category"],
            "question": b["question"],
            "bundle_id": b["bundle_id"],
            "bundle_sha256": b["bundle_sha256"][:16],
            "row_count": b["prov_entities"]["contributing_row_count"],
        }
        for b in bundles
    ]


@app.get("/api/bundle/{question_id}")
def get_bundle(question_id: str) -> dict[str, Any]:
    _ensure_ready()
    con = sqlite3.connect(str(AUDIT_DB_PATH))
    row = con.execute("SELECT bundle_json FROM provenance_bundles WHERE question_id = ?", (question_id,)).fetchone()
    con.close()
    if not row:
        raise HTTPException(status_code=404, detail=f"Question {question_id} not found")
    bundle = json.loads(row[0])
    dcon = duckdb.connect(str(SANDBOX_PATH), read_only=True)
    vrep = verify_bundle(dcon, bundle)
    dcon.close()
    return {"bundle": bundle, "verification": vrep, "tamper_state": TAMPER_STATE}


@app.post("/api/tamper/{question_id}")
def simulate_tamper(question_id: str) -> dict[str, Any]:
    _ensure_ready()
    shutil.copy2(WAREHOUSE_PATH, SANDBOX_PATH)
    con = sqlite3.connect(str(AUDIT_DB_PATH))
    row = con.execute("SELECT bundle_json FROM provenance_bundles WHERE question_id = ?", (question_id,)).fetchone()
    con.close()
    if not row:
        raise HTTPException(status_code=404, detail=f"Question {question_id} not found")
    bundle = json.loads(row[0])

    scon = duckdb.connect(str(SANDBOX_PATH))
    sample_id = bundle["prov_entities"]["sample_row_proofs"][0]["row_id"]
    if bundle["template"] == "vendor_tier_quarter":
        scon.execute("UPDATE vendor_invoices SET gross_amount_local = gross_amount_local + 24500.00 WHERE invoice_id = ?", [sample_id])
        TAMPER_STATE.update({
            "active": True,
            "table": "vendor_invoices",
            "row_id": sample_id,
            "description": f"Silently inflated vendor_invoices.{sample_id} gross_amount_local by +24,500.00",
        })
    else:
        scon.execute("UPDATE gl_journal_entries SET amount_local = amount_local - 18750.00 WHERE journal_id = ?", [sample_id])
        TAMPER_STATE.update({
            "active": True,
            "table": "gl_journal_entries",
            "row_id": sample_id,
            "description": f"Silently altered gl_journal_entries.{sample_id} amount_local by -18,750.00",
        })
    vrep = verify_bundle(scon, bundle)
    scon.close()
    return {"bundle": bundle, "verification": vrep, "tamper_state": TAMPER_STATE}


@app.post("/api/reset")
def reset_sandbox() -> dict[str, Any]:
    shutil.copy2(WAREHOUSE_PATH, SANDBOX_PATH)
    TAMPER_STATE.update({"active": False, "description": None, "table": None, "row_id": None})
    return {"ok": True, "tamper_state": TAMPER_STATE}


@app.get("/", response_class=HTMLResponse)
def index(qid: str = Query(default="Q19"), tamper: int = Query(default=0)) -> HTMLResponse:
    _ensure_ready()
    if tamper == 1:
        simulate_tamper(qid)
    else:
        reset_sandbox()
    data = get_bundle(qid)
    bundle = data["bundle"]
    vrep = data["verification"]
    questions = list_questions()
    is_tampered = vrep["status"] != "VERIFIED"

    status_bg = "#3B0D1D" if is_tampered else "#082F26"
    status_border = "#F43F5E" if is_tampered else "#10B981"
    status_color = "#FDA4AF" if is_tampered else "#34D399"
    status_label = "TAMPER DETECTED — REPLAY MISMATCH" if is_tampered else "VERIFIED — CRYPTOGRAPHIC REPLAY MATCH"

    q_items_html = ""
    for item in questions[:12]:
        active = "background:#1E293B;border-color:#38BDF8;" if item["question_id"] == qid else "background:#111A2E;border-color:#1E293B;"
        q_items_html += f"""
        <a href="/?qid={item['question_id']}" style="display:block;text-decoration:none;padding:9px 11px;margin-bottom:7px;border-radius:8px;border:1px solid;{active}">
          <div style="display:flex;justify-content:space-between;font-size:12px;color:#38BDF8;font-weight:700;">
            <span>{item['question_id']} · {item['category']}</span>
            <span style="color:#94A3B8;">{item['row_count']} rows</span>
          </div>
          <div style="font-size:12px;color:#E2E8F0;margin-top:3px;line-height:1.35;">{item['question'][:78]}...</div>
        </a>
        """

    claim_chips_html = ""
    diff_map = {d["claim_id"]: d for d in vrep.get("claim_diffs", [])}
    for c in bundle["claims"]:
        has_diff = c["claim_id"] in diff_map
        c_border = "#F43F5E" if has_diff else "#10B981"
        c_badge = f"DRIFT: {diff_map[c['claim_id']]['delta']:+,.2f}" if has_diff else "SHA-256 VERIFIED"
        c_badge_col = "#FDA4AF" if has_diff else "#34D399"
        claim_chips_html += f"""
        <div style="background:#0F172A;border:1.5px solid {c_border};border-radius:10px;padding:12px 14px;">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <span style="font-size:11px;font-weight:700;color:#38BDF8;background:#082F49;padding:2px 7px;border-radius:5px;">[{c['claim_id']}]</span>
            <span style="font-size:11px;font-weight:700;color:{c_badge_col};">{c_badge}</span>
          </div>
          <div style="font-size:12px;color:#94A3B8;margin-top:6px;">{c['label']}</div>
          <div style="font-size:21px;font-weight:800;color:#F8FAFC;margin-top:2px;">{c['formatted']}</div>
          <div style="font-size:11px;color:#64748B;margin-top:4px;font-family:monospace;">merkle:{c['rows_merkle_root'][:14]} · {c['source_row_count']} rows</div>
        </div>
        """

    sample_rows_html = ""
    mismatch_map = {}
    if vrep.get("localization"):
        for mm in vrep["localization"].get("sample_mismatches", []):
            mismatch_map[mm["row_id"]] = mm

    for sp in bundle["prov_entities"]["sample_row_proofs"][:6]:
        mm = mismatch_map.get(sp["row_id"])
        row_bg = "#3B0D1D" if mm else "#0F172A"
        row_col = "#FDA4AF" if mm else "#34D399"
        row_status = f"MISMATCH (got {mm.get('actual_sha256', 'MISSING')})" if mm else "SHA-256 OK"
        sample_rows_html += f"""
        <tr style="background:{row_bg};border-bottom:1px solid #1E293B;">
          <td style="padding:6px 8px;font-family:monospace;color:#E2E8F0;">{sp['row_id']}</td>
          <td style="padding:6px 8px;font-family:monospace;color:#94A3B8;">{sp['row_sha256']}</td>
          <td style="padding:6px 8px;font-family:monospace;font-weight:700;color:{row_col};">{row_status}</td>
        </tr>
        """

    tamper_banner = ""
    if is_tampered and TAMPER_STATE["active"]:
        loc = vrep.get("localization", {})
        tamper_banner = f"""
        <div style="background:#3B0D1D;border:1.5px solid #F43F5E;border-radius:10px;padding:12px 14px;margin-bottom:12px;">
          <div style="font-size:13px;font-weight:800;color:#FDA4AF;">PINPOINT TAMPER LOCALIZATION</div>
          <div style="font-size:12px;color:#FFE4E6;margin-top:4px;">{TAMPER_STATE['description']}</div>
          <div style="font-size:11.5px;font-family:monospace;color:#FECDD3;margin-top:6px;">
            Step: {loc.get('step_id')} · Table: {TAMPER_STATE['table']} · Row: {TAMPER_STATE['row_id']}<br/>
            Expected Merkle: {loc.get('expected_merkle_root')} != Live Merkle: {loc.get('actual_merkle_root')}
          </div>
        </div>
        """

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>Kelmscott Holdings — Data Provenance &amp; Evidence-Based AI Workbench</title>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{ background: #0B1120; color: #F8FAFC; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; padding: 18px 22px; }}
    .hdr {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #1E293B; padding-bottom: 12px; margin-bottom: 16px; }}
    .grid {{ display: grid; grid-template-columns: 310px 1fr 390px; gap: 16px; }}
    .card {{ background: #111A2E; border: 1px solid #1E293B; border-radius: 12px; padding: 15px; }}
    .sec-title {{ font-size: 12px; text-transform: uppercase; letter-spacing: 0.08em; color: #38BDF8; font-weight: 800; margin-bottom: 10px; }}
    .btn {{ display: inline-block; padding: 8px 14px; border-radius: 8px; font-size: 12px; font-weight: 700; text-decoration: none; cursor: pointer; border: none; }}
  </style>
</head>
<body>
  <div class="hdr">
    <div>
      <div style="font-size:20px;font-weight:800;color:#F8FAFC;">Kelmscott Holdings · Evidence-Based AI Answer &amp; Provenance Inspector</div>
      <div style="font-size:12.5px;color:#94A3B8;margin-top:2px;">W3C PROV-Inspired Cryptographic Bundle · DuckDB 80,000-Row Warehouse · Snapshot <span style="font-family:monospace;color:#38BDF8;">{bundle['prov_entities']['snapshot_id']}</span></div>
    </div>
    <div style="display:flex;gap:10px;align-items:center;">
      <a href="/?qid={qid}&amp;tamper=0" class="btn" style="background:#065F46;color:#D1FAE5;">Reset &amp; Verify Clean</a>
      <a href="/?qid={qid}&amp;tamper=1" class="btn" style="background:#9F1239;color:#FFE4E6;">Simulate Upstream Tamper</a>
    </div>
  </div>

  <div class="grid">
    <!-- Left Column: Question Suite -->
    <div class="card">
      <div class="sec-title">Executive Audit Questions (40 Total)</div>
      {q_items_html}
    </div>

    <!-- Center Column: Annotated Answer + Lineage Graph -->
    <div style="display:flex;flex-direction:column;gap:14px;">
      <div class="card">
        <div class="sec-title">Annotated Evidence-Bound Answer · {bundle['question_id']}</div>
        <div style="font-size:15px;font-weight:700;color:#F8FAFC;margin-bottom:10px;">{bundle['question']}</div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;">
          {claim_chips_html}
        </div>
      </div>

      <div class="card">
        <div class="sec-title">Provenance Lineage Graph (Source Rows -&gt; SQL Transforms -&gt; Verified Claims)</div>
        <div style="display:grid;grid-template-columns:1fr 24px 1fr 24px 1fr;align-items:center;gap:6px;margin-bottom:12px;">
          <div style="background:#0F172A;border:1px solid #38BDF8;border-radius:8px;padding:10px;">
            <div style="font-size:11px;font-weight:800;color:#38BDF8;">prov:Entity · Source Rows</div>
            <div style="font-size:12px;color:#E2E8F0;margin-top:4px;">{", ".join(bundle['prov_entities']['source_tables'])}</div>
            <div style="font-size:11px;font-family:monospace;color:#94A3B8;margin-top:4px;">{bundle['prov_entities']['contributing_row_count']} rows · {bundle['prov_entities']['primary_row_id_range'][0]}..{bundle['prov_entities']['primary_row_id_range'][1]}</div>
          </div>
          <div style="text-align:center;color:#38BDF8;font-weight:800;font-size:18px;">&rarr;</div>
          <div style="background:#0F172A;border:1px solid #F59E0B;border-radius:8px;padding:10px;">
            <div style="font-size:11px;font-weight:800;color:#F59E0B;">prov:Activity · SQL Pipeline</div>
            <div style="font-size:12px;color:#E2E8F0;margin-top:4px;">{bundle['prov_activities'][0]['step_id']} -&gt; {bundle['prov_activities'][1]['step_id']}</div>
            <div style="font-size:11px;font-family:monospace;color:#94A3B8;margin-top:4px;">sql_sha:{bundle['prov_activities'][1]['sql_sha256'][:14]}</div>
          </div>
          <div style="text-align:center;color:#10B981;font-weight:800;font-size:18px;">&rarr;</div>
          <div style="background:#0F172A;border:1px solid {status_border};border-radius:8px;padding:10px;">
            <div style="font-size:11px;font-weight:800;color:{status_color};">Verification Gate</div>
            <div style="font-size:12px;color:#E2E8F0;margin-top:4px;">Bundle {bundle['bundle_id']}</div>
            <div style="font-size:11px;font-family:monospace;color:#94A3B8;margin-top:4px;">cert:{bundle['bundle_sha256'][:14]}</div>
          </div>
        </div>
        <div style="background:#070D19;border:1px solid #1E293B;border-radius:8px;padding:10px;font-family:monospace;font-size:11.5px;color:#CBD5E1;white-space:pre-wrap;line-height:1.4;">{bundle['prov_activities'][1]['sql']}</div>
      </div>
    </div>

    <!-- Right Column: SHA-256 Replay Verifier -->
    <div class="card">
      <div class="sec-title">Independent SHA-256 Replay Verifier</div>
      <div style="background:{status_bg};border:1.5px solid {status_border};border-radius:10px;padding:12px;margin-bottom:12px;">
        <div style="font-size:13px;font-weight:800;color:{status_color};">{status_label}</div>
        <div style="font-size:12px;color:#E2E8F0;margin-top:5px;">
          Certificate Hash: <b>{"INTACT" if vrep['certificate_intact'] else "BROKEN"}</b> ·
          Row Merkle Root: <b>{"MATCH" if vrep['rows_merkle_match'] else "MISMATCH"}</b> ·
          Replay Latency: <b>{vrep['verify_ms']} ms</b>
        </div>
      </div>
      {tamper_banner}
      <div style="font-size:12px;font-weight:700;color:#CBD5E1;margin-bottom:6px;">Sample Row-Level SHA-256 Proofs</div>
      <table style="width:100%;border-collapse:collapse;font-size:11.5px;">
        <thead>
          <tr style="border-bottom:1px solid #334155;color:#94A3B8;text-align:left;">
            <th style="padding:5px 8px;">Row ID</th>
            <th style="padding:5px 8px;">Certified SHA-256</th>
            <th style="padding:5px 8px;">Replay Check</th>
          </tr>
        </thead>
        <tbody>
          {sample_rows_html}
        </tbody>
      </table>
      <div style="margin-top:12px;background:#0F172A;border:1px solid #1E293B;border-radius:8px;padding:10px;font-size:11.5px;color:#94A3B8;">
        <div><b style="color:#E2E8F0;">Bundle SHA-256:</b> <span style="font-family:monospace;">{bundle['bundle_sha256'][:32]}...</span></div>
        <div style="margin-top:4px;"><b style="color:#E2E8F0;">Rows Merkle Root:</b> <span style="font-family:monospace;">{bundle['prov_entities']['rows_merkle_root'][:32]}...</span></div>
        <div style="margin-top:4px;"><b style="color:#E2E8F0;">Audit Ledger:</b> SQLite <span style="font-family:monospace;">provenance_audit.db</span></div>
      </div>
    </div>
  </div>
</body>
</html>"""
    return HTMLResponse(html)
