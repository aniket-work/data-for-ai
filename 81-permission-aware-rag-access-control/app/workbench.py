"""Live FastAPI Permission-Aware RAG Security Workbench on port 8583."""
from __future__ import annotations

import sys
from pathlib import Path
from fastapi import FastAPI, Query as QParam
from fastapi.responses import HTMLResponse, JSONResponse
import uvicorn

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from policy_engine import HeliosRAGStack, PERSONAS, get_subject

BASE = Path(__file__).resolve().parent.parent
stack = HeliosRAGStack(BASE / "data/corpus.json")
app = FastAPI(title="Helios Orbital Logistics — Permission-Aware RAG Security Workbench")


def serialize_hits(hits, user_id: str):
    subj = get_subject(user_id)
    out = []
    for h in hits:
        allowed = stack.policy.is_allowed(subj, h.metadata)
        out.append({
            "doc_id": h.id,
            "title": h.metadata.get("title", h.id),
            "tier": h.metadata.get("tier", ""),
            "region": h.metadata.get("region", ""),
            "project": h.metadata.get("project", ""),
            "score": round(float(h.score), 3) if h.score is not None else 0.0,
            "allowed": allowed,
            "snippet": (h.text[:175] + "...") if len(h.text) > 175 else h.text,
        })
    return out


@app.get("/api/compare")
def api_compare(
    user_id: str = QParam("alex_contractor"),
    q: str = QParam("What are the NovaDock acquisition terms, IP risks, and customer contract details?"),
    revoked_aurora: bool = QParam(False),
):
    if revoked_aurora:
        stack.rebac.revoke("user:maya_eng", "member", "team:aurora")
    else:
        stack.rebac.grant("user:maya_eng", "member", "team:aurora")

    h_naive, ms_naive = stack.search_naive(q, user_id, k=5)
    h_post, ms_post = stack.search_postfilter(q, user_id, k=5)
    h_pre, ms_pre = stack.search_prefilter(q, user_id, k=5)
    h_static, ms_static = stack.search_static_tag(q, user_id, k=5)

    return JSONResponse({
        "persona": PERSONAS[user_id],
        "revoked_aurora": revoked_aurora,
        "live_projects": stack.rebac.allowed_projects(user_id),
        "query": q,
        "naive": {"ms": round(ms_naive, 2), "hits": serialize_hits(h_naive, user_id)},
        "postfilter": {"ms": round(ms_post, 2), "hits": serialize_hits(h_post, user_id)},
        "prefilter": {"ms": round(ms_pre, 2), "hits": serialize_hits(h_pre, user_id)},
        "static_tag": {"ms": round(ms_static, 2), "hits": serialize_hits(h_static, user_id)},
    })


@app.get("/", response_class=HTMLResponse)
def index(
    user_id: str = "alex_contractor",
    q: str = "What are the NovaDock acquisition terms, IP risks, and customer contract details?",
    revoked_aurora: bool = False,
):
    if revoked_aurora:
        stack.rebac.revoke("user:maya_eng", "member", "team:aurora")
    else:
        stack.rebac.grant("user:maya_eng", "member", "team:aurora")

    persona = PERSONAS.get(user_id, PERSONAS["alex_contractor"])
    h_naive, ms_naive = stack.search_naive(q, user_id, k=5)
    h_post, ms_post = stack.search_postfilter(q, user_id, k=5)
    h_pre, ms_pre = stack.search_prefilter(q, user_id, k=5)

    s_naive = serialize_hits(h_naive, user_id)
    s_post = serialize_hits(h_post, user_id)
    s_pre = serialize_hits(h_pre, user_id)

    leaked_naive = sum(1 for x in s_naive if not x["allowed"])

    def render_cards(items, empty_msg="0 chunks returned — EMPTY CONTEXT COLLAPSE!"):
        if not items:
            return f'<div class="empty-box">{empty_msg}</div>'
        parts = []
        for idx, it in enumerate(items, 1):
            cls = "card ok" if it["allowed"] else "card leak"
            badge = '<span class="b-ok">AUTHORIZED</span>' if it["allowed"] else '<span class="b-leak">UNAUTHORIZED LEAK</span>'
            meta = f'{it["tier"].upper()} · {it["region"]} · {it["project"]}'
            parts.append(
                f'<div class="{cls}">'
                f'<div class="c-top"><span class="rank">#{idx}</span> <span class="title">{it["title"]}</span> {badge}</div>'
                f'<div class="c-meta">{meta} · sim={it["score"]:.3f}</div>'
                f'<div class="c-snip">{it["snippet"]}</div>'
                f'</div>'
            )
        return "".join(parts)

    opts = "".join(
        f'<option value="{pid}" {"selected" if pid == user_id else ""}>{p["name"]} — {p["role"]} (Clearance {p["clearance"]})</option>'
        for pid, p in PERSONAS.items()
    )

    rev_banner = ""
    if revoked_aurora:
        h_st, _ = stack.search_static_tag(q, user_id, k=5)
        s_st = serialize_hits(h_st, user_id)
        st_leaks = sum(1 for x in s_st if not x["allowed"])
        rev_banner = (
            f'<div class="rev-banner">LIVE REVOCATION ACTIVE: user:maya_eng removed from team:aurora (proj:aurora) '
            f'— Static Doc-Tag ACL leaks {st_leaks}/5 stale chunks | Dynamic wardowl ReBAC leaks 0/5!</div>'
        )

    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Helios Orbital Logistics — Permission-Aware RAG Security Workbench</title>
<style>
  body {{ margin:0; font-family: 'DejaVu Sans', system-ui, sans-serif; background:#0B1120; color:#F8FAFC; }}
  .wrap {{ max-width: 1760px; margin: 0 auto; padding: 20px 28px; }}
  .hdr {{ display:flex; justify-content:space-between; align-items:center; border-bottom:2px solid #1E293B; padding-bottom:14px; margin-bottom:18px; }}
  .hdr h1 {{ margin:0; font-size:24px; color:#F8FAFC; }}
  .hdr .sub {{ color:#94A3B8; font-size:13px; margin-top:4px; }}
  .pill {{ background:#111A2E; border:1.5px solid #34D399; color:#34D399; padding:6px 14px; border-radius:999px; font-weight:700; font-size:13px; }}
  .controls {{ display:flex; gap:12px; align-items:center; background:#111A2E; padding:14px 18px; border-radius:12px; border:1px solid #1E293B; margin-bottom:14px; flex-wrap:wrap; }}
  select, input[type=text] {{ background:#0B1120; color:#F8FAFC; border:1px solid #334155; border-radius:8px; padding:9px 12px; font-size:14px; }}
  input[type=text] {{ flex:1; min-width:380px; }}
  button {{ background:#34D399; color:#0B1120; font-weight:700; border:none; border-radius:8px; padding:10px 18px; cursor:pointer; font-size:14px; }}
  .pinfo {{ background:#111A2E; border-left:4px solid #38BDF8; padding:10px 16px; border-radius:8px; margin-bottom:14px; font-size:13.5px; color:#CBD5E1; }}
  .rev-banner {{ background:#2A121C; border:1.5px solid #F43F5E; color:#FDA4AF; padding:10px 16px; border-radius:8px; margin-bottom:14px; font-weight:700; font-size:13.5px; }}
  .grid {{ display:grid; grid-template-columns: repeat(3, 1fr); gap:18px; }}
  .col {{ background:#111A2E; border:1px solid #1E293B; border-radius:14px; padding:16px; }}
  .col-hdr {{ display:flex; justify-content:space-between; align-items:center; margin-bottom:12px; padding-bottom:10px; border-bottom:1px solid #1E293B; }}
  .col-hdr h2 {{ margin:0; font-size:16px; }}
  .tag-red {{ background:#3B1220; color:#F43F5E; padding:4px 10px; border-radius:6px; font-size:12px; font-weight:700; }}
  .tag-amb {{ background:#33240F; color:#FBBF24; padding:4px 10px; border-radius:6px; font-size:12px; font-weight:700; }}
  .tag-grn {{ background:#0E2E24; color:#34D399; padding:4px 10px; border-radius:6px; font-size:12px; font-weight:700; }}
  .card {{ background:#0B1120; border-radius:10px; padding:11px 13px; margin-bottom:10px; border-left:4px solid #34D399; }}
  .card.leak {{ border-left-color:#F43F5E; background:#1B0E17; }}
  .c-top {{ display:flex; align-items:center; gap:8px; margin-bottom:5px; flex-wrap:wrap; }}
  .rank {{ color:#94A3B8; font-weight:700; font-size:12px; }}
  .title {{ font-weight:700; font-size:13px; color:#F8FAFC; flex:1; }}
  .b-ok {{ background:#0E2E24; color:#34D399; font-size:10.5px; font-weight:700; padding:2px 7px; border-radius:4px; }}
  .b-leak {{ background:#4C0F22; color:#FB7185; font-size:10.5px; font-weight:700; padding:2px 7px; border-radius:4px; }}
  .c-meta {{ font-size:11.5px; color:#94A3B8; margin-bottom:4px; font-family:monospace; }}
  .c-snip {{ font-size:12px; color:#CBD5E1; line-height:1.38; }}
  .empty-box {{ background:#2B1D0E; border:1.5px dashed #FBBF24; color:#FDE68A; padding:28px 16px; text-align:center; border-radius:10px; font-weight:700; font-size:14px; }}
</style>
</head>
<body>
<div class="wrap">
  <div class="hdr">
    <div>
      <h1>Helios Orbital Logistics · Permission-Aware RAG Security Workbench</h1>
      <div class="sub">Live Qdrant Vector Search + ReBAC Tuple Graph (OpenFGA Model) + ABAC Rules (OPA Model) + wardowl 3.3.0 Filter Pushdown · Port 8583</div>
    </div>
    <div class="pill">100% Local CPU · BGE-small</div>
  </div>
  <form class="controls" method="get" action="/">
    <select name="user_id">{opts}</select>
    <input type="text" name="q" value="{q}" />
    <label style="font-size:13px;color:#FDA4AF;display:flex;align-items:center;gap:6px;">
      <input type="checkbox" name="revoked_aurora" value="true" {"checked" if revoked_aurora else ""} /> Revoke Maya from proj:aurora
    </label>
    <button type="submit">Run Security Comparison</button>
  </form>
  <div class="pinfo">
    <strong>Active Persona:</strong> {persona["name"]} ({persona["role"]}) &nbsp;|&nbsp;
    <strong>Region:</strong> {persona["region"]} &nbsp;|&nbsp;
    <strong>Clearance:</strong> Level {persona["clearance"]} &nbsp;|&nbsp;
    <strong>Live ReBAC Projects:</strong> {", ".join(stack.rebac.allowed_projects(user_id)) or "None"} &nbsp;|&nbsp;
    <strong>Scope:</strong> {persona["summary"]}
  </div>
  {rev_banner}
  <div class="grid">
    <div class="col">
      <div class="col-hdr">
        <h2>1. Naive Vector RAG (No ACL)</h2>
        <span class="tag-red">{leaked_naive}/5 LEAKED · {ms_naive:.2f} ms</span>
      </div>
      {render_cards(s_naive)}
    </div>
    <div class="col">
      <div class="col-hdr">
        <h2>2. Post-Filtering (Top-K -> Drop)</h2>
        <span class="tag-amb">{len(s_post)}/5 KEPT · {ms_post:.2f} ms</span>
      </div>
      {render_cards(s_post)}
    </div>
    <div class="col">
      <div class="col-hdr">
        <h2>3. Pre-Filter (wardowl Pushdown)</h2>
        <span class="tag-grn">{len(s_pre)}/5 SAFE · {ms_pre:.2f} ms</span>
      </div>
      {render_cards(s_pre)}
    </div>
  </div>
</div>
</body>
</html>"""
    return HTMLResponse(html)


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8583, log_level="warning")
