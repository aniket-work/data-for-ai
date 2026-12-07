# SPDX-License-Identifier: MIT
"""Shared helpers: paths, the local LLM client (OpenAI-compatible), embeddings and chunking."""
from __future__ import annotations

import json
import os
import re
import time
import urllib.request
import warnings
from dataclasses import dataclass, field
from pathlib import Path

warnings.filterwarnings("ignore")
os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
ROOT = Path(__file__).resolve().parents[1]
if any((ROOT / ".runtime" / "models").glob("*bge-small*")):
    os.environ.setdefault("HF_HUB_OFFLINE", "1")   # the embedding model is cached: no network calls
DOCS = ROOT / "docs"
INDEX = ROOT / "index"
CHECKS = ROOT / "checks"
LLM_BASE = os.environ.get("LLM_BASE_URL", "http://127.0.0.1:8094/v1").rstrip("/")
LLM_MODEL = os.environ.get("LLM_MODEL", "local")
EMBED_MODEL = "BAAI/bge-small-en-v1.5"
BLUE, GOLD, SLATE = "#6C9BD2", "#F2B33D", "#94A3B8"   # vector RAG, GraphRAG, muted


@dataclass
class Usage:
    calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    seconds: float = 0.0
    log: list = field(default_factory=list)

    def add(self, other: "Usage") -> None:
        self.calls += other.calls; self.prompt_tokens += other.prompt_tokens
        self.completion_tokens += other.completion_tokens; self.seconds += other.seconds

    @property
    def tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens

    def short(self) -> str:
        return f"{self.calls} LLM call{'s' if self.calls != 1 else ''} · {self.tokens:,} tokens · {self.seconds:.1f} s"

    def as_dict(self) -> dict:
        return {"llm_calls": self.calls, "prompt_tokens": self.prompt_tokens,
                "completion_tokens": self.completion_tokens, "seconds": round(self.seconds, 2)}


def chat(messages: list[dict], usage: Usage | None = None, max_tokens: int = 600, schema: dict | None = None) -> str:
    """One chat completion against the local OpenAI-compatible server (temperature 0)."""
    body = {"model": LLM_MODEL, "messages": messages, "temperature": 0, "seed": 34, "max_tokens": max_tokens}
    if schema is not None:
        body["response_format"] = {"type": "json_schema", "json_schema": {"name": "out", "schema": schema}}
    req = urllib.request.Request(f"{LLM_BASE}/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json",
                                          "Authorization": "Bearer " + os.environ.get("LLM_API_KEY", "local")})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=600) as resp:
            out = json.loads(resp.read().decode())
    except OSError as exc:
        raise SystemExit(f"error: no local LLM at {LLM_BASE} ({exc.__class__.__name__}); "
                         "start an OpenAI-compatible server (see README)") from None
    dt = time.time() - t0
    u = out.get("usage") or {}
    if usage is not None:
        usage.calls += 1; usage.prompt_tokens += int(u.get("prompt_tokens") or 0)
        usage.completion_tokens += int(u.get("completion_tokens") or 0); usage.seconds += dt
    return (out["choices"][0]["message"].get("content") or "").strip()


def chat_json(messages: list[dict], schema: dict, usage: Usage | None = None, max_tokens: int = 900) -> dict:
    text = chat(messages, usage, max_tokens, schema)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)
        try:
            return json.loads(m.group(0)) if m else {}
        except json.JSONDecodeError:
            return {}


_EMB = None


def embedder():
    global _EMB
    if _EMB is None:
        from fastembed import TextEmbedding
        _EMB = TextEmbedding(EMBED_MODEL, cache_dir=str(ROOT / ".runtime" / "models"))
    return _EMB


def embed_passages(texts: list[str]) -> list[list[float]]:
    return [v.tolist() for v in embedder().passage_embed(texts)]


def embed_query(text: str) -> list[float]:
    return next(iter(embedder().query_embed([text]))).tolist()


def load_chunks(max_words: int = 220) -> list[dict]:
    """Split each document into chunks of whole paragraphs (at most ~max_words words each)."""
    chunks = []
    for path in sorted(DOCS.glob("*.md")):
        text = path.read_text(encoding="utf-8").strip()
        title = text.splitlines()[0].lstrip("# ").strip()
        paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
        cur: list[str] = []
        parts: list[str] = []
        for p in paras:
            if cur and len(" ".join(cur + [p]).split()) > max_words:
                parts.append("\n\n".join(cur)); cur = []
            cur.append(p)
        if cur:
            parts.append("\n\n".join(cur))
        for i, body in enumerate(parts):
            if i and not body.startswith("#"):
                body = f"# {title} (continued)\n\n{body}"
            chunks.append({"id": f"{path.stem}#{i}", "doc": path.stem, "title": title, "text": body})
    return chunks


def load_questions() -> list[dict]:
    import yaml
    return yaml.safe_load((CHECKS / "questions.yaml").read_text(encoding="utf-8"))["questions"]


def score(answer: str, q: dict) -> dict:
    """Automatic answer check: which expected facts appear, and whether a wrong item is claimed."""
    found = [f["label"] for f in q["facts"] if re.search(f["pattern"], answer, re.I | re.S)]
    wrong = []
    for w in q.get("wrong") or []:
        for m in re.finditer(w["pattern"], answer, re.I):
            around = answer[max(0, m.start() - 90): m.end() + 90]
            if not re.search(w.get("unless", r"$^"), around, re.I):
                wrong.append(w["label"]); break
    n = len(q["facts"])
    return {"found": found, "missing": [f["label"] for f in q["facts"] if f["label"] not in found],
            "wrong": wrong, "score": len(found), "of": n, "pass": len(found) == n and not wrong}
