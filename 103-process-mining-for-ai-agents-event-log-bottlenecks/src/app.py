"""
Alderbrook Freight & Claims — Agent Process Mining Workbench (FastAPI on port 8605)
"""
from __future__ import annotations
from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse, JSONResponse
import uvicorn
from process_miner import ProcessMiner

app = FastAPI(title="Alderbrook Agent Process Mining Workbench")
miner = ProcessMiner()

@app.get("/api/summary")
def api_summary() -> JSONResponse:
    return JSONResponse({
        "overview": miner.overview(),
        "dfg": miner.mine_dfg(),
        "variants": miner.mine_variants(top_k=12),
        "conformance": miner.check_conformance(),
        "regions": miner.regional_breakdown(),
    })

@app.get("/api/simulate")
def api_simulate(
    rework_cut: float = Query(80.0, ge=0.0, le=100.0),
    wait_cut: float = Query(70.0, ge=0.0, le=100.0),
    compliance_gate: bool = Query(True),
) -> JSONResponse:
    base = miner.simulate_what_if(0.0, 0.0, False)
    sim = miner.simulate_what_if(rework_cut, wait_cut, compliance_gate)
    return JSONResponse({"baseline": base, "simulated": sim})

HTML_PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Alderbrook Freight &amp; Claims — Agent Process Mining Workbench</title>
<style>
  :root { --bg:#0B1120; --panel:#111A2E; --card:#16223A; --border:#233554; --text:#F1F5F9; --muted:#94A3B8; --cyan:#06B6D4; --amber:#F59E0B; --emerald:#10B981; --coral:#F43F5E; --violet:#8B5CF6; }
  * { box-sizing:border-box; margin:0; padding:0; }
  body { background:var(--bg); color:var(--text); font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif; padding:20px 28px; }
  header { display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid var(--border); padding-bottom:14px; margin-bottom:18px; }
  .brand h1 { font-size:22px; font-weight:700; }
  .brand span { color:var(--cyan); }
  .brand p { color:var(--muted); font-size:13px; margin-top:3px; }
  .badge { background:rgba(6,182,212,0.14); border:1px solid var(--cyan); color:var(--cyan); padding:6px 12px; border-radius:999px; font-size:12px; font-weight:600; }
  .kpis { display:grid; grid-template-columns:repeat(5,1fr); gap:14px; margin-bottom:18px; }
  .kpi { background:var(--panel); border:1px solid var(--border); border-radius:10px; padding:14px 16px; }
  .kpi .lbl { color:var(--muted); font-size:11.5px; text-transform:uppercase; letter-spacing:0.6px; }
  .kpi .val { font-size:23px; font-weight:700; margin-top:6px; }
  .kpi .sub { font-size:12px; color:var(--muted); margin-top:4px; }
  .tabs { display:flex; gap:10px; margin-bottom:16px; }
  .tab { background:var(--panel); border:1px solid var(--border); color:var(--muted); padding:9px 18px; border-radius:8px; cursor:pointer; font-weight:600; font-size:13.5px; }
  .tab.active { background:rgba(6,182,212,0.16); border-color:var(--cyan); color:var(--text); }
  .view { display:none; }
  .view.active { display:block; }
  .grid2 { display:grid; grid-template-columns:1.55fr 1fr; gap:16px; }
  .panel { background:var(--panel); border:1px solid var(--border); border-radius:12px; padding:18px; }
  .panel h2 { font-size:16px; margin-bottom:12px; color:var(--text); }
  table { width:100%; border-collapse:collapse; font-size:13px; }
  th { text-align:left; color:var(--muted); border-bottom:1px solid var(--border); padding:8px 10px; font-weight:600; }
  td { padding:8px 10px; border-bottom:1px solid rgba(35,53,84,0.55); vertical-align:top; }
  .pill { display:inline-block; padding:2px 8px; border-radius:999px; font-size:11px; font-weight:700; margin-right:4px; }
  .pill.coral { background:rgba(244,63,94,0.18); color:var(--coral); border:1px solid rgba(244,63,94,0.5); }
  .pill.amber { background:rgba(245,158,11,0.18); color:var(--amber); border:1px solid rgba(245,158,11,0.5); }
  .pill.emerald { background:rgba(16,185,129,0.18); color:var(--emerald); border:1px solid rgba(16,185,129,0.5); }
  .pill.violet { background:rgba(139,92,246,0.18); color:var(--violet); border:1px solid rgba(139,92,246,0.5); }
  .controls { display:grid; grid-template-columns:repeat(3,1fr); gap:16px; margin-bottom:18px; }
  .ctrl { background:var(--card); border:1px solid var(--border); border-radius:10px; padding:14px; }
  .ctrl label { display:block; font-size:13px; color:var(--muted); margin-bottom:8px; }
  .ctrl input[type=range] { width:100%; accent-color:var(--cyan); }
  .sim-grid { display:grid; grid-template-columns:repeat(4,1fr); gap:14px; }
  .sim-card { background:var(--card); border:1px solid var(--border); border-radius:10px; padding:16px; }
  .sim-card .lbl { color:var(--muted); font-size:11.5px; text-transform:uppercase; }
  .sim-card .big { font-size:28px; font-weight:800; margin-top:6px; }
  .delta { font-size:13px; font-weight:700; margin-top:6px; color:var(--emerald); }
</style>
</head>
<body>
<header>
  <div class="brand">
    <h1>Alderbrook Freight &amp; Claims — <span>Agent Process Mining Workbench</span></h1>
    <p>6,000 Cargo Claim Cases &middot; 43,133 Timestamped Events &middot; DuckDB + NetworkX + Conformance Replay</p>
  </div>
  <div class="badge">100% LOCAL CPU &middot; PORT 8605</div>
</header>
<section class="kpis" id="kpiBar"></section>
<div class="tabs">
  <button class="tab active" onclick="switchTab('dfg', this)">1. DFG Bottleneck Heatmap</button>
  <button class="tab" onclick="switchTab('variants', this)">2. Variant Explorer</button>
  <button class="tab" onclick="switchTab('conformance', this)">3. Conformance Inspector</button>
  <button class="tab" onclick="switchTab('simulator', this)">4. What-If Simulator</button>
</div>
<section id="view-dfg" class="view active">
  <div class="grid2">
    <div class="panel"><h2>Directly-Follows Graph (Waiting-Time Bottleneck Map)</h2>
      <svg id="dfgSvg" viewBox="0 0 820 430" width="100%" height="410" style="background:#080D18;border-radius:10px;border:1px solid #1E2D4A;"></svg>
    </div>
    <div class="panel"><h2>Top Bottleneck Handoff Edges</h2>
      <table id="edgeTable"><thead><tr><th>Transition</th><th>Cases</th><th>Med Wait</th><th>Wait Share</th></tr></thead><tbody></tbody></table>
    </div>
  </div>
</section>
<section id="view-variants" class="view">
  <div class="panel"><h2>Execution Variants &amp; Operational Choreography</h2>
    <table id="variantTable"><thead><tr><th>ID</th><th>Cases</th><th>Share</th><th>Median Cycle</th><th>SLA %</th><th>Flags</th><th>Activity Trace</th></tr></thead><tbody></tbody></table>
  </div>
</section>
<section id="view-conformance" class="view">
  <div class="grid2">
    <div class="panel"><h2>Non-Conformant Case Sample (Replay Violations)</h2>
      <table id="violTable"><thead><tr><th>Case ID</th><th>Region</th><th>Claim $</th><th>Cycle</th><th>Violations</th></tr></thead><tbody></tbody></table>
    </div>
    <div class="panel"><h2>Regional Risk &amp; Bottleneck Breakdown</h2>
      <table id="regionTable"><thead><tr><th>Region</th><th>Cases</th><th>Med Cycle</th><th>Carrier Wait</th><th>Rework %</th><th>Maverick</th></tr></thead><tbody></tbody></table>
    </div>
  </div>
</section>
<section id="view-simulator" class="view">
  <div class="panel"><h2>Counterfactual What-If Cycle-Time &amp; Compliance Simulator</h2>
    <div class="controls">
      <div class="ctrl"><label>Rework Loop Reduction (Pre-Intake AI Check): <strong id="lblRework" style="color:var(--amber)">80%</strong></label><input id="slRework" type="range" min="0" max="100" step="10" value="80" oninput="runSim()"></div>
      <div class="ctrl"><label>CarrierDesk Queue Wait Reduction: <strong id="lblWait" style="color:var(--cyan)">70%</strong></label><input id="slWait" type="range" min="0" max="90" step="10" value="70" oninput="runSim()"></div>
      <div class="ctrl"><label>Enforce Automated Compliance Gate (&gt;=$15k):</label><label style="color:var(--emerald);font-weight:700;margin-top:8px;"><input id="chkGate" type="checkbox" checked onchange="runSim()"> Block 100% Maverick Bypasses</label></div>
    </div>
    <div class="sim-grid" id="simCards"></div>
  </div>
</section>
<script>
let DATA = null;
function switchTab(id, btn) {
  document.querySelectorAll(".tab").forEach(b => b.classList.remove("active"));
  document.querySelectorAll(".view").forEach(v => v.classList.remove("active"));
  btn.classList.add("active");
  document.getElementById("view-" + id).classList.add("active");
}
function renderDFG(dfg) {
  const svg = document.getElementById("dfgSvg");
  const pos = {
    "Claim_Submitted":[95,75],"Doc_Intake_Check":[285,75],"Carrier_Liability_Verify":[520,75],
    "Adjuster_Valuation":[710,175],"Doc_Rework_Request":[395,200],"Escalation_Review":[535,265],
    "Compliance_Approval":[510,355],"Auto_Threshold_Clear":[710,355],"Claim_Rejected":[235,355],
    "Dispute_Reopened":[95,355],"Payout_Issued":[355,355]
  };
  let html = "<defs>" +
    "<marker id=\"arrCyan\" markerWidth=\"8\" markerHeight=\"8\" refX=\"7\" refY=\"3\" orient=\"auto\"><path d=\"M0,0 L0,6 L7,3 z\" fill=\"#06B6D4\"/></marker>" +
    "<marker id=\"arrCoral\" markerWidth=\"8\" markerHeight=\"8\" refX=\"7\" refY=\"3\" orient=\"auto\"><path d=\"M0,0 L0,6 L7,3 z\" fill=\"#F43F5E\"/></marker>" +
    "<marker id=\"arrAmber\" markerWidth=\"8\" markerHeight=\"8\" refX=\"7\" refY=\"3\" orient=\"auto\"><path d=\"M0,0 L0,6 L7,3 z\" fill=\"#F59E0B\"/></marker></defs>";
  dfg.edges.slice(0, 11).forEach((e, idx) => {
    const p1 = pos[e.src], p2 = pos[e.dst];
    if (!p1 || !p2) return;
    const isTop = idx === 0;
    const color = isTop ? "#F43F5E" : (!e.is_normative ? "#F59E0B" : "#06B6D4");
    const marker = isTop ? "url(#arrCoral)" : (!e.is_normative ? "url(#arrAmber)" : "url(#arrCyan)");
    const w = isTop ? 4.5 : Math.max(1.5, Math.min(3.2, e.freq / 2200));
    const mx = (p1[0] + p2[0]) / 2, my = (p1[1] + p2[1]) / 2 - (isTop ? 16 : 0);
    html += "<line x1=\"" + p1[0] + "\" y1=\"" + p1[1] + "\" x2=\"" + p2[0] + "\" y2=\"" + p2[1] + "\" stroke=\"" + color + "\" stroke-width=\"" + w + "\" stroke-opacity=\"0.88\" marker-end=\"" + marker + "\"/>";
    if (isTop || !e.is_normative) {
      html += "<rect x=\"" + (mx-48) + "\" y=\"" + (my-12) + "\" width=\"96\" height=\"20\" rx=\"5\" fill=\"#0B1120\" stroke=\"" + color + "\" stroke-width=\"1\"/>";
      html += "<text x=\"" + mx + "\" y=\"" + (my+2) + "\" fill=\"" + color + "\" font-size=\"10.5\" font-weight=\"700\" text-anchor=\"middle\">" + e.median_wait_h + "h wait (" + e.freq + ")</text>";
    }
  });
  Object.entries(pos).forEach(([act, xy]) => {
    const x = xy[0], y = xy[1];
    const isHot = act === "Carrier_Liability_Verify" || act === "Doc_Rework_Request";
    const stroke = act === "Carrier_Liability_Verify" ? "#F43F5E" : (act === "Doc_Rework_Request" ? "#F59E0B" : "#38BDF8");
    html += "<rect x=\"" + (x-74) + "\" y=\"" + (y-20) + "\" width=\"148\" height=\"40\" rx=\"8\" fill=\"#16223A\" stroke=\"" + stroke + "\" stroke-width=\"" + (isHot ? 2.4 : 1.4) + "\"/>";
    html += "<text x=\"" + x + "\" y=\"" + (y+4) + "\" fill=\"#F1F5F9\" font-size=\"11\" font-weight=\"700\" text-anchor=\"middle\">" + act.replaceAll("_", " ") + "</text>";
  });
  svg.innerHTML = html;
}
async function runSim() {
  const r = document.getElementById("slRework").value;
  const w = document.getElementById("slWait").value;
  const g = document.getElementById("chkGate").checked;
  document.getElementById("lblRework").textContent = r + "%";
  document.getElementById("lblWait").textContent = w + "%";
  const res = await fetch("/api/simulate?rework_cut=" + r + "&wait_cut=" + w + "&compliance_gate=" + g);
  const d = await res.json();
  const b = d.baseline, s = d.simulated;
  const medPct = (100 * (b.median_cycle_h - s.median_cycle_h) / b.median_cycle_h).toFixed(1);
  const p95Pct = (100 * (b.p95_cycle_h - s.p95_cycle_h) / b.p95_cycle_h).toFixed(1);
  const slaDiff = (s.sla_compliance_pct - b.sla_compliance_pct).toFixed(1);
  const saved = (b.rework_cost_remaining_usd - s.rework_cost_remaining_usd).toLocaleString("en-US", {maximumFractionDigits: 0});
  document.getElementById("simCards").innerHTML =
    "<div class=\"sim-card\"><div class=\"lbl\">MEDIAN CYCLE TIME</div><div class=\"big\" style=\"color:var(--cyan)\">" + s.median_cycle_h + "h</div><div class=\"delta\">-" + medPct + "% vs " + b.median_cycle_h + "h baseline</div></div>" +
    "<div class=\"sim-card\"><div class=\"lbl\">P95 CYCLE TIME</div><div class=\"big\" style=\"color:var(--violet)\">" + s.p95_cycle_h + "h</div><div class=\"delta\">-" + p95Pct + "% vs " + b.p95_cycle_h + "h baseline</div></div>" +
    "<div class=\"sim-card\"><div class=\"lbl\">SLA COMPLIANCE</div><div class=\"big\" style=\"color:var(--emerald)\">" + s.sla_compliance_pct + "%</div><div class=\"delta\">+" + slaDiff + " pp vs " + b.sla_compliance_pct + "%</div></div>" +
    "<div class=\"sim-card\"><div class=\"lbl\">REWORK SAVED / BYPASSES</div><div class=\"big\" style=\"color:var(--amber)\">$" + saved + "</div><div class=\"delta\">" + s.maverick_cases_remaining + " maverick bypasses left</div></div>";
}
async function init() {
  const res = await fetch("/api/summary");
  DATA = await res.json();
  const ov = DATA.overview, c = DATA.conformance, top = DATA.dfg.top_bottleneck_edge;
  document.getElementById("kpiBar").innerHTML =
    "<div class=\"kpi\"><div class=\"lbl\">Median / P95 Cycle</div><div class=\"val\" style=\"color:var(--cyan)\">" + ov.median_cycle_h + "h / " + ov.p95_cycle_h + "h</div><div class=\"sub\">" + ov.wait_share_pct + "% pure waiting time</div></div>" +
    "<div class=\"kpi\"><div class=\"lbl\">Top Bottleneck Share</div><div class=\"val\" style=\"color:var(--coral)\">" + top.wait_share_pct + "%</div><div class=\"sub\">Doc Intake &rarr; Carrier Verify (" + top.median_wait_h + "h med)</div></div>" +
    "<div class=\"kpi\"><div class=\"lbl\">SLA Compliance</div><div class=\"val\" style=\"color:var(--amber)\">" + ov.sla_compliance_pct + "%</div><div class=\"sub\">Replay Fitness: " + c.mean_replay_fitness + "</div></div>" +
    "<div class=\"kpi\"><div class=\"lbl\">Rework Loop Waste</div><div class=\"val\" style=\"color:var(--amber)\">$" + c.rework_cost_usd.toLocaleString() + "</div><div class=\"sub\">" + c.rework_cases.toLocaleString() + " cases (" + c.rework_case_rate_pct + "%)</div></div>" +
    "<div class=\"kpi\"><div class=\"lbl\">Maverick Bypass Risk</div><div class=\"val\" style=\"color:var(--coral)\">$" + (c.maverick_exposure_usd/1e6).toFixed(2) + "M</div><div class=\"sub\">" + c.maverick_bypass_cases + " high-value claims unapproved</div></div>";
  renderDFG(DATA.dfg);
  document.querySelector("#edgeTable tbody").innerHTML = DATA.dfg.edges.slice(0, 8).map(e =>
    "<tr><td><strong>" + e.src.replaceAll("_"," ") + "</strong> &rarr; " + e.dst.replaceAll("_"," ") + (e.is_normative ? "" : " <span class=\"pill amber\">non-norm</span>") + "</td>" +
    "<td>" + e.case_count.toLocaleString() + "</td>" +
    "<td style=\"color:" + (e.median_wait_h > 20 ? "var(--coral)" : "var(--text)") + ";font-weight:700\">" + e.median_wait_h + "h</td>" +
    "<td><strong>" + e.wait_share_pct + "%</strong></td></tr>"
  ).join("");
  document.querySelector("#variantTable tbody").innerHTML = DATA.variants.top_variants.slice(0, 9).map(v =>
    "<tr><td><strong>" + v.variant_id + "</strong></td><td>" + v.cases.toLocaleString() + "</td><td>" + v.pct_cases + "%</td><td>" + v.median_cycle_h + "h</td><td>" + v.sla_pct + "%</td>" +
    "<td>" + (v.flags.length ? v.flags.map(f => "<span class=\"pill " + (f==="maverick_bypass"?"coral":(f==="rework_loop"?"amber":"violet")) + "\">" + f + "</span>").join("") : "<span class=\"pill emerald\">conformant</span>") + "</td>" +
    "<td style=\"color:var(--muted);font-size:11.5px\">" + v.trace + "</td></tr>"
  ).join("");
  document.querySelector("#violTable tbody").innerHTML = c.violation_examples.slice(0, 10).map(v =>
    "<tr><td><strong>" + v.case_id + "</strong></td><td>" + v.region + "</td><td>$" + v.claim_amount_usd.toLocaleString() + "</td><td>" + v.cycle_h + "h</td>" +
    "<td>" + v.violations.map(x => "<span class=\"pill " + (x.includes("maverick")?"coral":"amber") + "\">" + x + "</span>").join("") + "</td></tr>"
  ).join("");
  document.querySelector("#regionTable tbody").innerHTML = DATA.regions.map(r =>
    "<tr><td><strong>" + r.region + "</strong></td><td>" + r.cases.toLocaleString() + "</td><td>" + r.median_cycle_h + "h</td>" +
    "<td style=\"color:var(--coral);font-weight:700\">" + r.avg_carrier_wait_h + "h</td><td>" + r.rework_pct + "%</td>" +
    "<td style=\"color:var(--amber);font-weight:700\">" + r.maverick_cases + "</td></tr>"
  ).join("");
  const params = new URLSearchParams(window.location.search);
  const tab = params.get("tab");
  if (tab) {
    const idxMap = {dfg: 0, variants: 1, conformance: 2, simulator: 3};
    const btns = document.querySelectorAll(".tab");
    if (idxMap[tab] !== undefined) switchTab(tab, btns[idxMap[tab]]);
  }
  runSim();
}
init();
</script>
</body>
</html>
"""

@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    return HTMLResponse(HTML_PAGE)

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8605)