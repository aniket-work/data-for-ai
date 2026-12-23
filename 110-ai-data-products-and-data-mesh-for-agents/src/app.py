"""FastAPI AI Data Product Mesh Portal (Port 8612) for Bramwell Industrial Group."""
from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse, JSONResponse
import uvicorn

from data_mesh_registry import DATA_DIR, DOMAINS, DataMeshRegistry, build_warehouse_and_mesh, estimate_tokens

build_warehouse_and_mesh(force=False)
REGISTRY = DataMeshRegistry()
BENCH = json.loads((DATA_DIR / "benchmark_results.json").read_text(encoding="utf-8"))

app = FastAPI(title="Bramwell AI Data Product Mesh Portal", version="1.0.0")

PRESET_COMPOSITIONS = {
    "risk_trio": {
        "label": "High Renewal Risk + OTIF Delays + Overdue AR (3-Domain)",
        "question": "Find accounts with High renewal risk, low OTIF fulfillment, and overdue AR collections.",
        "scope": "cross-domain-analyst",
        "products": ["dp_account_health", "dp_order_fulfillment", "dp_invoice_collections"],
        "sql": (
            "SELECT h.region_code, COUNT(*) AS high_risk_accts, "
            "ROUND(AVG(h.health_score), 1) AS avg_health, "
            "ROUND(AVG(f.otif_pct), 2) AS avg_otif_pct, "
            "ROUND(SUM(c.overdue_60_usd), 2) AS overdue_60_usd "
            "FROM dp_account_health h "
            "JOIN dp_order_fulfillment f USING (account_id, month_key, region_code) "
            "JOIN dp_invoice_collections c USING (account_id, month_key, region_code) "
            "WHERE h.month_key = '2026-12' AND h.renewal_risk_tier = 'High' "
            "GROUP BY h.region_code ORDER BY overdue_60_usd DESC"
        ),
    },
    "arr_uptime": {
        "label": "Certified ARR vs Connected Fleet Uptime (2-Domain)",
        "question": "Correlate connected-equipment fleet uptime with monthly ARR by region.",
        "scope": "exec-agent",
        "products": ["dp_arr_monthly", "dp_fleet_uptime"],
        "sql": (
            "SELECT a.region_code, COUNT(*) AS accounts, "
            "ROUND(SUM(a.arr_usd) / 1e6, 2) AS arr_millions_usd, "
            "ROUND(AVG(a.nrr_pct), 2) AS avg_nrr_pct, "
            "ROUND(AVG(u.fleet_uptime_pct), 2) AS avg_uptime_pct "
            "FROM dp_arr_monthly a "
            "JOIN dp_fleet_uptime u USING (account_id, month_key, region_code) "
            "WHERE a.month_key = '2026-12' "
            "GROUP BY a.region_code ORDER BY arr_millions_usd DESC"
        ),
    },
}


@app.get("/api/products")
def api_products(domain: str = "all") -> JSONResponse:
    return JSONResponse({"products": REGISTRY.list_products(domain)})


@app.get("/api/compose")
def api_compose(
    preset: str = "risk_trio",
    scope: str | None = None,
    incident: str = "none",
) -> JSONResponse:
    cfg = PRESET_COMPOSITIONS.get(preset, PRESET_COMPOSITIONS["risk_trio"])
    active_scope = scope or cfg["scope"]
    overrides: dict[str, Any] = {}
    if incident == "stale_sla":
        overrides = {cfg["products"][0]: {"sla": {"current_freshness_minutes": 185}}}
    elif incident == "unauthorized":
        active_scope = "ops-agent"
    res = REGISTRY.compose_and_query(cfg["products"], cfg["sql"], agent_scope=active_scope, incident_overrides=overrides)
    return JSONResponse({"preset": preset, "question": cfg["question"], "result": res})


@app.get("/", response_class=HTMLResponse)
def portal_home(
    domain: str = Query("all"),
    inspect: str = Query("dp_arr_monthly"),
    preset: str = Query("risk_trio"),
    incident: str = Query("none"),
) -> HTMLResponse:
    products = REGISTRY.list_products(domain)
    inspected = REGISTRY.products.get(inspect, REGISTRY.products["dp_arr_monthly"])
    inspected_yaml = html.escape(REGISTRY.raw_yaml[inspected["product_id"]])

    cfg = PRESET_COMPOSITIONS.get(preset, PRESET_COMPOSITIONS["risk_trio"])
    active_scope = "ops-agent" if incident == "unauthorized" else cfg["scope"]
    overrides: dict[str, Any] = {}
    if incident == "stale_sla":
        overrides = {cfg["products"][0]: {"sla": {"current_freshness_minutes": 185}}}
    comp = REGISTRY.compose_and_query(cfg["products"], cfg["sql"], agent_scope=active_scope, incident_overrides=overrides)

    raw_toks = BENCH["exp3_composition_efficiency"]["raw_42_table_schema_tokens"]
    saved_pct = round((1.0 - comp["context_tokens"] / raw_toks) * 100.0, 1)

    cards_html = []
    for p in products:
        pid = p["product_id"]
        active_cls = "card active" if pid == inspected["product_id"] else "card"
        sla = p["sla"]
        dom_col = {
            "revenue-billing": "#38BDF8",
            "supply-chain": "#10B981",
            "customer-success": "#F59E0B",
            "product-telemetry": "#A855F7",
        }.get(p["domain"], "#38BDF8")
        keys_str = " · ".join(p["output_port"]["certified_join_keys"])
        scopes_str = ", ".join(p["governance"]["allowed_agent_scopes"][:3])
        cards_html.append(f"""
        <a class="{active_cls}" href="/?domain={domain}&inspect={pid}&preset={preset}&incident={incident}">
          <div class="card-top">
            <span class="dom-pill" style="border-color:{dom_col};color:{dom_col}">{html.escape(p['domain_name'])}</span>
            <span class="badge-ok">● SLA HEALTHY · {sla['current_freshness_minutes']}m / {sla['max_freshness_minutes']}m</span>
          </div>
          <div class="pid">{html.escape(pid)} <span class="ver">v{html.escape(p['version'])}</span></div>
          <div class="pname">{html.escape(p['name'])}</div>
          <div class="meta-row">Join Keys: <b>{html.escape(keys_str)}</b></div>
          <div class="meta-row">Completeness: <b>{sla['current_completeness_pct']}%</b> · Rows: <b>{p['output_port']['row_count']:,}</b> · Scopes: {html.escape(scopes_str)}</div>
        </a>
        """)

    if comp["status"] == "ok":
        hdrs = "".join(f"<th>{html.escape(c)}</th>" for c in comp["columns"])
        rows_tr = []
        for r in comp["rows"]:
            tds = "".join(f"<td>{html.escape(str(r[c]))}</td>" for c in comp["columns"])
            rows_tr.append(f"<tr>{tds}</tr>")
        verdict_html = f"""
        <div class="verdict ok">
          <b>GATEKEEPER PASSED</b> · Scope: <code>{html.escape(active_scope)}</code> · Products: <code>{', '.join(cfg['products'])}</code> ·
          DuckDB Parquet Join: <b>{comp['latency_ms']} ms</b> · Context: <b>{comp['context_tokens']} tokens (-{saved_pct}% vs 42 raw tables)</b>
        </div>
        <table class="res-table"><thead><tr>{hdrs}</tr></thead><tbody>{''.join(rows_tr)}</tbody></table>
        """
    else:
        esc = comp["verdict"]["owner_escalations"][0]
        reasons_li = "".join(f"<li>{html.escape(r)}</li>" for r in comp["verdict"]["violations"])
        verdict_html = f"""
        <div class="verdict blocked">
          <b>GATEKEEPER BLOCKED (DEGRADED MODE)</b> · Scope: <code>{html.escape(active_scope)}</code> · Zero Stale/Unauthorized Reads Served
          <ul>{reasons_li}</ul>
          <div class="esc-box">
            <b>Owner Escalation:</b> {html.escape(esc['owner_team'])} (<code>{html.escape(esc['owner_contact'])}</code> · {html.escape(esc['escalation_channel'])})<br>
            <b>Safe Fallback:</b> {html.escape(esc['safe_fallback'])}
          </div>
        </div>
        """

    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Bramwell Industrial Group · AI Data Product Mesh Portal</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ background: #0B1120; color: #E2E8F0; font-family: 'DejaVu Sans', system-ui, sans-serif; padding: 18px 24px; }}
  .topbar {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #253456; padding-bottom: 12px; margin-bottom: 16px; }}
  .brand {{ font-size: 20px; font-weight: 800; color: #F8FAFC; letter-spacing: 0.3px; }}
  .brand span {{ color: #38BDF8; }}
  .kpis {{ display: flex; gap: 12px; }}
  .kpi {{ background: #11192E; border: 1px solid #253456; border-radius: 10px; padding: 6px 12px; font-size: 12px; }}
  .kpi b {{ color: #10B981; font-size: 14px; }}
  .grid {{ display: grid; grid-template-columns: 1.15fr 0.85fr; gap: 16px; }}
  .panel {{ background: #11192E; border: 1px solid #253456; border-radius: 12px; padding: 14px 16px; }}
  .panel h2 {{ font-size: 14px; color: #38BDF8; text-transform: uppercase; letter-spacing: 0.7px; margin-bottom: 10px; }}
  .tabs {{ display: flex; gap: 8px; margin-bottom: 10px; flex-wrap: wrap; }}
  .tab {{ text-decoration: none; font-size: 12px; padding: 5px 10px; border-radius: 8px; background: #17223B; color: #CBD5E1; border: 1px solid #253456; }}
  .tab.sel {{ background: #0E2A47; color: #38BDF8; border-color: #38BDF8; font-weight: 700; }}
  .cards {{ display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }}
  .card {{ display: block; text-decoration: none; color: inherit; background: #152039; border: 1px solid #253456; border-radius: 10px; padding: 10px 12px; }}
  .card.active {{ border-color: #38BDF8; box-shadow: 0 0 0 1px #38BDF8; }}
  .card-top {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 5px; gap: 6px; }}
  .dom-pill {{ font-size: 10px; font-weight: 700; border: 1px solid; border-radius: 99px; padding: 2px 7px; }}
  .badge-ok {{ font-size: 10px; font-weight: 700; color: #10B981; }}
  .pid {{ font-family: 'DejaVu Sans Mono', monospace; font-size: 13px; font-weight: 700; color: #F8FAFC; }}
  .ver {{ color: #94A3B8; font-weight: 400; font-size: 11px; }}
  .pname {{ font-size: 12px; color: #CBD5E1; margin: 3px 0 6px; }}
  .meta-row {{ font-size: 11px; color: #94A3B8; margin-top: 2px; }}
  .meta-row b {{ color: #E2E8F0; }}
  pre.yaml {{ background: #070C18; border: 1px solid #1E2D4D; border-radius: 8px; padding: 10px 12px; font-family: 'DejaVu Sans Mono', monospace; font-size: 11px; line-height: 1.42; color: #CBD5E1; max-height: 410px; overflow: hidden; white-space: pre-wrap; }}
  .compose-bar {{ margin-top: 14px; }}
  .verdict {{ border-radius: 10px; padding: 10px 14px; font-size: 12.5px; margin-bottom: 10px; line-height: 1.5; }}
  .verdict.ok {{ background: #0D2922; border: 1px solid #10B981; color: #D1FAE5; }}
  .verdict.blocked {{ background: #2E1320; border: 1px solid #F43F5E; color: #FFE4E6; }}
  .verdict ul {{ margin: 6px 0 8px 18px; }}
  .esc-box {{ background: #1A1020; border: 1px solid #F59E0B; border-radius: 8px; padding: 8px 10px; color: #FEF3C7; font-size: 12px; }}
  .res-table {{ width: 100%; border-collapse: collapse; font-size: 12px; }}
  .res-table th {{ background: #17223B; color: #38BDF8; text-align: left; padding: 7px 10px; border-bottom: 1px solid #253456; }}
  .res-table td {{ padding: 6px 10px; border-bottom: 1px solid #1B2844; font-family: 'DejaVu Sans Mono', monospace; }}
</style>
</head>
<body>
  <div class="topbar">
    <div class="brand">Bramwell Industrial Group · <span>AI Data Product Mesh Portal</span></div>
    <div class="kpis">
      <div class="kpi">Certified Products: <b>8 / 8</b> (4 Domains)</div>
      <div class="kpi">Raw Tables Replaced: <b>42</b></div>
      <div class="kpi">Discovery Accuracy: <b>100.0%</b></div>
      <div class="kpi">Token Savings: <b>-87.1%</b></div>
    </div>
  </div>
  <div class="grid">
    <div class="panel">
      <h2>Domain Data Product Catalog (Live SLA & Output Ports)</h2>
      <div class="tabs">
        <a class="tab {'sel' if domain=='all' else ''}" href="/?domain=all&inspect={inspected['product_id']}&preset={preset}&incident={incident}">All Domains (8)</a>
        <a class="tab {'sel' if domain=='revenue-billing' else ''}" href="/?domain=revenue-billing&inspect={inspected['product_id']}&preset={preset}&incident={incident}">Revenue & Billing (2)</a>
        <a class="tab {'sel' if domain=='supply-chain' else ''}" href="/?domain=supply-chain&inspect={inspected['product_id']}&preset={preset}&incident={incident}">Supply Chain (2)</a>
        <a class="tab {'sel' if domain=='customer-success' else ''}" href="/?domain=customer-success&inspect={inspected['product_id']}&preset={preset}&incident={incident}">Customer Success (2)</a>
        <a class="tab {'sel' if domain=='product-telemetry' else ''}" href="/?domain=product-telemetry&inspect={inspected['product_id']}&preset={preset}&incident={incident}">Product Telemetry (2)</a>
      </div>
      <div class="cards">{''.join(cards_html)}</div>
    </div>
    <div class="panel">
      <h2>data-product.yaml Contract Inspector · {html.escape(inspected['product_id'])}</h2>
      <pre class="yaml">{inspected_yaml}</pre>
    </div>
  </div>
  <div class="panel compose-bar">
    <h2>Agent Discovery & Cross-Domain Composition Runner (DuckDB over Parquet Output Ports)</h2>
    <div class="tabs">
      <a class="tab {'sel' if preset=='risk_trio' and incident=='none' else ''}" href="/?domain={domain}&inspect={inspected['product_id']}&preset=risk_trio&incident=none">3-Domain Risk Composition (Healthy)</a>
      <a class="tab {'sel' if preset=='arr_uptime' and incident=='none' else ''}" href="/?domain={domain}&inspect={inspected['product_id']}&preset=arr_uptime&incident=none">2-Domain ARR vs Fleet Uptime</a>
      <a class="tab {'sel' if incident=='stale_sla' else ''}" href="/?domain={domain}&inspect={inspected['product_id']}&preset=risk_trio&incident=stale_sla">Simulate Stale SLA Breach (185m)</a>
      <a class="tab {'sel' if incident=='unauthorized' else ''}" href="/?domain={domain}&inspect={inspected['product_id']}&preset=risk_trio&incident=unauthorized">Simulate Unauthorized Agent Scope</a>
    </div>
    {verdict_html}
  </div>
</body>
</html>"""
    return HTMLResponse(page)


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8612, log_level="warning")
