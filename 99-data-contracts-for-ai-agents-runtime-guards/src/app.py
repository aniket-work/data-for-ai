"""FastAPI Local UI for Lesson 99: Runtime Agent Data Contract Gateway (Port 8601)."""
from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from pathlib import Path

import duckdb
from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse, JSONResponse

from benchmark import inject_fault
from contract_gateway import AgentContractGateway, load_contracts, seed_boreal_warehouse

BASE = Path(__file__).resolve().parent.parent
SNAPSHOT = json.loads((BASE / "data/ui_snapshot.json").read_text(encoding="utf-8"))
HTML_TEMPLATE = (BASE / "src/workbench.html").read_text(encoding="utf-8")
CONTRACTS = load_contracts(BASE / "contracts")
REF_TIME = datetime(2026, 12, 23, 14, 0, 0, tzinfo=timezone.utc)

app = FastAPI(title="Boreal Rail — Runtime Agent Data Contract Gateway")


def _run_sim(scenario: str) -> dict:
    con = duckdb.connect(":memory:")
    seed_boreal_warehouse(con, REF_TIME)
    gw = AgentContractGateway(con, CONTRACTS)
    scenario_map = {
        "healthy": ("waybills_live", None),
        "unit_flip": ("waybills_live", "unit_flip_cents_to_dollars"),
        "minor_lag": ("waybills_live", "freshness_minor_lag"),
        "null_spike": ("yard_dwell_telemetry", "null_spike_40pct"),
        "duplicate_pk": ("waybills_live", "duplicate_pk_waybills"),
        "enum_drift": ("reefer_temp_alerts", "enum_drift_reefer"),
    }
    ds, fault = scenario_map.get(scenario, ("waybills_live", "unit_flip_cents_to_dollars"))
    desc = inject_fault(con, fault, ds) if fault else "Healthy live dataset (all SLAs green)"
    dec = gw.evaluate(ds, REF_TIME, mode="full_gateway")
    con.close()
    return {"scenario": scenario, "fault_desc": desc, "decision": dec.model_dump()}


def _pill_cls(action: str) -> str:
    if action == "PASS":
        return "p-pass"
    if action == "DEGRADE_FALLBACK":
        return "p-fb"
    return "p-blk"


@app.get("/", response_class=HTMLResponse)
def index(scenario: str = Query(default="unit_flip")):
    sim = _run_sim(scenario)
    trace = SNAPSHOT["full_gateway_trace"]
    sample_rows = [trace[0], trace[4], trace[20], trace[23], trace[24], trace[27], trace[28], trace[32], trace[34], trace[37], trace[39]]
    rows_html = []
    for r in sample_rows:
        served = r["served_table"] or "-- blocked --"
        rows_html.append(
            f'<tr><td><b>{r["query_id"]}</b></td>'
            f'<td style="font-family:monospace;font-size:11.5px;color:#38bdf8">{r["dataset"]}</td>'
            f'<td style="color:#cbd5e1">{html.escape(r["fault_desc"][:48])}</td>'
            f'<td><span class="pill {_pill_cls(r["action"])}">{r["action"]}</span></td>'
            f'<td style="font-family:monospace;font-size:11.5px">{served}</td>'
            f'<td>{r["overhead_ms"]:.2f}</td></tr>'
        )
    sla_html = [
        f'<div class="sla-item"><div class="name">{c["dataset"]}</div>'
        f'<div class="meta">SLA &le; {c["freshness_sla_minutes"]}m &middot; Fallback: {c["fallback_snapshot"]} &middot; PK: {c["primary_key"]}</div></div>'
        for c in SNAPSHOT["contracts"]
    ]
    d = sim["decision"]
    status_html = f'<span class="pill {_pill_cls(d["action"])}">{d["action"]}</span> &nbsp; <b>{html.escape(sim["fault_desc"])}</b> ({d["overhead_ms"]:.2f} ms)'
    json_str = html.escape(json.dumps(d["diagnostics_payload"], indent=2))

    page = HTML_TEMPLATE
    page = page.replace('<tbody id="trace-body"></tbody>', f'<tbody id="trace-body">{"".join(rows_html)}</tbody>')
    page = page.replace('<div class="sla-grid" id="sla-grid"></div>', f'<div class="sla-grid" id="sla-grid">{"".join(sla_html)}</div>')
    page = page.replace('Loading simulation...', status_html)
    page = page.replace('<pre id="sim-json">{}</pre>', f'<pre id="sim-json">{json_str}</pre>')
    # Highlight the active scenario button
    page = page.replace('class="btn active" id="btn-unit_flip"', 'class="btn" id="btn-unit_flip"')
    page = page.replace(f'class="btn" id="btn-{scenario}"', f'class="btn active" id="btn-{scenario}"')
    # Remove init() auto-call so SSR stays pristine unless user clicks a button
    page = page.replace("init();\n<\/script>", "// Interactive buttons call runSim() live\n<\/script>")
    return page


@app.get("/api/snapshot")
def snapshot():
    return JSONResponse(SNAPSHOT)


@app.get("/api/simulate/{scenario}")
def simulate(scenario: str):
    return JSONResponse(_run_sim(scenario))
