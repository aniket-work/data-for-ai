"""FastAPI local workbench for Northstar MedSupply Structured Extraction (port 8575)."""
from __future__ import annotations
import html
import json
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import HTMLResponse

BASE_DIR = Path(__file__).resolve().parent.parent
OUT_DIR = BASE_DIR / "outputs"

app = FastAPI(title="Northstar MedSupply — Structured Extraction Workbench")


def load_json(name: str) -> dict:
    return json.loads((OUT_DIR / name).read_text(encoding="utf-8"))


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    bench = load_json("benchmark_summary.json")
    pai = load_json("pydantic_validated.json")
    lx_docs = [
        json.loads(line)
        for line in (OUT_DIR / "extractions.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    doc0 = lx_docs[0]
    raw_text = doc0["text"]
    exts = sorted(
        [e for e in doc0.get("extractions", []) if e.get("char_interval")],
        key=lambda e: e["char_interval"]["start_pos"],
    )
    colors = {
        "contract_ref": "#BEF264",
        "party": "#38BDF8",
        "effective_date": "#F59E0B",
        "monetary_amount": "#F43F5E",
        "payment_term": "#A78BFA",
        "sla_clause": "#2DD4BF",
        "compliance_std": "#FB923C",
    }
    parts = []
    cursor = 0
    for e in exts:
        s = e["char_interval"]["start_pos"]
        en = e["char_interval"]["end_pos"]
        if s < cursor:
            continue
        parts.append(html.escape(raw_text[cursor:s]))
        col = colors.get(e["extraction_class"], "#BEF264")
        parts.append(
            f'<span class="hl" style="border-color:{col};background:{col}22;">'
            f'{html.escape(raw_text[s:en])}'
            f'<sup style="color:{col};">[{s}:{en}] {html.escape(e["extraction_class"])}</sup></span>'
        )
        cursor = en
    parts.append(html.escape(raw_text[cursor:]))
    highlighted_html = "".join(parts)

    retry_rows = []
    for r in pai["retry_audit_log"]:
        if r["attempt"] > 1:
            fb = html.escape(str(r["retry_feedback"])[:125])
            retry_rows.append(
                f'<tr><td><b>{html.escape(r["case"])}</b></td>'
                f'<td><span class="badge rose">Caught on pass 1</span></td>'
                f'<td class="mono">{fb}</td>'
                f'<td><span class="badge lime">Auto-fixed pass {r["attempt"]}</span></td></tr>'
            )

    order_rows = []
    for o in pai["purchase_orders"]:
        tot = f"{o['total_usd']:,.2f}"
        order_rows.append(
            f'<tr><td class="mono">{html.escape(o["po_number"])}</td>'
            f'<td>{html.escape(o["clinic_site"])}</td>'
            f'<td>{o["quantity"]}</td>'
            f'<td class="mono">USD {tot}</td>'
            f'<td><span class="badge lime">{html.escape(o["status"])}</span></td>'
            f'<td class="mono">{html.escape(o["release_date"])}</td></tr>'
        )

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>Northstar MedSupply — Structured Extraction Workbench</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ background: #0B1120; color: #F8FAFC; font-family: DejaVu Sans, system-ui, sans-serif; padding: 28px 36px; }}
  .topbar {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #263554; padding-bottom: 16px; margin-bottom: 22px; }}
  .brand {{ font-size: 24px; font-weight: 800; color: #F8FAFC; }}
  .brand span {{ color: #BEF264; }}
  .pill {{ background: #131C31; border: 1px solid #263554; padding: 6px 14px; border-radius: 999px; font-size: 13px; color: #94A3B8; }}
  .kpis {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px; margin-bottom: 22px; }}
  .kpi {{ background: #131C31; border: 1px solid #263554; border-radius: 14px; padding: 16px 20px; border-top: 4px solid #BEF264; }}
  .kpi.rose {{ border-top-color: #F43F5E; }}
  .kpi .val {{ font-size: 30px; font-weight: 800; margin-bottom: 4px; }}
  .kpi .lbl {{ font-size: 13px; color: #94A3B8; }}
  .grid {{ display: grid; grid-template-columns: 1.15fr 0.85fr; gap: 20px; }}
  .panel {{ background: #131C31; border: 1px solid #263554; border-radius: 16px; padding: 20px; }}
  .panel h2 {{ font-size: 17px; margin-bottom: 12px; color: #BEF264; display: flex; justify-content: space-between; }}
  .panel h2.rose {{ color: #F43F5E; }}
  .docbox {{ background: #0B1120; border: 1px solid #263554; border-radius: 10px; padding: 16px; font-size: 13.5px; line-height: 1.85; color: #E2E8F0; max-height: 510px; overflow: hidden; }}
  .hl {{ border-bottom: 2px solid #BEF264; padding: 1px 4px; border-radius: 4px; }}
  .hl sup {{ font-size: 10px; font-weight: 700; margin-left: 4px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12.5px; margin-bottom: 16px; }}
  th, td {{ text-align: left; padding: 8px 10px; border-bottom: 1px solid #263554; vertical-align: top; }}
  th {{ color: #94A3B8; font-weight: 700; font-size: 11.5px; text-transform: uppercase; }}
  .mono {{ font-family: DejaVu Sans Mono, monospace; font-size: 11.5px; }}
  .badge {{ display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 700; }}
  .badge.lime {{ background: #BEF26422; color: #BEF264; border: 1px solid #BEF26455; }}
  .badge.rose {{ background: #F43F5E22; color: #F43F5E; border: 1px solid #F43F5E55; }}
</style>
</head>
<body>
  <div class="topbar">
    <div class="brand">Northstar MedSupply · <span>Structured Extraction Workbench</span></div>
    <div class="pill">LangExtract JSONL + HTML Grounding · Pydantic AI Strict Schema + Retries · Local Port 8575</div>
  </div>
  <div class="kpis">
    <div class="kpi"><div class="val" style="color:#BEF264;">{bench["langextract"]["exact_grounded"]} / {bench["langextract"]["total_extractions"]}</div><div class="lbl">LangExtract Exact Char-Offset Grounded Spans (100%)</div></div>
    <div class="kpi rose"><div class="val" style="color:#F43F5E;">{bench["pydantic_ai"]["validation_retries_triggered"]} Caught</div><div class="lbl">Pydantic AI Validation Retries Auto-Fixed (20% → 100%)</div></div>
    <div class="kpi"><div class="val" style="color:#38BDF8;">3 Docs</div><div class="lbl">PDF Contract · Procurement Email Thread · Clinical Notes</div></div>
    <div class="kpi rose"><div class="val" style="color:#F59E0B;">{bench["langextract"]["elapsed_ms"]} ms / {bench["pydantic_ai"]["elapsed_ms"]} ms</div><div class="lbl">Local Run Latency (LangExtract / Pydantic AI)</div></div>
  </div>
  <div class="grid">
    <div class="panel">
      <h2>LangExtract Source-Grounded PDF Contract <span>supplier_contract_ns2026.pdf</span></h2>
      <div class="docbox">{highlighted_html}</div>
    </div>
    <div class="panel">
      <h2 class="rose">Pydantic AI Automatic Validation Retries <span>retries=3</span></h2>
      <table>
        <thead><tr><th>Case</th><th>Pass 1</th><th>Validator Feedback</th><th>Result</th></tr></thead>
        <tbody>{''.join(retry_rows)}</tbody>
      </table>
      <h2>Validated Purchase Orders (SQL/CSV Ready) <span>pydantic_orders.csv</span></h2>
      <table>
        <thead><tr><th>PO</th><th>Clinic</th><th>Qty</th><th>Total</th><th>Status</th><th>Release</th></tr></thead>
        <tbody>{''.join(order_rows)}</tbody>
      </table>
    </div>
  </div>
</body>
</html>"""


@app.get("/langextract-review", response_class=HTMLResponse)
def langextract_review() -> str:
    return (OUT_DIR / "langextract_review.html").read_text(encoding="utf-8")
