# SPDX-License-Identifier: MIT
"""Shared helpers: the local LLM client, the console, colours and number checks."""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path

from rich.console import Console

ROOT = Path(__file__).resolve().parents[1]
LLM = os.environ.get("LLM_BASE_URL", "http://127.0.0.1:8095/v1").rstrip("/")
LLM_MODEL = os.environ.get("LLM_MODEL", "qwen3-4b-instruct")
TEMPERATURE = float(os.environ.get("LLM_TEMPERATURE", "0.3"))
# Generated SQL can be anything (a runaway cross join, say), so every query runs with a memory cap and a timeout.
SAFE_DUCKDB = {"memory_limit": "1GB", "threads": 2}
QUERY_TIMEOUT_S = 30
SAFFRON, LAVENDER, SLATE, WHITE = "#F5A524", "#B79CED", "#94A3B8", "#F8FAFC"
console = Console(width=int(os.environ.get("AGENT_WIDTH", "150")), highlight=False,
                  force_terminal=sys.stdout.isatty() or None)


class Usage:
    def __init__(self) -> None:
        self.calls = 0
        self.prompt = 0
        self.completion = 0
        self.seconds = 0.0

    def as_dict(self) -> dict:
        return {"llm_calls": self.calls, "prompt_tokens": self.prompt, "completion_tokens": self.completion,
                "llm_seconds": round(self.seconds, 1)}


def chat(messages: list[dict], usage: Usage, tools: list[dict] | None = None, seed: int = 1,
         max_tokens: int = 700) -> dict:
    body = {"model": LLM_MODEL, "messages": messages, "temperature": TEMPERATURE, "seed": seed, "max_tokens": max_tokens}
    if tools:
        body["tools"] = tools
    req = urllib.request.Request(LLM + "/chat/completions", data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer local"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=900) as resp:
        data = json.loads(resp.read().decode())
    usage.calls += 1
    usage.seconds += time.time() - t0
    u = data.get("usage") or {}
    usage.prompt += int(u.get("prompt_tokens") or 0)
    usage.completion += int(u.get("completion_tokens") or 0)
    return data["choices"][0]["message"]


NUM = re.compile(r"(?<![\w.])\$?(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)(\s*%)?")


def answer_numbers(text: str) -> list[tuple[str, float, bool]]:
    out = []
    for m in NUM.finditer(text or ""):
        v = float(m.group(1).replace(",", ""))
        out.append((m.group(0).strip(), v, bool(m.group(2))))
    return out


def ungrounded(answer: str, tool_values: list[float]) -> list[str]:
    """Numbers in the answer that do not appear (after rounding) in any tool result."""
    bad = []
    for raw, v, pct in answer_numbers(answer):
        if (2000 <= v <= 2100 and float(v).is_integer()) or v in (1, 2, 3, 4) or re.fullmatch(r"20\d\d-\d\d", raw):
            continue
        cands = [v / 100] if pct else [v, v / 100]
        ok = False
        for c in cands:
            for k in tool_values:
                tol = 0.0006 if abs(k) < 1.5 else max(0.006, abs(k) * 0.0006)
                if abs(c - k) <= tol:
                    ok = True
                    break
            if ok:
                break
        if not ok:
            bad.append(raw)
    return bad


def flat_numbers(obj) -> list[float]:
    out: list[float] = []
    if isinstance(obj, bool):
        return out
    if isinstance(obj, (int, float)):
        out.append(float(obj))
    elif isinstance(obj, str):
        try:
            out.append(float(obj.replace(",", "")))
        except ValueError:
            pass
    elif isinstance(obj, dict):
        for v in obj.values():
            out += flat_numbers(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            out += flat_numbers(v)
    return out
