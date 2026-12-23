"""VeloGrid Streaming Agent Context Workbench — FastAPI interactive UI on port 8590."""
from __future__ import annotations

import html
import json
from pathlib import Path
from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse

BASE = Path(__file__).resolve().parent.parent
BENCH = json.loads((BASE / "data/benchmark_results.json").read_text(encoding="utf-8"))
DS = json.loads((BASE / "data/velogrid_stream_dataset.json").read_text(encoding="utf-8"))
RW_SQL = (BASE / "reference/risingwave_v26_streaming_rag.sql").read_text(encoding="utf-8")
FLINK_PY = (BASE / "reference/flink_agents_dispatch.py").read_text(encoding="utf-8")

app = FastAPI(title="VeloGrid Streaming Agent Context Workbench")


def _esc(s: str) -> str:
    return html.escape(str(s))


@app.get("/", response_class=HTMLResponse)
def index(tab: str = Query("stream")):
    s1 = BENCH["exp1"]["summary"]
    e2 = BENCH["exp2"]
    e3 = BENCH["exp3"]["scaling"]

    # Build latest materialized hub state (MV_HUB_LIVE_HEALTH)
    latest_hub: dict[str, dict] = {}
    for ev in DS["telemetry_events"]:
        latest_hub[ev["hub_id"]] = ev

    hub_rows = ""
    for hub, ev in sorted(latest_hub.items()):
        st = ev["dock_status"]
        badge_cls = "b-rose" if st == "OFFLINE" else ("b-amber" if st == "CONGESTED" else "b-em")
        hub_rows += f"""
        <tr>
          <td><strong>{_esc(hub)}</strong></td>
          <td>{_esc(ev['dock_id'])}</td>
          <td><span class="badge {badge_cls}">{_esc(st)}</span></td>
          <td>{ev['inverter_volts']:.1f} V</td>
          <td>{ev['queue_depth']} vans</td>
          <td>{_esc(ev['signal_type'])}</td>
          <td><span class="mono cyan">0.18s lag</span></td>
        </tr>"""

    recent_events = DS["incident_notes"][-8:][::-1]
    stream_cards = ""
    for n in recent_events:
        sev = n["severity"]
        scol = "b-rose" if sev == "CRITICAL" else ("b-amber" if sev == "HIGH" else "b-em")
        stream_cards += f"""
        <div class="ev-row">
          <div class="ev-meta">
            <span class="badge {scol}">{_esc(sev)}</span>
            <span class="mono cyan">{_esc(n['note_id'])}</span>
            <span class="hub-pill">{_esc(n['hub_id'])} · {_esc(n['dock_id'])}</span>
            <span class="muted">topic: ops.incident_notes</span>
          </div>
          <div class="ev-text">{_esc(n['note_text'])}</div>
        </div>"""

    comp_rows = ""
    for c in BENCH["exp1"]["sample_comparisons"][:6]:
        db = c["daily_batch"]
        hb = c["hourly_microbatch"]
        rt = c["realtime_streaming"]
        def pill(ok, act, lag):
            cls = "b-em" if ok else "b-rose"
            lbl = "OK" if ok else "STALE"
            lag_s = f"{lag:.2f}s" if lag < 10 else f"{int(lag):,}s"
            return f'<div><span class="badge {cls}">{lbl}</span> <span class="mono">{_esc(act)}</span><div class="sub-lag">lag: {lag_s}</div></div>'
        comp_rows += f"""
        <tr>
          <td><strong>{_esc(c['task_id'])}</strong><div class="muted">{_esc(c['hub_id'])}</div></td>
          <td class="q-cell">{_esc(c['query'])}</td>
          <td>{pill(db['correct'], db['predicted_action'], db['lag_sec'])}</td>
          <td>{pill(hb['correct'], hb['predicted_action'], hb['lag_sec'])}</td>
          <td>{pill(rt['correct'], rt['predicted_action'], rt['lag_sec'])}</td>
        </tr>"""

    rag_rows = ""
    for r in e3:
        rag_rows += f"""
        <tr>
          <td><strong>{r['corpus_size']:,} docs</strong></td>
          <td class="mono em">{r['incremental_burst_ms']:.1f} ms ({r['incremental_per_event_ms']:.1f} ms/ev)</td>
          <td class="mono rose">{r['batch_reindex_ms']:,.1f} ms</td>
          <td><span class="badge b-cyan">{r['speedup_x']:.1f}x faster</span></td>
          <td class="mono amber">{r['compute_reduction_pct']:.2f}% saved</td>
        </tr>"""

    tab_stream = f"""
    <div class="grid-4">
      <div class="kpi"><div class="kpi-l">Streaming Accuracy</div><div class="kpi-v em">{s1['realtime_streaming']['accuracy_pct']}%</div><div class="kpi-s">60 / 60 live tasks</div></div>
      <div class="kpi"><div class="kpi-l">Stale-Action Errors</div><div class="kpi-v cyan">{s1['realtime_streaming']['stale_error_rate_pct']}%</div><div class="kpi-s">vs 70.0% Daily Batch</div></div>
      <div class="kpi"><div class="kpi-l">p99 Freshness Lag</div><div class="kpi-v amber">{s1['realtime_streaming']['lag_p99_sec']}s</div><div class="kpi-s">vs 82,260s Daily ETL</div></div>
      <div class="kpi"><div class="kpi-l">5-Min Window F1</div><div class="kpi-v em">{e2['stateful_window']['f1_pct']}%</div><div class="kpi-s">vs 35.7% Stateless</div></div>
    </div>
    <div class="grid-2">
      <div class="panel">
        <div class="p-head"><h3>Incremental Materialized View: <code>mv_hub_live_health</code></h3><span class="badge b-em">LIVE · SUB-SECOND</span></div>
        <table>
          <thead><tr><th>Hub</th><th>Dock</th><th>Live State</th><th>Volts</th><th>Queue</th><th>Last Signal</th><th>Lag</th></tr></thead>
          <tbody>{hub_rows}</tbody>
        </table>
      </div>
      <div class="panel">
        <div class="p-head"><h3>Kafka / Redpanda Live Event Stream (<code>ops.incident_notes</code>)</h3><span class="badge b-cyan">EMBEDDING + HNSW</span></div>
        <div class="stream-list">{stream_cards}</div>
      </div>
    </div>"""

    tab_compare = f"""
    <div class="panel">
      <div class="p-head">
        <h3>Agent Decision Comparator: Daily Batch vs Hourly Micro-Batch vs Real-Time Streaming</h3>
        <span class="badge b-em">Streaming 100% · Hourly 65% · Daily 30%</span>
      </div>
      <table>
        <thead><tr><th>Task</th><th>Live Operational Agent Question</th><th>Daily Batch (24h)</th><th>Hourly Micro-Batch (60m)</th><th>Real-Time Streaming + RAG</th></tr></thead>
        <tbody>{comp_rows}</tbody>
      </table>
    </div>"""

    tab_rag = f"""
    <div class="grid-2">
      <div class="panel">
        <div class="p-head"><h3>Exp 3: Incremental Upsert vs Batch Re-Index (<code>BAAI/bge-small-en-v1.5</code>)</h3><span class="badge b-amber">100% LOCAL CPU</span></div>
        <table>
          <thead><tr><th>Corpus</th><th>Incremental (5-ev)</th><th>Full Batch Re-Index</th><th>Speedup</th><th>Compute Saved</th></tr></thead>
          <tbody>{rag_rows}</tbody>
        </table>
        <div class="p-head" style="margin-top:18px;"><h3>Flink Agents Keyed Stateful Window Pattern</h3><span class="badge b-rose">EXACTLY-ONCE</span></div>
        <pre class="code-box">{_esc(FLINK_PY[:980])}</pre>
      </div>
      <div class="panel">
        <div class="p-head"><h3>RisingWave v2.6+ Streaming SQL + Native HNSW Vector RAG</h3><span class="badge b-cyan">PG-COMPATIBLE</span></div>
        <pre class="code-box">{_esc(RW_SQL[:1680])}</pre>
      </div>
    </div>"""

    body = tab_stream if tab == "stream" else (tab_compare if tab == "compare" else tab_rag)

    def tcls(t):
        return "tab active" if tab == t else "tab"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>VeloGrid Streaming Agent Context Workbench</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ background: #0B1120; color: #F8FAFC; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; padding: 20px 26px; }}
  .topbar {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #1E293B; padding-bottom: 14px; margin-bottom: 18px; }}
  .brand {{ display: flex; align-items: center; gap: 12px; }}
  .dot {{ width: 12px; height: 12px; border-radius: 50%; background: #10B981; box-shadow: 0 0 10px #10B981; }}
  h1 {{ font-size: 20px; font-weight: 700; letter-spacing: -0.01em; }}
  .sub {{ font-size: 12.5px; color: #94A3B8; margin-top: 2px; }}
  .tabs {{ display: flex; gap: 10px; }}
  .tab {{ text-decoration: none; color: #CBD5E1; background: #111A2E; border: 1px solid #1E293B; padding: 8px 16px; border-radius: 8px; font-size: 13px; font-weight: 600; }}
  .tab.active {{ background: #0E2A3A; color: #06B6D4; border-color: #06B6D4; }}
  .grid-4 {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin-bottom: 16px; }}
  .grid-2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }}
  .kpi {{ background: #111A2E; border: 1px solid #1E293B; border-radius: 12px; padding: 14px 16px; }}
  .kpi-l {{ font-size: 12px; color: #94A3B8; text-transform: uppercase; letter-spacing: 0.04em; }}
  .kpi-v {{ font-size: 28px; font-weight: 800; margin: 4px 0 2px; }}
  .kpi-s {{ font-size: 12px; color: #94A3B8; }}
  .panel {{ background: #111A2E; border: 1px solid #1E293B; border-radius: 12px; padding: 16px; }}
  .p-head {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }}
  .p-head h3 {{ font-size: 14.5px; font-weight: 700; color: #F8FAFC; }}
  code {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; color: #06B6D4; font-size: 12.5px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12.5px; }}
  th {{ text-align: left; color: #94A3B8; font-weight: 600; border-bottom: 1px solid #1E293B; padding: 8px 8px; font-size: 11.5px; text-transform: uppercase; }}
  td {{ padding: 9px 8px; border-bottom: 1px solid #18233A; vertical-align: top; color: #E2E8F0; }}
  .q-cell {{ max-width: 310px; line-height: 1.35; }}
  .badge {{ display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 700; }}
  .b-em {{ background: rgba(16,185,129,0.16); color: #10B981; border: 1px solid rgba(16,185,129,0.4); }}
  .b-rose {{ background: rgba(244,63,94,0.16); color: #F43F5E; border: 1px solid rgba(244,63,94,0.4); }}
  .b-amber {{ background: rgba(245,158,11,0.16); color: #F59E0B; border: 1px solid rgba(245,158,11,0.4); }}
  .b-cyan {{ background: rgba(6,182,212,0.16); color: #06B6D4; border: 1px solid rgba(6,182,212,0.4); }}
  .em {{ color: #10B981; }} .rose {{ color: #F43F5E; }} .amber {{ color: #F59E0B; }} .cyan {{ color: #06B6D4; }} .muted {{ color: #94A3B8; font-size: 11.5px; }}
  .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 11.5px; }}
  .sub-lag {{ font-size: 11px; color: #94A3B8; margin-top: 3px; }}
  .stream-list {{ display: flex; flex-direction: column; gap: 8px; }}
  .ev-row {{ background: #0D1628; border: 1px solid #1E293B; border-radius: 8px; padding: 9px 11px; }}
  .ev-meta {{ display: flex; align-items: center; gap: 8px; margin-bottom: 4px; }}
  .hub-pill {{ background: #172542; color: #E2E8F0; font-size: 11px; padding: 2px 7px; border-radius: 6px; font-weight: 600; }}
  .ev-text {{ font-size: 12.2px; color: #CBD5E1; line-height: 1.35; }}
  .code-box {{ background: #090F1D; border: 1px solid #1E293B; border-radius: 8px; padding: 11px; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 11px; line-height: 1.38; color: #CBD5E1; overflow: hidden; white-space: pre-wrap; }}
</style>
</head>
<body>
  <div class="topbar">
    <div class="brand">
      <div class="dot"></div>
      <div>
        <h1>VeloGrid Streaming Agent Context Workbench</h1>
        <div class="sub">Kafka / Redpanda Topics · Flink Agents 5-Min Windows · RisingWave v2.6 Live Vector RAG · Port 8590</div>
      </div>
    </div>
    <div class="tabs">
      <a class="{tcls('stream')}" href="/?tab=stream">1. Live Stream &amp; MV</a>
      <a class="{tcls('compare')}" href="/?tab=compare">2. Batch vs Streaming Agent</a>
      <a class="{tcls('rag')}" href="/?tab=rag">3. Live Vector RAG &amp; SQL</a>
    </div>
  </div>
  {body}
</body>
</html>"""


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8590)
