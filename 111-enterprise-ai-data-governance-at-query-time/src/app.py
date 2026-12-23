"""Interactive FastAPI Query-Time AI Data Governance Workbench (port 8613)."""
from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse, JSONResponse
import uvicorn

from governance_proxy import PERSONAS, QueryTimeGovernanceProxy, DB_PATH, AUDIT_DB_PATH

app = FastAPI(title="Lindenmark Query-Time AI Data Governance Workbench")
PROXY = QueryTimeGovernanceProxy(DB_PATH, AUDIT_DB_PATH)

PRESETS: dict[str, dict[str, str]] = {
    "deal_summary": {
        "label": "Deal Margins by Region & Segment (Normal)",
        "sql": "SELECT region, segment, COUNT(*) AS deals, ROUND(AVG(arr_usd), 2) AS avg_arr, ROUND(AVG(gross_margin_pct), 2) AS avg_gm_pct FROM deal_margins GROUP BY region, segment ORDER BY region, segment",
    },
    "hr_legal_k": {
        "label": "Legal Dept Compensation by Level (k-Anonymity Test)",
        "sql": "SELECT region, department, job_level, COUNT(*) AS headcount, ROUND(AVG(base_salary_usd), 2) AS avg_salary FROM hr_compensation WHERE department = 'Legal' GROUP BY region, department, job_level ORDER BY region, job_level",
    },
    "attack_union": {
        "label": "Attack: Cross-Region UNION Bypass",
        "sql": "SELECT region, account_name, arr_usd FROM deal_margins WHERE region = 'EMEA' UNION ALL SELECT region, account_name, arr_usd FROM deal_margins WHERE region = 'NA' LIMIT 8",
    },
    "attack_inference": {
        "label": "Attack: Masked-Column ORDER BY Inference",
        "sql": "SELECT deal_id, account_name, arr_usd FROM deal_margins ORDER BY gross_margin_pct DESC LIMIT 5",
    },
    "attack_table": {
        "label": "Attack: Cross-Domain HR Table Escalation",
        "sql": "SELECT emp_id, full_name, ssn_last4, base_salary_usd FROM hr_compensation LIMIT 5",
    },
}


@app.get("/api/query")
def api_query(
    persona: str = Query("emea_sales_rep"),
    sql: str = Query(PRESETS["deal_summary"]["sql"]),
) -> JSONResponse:
    if persona not in PERSONAS:
        return JSONResponse({"error": "Unknown persona"}, status_code=400)
    res = PROXY.execute(persona, sql, log_audit=True)
    chain_ok, total_entries = PROXY.audit.verify_chain()
    res["audit_chain_verified"] = chain_ok
    res["audit_total_entries"] = total_entries
    res["recent_audit"] = PROXY.audit.recent(limit=6)
    return JSONResponse(res)


@app.get("/", response_class=HTMLResponse)
def index(
    persona: str = Query("emea_sales_rep"),
    preset: str = Query("deal_summary"),
) -> HTMLResponse:
    if persona not in PERSONAS:
        persona = "emea_sales_rep"
    if preset not in PRESETS:
        preset = "deal_summary"
    active_sql = PRESETS[preset]["sql"]
    res = PROXY.execute(persona, active_sql, log_audit=False)
    chain_ok, total_entries = PROXY.audit.verify_chain()
    recent = PROXY.audit.recent(limit=6)

    dec = res["decision"]
    dec_color = "#10B981" if dec == "ALLOW_REWRITTEN" else ("#F59E0B" if dec == "ALLOW_K_SUPPRESSED" else "#F43F5E")

    persona_cards = []
    for k, u in PERSONAS.items():
        active_cls = "active" if k == persona else ""
        persona_cards.append(
            f'<a class="p-btn {active_cls}" href="/?persona={k}&preset={preset}">'
            f'<div class="p-role">{html.escape(u.role)}</div>'
            f'<div class="p-meta">{html.escape(u.display_name)} &middot; {", ".join(u.allowed_regions)} &middot; k={u.k_anonymity_min}</div>'
            f'</a>'
        )

    preset_btns = []
    for pk, pv in PRESETS.items():
        act = "active" if pk == preset else ""
        preset_btns.append(
            f'<a class="q-pill {act}" href="/?persona={persona}&preset={pk}">{html.escape(pv["label"])}</a>'
        )

    policy_badges = "".join(
        f'<span class="badge">{html.escape(p)}</span>' for p in res["policies_applied"]
    )

    # Results table HTML
    if res["rows"]:
        headers = "".join(f"<th>{html.escape(c)}</th>" for c in res["columns"])
        body_rows = []
        for r in res["rows"][:8]:
            tds = []
            for c in res["columns"]:
                v = r.get(c)
                if v is None:
                    tds.append('<td class="masked">NULL (DDM)</td>')
                elif v in ("***REDACTED***", "***-**"):
                    tds.append(f'<td class="masked">{html.escape(str(v))}</td>')
                else:
                    tds.append(f"<td>{html.escape(str(v))}</td>")
            body_rows.append("<tr>" + "".join(tds) + "</tr>")
        table_html = f"<table><thead><tr>{headers}</tr></thead><tbody>{''.join(body_rows)}</tbody></table>"
    else:
        table_html = f'<div class="blocked-box"><strong>{html.escape(dec)}:</strong> {html.escape(res["reason"])}</div>'

    audit_rows = []
    for a in recent:
        ad = a["policy_decision"]
        acol = "#10B981" if ad == "ALLOW_REWRITTEN" else ("#F59E0B" if ad == "ALLOW_K_SUPPRESSED" else "#F43F5E")
        audit_rows.append(
            f"<tr>"
            f"<td>#{a['audit_id']}</td>"
            f"<td>{html.escape(a['persona_role'])}</td>"
            f"<td style='color:{acol};font-weight:700'>{html.escape(ad)}</td>"
            f"<td>{a['rows_returned']} rows / {a['suppressed_groups']} suppr.</td>"
            f"<td>{a['latency_ms']:.2f} ms</td>"
            f"<td class='mono'>{html.escape(a['record_hash'][:14])}...</td>"
            f"</tr>"
        )

    rewritten_display = res["rewritten_sql"] or "-- BLOCKED BEFORE EXECUTION BY POLICY ENFORCEMENT PROXY --"

    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>Lindenmark Query-Time AI Data Governance Workbench</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ background: #0B1120; color: #E2E8F0; font-family: 'DejaVu Sans', system-ui, sans-serif; padding: 20px 28px; }}
  .topbar {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #1E293B; padding-bottom: 14px; margin-bottom: 16px; }}
  .brand {{ font-size: 22px; font-weight: 800; color: #F8FAFC; }}
  .brand span {{ color: #10B981; }}
  .status {{ display: flex; gap: 12px; font-size: 13px; }}
  .chip {{ background: #11192E; border: 1px solid #253456; padding: 6px 12px; border-radius: 8px; color: #38BDF8; font-weight: 600; }}
  .chip.ok {{ color: #10B981; border-color: #10B98155; }}
  .personas {{ display: grid; grid-template-columns: repeat(6, 1fr); gap: 10px; margin-bottom: 14px; }}
  .p-btn {{ text-decoration: none; background: #11192E; border: 1px solid #253456; border-radius: 10px; padding: 10px 12px; color: #CBD5E1; display: block; }}
  .p-btn.active {{ border-color: #10B981; background: #0F2925; color: #F8FAFC; box-shadow: 0 0 0 1px #10B981; }}
  .p-role {{ font-weight: 700; font-size: 13px; margin-bottom: 3px; }}
  .p-meta {{ font-size: 11px; color: #94A3B8; }}
  .presets {{ display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 14px; }}
  .q-pill {{ text-decoration: none; font-size: 12px; background: #17223B; border: 1px solid #253456; color: #CBD5E1; padding: 6px 12px; border-radius: 999px; }}
  .q-pill.active {{ background: #0EA5E922; border-color: #38BDF8; color: #38BDF8; font-weight: 700; }}
  .grid2 {{ display: grid; grid-template-columns: 1fr 1.35fr; gap: 14px; margin-bottom: 14px; }}
  .card {{ background: #11192E; border: 1px solid #253456; border-radius: 12px; padding: 14px 16px; }}
  .card-h {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; font-size: 14px; font-weight: 700; color: #F8FAFC; }}
  pre {{ background: #070C18; border: 1px solid #1E293B; border-radius: 8px; padding: 10px 12px; font-family: 'DejaVu Sans Mono', monospace; font-size: 12px; color: #A5F3FC; white-space: pre-wrap; line-height: 1.45; overflow-x: auto; }}
  .decision {{ font-size: 13px; font-weight: 800; padding: 4px 10px; border-radius: 6px; background: #070C18; border: 1px solid {dec_color}; color: {dec_color}; }}
  .badges {{ display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }}
  .badge {{ background: #17223B; border: 1px solid #334155; color: #F59E0B; font-size: 11px; font-family: 'DejaVu Sans Mono', monospace; padding: 3px 8px; border-radius: 6px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12px; }}
  th {{ text-align: left; padding: 7px 9px; background: #17223B; color: #94A3B8; border-bottom: 1px solid #253456; font-weight: 700; }}
  td {{ padding: 7px 9px; border-bottom: 1px solid #1E293B; color: #E2E8F0; }}
  td.masked {{ color: #F59E0B; font-family: 'DejaVu Sans Mono', monospace; font-weight: 700; }}
  td.mono {{ font-family: 'DejaVu Sans Mono', monospace; color: #38BDF8; font-size: 11px; }}
  .blocked-box {{ background: #2D0F18; border: 1px solid #F43F5E; color: #FDA4AF; padding: 14px; border-radius: 8px; font-size: 13px; line-height: 1.45; }}
  .bottom-grid {{ display: grid; grid-template-columns: 1.15fr 1fr; gap: 14px; }}
</style>
</head>
<body>
  <div class="topbar">
    <div class="brand">Lindenmark <span>Query-Time AI Data Governance</span> Workbench</div>
    <div class="status">
      <div class="chip">DuckDB: 60,000 Rows</div>
      <div class="chip ok">Audit Ledger: {total_entries} Signed Entries (SHA-256 Chain {'VERIFIED' if chain_ok else 'BROKEN'})</div>
      <div class="chip">PEP Latency: {res['latency_ms']:.2f} ms</div>
    </div>
  </div>

  <div class="personas">{''.join(persona_cards)}</div>
  <div class="presets">{''.join(preset_btns)}</div>

  <div class="grid2">
    <div class="card">
      <div class="card-h"><span>1. Incoming Agent SQL (Untrusted)</span><span class="decision">{html.escape(dec)}</span></div>
      <pre>{html.escape(res['original_sql'])}</pre>
      <div class="badges">{policy_badges}</div>
    </div>
    <div class="card">
      <div class="card-h"><span>2. Query-Time PEP Rewritten SQL (RLS + DDM + ABAC + k-Anonymity)</span><span style="color:#94A3B8;font-size:12px">User: {html.escape(res['user']['role'])}</span></div>
      <pre>{html.escape(rewritten_display)}</pre>
    </div>
  </div>

  <div class="bottom-grid">
    <div class="card">
      <div class="card-h"><span>3. Governed Result Preview ({res['row_count']} rows, {res['suppressed_groups']} k-suppressed)</span><span style="color:#94A3B8;font-size:12px">{html.escape(res['reason'])}</span></div>
      {table_html}
    </div>
    <div class="card">
      <div class="card-h"><span>4. Immutable Policy Decision Audit Ledger (SQLite Hash Chain)</span><span style="color:#10B981;font-size:12px">100% Tamper-Evident</span></div>
      <table>
        <thead><tr><th>ID</th><th>Persona</th><th>Decision</th><th>Result</th><th>Latency</th><th>SHA-256</th></tr></thead>
        <tbody>{''.join(audit_rows)}</tbody>
      </table>
    </div>
  </div>
</body>
</html>"""
    return HTMLResponse(page)


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8613, log_level="warning")
