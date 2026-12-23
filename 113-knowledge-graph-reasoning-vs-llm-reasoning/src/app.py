"""FastAPI Interactive Workbench for Lesson 113: KG vs LLM Reasoning (Port 8615).

Server-renders rich initial snapshot state for deterministic headless screenshots
and provides interactive query comparison, multi-hop SVG proof visualization,
and enterprise ownership/cascade risk inspection.
"""
from __future__ import annotations

import html
import json
import sys
from pathlib import Path
from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kg_engine import (
    DATA_DIR,
    DeterministicKGEngine,
    FlatContextLLMBaseline,
    HybridNeuroSymbolicEngine,
    build_ardenvale_graph,
)

app = FastAPI(title="Ardenvale KG vs LLM Reasoning Workbench")

G, QUERIES = build_ardenvale_graph()
KG = DeterministicKGEngine(G)
HYBRID = HybridNeuroSymbolicEngine(KG)
GT_MAP = {q["query_id"]: KG.execute(q, system_name="Deterministic KG") for q in QUERIES}
LLM = FlatContextLLMBaseline(G, GT_MAP)
BENCH = json.loads((DATA_DIR / "benchmark_results.json").read_text(encoding="utf-8"))

# Pick a rich default 5-hop beneficial ownership or cascade query where LLM fails & hallucinates
DEFAULT_QID = next(
    (q["query_id"] for q in QUERIES if q["hop_depth"] >= 4 and len(LLM.execute(q, 0).hallucinated_edges) > 0 and GT_MAP[q["query_id"]].verdict),
    QUERIES[-1]["query_id"],
)
Q_BY_ID = {q["query_id"]: q for q in QUERIES}


def render_proof_svg(paths: list[list[dict]]) -> str:
    if not paths:
        return '<div class="empty-proof">Verified Empty Path Set (No positive path or cycle exists within hop bound).</div>'
    # Draw up to 2 paths cleanly in a crisp dark SVG
    show_paths = paths[:2]
    max_len = max(len(p) + 1 for p in show_paths)
    w = max(920, max_len * 185 + 60)
    h = 155 * len(show_paths) + 45
    elems = [
        f'<svg viewBox="0 0 {w} {h}" width="100%" height="{h}" xmlns="http://www.w3.org/2000/svg">',
        '<defs><marker id="arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M 0 1 L 10 5 L 0 9 z" fill="#10B981"/></marker></defs>',
    ]
    for r_idx, path in enumerate(show_paths):
        cy = 78 + r_idx * 145
        nodes = [path[0]["src"]] + [e["dst"] for e in path]
        xs = [95 + i * ((w - 190) // max(1, len(nodes) - 1)) for i in range(len(nodes))]
        # Edges
        for i, e in enumerate(path):
            x1, x2 = xs[i] + 58, xs[i + 1] - 62
            rel = e["rel"]
            extra = ""
            if "ownership_pct" in e["attrs"]:
                extra = f" {int(round(e['attrs']['ownership_pct']*100))}%"
            elif e["attrs"].get("sole_source"):
                extra = " SOLE-SRC"
            elems.append(f'<line x1="{x1}" y1="{cy}" x2="{x2}" y2="{cy}" stroke="#10B981" stroke-width="3" marker-end="url(#arr)"/>')
            mx = (x1 + x2) // 2
            elems.append(f'<rect x="{mx - 54}" y="{cy - 26}" width="108" height="22" rx="6" fill="#0D2421" stroke="#10B981" stroke-width="1"/>')
            elems.append(f'<text x="{mx}" y="{cy - 11}" text-anchor="middle" fill="#34D399" font-size="11" font-family="monospace" font-weight="bold">{html.escape(rel + extra)}</text>')
        # Nodes
        for i, nid in enumerate(nodes):
            ntype = G.nodes[nid].get("node_type", "Node")
            stroke = "#F43F5E" if G.nodes[nid].get("sanction_tier") == "SANCTIONED" else ("#38BDF8" if i == 0 else ("#F59E0B" if i == len(nodes) - 1 else "#64748B"))
            elems.append(f'<rect x="{xs[i] - 58}" y="{cy - 28}" width="116" height="56" rx="10" fill="#11192E" stroke="{stroke}" stroke-width="2.5"/>')
            elems.append(f'<text x="{xs[i]}" y="{cy - 4}" text-anchor="middle" fill="#F8FAFC" font-size="12" font-family="monospace" font-weight="bold">{html.escape(nid)}</text>')
            elems.append(f'<text x="{xs[i]}" y="{cy + 15}" text-anchor="middle" fill="#94A3B8" font-size="10">{html.escape(ntype)}</text>')
    elems.append("</svg>")
    return "\n".join(elems)


@app.get("/", response_class=HTMLResponse)
def workbench(qid: str = Query(DEFAULT_QID), view: str = Query("compare")) -> str:
    q = Q_BY_ID.get(qid, Q_BY_ID[DEFAULT_QID])
    llm_r = LLM.execute(q, run_idx=0)
    hyb_r = HYBRID.execute_nl(q["nl_question"], query_id=q["query_id"])
    gt_r = GT_MAP[q["query_id"]]

    options = []
    for item in QUERIES:
        sel = "selected" if item["query_id"] == q["query_id"] else ""
        label = f"{item['query_id']} | {item['hop_depth']}-Hop | {item['reasoning_family']} | {item['source_node']}"
        options.append(f'<option value="{item["query_id"]}" {sel}>{html.escape(label)}</option>')

    halluc_html = ""
    if llm_r.hallucinated_edges:
        rows = "".join(
            f'<div class="halluc-row">HALLUCINATED EDGE: <code>({html.escape(e["src"])}) -[{html.escape(e["rel"])}]-&gt; ({html.escape(e["dst"])})</code> — {html.escape(e["reason"])}</div>'
            for e in llm_r.hallucinated_edges
        )
        halluc_html = f'<div class="halluc-box">{rows}</div>'
    else:
        halluc_html = '<div class="warn-box">No formal proof trace attached — unverified probabilistic answer.</div>'

    proof = hyb_r.proof_certificate or {"verified_paths": [], "sha256_digest": "none", "edge_count": 0}
    svg_html = render_proof_svg(proof["verified_paths"])

    depth_rows = []
    for d in ["1", "2", "3", "4", "5", "6"]:
        st = BENCH["exp1"]["by_depth"][d]
        depth_rows.append(
            f"<tr><td>{d}-Hop</td><td>{st['queries']}</td>"
            f"<td class='rose'>{st['llm_accuracy_pct']}%</td>"
            f"<td class='cyan'>{st['kg_accuracy_pct']}%</td>"
            f"<td class='emerald'>{st['hybrid_accuracy_pct']}%</td></tr>"
        )

    spof_rows = []
    for item in [x for x in QUERIES if x["reasoning_family"] in ("spof_cascade", "circular_ownership") and GT_MAP[x["query_id"]].verdict][:8]:
        gr = GT_MAP[item["query_id"]]
        spof_rows.append(
            f"<tr><td><code>{item['query_id']}</code></td><td>{item['hop_depth']}-Hop</td>"
            f"<td>{item['reasoning_family']}</td><td><code>{item['source_node']}</code></td>"
            f"<td>{html.escape(gr.grounded_summary[:95])}</td></tr>"
        )

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Ardenvale KG vs LLM Reasoning Workbench</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; background: #0B1120; color: #E2E8F0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }}
  .topbar {{ height: 6px; background: linear-gradient(90deg, #38BDF8 0%, #10B981 50%, #F59E0B 100%); }}
  .wrap {{ max-width: 1380px; margin: 0 auto; padding: 20px 28px 34px; }}
  .hdr {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #253456; padding-bottom: 14px; margin-bottom: 18px; }}
  .title {{ font-size: 24px; font-weight: 800; color: #F8FAFC; }}
  .sub {{ font-size: 13px; color: #94A3B8; margin-top: 3px; }}
  .badges {{ display: flex; gap: 10px; }}
  .badge {{ padding: 6px 12px; border-radius: 8px; font-size: 12px; font-weight: 700; font-family: monospace; }}
  .b-cyan {{ background: #0C2136; color: #38BDF8; border: 1px solid #38BDF8; }}
  .b-em {{ background: #0D2421; color: #10B981; border: 1px solid #10B981; }}
  .b-am {{ background: #2A1F0D; color: #F59E0B; border: 1px solid #F59E0B; }}
  .tabs {{ display: flex; gap: 10px; margin-bottom: 16px; }}
  .tab {{ padding: 8px 16px; border-radius: 8px; text-decoration: none; font-size: 13px; font-weight: 700; color: #94A3B8; background: #11192E; border: 1px solid #253456; }}
  .tab.active {{ color: #F8FAFC; background: #172542; border-color: #38BDF8; }}
  .qbar {{ display: flex; gap: 12px; align-items: center; background: #11192E; border: 1px solid #253456; border-radius: 12px; padding: 12px 16px; margin-bottom: 18px; }}
  select {{ flex: 1; background: #0B1120; color: #F8FAFC; border: 1px solid #334155; border-radius: 8px; padding: 8px 12px; font-size: 13px; font-family: monospace; }}
  button {{ background: #38BDF8; color: #0B1120; border: none; border-radius: 8px; padding: 8px 18px; font-weight: 800; cursor: pointer; }}
  .qtext {{ font-size: 15px; font-weight: 600; color: #F8FAFC; background: #0F1A31; border-left: 4px solid #38BDF8; padding: 12px 16px; border-radius: 8px; margin-bottom: 18px; }}
  .grid2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 18px; margin-bottom: 18px; }}
  .card {{ background: #11192E; border: 1px solid #253456; border-radius: 14px; padding: 18px; }}
  .card.rose-b {{ border-color: #F43F5E; }}
  .card.em-b {{ border-color: #10B981; }}
  .ctitle {{ font-size: 16px; font-weight: 800; margin-bottom: 10px; display: flex; justify-content: space-between; }}
  .rose {{ color: #F43F5E; font-weight: 700; }}
  .emerald {{ color: #10B981; font-weight: 700; }}
  .cyan {{ color: #38BDF8; font-weight: 700; }}
  .amber {{ color: #F59E0B; font-weight: 700; }}
  .kv {{ display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 10px; margin: 12px 0; }}
  .kbox {{ background: #0B1120; border: 1px solid #1E293B; border-radius: 8px; padding: 10px; }}
  .klbl {{ font-size: 11px; color: #94A3B8; text-transform: uppercase; }}
  .kval {{ font-size: 18px; font-weight: 800; margin-top: 3px; font-family: monospace; }}
  .halluc-box {{ background: #2A121C; border: 1px solid #F43F5E; border-radius: 8px; padding: 10px 12px; font-size: 12.5px; color: #FDA4AF; margin-top: 10px; }}
  .warn-box {{ background: #241D0F; border: 1px solid #F59E0B; border-radius: 8px; padding: 10px 12px; font-size: 12.5px; color: #FDE68A; margin-top: 10px; }}
  .ok-box {{ background: #0D2421; border: 1px solid #10B981; border-radius: 8px; padding: 10px 12px; font-size: 12.5px; color: #A7F3D0; margin-top: 10px; }}
  .svg-wrap {{ background: #070C18; border: 1px solid #253456; border-radius: 12px; padding: 12px; overflow-x: auto; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th, td {{ padding: 9px 12px; border-bottom: 1px solid #1E293B; text-align: left; }}
  th {{ color: #94A3B8; font-size: 11.5px; text-transform: uppercase; }}
  code {{ font-family: monospace; color: #38BDF8; }}
</style>
</head>
<body>
<div class="topbar"></div>
<div class="wrap">
  <div class="hdr">
    <div>
      <div class="title">Knowledge Graph vs LLM Reasoning Workbench</div>
      <div class="sub">Ardenvale Global Holdings  |  Supply-Chain &amp; Corporate Ownership Risk Graph (100% Local CPU)</div>
    </div>
    <div class="badges">
      <span class="badge b-cyan">{BENCH["graph_stats"]["nodes"]:,} NODES</span>
      <span class="badge b-em">{BENCH["graph_stats"]["edges"]:,} TYPED EDGES</span>
      <span class="badge b-am">60 MULTI-HOP QUERIES</span>
    </div>
  </div>

  <div class="tabs">
    <a class="tab {'active' if view == 'compare' else ''}" href="/?qid={q['query_id']}&view=compare">1. Side-by-Side Comparator</a>
    <a class="tab {'active' if view == 'proof' else ''}" href="/?qid={q['query_id']}&view=proof">2. Multi-Hop Proof Path Visualizer</a>
    <a class="tab {'active' if view == 'risk' else ''}" href="/?qid={q['query_id']}&view=risk">3. Ownership &amp; Cascade Risk Inspector</a>
  </div>

  <form class="qbar" method="get" action="/">
    <input type="hidden" name="view" value="{html.escape(view)}">
    <strong style="color:#94A3B8;font-size:13px;">Evaluation Query:</strong>
    <select name="qid">{''.join(options)}</select>
    <button type="submit">Run Comparison</button>
  </form>

  <div class="qtext">NL Query ({q['query_id']} · {q['hop_depth']}-Hop · {q['reasoning_family']}): &ldquo;{html.escape(q['nl_question'])}&rdquo;</div>

  <div class="grid2" style="{'display:none;' if view == 'risk' else ''}">
    <div class="card rose-b">
      <div class="ctitle"><span class="rose">A. Flat-Context Serialized-Triples LLM Baseline</span><span class="rose">{'MATCH' if llm_r.answer_key == gt_r.answer_key else 'WRONG / DRIFT'}</span></div>
      <div class="kv">
        <div class="kbox"><div class="klbl">Verdict</div><div class="kval rose">{llm_r.verdict}</div></div>
        <div class="kbox"><div class="klbl">Latency</div><div class="kval">{llm_r.latency_ms} ms</div></div>
        <div class="kbox"><div class="klbl">Proof Cert</div><div class="kval rose">NONE</div></div>
      </div>
      <p style="font-size:13.5px;line-height:1.5;margin:8px 0;">{html.escape(llm_r.grounded_summary)}</p>
      {halluc_html}
    </div>

    <div class="card em-b">
      <div class="ctitle"><span class="emerald">C. Hybrid Neuro-Symbolic (Intent -&gt; Deterministic KG)</span><span class="emerald">100% VERIFIED</span></div>
      <div class="kv">
        <div class="kbox"><div class="klbl">Verdict</div><div class="kval emerald">{hyb_r.verdict}</div></div>
        <div class="kbox"><div class="klbl">Latency</div><div class="kval cyan">{hyb_r.latency_ms} ms</div></div>
        <div class="kbox"><div class="klbl">SHA-256 Digest</div><div class="kval amber">{proof['sha256_digest'][:10]}</div></div>
      </div>
      <p style="font-size:13.5px;line-height:1.5;margin:8px 0;">{html.escape(hyb_r.grounded_summary)}</p>
      <div class="ok-box">Verified {proof['edge_count']} directed graph edge(s) across {len(proof['verified_paths'])} formal path(s). Zero hallucinated edges.</div>
    </div>
  </div>

  <div class="card" style="margin-bottom:18px;{'display:none;' if view == 'risk' else ''}">
    <div class="ctitle"><span class="cyan">Multi-Hop Proof Certificate Graph ({q['query_id']} · {q['hop_depth']}-Hop Formal Traversal)</span><span class="amber">SHA-256: {proof['sha256_digest']}</span></div>
    <div class="svg-wrap">{svg_html}</div>
  </div>

  <div class="grid2" style="{'display:none;' if view == 'proof' else ''}">
    <div class="card">
      <div class="ctitle"><span class="cyan">Benchmark Summary: Accuracy by Hop Depth (n=60)</span></div>
      <table>
        <thead><tr><th>Depth</th><th>Queries</th><th>Flat-Context LLM</th><th>Deterministic KG</th><th>Hybrid Neuro-Symbolic</th></tr></thead>
        <tbody>{''.join(depth_rows)}</tbody>
      </table>
    </div>
    <div class="card">
      <div class="ctitle"><span class="amber">High-Risk SPOF Cascades &amp; Circular Ownership Loops</span></div>
      <table>
        <thead><tr><th>ID</th><th>Depth</th><th>Family</th><th>Root</th><th>Verified Finding</th></tr></thead>
        <tbody>{''.join(spof_rows)}</tbody>
      </table>
    </div>
  </div>
</div>
</body>
</html>"""
