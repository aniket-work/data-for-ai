"""Local Hybrid Audio/Video RAG Knowledge Base (BM25 + TF-IDF Cosine + RRF) with [MM:SS] speaker citations."""
import json
import re
import time
from pathlib import Path
import numpy as np
from rank_bm25 import BM25Okapi
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

BASE = Path(__file__).resolve().parent.parent
TRANSCRIPTS_DIR = BASE / "outputs/transcripts"
OUT = BASE / "outputs"


def tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


class AudioVideoRAG:
    def __init__(self, transcripts_dir: Path = TRANSCRIPTS_DIR):
        self.chunks: list[dict] = []
        self._load_markdown(transcripts_dir)
        corpus_tokens = [tokenize(c["search_text"]) for c in self.chunks]
        self.bm25 = BM25Okapi(corpus_tokens)
        self.vectorizer = TfidfVectorizer(ngram_range=(1, 2), stop_words="english")
        self.tfidf = self.vectorizer.fit_transform([c["search_text"] for c in self.chunks])

    def _load_markdown(self, directory: Path):
        for md_path in sorted(directory.glob("cascadia_*.md")):
            if md_path.name.endswith(("_caption_first.md", "_hearsay_cli.md")):
                continue
            raw = md_path.read_text(encoding="utf-8")
            meta = {}
            if raw.startswith("---"):
                parts = raw.split("---", 2)
                for line in parts[1].splitlines():
                    if ":" in line:
                        k, v = line.split(":", 1)
                        meta[k.strip()] = v.strip()
                body = parts[2]
            else:
                body = raw

            doc_turns = []
            for line in body.splitlines():
                m = re.match(r"^-\s*\*\*\[(\d{2}:\d{2})\]\s*([^:]+):\*\*\s*(.+)$", line.strip())
                if not m:
                    continue
                ts, speaker, text = m.group(1), m.group(2).strip(), m.group(3).strip()
                # Merge consecutive lines by the same speaker into a full speaker turn (keeping first timestamp)
                if doc_turns and doc_turns[-1]["speaker"] == speaker and meta.get("source_type") != "lecture_video":
                    doc_turns[-1]["text"] += " " + text
                else:
                    doc_turns.append({"timestamp": ts, "speaker": speaker, "text": text})
            for t in doc_turns:
                self.chunks.append({
                    "doc_id": meta.get("id", md_path.stem),
                    "title": meta.get("title", md_path.stem),
                    "source_type": meta.get("source_type", "audio"),
                    "media_file": meta.get("media_file", ""),
                    "timestamp": t["timestamp"],
                    "speaker": t["speaker"],
                    "text": t["text"],
                    "citation": f"[{meta.get('media_file', md_path.stem)} @ {t['timestamp']} · {t['speaker']}]",
                    "search_text": f"{meta.get('title', '')} {t['speaker']} {t['text']}",
                })

    def search(self, query: str, top_k: int = 3, source_type: str | None = None, speaker: str | None = None) -> dict:
        t0 = time.perf_counter()
        q_toks = tokenize(query)
        bm25_scores = self.bm25.get_scores(q_toks)
        q_vec = self.vectorizer.transform([query])
        vec_scores = cosine_similarity(q_vec, self.tfidf)[0]

        bm25_rank = np.argsort(-bm25_scores)
        vec_rank = np.argsort(-vec_scores)
        rrf_k = 60
        rrf = np.zeros(len(self.chunks), dtype=np.float64)
        for rank_i, idx in enumerate(bm25_rank):
            rrf[idx] += 1.0 / (rrf_k + rank_i + 1)
        for rank_i, idx in enumerate(vec_rank):
            rrf[idx] += 1.0 / (rrf_k + rank_i + 1)

        order = np.argsort(-rrf)
        hits = []
        for idx in order:
            c = self.chunks[int(idx)]
            if source_type and source_type != "all" and c["source_type"] != source_type:
                continue
            if speaker and speaker != "all" and c["speaker"].lower() != speaker.lower():
                continue
            hits.append({
                **{k: v for k, v in c.items() if k != "search_text"},
                "rrf_score": round(float(rrf[idx]), 5),
                "bm25_score": round(float(bm25_scores[idx]), 3),
                "tfidf_score": round(float(vec_scores[idx]), 3),
            })
            if len(hits) >= top_k:
                break

        latency_ms = (time.perf_counter() - t0) * 1000.0
        answer = ""
        if hits:
            top = hits[0]
            answer = f"{top['speaker']} ({top['media_file']} at [{top['timestamp']}]): {top['text']}"
        return {
            "query": query,
            "latency_ms": round(latency_ms, 2),
            "total_indexed_chunks": len(self.chunks),
            "grounded_answer": answer,
            "hits": hits,
        }


def run_eval():
    kb = AudioVideoRAG()
    queries = [
        {
            "query": "Why did Cascadia switch to faster-whisper with int8 quantization?",
            "expected_doc": "cascadia_podcast_ep14",
            "expected_speaker": "Maya Chen",
        },
        {
            "query": "What should we check about pyannote diarization model licenses?",
            "expected_doc": "cascadia_design_review",
            "expected_speaker": "Marcus Patel",
        },
        {
            "query": "What consent and copyright rules apply before indexing meetings or podcasts?",
            "expected_doc": "cascadia_design_review",
            "expected_speaker": "Priya Nair",
        },
        {
            "query": "How does hearsay avoid local inference on YouTube videos with captions?",
            "expected_doc": "cascadia_podcast_ep14",
            "expected_speaker": "Maya Chen",
        },
        {
            "query": "How does WhisperX achieve millisecond word boundaries?",
            "expected_doc": "cascadia_lecture_clip",
            "expected_speaker": "Prof. Lin",
        },
        {
            "query": "Why combine voice activity detection with word timestamps in classrooms?",
            "expected_doc": "cascadia_lecture_clip",
            "expected_speaker": "Prof. Lin",
        },
    ]

    rows = []
    doc_hits = 0
    spk_hits = 0
    for q in queries:
        res = kb.search(q["query"], top_k=3)
        top1 = res["hits"][0]
        d_ok = top1["doc_id"] == q["expected_doc"]
        s_ok = top1["speaker"] == q["expected_speaker"]
        doc_hits += int(d_ok)
        spk_hits += int(s_ok)
        rows.append({
            "query": q["query"],
            "expected_doc": q["expected_doc"],
            "expected_speaker": q["expected_speaker"],
            "top1_doc": top1["doc_id"],
            "top1_speaker": top1["speaker"],
            "top1_timestamp": top1["timestamp"],
            "top1_snippet": top1["text"],
            "doc_hit": d_ok,
            "speaker_hit": s_ok,
            "latency_ms": res["latency_ms"],
        })

    avg_ms = round(float(np.mean([r["latency_ms"] for r in rows])), 2)
    report = {
        "indexed_chunks": len(kb.chunks),
        "queries_evaluated": len(queries),
        "top1_doc_recall_pct": round(doc_hits / len(queries) * 100.0, 1),
        "top1_speaker_citation_pct": round(spk_hits / len(queries) * 100.0, 1),
        "avg_query_latency_ms": avg_ms,
        "results": rows,
    }
    (OUT / "rag_eval.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    run_eval()
