"""
Solstice Meridian Systems — Interactive Agentic Memory & Belief-Revision Inspector (FastAPI, port 8598)
Run: uvicorn app:app --host 127.0.0.1 --port 8598
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse

BASE = Path(__file__).resolve().parent.parent
DB_PATH = BASE / "data" / "solstice_memory.db"
RESULTS_PATH = BASE / "data" / "benchmark_results.json"

app = FastAPI(title="Solstice Meridian — Agentic Memory Inspector")


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


@app.get("/api/summary")
def api_summary():
    return json.loads(RESULTS_PATH.read_text(encoding="utf-8"))


@app.get("/api/memory")
def api_memory(tenant_id: str = "tenant_nordic_rail", account_id: str = "ACC-101"):
    conn = get_conn()
    sem = [dict(r) for r in conn.execute(
        "SELECT * FROM semantic_memory WHERE tenant_id=? AND account_id=? ORDER BY fact_key, version",
        (tenant_id, account_id),
    ).fetchall()]
    ep = [dict(r) for r in conn.execute(
        "SELECT * FROM episodic_memory WHERE tenant_id=? AND account_id=? ORDER BY day_num ASC",
        (tenant_id, account_id),
    ).fetchall()]
    audit = [dict(r) for r in conn.execute(
        "SELECT * FROM write_audit_log ORDER BY id DESC LIMIT 40"
    ).fetchall()]
    conn.close()
    return {"semantic": sem, "episodic": ep, "audit": audit}


@app.get("/", response_class=HTMLResponse)
def index(tab: str = Query("browser"), tenant: str = Query("tenant_nordic_rail"), account: str = Query("ACC-101")):
    data = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
    counts = data["db_counts"]
    exp1 = data["exp1_architecture_comparison"]
    exp3 = data["exp3_isolation_and_provenance_gate"]

    conn = get_conn()
    sem_rows = [dict(r) for r in conn.execute(
        "SELECT * FROM semantic_memory WHERE tenant_id=? AND account_id=? ORDER BY status='active' DESC, fact_key, version DESC",
        (tenant, account),
    ).fetchall()]
    ep_rows = [dict(r) for r in conn.execute(
        "SELECT * FROM episodic_memory WHERE tenant_id=? AND account_id=? ORDER BY day_num ASC",
        (tenant, account),
    ).fetchall()]
    audit_rows = [dict(r) for r in conn.execute(
        "SELECT * FROM write_audit_log ORDER BY decision='BLOCKED' DESC, id DESC LIMIT 22"
    ).fetchall()]
    conn.close()

    def badge(status: str) -> str:
        colors = {
            "active": ("#064e3b", "#34d399"),
            "superseded": ("#451a03", "#fbbf24"),
            "expired": ("#3f1d2b", "#fb7185"),
            "COMMITTED": ("#064e3b", "#34d399"),
            "BLOCKED": ("#4c0519", "#fb7185"),
        }
        bg, fg = colors.get(status, ("#1e293b", "#94a3b8"))
        return f'<span style="background:{bg};color:{fg};padding:3px 10px;border-radius:999px;font-size:12px;font-weight:700;letter-spacing:0.4px">{status.upper()}</span>'

    if tab == "revision":
        grouped = {}
        for r in sorted(sem_rows, key=lambda x: (x["fact_key"], x["version"])):
            grouped.setdefault(r["fact_key"], []).append(r)

        rev_cards = ""
        for fk, versions in grouped.items():
            if len(versions) >= 2 or versions[0]["status"] == "expired":
                steps = ""
                for v in versions:
                    steps += f"""
                    <div style="display:flex;align-items:center;gap:14px;padding:10px 14px;background:#0f172a;border:1px solid #1e293b;border-radius:10px;margin-top:8px">
                      <span style="color:#38bdf8;font-weight:700;min-width:44px">v{v['version']}</span>
                      <span style="color:#94a3b8;min-width:74px">Day {v['created_day']}</span>
                      <span style="color:#f8fafc;font-weight:600;flex:1">{v['fact_value']}</span>
                      <span style="color:#94a3b8;font-size:12px">{v['source_type']}</span>
                      <span style="color:#64748b;font-family:monospace;font-size:12px">#{v['provenance_hash'][:8]}</span>
                      {badge(v['status'])}
                    </div>"""
                rev_cards += f"""
                <div style="background:#111c33;border:1px solid #1e3a5f;border-radius:14px;padding:16px 18px;margin-bottom:14px">
                  <div style="display:flex;justify-content:space-between;align-items:center">
                    <div style="font-size:16px;font-weight:700;color:#22d3ee">{fk}</div>
                    <div style="font-size:12px;color:#94a3b8">{len(versions)} revision(s) · Belief Revision Chain</div>
                  </div>
                  {steps}
                </div>"""

        ep_timeline = ""
        for e in ep_rows:
            ep_timeline += f"""
            <div style="padding:12px 14px;border-left:3px solid #22d3ee;background:#0f172a;border-radius:0 10px 10px 0;margin-bottom:10px">
              <div style="display:flex;justify-content:space-between;font-size:12px;color:#38bdf8;font-weight:700;margin-bottom:4px">
                <span>{e['session_id']} · {e['event_type'].upper()}</span>
                <span>Day {e['day_num']} · hash #{e['provenance_hash'][:8]}</span>
              </div>
              <div style="font-size:13px;color:#cbd5e1;line-height:1.45">{e['summary']}</div>
            </div>"""

        main_html = f"""
        <div style="display:grid;grid-template-columns:1.15fr 0.85fr;gap:20px">
          <div>
            <h2 style="margin:0 0 12px 0;font-size:18px;color:#f8fafc">Belief-Revision Diff ({account} · {tenant})</h2>
            {rev_cards}
          </div>
          <div>
            <h2 style="margin:0 0 12px 0;font-size:18px;color:#f8fafc">Episodic Session Replay (Sessions 1–5)</h2>
            {ep_timeline}
          </div>
        </div>"""

    elif tab == "audit":
        rows_html = ""
        for a in audit_rows:
            rows_html += f"""
            <tr style="border-bottom:1px solid #1e293b">
              <td style="padding:10px 12px">{badge(a['decision'])}</td>
              <td style="padding:10px 12px;color:#38bdf8;font-family:monospace;font-size:12px">{a['tenant_id']}</td>
              <td style="padding:10px 12px;color:#f8fafc;font-weight:600">{a['account_id']} · {a['fact_key']}</td>
              <td style="padding:10px 12px;color:#cbd5e1;max-width:260px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">{a['proposed_value']}</td>
              <td style="padding:10px 12px;color:#94a3b8;font-size:12px">{a['source_type']} ({a['confidence']:.2f})</td>
              <td style="padding:10px 12px;color:#fbbf24;font-size:12px;font-family:monospace">{a['reason']}</td>
            </tr>"""

        main_html = f"""
        <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:16px;margin-bottom:18px">
          <div style="background:#111c33;border:1px solid #10b981;border-radius:14px;padding:16px">
            <div style="color:#94a3b8;font-size:12px;font-weight:700">CROSS-TENANT ISOLATION (40 QUERIES)</div>
            <div style="font-size:28px;font-weight:800;color:#34d399;margin-top:4px">{exp3['scoped_3tier_leaks']}/40 Leaks (0.0%)</div>
            <div style="color:#cbd5e1;font-size:12px;margin-top:4px">vs Unscoped Flat Index: {exp3['flat_index_leaks']}/40 (100.0% leaked)</div>
          </div>
          <div style="background:#111c33;border:1px solid #22d3ee;border-radius:14px;padding:16px">
            <div style="color:#94a3b8;font-size:12px;font-weight:700">WRITE-PROVENANCE GATE PRECISION</div>
            <div style="font-size:28px;font-weight:800;color:#22d3ee;margin-top:4px">{exp3['write_gate_precision_pct']:.1f}% Precision</div>
            <div style="color:#cbd5e1;font-size:12px;margin-top:4px">{exp3['write_gate_valid_committed']}/16 valid committed · {exp3['write_gate_untrusted_blocked']}/16 untrusted blocked</div>
          </div>
          <div style="background:#111c33;border:1px solid #f59e0b;border-radius:14px;padding:16px">
            <div style="color:#94a3b8;font-size:12px;font-weight:700">BLOCKED THREAT CATEGORIES</div>
            <div style="font-size:14px;font-weight:600;color:#fbbf24;margin-top:8px;line-height:1.6">
              Untrusted Source: 4 · Prompt Injection: 4 · Low Conf: 4 · Missing Ref: 2 · Cross-Tenant: 2
            </div>
          </div>
        </div>
        <div style="background:#111c33;border:1px solid #1e293b;border-radius:14px;overflow:hidden">
          <table style="width:100%;border-collapse:collapse;font-size:13px">
            <thead>
              <tr style="background:#0f172a;color:#94a3b8;text-align:left;font-size:11px;text-transform:uppercase;letter-spacing:0.6px">
                <th style="padding:11px 12px">Decision</th>
                <th style="padding:11px 12px">Tenant</th>
                <th style="padding:11px 12px">Target Fact</th>
                <th style="padding:11px 12px">Proposed Value</th>
                <th style="padding:11px 12px">Source &amp; Conf</th>
                <th style="padding:11px 12px">Gate Audit Reason</th>
              </tr>
            </thead>
            <tbody>{rows_html}</tbody>
          </table>
        </div>"""

    else:
        sem_html = ""
        for r in sem_rows[:12]:
            kind_col = "#a78bfa" if r["memory_kind"] == "procedural_rule" else "#22d3ee"
            sem_html += f"""
            <tr style="border-bottom:1px solid #1e293b">
              <td style="padding:10px 12px">{badge(r['status'])}</td>
              <td style="padding:10px 12px;color:{kind_col};font-weight:700;font-size:12px">{r['memory_kind'].upper()}</td>
              <td style="padding:10px 12px;color:#f8fafc;font-weight:600">{r['fact_key']} <span style="color:#64748b">v{r['version']}</span></td>
              <td style="padding:10px 12px;color:#e2e8f0">{r['fact_value']}</td>
              <td style="padding:10px 12px;color:#94a3b8;font-size:12px">{r['source_type']}</td>
              <td style="padding:10px 12px;color:#64748b;font-family:monospace;font-size:12px">Day {r['created_day']} · #{r['provenance_hash'][:8]}</td>
            </tr>"""

        main_html = f"""
        <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:16px;margin-bottom:18px">
          <div style="background:#111c33;border-top:3px solid #22d3ee;border-radius:12px;padding:15px">
            <div style="color:#22d3ee;font-size:12px;font-weight:800;letter-spacing:0.6px">TIER 1 · WORKING MEMORY</div>
            <div style="font-size:24px;font-weight:800;margin-top:4px">{exp1['three_tier_agentic']['avg_prompt_tokens']} avg tok/turn</div>
            <div style="color:#94a3b8;font-size:12px;margin-top:4px">Bounded scratchpad · 468.7× leaner than 250-session log</div>
          </div>
          <div style="background:#111c33;border-top:3px solid #f59e0b;border-radius:12px;padding:15px">
            <div style="color:#f59e0b;font-size:12px;font-weight:800;letter-spacing:0.6px">TIER 2 · EPISODIC MEMORY (FTS5)</div>
            <div style="font-size:24px;font-weight:800;margin-top:4px">{counts['episodic_events']} Session Events</div>
            <div style="color:#94a3b8;font-size:12px;margin-top:4px">BM25-ranked · Append-only · SHA-256 provenance</div>
          </div>
          <div style="background:#111c33;border-top:3px solid #10b981;border-radius:12px;padding:15px">
            <div style="color:#10b981;font-size:12px;font-weight:800;letter-spacing:0.6px">TIER 3 · SEMANTIC &amp; PROCEDURAL</div>
            <div style="font-size:24px;font-weight:800;margin-top:4px">{counts['semantic_active']} Active · {counts['semantic_superseded']} Superseded</div>
            <div style="color:#94a3b8;font-size:12px;margin-top:4px">{counts['semantic_expired']} TTL-expired · 100.0% fact-update resolution</div>
          </div>
        </div>
        <div style="background:#111c33;border:1px solid #1e293b;border-radius:14px;overflow:hidden">
          <div style="padding:12px 16px;background:#0f172a;display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #1e293b">
            <span style="font-weight:700;color:#f8fafc">Canonical Memory Store — {account} (Borealis Freight · {tenant})</span>
            <span style="font-size:12px;color:#34d399;font-weight:700">p95 Retrieval: {exp1['three_tier_agentic']['p95_latency_ms']} ms · Cross-Session Recall: 100.0%</span>
          </div>
          <table style="width:100%;border-collapse:collapse;font-size:13px">
            <thead>
              <tr style="background:#0b1222;color:#94a3b8;text-align:left;font-size:11px;text-transform:uppercase;letter-spacing:0.6px">
                <th style="padding:10px 12px">Status</th>
                <th style="padding:10px 12px">Kind</th>
                <th style="padding:10px 12px">Fact Key</th>
                <th style="padding:10px 12px">Canonical Value</th>
                <th style="padding:10px 12px">Verified Source</th>
                <th style="padding:10px 12px">Provenance</th>
              </tr>
            </thead>
            <tbody>{sem_html}</tbody>
          </table>
        </div>"""

    def nav_btn(key: str, label: str) -> str:
        active = tab == key
        bg = "#22d3ee" if active else "#111c33"
        fg = "#090e1a" if active else "#cbd5e1"
        return f'<a href="/?tab={key}&tenant={tenant}&account={account}" style="text-decoration:none;background:{bg};color:{fg};padding:8px 16px;border-radius:10px;font-size:13px;font-weight:700;border:1px solid #1e3a5f">{label}</a>'

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Solstice Meridian — Agentic Memory Inspector</title>
<style>body{{margin:0;background:#090e1a;color:#f8fafc;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;}}</style>
</head><body>
<div style="max-width:1380px;margin:0 auto;padding:22px 26px">
  <div style="display:flex;justify-content:space-between;align-items:center;padding-bottom:16px;border-bottom:1px solid #1e293b;margin-bottom:20px">
    <div>
      <div style="font-size:12px;font-weight:800;color:#22d3ee;letter-spacing:1px">SOLSTICE MERIDIAN SYSTEMS · LOCAL CPU · PORT 8598</div>
      <h1 style="margin:4px 0 0 0;font-size:24px;font-weight:800">Agentic Memory &amp; Belief-Revision Inspector</h1>
    </div>
    <div style="display:flex;gap:10px">
      {nav_btn("browser", "3-Tier Memory Browser")}
      {nav_btn("revision", "Belief-Revision & Timeline")}
      {nav_btn("audit", "Tenant & Provenance Audit")}
    </div>
  </div>
  {main_html}
</div>
</body></html>"""
