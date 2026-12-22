"""Cascadia Soundworks Audio/Video RAG Workbench (FastAPI on port 8577)."""
import json
from pathlib import Path
from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse
from rag_kb import AudioVideoRAG

BASE = Path(__file__).resolve().parent.parent
OUT = BASE / "outputs"

app = FastAPI(title="Cascadia Soundworks · Audio/Video RAG Workbench")
kb = AudioVideoRAG()


def load_json(name: str) -> dict:
    return json.loads((OUT / name).read_text(encoding="utf-8"))


@app.get("/api/summary")
def api_summary():
    return {
        "whisper": load_json("whisper_benchmark.json"),
        "diarization": load_json("diarization_alignment.json"),
        "hearsay": load_json("hearsay_benchmark.json"),
        "rag_eval": load_json("rag_eval.json"),
    }


@app.get("/api/search")
def api_search(
    q: str = Query("What should we check about pyannote diarization model licenses?"),
    source_type: str = Query("all"),
    speaker: str = Query("all"),
):
    return kb.search(q, top_k=3, source_type=source_type, speaker=speaker)


@app.get("/", response_class=HTMLResponse)
def index(tab: str = Query("rag"), q: str = Query("What should we check about pyannote diarization model licenses?")):
    wb = load_json("whisper_benchmark.json")
    diar = load_json("diarization_alignment.json")
    hs = load_json("hearsay_benchmark.json")
    rag_eval = load_json("rag_eval.json")
    search_res = kb.search(q, top_k=3)

    bench_rows = "".join(
        f"<tr><td>{r['name']}</td><td>{r['total_transcribe_sec']:.2f}s</td><td>{r['rtf']:.4f}</td>"
        f"<td class='em'>{r['speedup_vs_openai']:.2f}x</td><td>{r['wer_pct']:.2f}%</td></tr>"
        for r in wb["results"]
    )

    diar_rows = "".join(
        f"<tr><td>{r['title']}</td><td>{r['num_speakers']}</td><td>{r['total_words_aligned']}</td>"
        f"<td>{r['coarse_segment_avg_sec']}s -> {r['word_level_avg_sec']}s</td>"
        f"<td>{r['turn_start_mae_ms']} ms</td><td class='em'>{r['speaker_turn_accuracy_pct']}%</td>"
        f"<td>{r['diarization_error_rate_pct']}%</td></tr>"
        for r in diar["records"]
    )

    hit_cards = "".join(
        f"""<div class='hit'>
          <div class='hit-head'>
            <span class='badge em-bg'>[{h['timestamp']}]</span>
            <span class='badge vi-bg'>{h['speaker']}</span>
            <span class='muted'>{h['media_file']} · {h['source_type']}</span>
            <span class='score'>RRF {h['rrf_score']:.4f}</span>
          </div>
          <div class='hit-text'>"{h['text']}"</div>
        </div>"""
        for h in search_res["hits"]
    )

    timeline_turns = "".join(
        f"<div class='turn'><span class='badge em-bg'>[{int(t['start'])//60:02d}:{int(t['start'])%60:02d}]</span> "
        f"<span class='badge vi-bg'>{t['predicted_speaker']}</span> <span>{t['text']}</span></div>"
        for t in diar["records"][1]["turns"][:6]
    )

    show_rag = "block" if tab == "rag" else "none"
    show_bench = "block" if tab == "bench" else "none"

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>Cascadia Soundworks · Audio &amp; Video RAG Workbench (Port 8577)</title>
<style>
  body {{ margin:0; font-family: 'DejaVu Sans', system-ui, sans-serif; background:#0B1120; color:#F8FAFC; }}
  .topbar {{ height:6px; background:linear-gradient(90deg, #10B981 0%, #A855F7 100%); }}
  .wrap {{ max-width:1760px; margin:0 auto; padding:26px 42px; }}
  .header {{ display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid #263554; padding-bottom:18px; margin-bottom:22px; }}
  h1 {{ margin:0; font-size:28px; }}
  .sub {{ color:#94A3B8; font-size:15px; margin-top:4px; }}
  .tabs a {{ text-decoration:none; color:#CBD5E1; background:#131C31; border:1px solid #263554; padding:10px 18px; border-radius:10px; margin-left:10px; font-weight:700; font-size:14px; }}
  .tabs a.active {{ background:#10B981; color:#0B1120; border-color:#10B981; }}
  .kpis {{ display:grid; grid-template-columns:repeat(4,1fr); gap:18px; margin-bottom:22px; }}
  .kpi {{ background:#131C31; border:1px solid #263554; border-top:4px solid #10B981; border-radius:14px; padding:16px 20px; }}
  .kpi.vi {{ border-top-color:#A855F7; }}
  .kpi .val {{ font-size:30px; font-weight:800; color:#10B981; }}
  .kpi.vi .val {{ color:#A855F7; }}
  .kpi .lbl {{ color:#94A3B8; font-size:13px; margin-top:4px; }}
  .grid2 {{ display:grid; grid-template-columns:1.25fr 0.75fr; gap:22px; }}
  .card {{ background:#131C31; border:1px solid #263554; border-radius:14px; padding:20px 24px; margin-bottom:20px; }}
  .card h2 {{ margin:0 0 14px 0; font-size:19px; color:#F8FAFC; }}
  form.search {{ display:flex; gap:10px; margin-bottom:16px; }}
  form.search input {{ flex:1; background:#0B1120; border:1px solid #334155; color:#F8FAFC; padding:12px 16px; border-radius:10px; font-size:15px; }}
  form.search button {{ background:#10B981; color:#0B1120; border:none; padding:12px 22px; border-radius:10px; font-weight:800; cursor:pointer; font-size:15px; }}
  .hit {{ background:#0F172A; border:1px solid #263554; border-left:4px solid #10B981; border-radius:10px; padding:14px 16px; margin-bottom:12px; }}
  .hit-head {{ display:flex; align-items:center; gap:10px; margin-bottom:8px; font-size:13px; }}
  .hit-text {{ font-size:15px; line-height:1.45; color:#E2E8F0; }}
  .badge {{ padding:3px 9px; border-radius:6px; font-weight:700; font-size:12px; }}
  .em-bg {{ background:#064E3B; color:#34D399; }}
  .vi-bg {{ background:#3B0764; color:#D8B4FE; }}
  .score {{ margin-left:auto; color:#94A3B8; font-family:monospace; }}
  .muted {{ color:#94A3B8; }}
  .em {{ color:#10B981; font-weight:700; }}
  table {{ width:100%; border-collapse:collapse; font-size:14px; }}
  th, td {{ text-align:left; padding:11px 12px; border-bottom:1px solid #1E293B; }}
  th {{ color:#10B981; background:#0F172A; }}
  .warn {{ background:#1E1B4B; border:1px solid #7C3AED; border-left:5px solid #A855F7; border-radius:12px; padding:14px 18px; margin-bottom:14px; font-size:14px; line-height:1.45; }}
  .turn {{ background:#0F172A; border:1px solid #1E293B; border-radius:8px; padding:9px 12px; margin-bottom:8px; font-size:13.5px; line-height:1.4; }}
</style>
</head>
<body>
<div class="topbar"></div>
<div class="wrap">
  <div class="header">
    <div>
      <h1>Cascadia Soundworks · Audio &amp; Video RAG Workbench</h1>
      <div class="sub">Local CPU Pipeline: faster-whisper (CTranslate2) · Word-Level Alignment &amp; Diarization · hearsay Markdown · Hybrid RAG (Port 8577)</div>
    </div>
    <div class="tabs">
      <a href="/?tab=rag" class="{'active' if tab == 'rag' else ''}">Search &amp; Citations</a>
      <a href="/?tab=bench" class="{'active' if tab == 'bench' else ''}">Benchmarks &amp; Diarization</a>
    </div>
  </div>

  <div class="kpis">
    <div class="kpi"><div class="val">5.11x</div><div class="lbl">faster-whisper int8 + VAD speedup (4.84s vs 24.72s, 4.45% WER)</div></div>
    <div class="kpi vi"><div class="val">91.7% - 100%</div><div class="lbl">Open-license local speaker attribution (0.0% - 1.2% DER)</div></div>
    <div class="kpi"><div class="val">0.30 ms</div><div class="lbl">hearsay caption-first ingest vs 2.85s local Whisper fallback</div></div>
    <div class="kpi vi"><div class="val">{rag_eval['top1_doc_recall_pct']}%</div><div class="lbl">Top-1 source &amp; speaker citation recall ({rag_eval['avg_query_latency_ms']} ms avg)</div></div>
  </div>

  <div style="display:{show_rag}">
    <div class="grid2">
      <div class="card">
        <h2>Interactive Audio/Video RAG Search (BM25 + TF-IDF + RRF)</h2>
        <form class="search" method="get" action="/">
          <input type="hidden" name="tab" value="rag"/>
          <input name="q" value="{q}"/>
          <button type="submit">Search Transcripts</button>
        </form>
        <div class="muted" style="margin-bottom:12px;font-size:13px;">
          Indexed {search_res['total_indexed_chunks']} speaker-attributed turns across Podcast Ep 14, Design Review Meeting, and CS 482 Lecture Video · Query latency: <strong class="em">{search_res['latency_ms']} ms</strong>
        </div>
        {hit_cards}
      </div>
      <div>
        <div class="card">
          <h2>Compliance &amp; Licensing Guardrails</h2>
          <div class="warn">
            <strong>1. Diarization Model Licensing:</strong> Before deploying neural diarizers such as <code>pyannote/speaker-diarization-3.1</code>, verify gated Hugging Face terms and commercial license permissions. For zero-token offline runs, use open-license acoustic clustering.
          </div>
          <div class="warn">
            <strong>2. Content Rights &amp; Recording Consent:</strong> Confirm you hold legal rights to process every podcast, YouTube video, lecture, or meeting recording (copyright, platform ToS, and participant recording consent).
          </div>
        </div>
        <div class="card">
          <h2>Sample Diarized Meeting Timeline (Design Review)</h2>
          {timeline_turns}
        </div>
      </div>
    </div>
  </div>

  <div style="display:{show_bench}">
    <div class="card">
      <h2>1. Local CPU Transcription Benchmark (153.7s Audio · base.en · 4 Threads)</h2>
      <table>
        <thead><tr><th>Engine &amp; Config</th><th>Total Time</th><th>RTF</th><th>Speedup</th><th>WER</th></tr></thead>
        <tbody>{bench_rows}</tbody>
      </table>
    </div>
    <div class="card">
      <h2>2. Word-Level Alignment &amp; Open-License Speaker Diarization</h2>
      <table>
        <thead><tr><th>Recording</th><th>Speakers</th><th>Aligned Words</th><th>Avg Span (Coarse -> Word)</th><th>Turn-Start MAE</th><th>Turn Accuracy</th><th>DER</th></tr></thead>
        <tbody>{diar_rows}</tbody>
      </table>
    </div>
  </div>
</div>
</body>
</html>"""


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8577)
