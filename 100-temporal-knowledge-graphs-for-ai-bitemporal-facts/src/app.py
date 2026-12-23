"""Local Interactive FastAPI Bi-Temporal Knowledge Graph Explorer (Port 8602)."""
from __future__ import annotations
from pathlib import Path
from typing import Any
from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse
from temporal_kg import BiTemporalKG

DB_PATH = Path(__file__).resolve().parent.parent / "data/helios_meridian.db"
app = FastAPI(title="Bi-Temporal Knowledge Graph Explorer — Helios Meridian")
kg = BiTemporalKG(DB_PATH)

@app.get("/api/stats")
def api_stats() -> dict[str, Any]:
    st = kg.stats()
    st["overlapping_active_intervals"] = kg.count_overlapping_active_intervals()
    return st

@app.get("/api/inspect")
def api_inspect(
    entity_id: str = Query("SUP-01"),
    rel_type: str = Query("CERT_STATUS"),
    valid_at: str = Query("2025-06-20"),
    tx_at: str = Query("2025-06-30"),
) -> dict[str, Any]:
    at_tx = kg.query_relation(entity_id, rel_type, valid_at=valid_at, tx_at=tx_at)
    latest = kg.query_relation(entity_id, rel_type, valid_at=valid_at, tx_at="2026-02-01")
    evo = kg.evolution_diff(entity_id, rel_type, "2025-01-01", "2025-12-31", tx_at="2026-02-01")
    two_hop = kg.two_hop_as_of(entity_id, valid_at=valid_at, tx_at=tx_at)
    all_rows = kg.conn.execute(
        "SELECT * FROM edges WHERE src_id = ? AND rel_type = ? ORDER BY edge_id ASC",
        (entity_id, rel_type),
    ).fetchall()
    return {
        "entity_id": entity_id, "rel_type": rel_type, "valid_at": valid_at, "tx_at": tx_at,
        "belief_at_tx": at_tx[0] if at_tx else None,
        "truth_known_today": latest[0] if latest else None,
        "audit_divergence": (at_tx[0]["dst_id"] if at_tx else None) != (latest[0]["dst_id"] if latest else None),
        "evolution": evo, "two_hop": two_hop,
        "raw_audit_log": [dict(r) for r in all_rows],
    }

HTML_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Bi-Temporal Knowledge Graph Explorer · Helios Meridian</title>
<style>
  :root {
    --bg: #090f1d; --panel: #111a2e; --card: #16223b; --border: #253656;
    --text: #f8fafc; --muted: #94a3b8; --cyan: #38bdf8; --emerald: #10b981;
    --amber: #f59e0b; --rose: #f43f5e; --violet: #a78bfa;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; font-family: "DejaVu Sans", system-ui, sans-serif; }
  body { background: var(--bg); color: var(--text); padding: 24px 32px; }
  .header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 18px; border-bottom: 1px solid var(--border); padding-bottom: 14px; }
  .title h1 { font-size: 26px; font-weight: 800; }
  .title p { color: var(--muted); font-size: 13.5px; margin-top: 4px; }
  .pills { display: flex; gap: 10px; }
  .pill { background: var(--card); border: 1px solid var(--border); padding: 7px 14px; border-radius: 999px; font-size: 12.5px; font-weight: 700; }
  .pill.cyan { border-color: var(--cyan); color: var(--cyan); }
  .pill.emerald { border-color: var(--emerald); color: var(--emerald); }
  .pill.amber { border-color: var(--amber); color: var(--amber); }
  .controls { display: grid; grid-template-columns: 1.15fr 1.15fr 1.15fr; gap: 16px; margin-bottom: 18px; }
  .ctrl-box { background: var(--panel); border: 1px solid var(--border); border-radius: 14px; padding: 14px 18px; }
  .ctrl-box label { display: block; font-size: 11.5px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.7px; color: var(--muted); margin-bottom: 8px; }
  .ctrl-box select, .ctrl-box input[type=range] { width: 100%; }
  select { background: var(--card); color: var(--text); border: 1px solid var(--border); border-radius: 8px; padding: 8px 10px; font-size: 14px; font-weight: 600; }
  .date-readout { display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; }
  .date-val { font-size: 17px; font-weight: 800; font-family: monospace; }
  .date-val.cyan { color: var(--cyan); }
  .date-val.amber { color: var(--amber); }
  .grid { display: grid; grid-template-columns: 1.12fr 1fr; gap: 18px; }
  .panel { background: var(--panel); border: 1px solid var(--border); border-radius: 16px; padding: 18px 20px; }
  .panel h2 { font-size: 14.5px; font-weight: 800; text-transform: uppercase; letter-spacing: 0.6px; margin-bottom: 12px; color: var(--cyan); }
  .dual-compare { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; margin-bottom: 14px; }
  .clock-card { background: var(--card); border-radius: 12px; padding: 14px 16px; border: 2px solid var(--border); }
  .clock-card.before { border-color: var(--cyan); }
  .clock-card.after { border-color: var(--amber); }
  .clock-card .kicker { font-size: 11px; font-weight: 800; text-transform: uppercase; color: var(--muted); }
  .clock-card .val { font-size: 19px; font-weight: 800; margin: 8px 0 6px; }
  .clock-card.before .val { color: var(--cyan); }
  .clock-card.after .val { color: var(--amber); }
  .clock-card .meta { font-size: 12px; color: var(--muted); font-family: monospace; line-height: 1.5; }
  .banner { padding: 10px 14px; border-radius: 10px; font-size: 13px; font-weight: 700; margin-bottom: 14px; }
  .banner.alert { background: rgba(244, 63, 94, 0.14); border: 1px solid var(--rose); color: #fda4af; }
  .banner.ok { background: rgba(16, 185, 129, 0.14); border: 1px solid var(--emerald); color: #6ee7b7; }
  table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
  th { text-align: left; color: var(--muted); font-size: 11px; text-transform: uppercase; padding: 8px 6px; border-bottom: 1px solid var(--border); }
  td { padding: 9px 6px; border-bottom: 1px solid rgba(37, 54, 86, 0.55); font-family: monospace; }
  .tag { display: inline-block; padding: 2px 8px; border-radius: 6px; font-size: 11px; font-weight: 700; }
  .tag.active { background: rgba(16, 185, 129, 0.2); color: var(--emerald); }
  .tag.superseded { background: rgba(148, 163, 184, 0.18); color: var(--muted); }
  .tag.restated { background: rgba(244, 63, 94, 0.22); color: var(--rose); }
  svg { width: 100%; height: 325px; background: #0c1426; border-radius: 12px; border: 1px solid var(--border); }
</style>
</head>
<body>
  <div class="header">
    <div class="title">
      <h1>Bi-Temporal Knowledge Graph Explorer · Helios Meridian</h1>
      <p>Dual-Clock Enterprise Memory (SQLite Temporal Index + NetworkX 2-Hop Traversal · 100% Local CPU)</p>
    </div>
    <div class="pills" id="statsPills">
      <div class="pill cyan">103 Entities</div>
      <div class="pill emerald">448 Bi-Temporal Edges</div>
      <div class="pill amber">0 Overlapping Intervals</div>
    </div>
  </div>
  <div class="controls">
    <div class="ctrl-box">
      <label>Enterprise Entity &amp; Relationship</label>
      <select id="presetSelect" onchange="loadState()">
        <option value="SUP-01|CERT_STATUS">SUP-01 · CERT_STATUS (Retroactive Lab Suspension)</option>
        <option value="ACCT-01|PRICING_TIER">ACCT-01 · PRICING_TIER (Backdated Enterprise Rebate)</option>
        <option value="SUB-01|OWNED_BY_DIVISION">SUB-01 · OWNED_BY_DIVISION (M&amp;A Closing Restatement)</option>
        <option value="ACCT-07|ACCOUNT_OWNER">ACCT-07 · ACCOUNT_OWNER (3-Quarter Owner Handoffs)</option>
        <option value="SUP-11|CERT_STATUS">SUP-11 · CERT_STATUS (ISO Lapse &amp; AS9100 Renewal)</option>
      </select>
    </div>
    <div class="ctrl-box">
      <div class="date-readout"><label style="margin:0">Clock 1 · Valid Time (As-Of Reality)</label><span class="date-val cyan" id="validVal">2025-06-20</span></div>
      <input type="range" id="validSlider" min="0" max="5" value="2" oninput="loadState()" />
    </div>
    <div class="ctrl-box">
      <div class="date-readout"><label style="margin:0">Clock 2 · Transaction Time (System Belief)</label><span class="date-val amber" id="txVal">2025-06-30</span></div>
      <input type="range" id="txSlider" min="0" max="3" value="1" oninput="loadState()" />
    </div>
  </div>
  <div class="grid">
    <div class="panel">
      <h2>Dual-Clock Inspector: System Belief vs Restated Reality</h2>
      <div id="divergenceBanner" class="banner alert">Loading...</div>
      <div class="dual-compare">
        <div class="clock-card before"><div class="kicker">What AI Believed at tx_at</div><div class="val" id="beforeVal">-</div><div class="meta" id="beforeMeta"></div></div>
        <div class="clock-card after"><div class="kicker">What We Know Today (2026-02-01)</div><div class="val" id="afterVal">-</div><div class="meta" id="afterMeta"></div></div>
      </div>
      <h2 style="margin-top:8px; color: var(--emerald);">Indexed As-Of 2-Hop Subgraph</h2>
      <svg id="graphSvg" viewBox="0 0 760 325"></svg>
    </div>
    <div class="panel">
      <h2 style="color: var(--amber);">Relationship Evolution Diff (2025 Full Lifecycle)</h2>
      <table><thead><tr><th>Target State</th><th>Valid From</th><th>Valid To</th><th>Ingested</th><th>Status</th></tr></thead><tbody id="evoBody"></tbody></table>
      <h2 style="margin-top: 22px; color: var(--violet);">Immutable Bi-Temporal Audit Ledger (All Rows)</h2>
      <table><thead><tr><th>ID</th><th>Target</th><th>Valid Window</th><th>Tx Window</th><th>Flag</th></tr></thead><tbody id="auditBody"></tbody></table>
    </div>
  </div>
<script>
var VALID_DATES = ["2025-02-15", "2025-04-15", "2025-06-20", "2025-07-15", "2025-08-15", "2025-11-01"];
var TX_DATES = ["2025-03-31", "2025-06-30", "2025-10-15", "2026-02-01"];
function initFromUrl() {
  var p = new URLSearchParams(window.location.search);
  if (p.get("preset")) document.getElementById("presetSelect").value = p.get("preset");
  if (p.get("v")) document.getElementById("validSlider").value = p.get("v");
  if (p.get("t")) document.getElementById("txSlider").value = p.get("t");
}
function renderSvg(center, twoHop) {
  var svg = document.getElementById("graphSvg");
  var edges = (twoHop && twoHop.edges) ? twoHop.edges.slice(0, 8) : [];
  var nodeSet = {}; nodeSet[center] = true;
  edges.forEach(function(e){ nodeSet[e.src] = true; nodeSet[e.dst] = true; });
  var nodes = Object.keys(nodeSet);
  var cx = 380, cy = 162, r = 112, pos = {};
  pos[center] = { x: cx, y: cy };
  var others = nodes.filter(function(n){ return n !== center; });
  others.forEach(function(n, i) {
    var ang = (2 * Math.PI * i) / Math.max(1, others.length) - Math.PI / 2;
    pos[n] = { x: cx + Math.cos(ang) * (r + 125), y: cy + Math.sin(ang) * r };
  });
  var out = "";
  edges.forEach(function(e) {
    var p1 = pos[e.src], p2 = pos[e.dst]; if (!p1 || !p2) return;
    var col = (e.src === center) ? "#38bdf8" : "#10b981";
    out += "<line x1='" + p1.x + "' y1='" + p1.y + "' x2='" + p2.x + "' y2='" + p2.y + "' stroke='" + col + "' stroke-width='2.5' opacity='0.85'/>";
    var mx = (p1.x + p2.x) / 2, my = (p1.y + p2.y) / 2;
    out += "<rect x='" + (mx-58) + "' y='" + (my-10) + "' width='116' height='20' rx='5' fill='#090f1d' stroke='" + col + "' stroke-width='1'/>";
    out += "<text x='" + mx + "' y='" + (my+4) + "' text-anchor='middle' fill='#e2e8f0' font-size='10' font-weight='700'>" + e.rel + "</text>";
  });
  nodes.forEach(function(n) {
    var p = pos[n], isC = (n === center);
    var fill = isC ? "#1e3a5f" : "#16223b", stroke = isC ? "#f59e0b" : "#38bdf8";
    out += "<rect x='" + (p.x-68) + "' y='" + (p.y-18) + "' width='136' height='36' rx='10' fill='" + fill + "' stroke='" + stroke + "' stroke-width='" + (isC?3:2) + "'/>";
    out += "<text x='" + p.x + "' y='" + (p.y+5) + "' text-anchor='middle' fill='#f8fafc' font-size='11.5' font-weight='800'>" + n + "</text>";
  });
  svg.innerHTML = out;
}
async function loadState() {
  var parts = document.getElementById("presetSelect").value.split("|");
  var entity_id = parts[0], rel_type = parts[1];
  var valid_at = VALID_DATES[parseInt(document.getElementById("validSlider").value, 10)];
  var tx_at = TX_DATES[parseInt(document.getElementById("txSlider").value, 10)];
  document.getElementById("validVal").textContent = valid_at;
  document.getElementById("txVal").textContent = tx_at;
  var res = await fetch("/api/inspect?entity_id=" + entity_id + "&rel_type=" + rel_type + "&valid_at=" + valid_at + "&tx_at=" + tx_at);
  var d = await res.json();
  var b = d.belief_at_tx, a = d.truth_known_today;
  document.getElementById("beforeVal").textContent = b ? b.dst_id : "NO ACTIVE EDGE";
  document.getElementById("beforeMeta").innerHTML = b ? ("Valid: " + b.valid_from + " .. " + b.valid_to + "<br/>Ingested: " + b.ingested_at + " · Superseded: " + b.superseded_at + "<br/>Doc: " + b.source_doc) : "No fact ingested";
  document.getElementById("afterVal").textContent = a ? a.dst_id : "NO ACTIVE EDGE";
  document.getElementById("afterMeta").innerHTML = a ? ("Valid: " + a.valid_from + " .. " + a.valid_to + "<br/>Ingested: " + a.ingested_at + " · Restatement: " + (a.is_restatement ? "YES" : "NO") + "<br/>Doc: " + a.source_doc) : "No fact known";
  var banner = document.getElementById("divergenceBanner");
  if (d.audit_divergence) {
    banner.className = "banner alert";
    banner.textContent = "RETROACTIVE AUDIT DIVERGENCE: On " + tx_at + ", AI believed " + (b?b.dst_id:"NONE") + " — later restated to " + (a?a.dst_id:"NONE") + "!";
  } else {
    banner.className = "banner ok";
    banner.textContent = "CONSISTENT BELIEF: System knowledge on " + tx_at + " matches current audited reality for " + valid_at + ".";
  }
  document.getElementById("evoBody").innerHTML = d.evolution.map(function(r) {
    var cls = r.is_restatement ? "restated" : "active";
    var lbl = r.is_restatement ? "RESTATED" : "ACTIVE";
    return "<tr><td style='color:#f8fafc;font-weight:700'>" + r.dst_id + "</td><td>" + r.valid_from + "</td><td>" + r.valid_to + "</td><td>" + r.ingested_at + "</td><td><span class='tag " + cls + "'>" + lbl + "</span></td></tr>";
  }).join("");
  document.getElementById("auditBody").innerHTML = d.raw_audit_log.slice(0, 7).map(function(r) {
    var sup = r.superseded_at !== "9999-12-31";
    var cls = sup ? "superseded" : (r.is_restatement ? "restated" : "active");
    var lbl = sup ? "SUPERSEDED" : (r.is_restatement ? "RESTATED" : "CURRENT");
    return "<tr><td>#" + r.edge_id + "</td><td style='color:#38bdf8'>" + r.dst_id + "</td><td>" + r.valid_from + " -> " + r.valid_to + "</td><td>" + r.ingested_at + " -> " + (sup ? r.superseded_at : "OPEN") + "</td><td><span class='tag " + cls + "'>" + lbl + "</span></td></tr>";
  }).join("");
  renderSvg(entity_id, d.two_hop);
}
fetch("/api/stats").then(function(r){ return r.json(); }).then(function(s){
  document.getElementById("statsPills").innerHTML = "<div class='pill cyan'>" + s.entities + " Entities</div><div class='pill emerald'>" + s.total_edges + " Bi-Temporal Edges (" + s.superseded_audit_edges + " Audit History)</div><div class='pill amber'>" + s.overlapping_active_intervals + " Overlapping Intervals</div>";
});
initFromUrl();
loadState();
</script>
</body>
</html>"""

@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return HTML_PAGE