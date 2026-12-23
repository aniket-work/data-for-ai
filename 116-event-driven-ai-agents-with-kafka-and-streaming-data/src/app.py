"""Local FastAPI Event-Driven Agent Monitor Workbench (Port 8618) for Lesson 116."""
from __future__ import annotations

import html
import json
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
import uvicorn

ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = ROOT / "data" / "benchmark_results.json"

app = FastAPI(title="Anchorpoint Commerce — Event-Driven Agent Monitor")


def load_data() -> dict:
    return json.loads(DATA_PATH.read_text(encoding="utf-8"))


@app.get("/api/summary")
def api_summary() -> dict:
    return load_data()


def render_page(view: str = "monitor") -> str:
    data = load_data()
    e1 = data["exp1"]
    e2 = data["exp2_crash_recovery"]
    e3 = data["exp3_performance"]
    sf = e1["stateful_windowed"]

    part_rows = []
    for p in data["partitions"]:
        lag_cls = "badge-ok" if p["lag"] == 0 else "badge-warn"
        part_rows.append(
            f"<tr><td class='mono'>{html.escape(p['topic'])}</td>"
            f"<td class='mono'>P{p['partition']}</td>"
            f"<td class='mono'>{p['messages']:,}</td>"
            f"<td class='mono'>{p['high_watermark']:,}</td>"
            f"<td class='mono'>{p['committed_offset']:,}</td>"
            f"<td><span class='badge {lag_cls}'>lag {p['lag']}</span></td></tr>"
        )

    feed_rows = []
    # Show a rich mix of triggered incidents, suppressed noise, duplicates, and DLQ
    triggers = [g for g in data["gate_feed"] if g["status"] == "TRIGGERED_INCIDENT"][:6]
    others = [g for g in data["gate_feed"] if g["status"] != "TRIGGERED_INCIDENT"][:8]
    mixed = sorted(triggers + others, key=lambda x: x["event_ts"])[:12]
    status_cls = {
        "TRIGGERED_INCIDENT": "badge-trig",
        "SUPPRESSED_NOISE": "badge-noise",
        "SUPPRESSED_DUPLICATE": "badge-dup",
        "SUPPRESSED_COOLDOWN": "badge-dup",
        "DLQ_ISOLATED": "badge-dlq",
    }
    for g in mixed:
        st = g["status"]
        cls = status_cls.get(st, "badge-noise")
        feed_rows.append(
            f"<tr><td class='mono'>{html.escape(g['topic'])}:P{g['partition']}@{g['offset']}</td>"
            f"<td class='mono'>{html.escape(g['entity_key'])}</td>"
            f"<td><span class='badge {cls}'>{html.escape(st)}</span></td>"
            f"<td class='muted'>{html.escape(str(g.get('reason', '')))}</td></tr>"
        )

    memo_cards = []
    for m in data["memos"][:4]:
        sev_cls = "badge-dlq" if m["severity"] == "P1" else "badge-warn"
        topics_str = ", ".join(m["correlated_topics"])
        ev_str = ", ".join(m["evidence_event_ids"][:4])
        memo_cards.append(
            f"<div class='memo-card'>"
            f"<div class='memo-head'><span class='mono cyan'>{html.escape(m['memo_id'])} · {html.escape(m['incident_key'])}</span>"
            f"<span class='badge {sev_cls}'>{html.escape(m['severity'])} · {m['mttd_event_sec']:.1f}s MTTD · {m['wall_latency_ms']:.2f}ms</span></div>"
            f"<div class='memo-cause'>{html.escape(m['root_cause_hypothesis'])}</div>"
            f"<div class='memo-meta'><b>Correlated Topics:</b> {html.escape(topics_str)} &nbsp;|&nbsp; <b>Evidence:</b> <span class='mono'>{html.escape(ev_str)}</span></div>"
            f"<div class='memo-act'><b>Recommended Runbook:</b> {html.escape(m['recommended_action'])}</div>"
            f"</div>"
        )

    dlq_rows = []
    for r in data["dlq_records"][:10]:
        dlq_rows.append(
            f"<tr><td class='mono'>dlq@{r['dlq_offset']}</td>"
            f"<td class='mono'>{html.escape(r['source_topic'])}:P{r['source_partition']}@{r['source_offset']}</td>"
            f"<td><span class='badge badge-dlq'>{html.escape(r['error_reason'])}</span></td>"
            f"<td class='mono muted'>{html.escape(r['raw_excerpt'][:72])}</td></tr>"
        )

    if view == "dlq":
        main_section = f"""
        <div class="grid-2">
          <div class="panel">
            <h2>Autonomous Investigation Memos (18 / 18 Clean Triggers)</h2>
            {''.join(memo_cards)}
          </div>
          <div class="panel">
            <h2>Dead-Letter Queue Inspector (events.dlq — {e2['dlq_poison_pills_isolated']}/40 Isolated)</h2>
            <table>
              <thead><tr><th>DLQ Offset</th><th>Source Partition</th><th>Schema Error</th><th>Raw Payload Excerpt</th></tr></thead>
              <tbody>{''.join(dlq_rows)}</tbody>
            </table>
          </div>
        </div>
        """
    else:
        main_section = f"""
        <div class="grid-2">
          <div class="panel">
            <h2>Topic Partition Offset Tracker (SQLite Kafka Log)</h2>
            <table>
              <thead><tr><th>Topic</th><th>Part</th><th>Messages</th><th>Watermark</th><th>Committed</th><th>Status</th></tr></thead>
              <tbody>{''.join(part_rows)}</tbody>
            </table>
          </div>
          <div class="panel">
            <h2>Sliding-Window Gate Feed (Noise vs. Triggered Incidents)</h2>
            <table>
              <thead><tr><th>Topic / Offset</th><th>Entity Key</th><th>Gate Decision</th><th>Reason</th></tr></thead>
              <tbody>{''.join(feed_rows)}</tbody>
            </table>
          </div>
        </div>
        """

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>Anchorpoint Commerce — Event-Driven Agent Monitor</title>
<style>
  body {{ margin:0; padding:22px 28px; background:#0B1120; color:#F8FAFC; font-family:'DejaVu Sans',system-ui,sans-serif; }}
  .topbar {{ display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid #24334D; padding-bottom:14px; margin-bottom:18px; }}
  .brand {{ font-size:24px; font-weight:800; color:#F8FAFC; }}
  .brand span {{ color:#38BDF8; }}
  .tabs a {{ text-decoration:none; color:#94A3B8; padding:8px 16px; border-radius:8px; margin-left:8px; font-weight:700; font-size:13px; border:1px solid #24334D; }}
  .tabs a.active {{ background:#11263F; color:#38BDF8; border-color:#38BDF8; }}
  .kpis {{ display:grid; grid-template-columns:repeat(5, 1fr); gap:14px; margin-bottom:18px; }}
  .kpi {{ background:#111A2E; border:1px solid #24334D; border-radius:12px; padding:14px 16px; }}
  .kpi .lbl {{ font-size:11px; text-transform:uppercase; color:#94A3B8; letter-spacing:0.6px; }}
  .kpi .val {{ font-size:24px; font-weight:800; margin-top:4px; }}
  .cyan {{ color:#38BDF8; }} .emerald {{ color:#10B981; }} .amber {{ color:#F59E0B; }} .rose {{ color:#F43F5E; }} .muted {{ color:#94A3B8; }}
  .grid-2 {{ display:grid; grid-template-columns:1fr 1.15fr; gap:18px; }}
  .panel {{ background:#111A2E; border:1px solid #24334D; border-radius:12px; padding:16px 18px; }}
  .panel h2 {{ margin:0 0 12px 0; font-size:16px; color:#38BDF8; }}
  table {{ width:100%; border-collapse:collapse; font-size:12.5px; }}
  th {{ text-align:left; color:#94A3B8; border-bottom:1px solid #24334D; padding:7px 6px; font-weight:700; }}
  td {{ border-bottom:1px solid #1B2842; padding:7px 6px; }}
  .mono {{ font-family:'DejaVu Sans Mono',monospace; font-size:11.8px; }}
  .badge {{ display:inline-block; padding:3px 8px; border-radius:6px; font-weight:700; font-size:11px; }}
  .badge-ok {{ background:#0B3328; color:#10B981; border:1px solid #10B981; }}
  .badge-trig {{ background:#0B3328; color:#10B981; border:1px solid #10B981; }}
  .badge-noise {{ background:#1E293B; color:#94A3B8; border:1px solid #475569; }}
  .badge-dup {{ background:#33260A; color:#F59E0B; border:1px solid #F59E0B; }}
  .badge-dlq {{ background:#3B1220; color:#F43F5E; border:1px solid #F43F5E; }}
  .badge-warn {{ background:#33260A; color:#F59E0B; border:1px solid #F59E0B; }}
  .memo-card {{ background:#0E182C; border:1px solid #24334D; border-radius:10px; padding:11px 13px; margin-bottom:10px; }}
  .memo-head {{ display:flex; justify-content:space-between; align-items:center; margin-bottom:5px; }}
  .memo-cause {{ font-size:14.5px; font-weight:700; color:#F8FAFC; margin-bottom:4px; }}
  .memo-meta {{ font-size:11.8px; color:#94A3B8; margin-bottom:4px; }}
  .memo-act {{ font-size:12px; color:#10B981; }}
</style></head>
<body>
  <div class="topbar">
    <div class="brand">Anchorpoint Commerce · <span>Event-Driven AI Agent Monitor</span></div>
    <div class="tabs">
      <a href="/" class="{'active' if view == 'monitor' else ''}">Partitions &amp; Sliding-Window Gate</a>
      <a href="/dlq" class="{'active' if view == 'dlq' else ''}">Investigation Memos &amp; DLQ Inspector</a>
    </div>
  </div>
  <div class="kpis">
    <div class="kpi"><div class="lbl">Events Replayed</div><div class="val cyan">{data['workload']['total_events']:,}</div></div>
    <div class="kpi"><div class="lbl">Incident Recall</div><div class="val emerald">{sf['true_incidents_detected']}/18 ({sf['recall_pct']:.0f}%)</div></div>
    <div class="kpi"><div class="lbl">Noise + Dup Suppressed</div><div class="val emerald">{sf['suppressed_noise'] + sf['suppressed_duplicates_and_cooldown']} (0 Wasted)</div></div>
    <div class="kpi"><div class="lbl">Trigger-to-Memo p95</div><div class="val amber">{e3['p95_trigger_to_memo_ms']:.2f} ms</div></div>
    <div class="kpi"><div class="lbl">DLQ Poison Pills</div><div class="val rose">{e2['dlq_poison_pills_isolated']}/40 Isolated</div></div>
  </div>
  {main_section}
</body></html>"""


@app.get("/", response_class=HTMLResponse)
def home() -> str:
    return render_page("monitor")


@app.get("/dlq", response_class=HTMLResponse)
def dlq_view() -> str:
    return render_page("dlq")


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8618, log_level="warning")
