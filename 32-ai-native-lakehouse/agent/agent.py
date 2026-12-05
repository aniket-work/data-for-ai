#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Northvane quality agent: a local LLM that combines lakehouse analytics with document retrieval.

  python agent/agent.py --mode warehouse "question"   only governed metrics (a classic warehouse view)
  python agent/agent.py --mode lakehouse "question"   metrics + ontology + document search

The model only chooses tools and writes the answer. Numbers come from Saiku
(OSSIE metrics over Iceberg + Delta); causes and fixes come from the active
service documents in LanceDB. A runtime grounding check rejects any final
answer whose numbers do not appear in a tool result.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.request
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parent))

from rich.console import Console  # noqa: E402
from rich.panel import Panel  # noqa: E402

from tools import SCHEMAS, Tools  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "checks" / "agent_runs"
LLM = os.environ.get("LLM_BASE_URL", "http://127.0.0.1:8092/v1").rstrip("/")
LLM_MODEL = os.environ.get("LLM_MODEL", "qwen3-4b-instruct")
console = Console(width=int(os.environ.get("AGENT_WIDTH", "118")), force_terminal=sys.stdout.isatty() or None)

PROMPTS = {
    "warehouse": (
        "You are the quality analyst agent of Northvane Appliances. You can only query governed metrics "
        "(query_metrics) from the data warehouse. Call the tool first. Answer with the numbers from the tool. "
        "If the question asks for a cause or a fix that the metrics cannot show, say plainly that the warehouse "
        "data does not contain it. Use at most 120 words. Plain text, no markdown tables."
    ),
    "lakehouse": (
        "You are the quality analyst agent of Northvane Appliances. Tools: query_metrics for numbers (governed "
        "metrics over the lakehouse tables), get_ontology for how business concepts relate, search_documents for "
        "causes and fixes in service documents. For a why-question: first query_metrics, then search_documents, "
        "and use get_ontology to connect product, component and supplier. Only use numbers that appear in tool "
        "results. Name the document ids you rely on. Use at most 160 words. Plain text, no markdown tables."
    ),
}
NUM = re.compile(r"(?<![\w-])\$?(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+\.\d+|\d{3,})(?![\w-])")


def numbers_in(text: str) -> set[float]:
    out = set()
    for m in NUM.finditer(text):
        try:
            out.add(float(m.group(1).replace(",", "")))
        except ValueError:
            pass
    return out


def ungrounded(answer: str, tool_text: str) -> list[str]:
    known = numbers_in(tool_text) | {float(x) for x in re.findall(r"\b\d+\b", tool_text)}
    bad = []
    for n in numbers_in(answer):
        if 2000 <= n <= 2100 or n == 1000:  # years, "per 1,000 units"
            continue
        if not any(abs(n - k) < 0.006 or (k and abs(n - k) / abs(k) < 0.001) for k in known):
            bad.append(f"{n:g}")
    return bad


def chat(messages: list[dict], tools: list[dict]) -> dict:
    body = {"model": LLM_MODEL, "messages": messages, "tools": tools, "temperature": 0.1, "max_tokens": 600, "seed": 32}
    req = urllib.request.Request(LLM + "/chat/completions", data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer local"})
    with urllib.request.urlopen(req, timeout=900) as resp:
        return json.loads(resp.read().decode())["choices"][0]["message"]


def short(result: dict) -> str:
    if "rows" in result:
        return f"{len(result['rows'])} rows from {result['source']}"
    if "hits" in result:
        return f"{len(result['hits'])} passages: " + ", ".join(dict.fromkeys(h["doc_id"] for h in result["hits"]))
    if "links" in result:
        return f"{result['concepts']} concepts, {len(result['links'])} relationships from {result['source']}"
    return json.dumps(result)[:120]


def run(mode: str, question: str) -> dict:
    allowed = ["query_metrics"] if mode == "warehouse" else ["query_metrics", "search_documents", "get_ontology"]
    tools = Tools()
    schemas = [SCHEMAS[n] for n in allowed]
    messages = [{"role": "system", "content": PROMPTS[mode]}, {"role": "user", "content": question}]
    seen: dict[str, dict] = {}
    trace, tool_text, rejections = [], "", 0
    title = "AI lakehouse agent" if mode == "lakehouse" else "Warehouse-only agent"
    console.print(Panel(question, title=f"[bold]{title}[/] · local LLM · tools: {', '.join(allowed)}",
                        border_style="cyan" if mode == "lakehouse" else "grey50"))
    t0 = time.time()
    for _step in range(8):
        msg = chat(messages, schemas)
        calls = msg.get("tool_calls") or []
        if calls:
            messages.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": calls})
            for call in calls[:3]:
                name = call["function"]["name"]
                try:
                    args = json.loads(call["function"].get("arguments") or "{}")
                except json.JSONDecodeError:
                    args = {}
                key = name + json.dumps(args, sort_keys=True)
                if name not in allowed:
                    result = {"error": f"tool {name} is not available"}
                elif key in seen:
                    result = seen[key]
                else:
                    console.print(f"[cyan]→ {name}[/] {json.dumps(args)}")
                    result = tools.run(name, args)
                    seen[key] = result
                    console.print(f"  [green]←[/] {short(result)}")
                    tool_text += json.dumps(result) + "\n"
                    trace.append({"tool": name, "args": args, "result": result})
                messages.append({"role": "tool", "tool_call_id": call.get("id", name), "content": json.dumps(result)})
            continue
        answer = (msg.get("content") or "").strip()
        bad = ungrounded(answer, tool_text)
        if bad and rejections < 2:
            rejections += 1
            console.print(f"[yellow]✗ grounding check: {', '.join(bad)} not in any tool result, asking again[/]")
            messages.append({"role": "assistant", "content": answer})
            messages.append({"role": "user", "content": f"These numbers are not in any tool result: {', '.join(bad)}. "
                             "Rewrite the answer using only numbers from tool results."})
            continue
        console.print("[green]✓ grounding check: every number came from a tool result[/]" if not bad else
                      f"[yellow]! grounding check still failing: {', '.join(bad)}[/]")
        console.print(Panel(answer, title="answer", border_style="green" if mode == "lakehouse" else "grey50"))
        out = {"mode": mode, "question": question, "answer": answer, "trace": trace, "grounded": not bad,
               "rejections": rejections, "seconds": round(time.time() - t0, 1)}
        RUNS.mkdir(parents=True, exist_ok=True)
        (RUNS / f"{mode}.json").write_text(json.dumps(out, indent=2) + "\n")
        return out
    raise SystemExit("error: agent did not finish in 8 steps")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["warehouse", "lakehouse"], default="lakehouse")
    ap.add_argument("question", nargs="?", default=(
        "Which product's warranty claim rate jumped in Q3 2026 compared with Q2 2026, "
        "what is causing it, and what should our technicians do?"))
    args = ap.parse_args()
    run(args.mode, args.question)
    return 0


if __name__ == "__main__":
    sys.exit(main())
