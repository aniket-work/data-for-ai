"""FastAPI Real-Time LTAP Console on http://127.0.0.1:8566."""
from __future__ import annotations
import json
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
import uvicorn

ROOT = Path(__file__).resolve().parent.parent
REPORTS = ROOT / "reports"
app = FastAPI(title="Mariner Harbor Energy — LTAP Real-Time Lakehouse Console")


def load_summary() -> dict:
    return json.loads((REPORTS / "summary.json").read_text(encoding="utf-8"))


@app.get("/api/summary")
def api_summary() -> dict:
    return load_summary()


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    s = load_summary()
    tc = s["two_copy_etl"]
    lt = s["ltap_unified"]
    d = s["deltas"]
    reg_rows = "".join(
        f"<tr><td><b>{r['region']}</b></td><td>{r['substations']}</td>"
        f"<td class='cyan'>{r['total_available_mwh']:.1f} MWh</td>"
        f"<td>{r['total_reserved_mwh']:.1f} MWh</td>"
        f"<td>{r['avg_load_mw']:.1f} MW</td>"
        f"<td class='orange'>{r['peak_temp_c']:.1f} °C</td></tr>"
        for r in lt["regional_olap_summary"]
    )
    saved_str = f"${d['tariff_penalty_saved_usd']:,.0f}"
    pen_str = f"${tc['tariff_penalty_usd']:,.2f}"
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<title>Mariner Harbor Energy — LTAP Real-Time Lakehouse Console</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ background: #0B1120; color: #F1F5F9; font-family: Inter, system-ui, sans-serif; padding: 28px 36px; }}
  .top {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #1E293B; padding-bottom: 18px; margin-bottom: 24px; }}
  .brand {{ font-size: 26px; font-weight: 800; letter-spacing: -0.02em; }}
  .brand span {{ color: #00D4FF; }}
  .pill {{ background: #111C33; border: 1px solid #00D4FF; color: #00D4FF; padding: 6px 14px; border-radius: 999px; font-size: 13px; font-weight: 700; }}
  .grid4 {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px; margin-bottom: 22px; }}
  .card {{ background: #111827; border: 1px solid #1E293B; border-radius: 14px; padding: 18px 20px; }}
  .card.hi-cyan {{ border-color: #00D4FF; }}
  .card.hi-orange {{ border-color: #FF6B2B; }}
  .label {{ color: #94A3B8; font-size: 12px; text-transform: uppercase; letter-spacing: 0.06em; margin-bottom: 8px; }}
  .val {{ font-size: 32px; font-weight: 800; }}
  .sub {{ color: #CBD5E1; font-size: 13px; margin-top: 6px; }}
  .cyan {{ color: #00D4FF; }}
  .orange {{ color: #FF6B2B; }}
  .green {{ color: #34D399; }}
  .red {{ color: #F87171; }}
  .grid2 {{ display: grid; grid-template-columns: 1.15fr 1fr; gap: 18px; }}
  h2 {{ font-size: 16px; font-weight: 700; margin-bottom: 12px; color: #E2E8F0; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13.5px; }}
  th {{ text-align: left; color: #94A3B8; font-weight: 600; border-bottom: 1px solid #1E293B; padding: 9px 10px; }}
  td {{ padding: 10px; border-bottom: 1px solid #1E293B; color: #E2E8F0; }}
  .badge-ok {{ background: rgba(52,211,153,0.14); color: #34D399; padding: 3px 9px; border-radius: 6px; font-weight: 700; font-size: 12px; }}
  .badge-bad {{ background: rgba(248,113,113,0.14); color: #F87171; padding: 3px 9px; border-radius: 6px; font-weight: 700; font-size: 12px; }}
</style></head><body>
  <div class="top">
    <div class="brand">Mariner Harbor Energy · <span>Unified LTAP Console</span></div>
    <div class="pill">Delta Lake v{lt['delta_commit']['substations_delta_version']} · Single Copy · 0 ms ETL Lag</div>
  </div>
  <div class="grid4">
    <div class="card hi-cyan">
      <div class="label">Point-Lookup Latency (600 concurrent)</div>
      <div class="val cyan">{lt['point_lookup_p50_ms']:.3f} ms <span style="font-size:16px;color:#94A3B8">p50</span></div>
      <div class="sub">p95: {lt['point_lookup_p95_ms']:.3f} ms · p99: {lt['point_lookup_p99_ms']:.3f} ms</div>
    </div>
    <div class="card hi-cyan">
      <div class="label">DuckDB OLAP on Same Copy</div>
      <div class="val cyan">{lt['olap_p50_ms']:.1f} ms <span style="font-size:16px;color:#94A3B8">p50</span></div>
      <div class="sub">24,000 telemetry rows joined live · 0 ETL copies</div>
    </div>
    <div class="card hi-orange">
      <div class="label">Tariff Penalty Prevented</div>
      <div class="val orange">{saved_str}</div>
      <div class="sub">{tc['double_bookings']} double-bookings → 0 on SUB-HARBOR-04</div>
    </div>
    <div class="card">
      <div class="label">Single-Point Governance</div>
      <div class="val green">0 Drift</div>
      <div class="sub">{lt['governance_audit_events']} audited reads · 0 unmasked PII leaks</div>
    </div>
  </div>
  <div class="grid2">
    <div class="card">
      <h2>Two-Copy ETL vs Unified LTAP Scorecard (120 Concurrent Agent Orders)</h2>
      <table>
        <thead><tr><th>Metric</th><th>Two-Copy ETL</th><th>Unified LTAP</th></tr></thead>
        <tbody>
          <tr><td>Data Copies on Storage</td><td><span class="badge-bad">2 copies + cache</span></td><td><span class="badge-ok">1 Delta copy</span></td></tr>
          <tr><td>Data Freshness Lag</td><td class="red">{tc['etl_batch_lag_minutes']} min batch lag</td><td class="green">0 ms (live ACID)</td></tr>
          <tr><td>Double-Bookings</td><td class="red">{tc['double_bookings']} over-books</td><td class="green">0 over-books</td></tr>
          <tr><td>SUB-HARBOR-04 Headroom</td><td class="red">{tc['true_oltp_harbor04_mwh']} MWh (depleted!)</td><td class="green">{lt['harbor04_final_mwh']} MWh (protected)</td></tr>
          <tr><td>Peak-Tariff Penalty</td><td class="red">{pen_str}</td><td class="green">$0.00</td></tr>
          <tr><td>Governance Drift Leaks</td><td class="red">{tc['governance_drift_unmasked_reads']} unmasked reads</td><td class="green">0 unmasked reads</td></tr>
        </tbody>
      </table>
    </div>
    <div class="card">
      <h2>Live DuckDB OLAP Rollup (Same Delta Lake Copy, Zero ETL)</h2>
      <table>
        <thead><tr><th>Region</th><th>Subs</th><th>Avail</th><th>Resv</th><th>Avg Load</th><th>Peak °C</th></tr></thead>
        <tbody>{reg_rows}</tbody>
      </table>
    </div>
  </div>
</body></html>"""


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8566, log_level="warning")
