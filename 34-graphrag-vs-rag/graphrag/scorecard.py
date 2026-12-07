#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Scorecard from the recorded runs in checks/runs/ (written by ask.py) plus the indexing cost."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BLUE, CHECKS, GOLD, INDEX, SLATE, load_questions  # noqa: E402
from rich.console import Console  # noqa: E402
from rich.table import Table  # noqa: E402

console = Console(width=134, highlight=False)


def net(chk: dict) -> int:
    return chk["score"] - len(chk["wrong"])


def cell(checks: list[dict], color: str) -> str:
    passed = sum(c["pass"] for c in checks)
    avg = sum(net(c) for c in checks) / len(checks)
    s = f"{passed}/{len(checks)} pass · {avg:.1f}/{checks[0]['of']}"
    return f"[bold {color}]{s}[/]" if passed * 2 > len(checks) else f"[{SLATE}]{s}[/]"


def main() -> int:
    runs = {q["id"]: [json.loads(f.read_text()) for f in sorted((CHECKS / "runs" / q["id"]).glob("run-*.json"))]
            for q in load_questions()}
    n = max((len(v) for v in runs.values()), default=0)
    t = Table(title=f"Scorecard · {n} runs per question, same local LLM (Qwen3 4B) · facts checked automatically, wrong claims subtracted",
              title_justify="left", header_style="bold", border_style="#334155")
    for c, j in [("question", "left"), ("type", "left"), ("vector RAG", "right"), ("GraphRAG", "right"),
                 ("RAG tokens · s", "right"), ("GraphRAG tokens · s", "right")]:
        t.add_column(c, justify=j)
    rows, wins = [], {"rag": 0, "graph": 0, "tie": 0}
    tok = lambda u: u["prompt_tokens"] + u["completion_tokens"]
    for q in load_questions():
        rs = runs[q["id"]]
        if not rs:
            continue
        rc, gc = [x["rag"]["check"] for x in rs], [x["graphrag"]["check"] for x in rs]
        ra, ga = sum(map(net, rc)) / len(rc), sum(map(net, gc)) / len(gc)
        wins["rag" if ra > ga else "graph" if ga > ra else "tie"] += 1
        avg = lambda side, f: sum(f(x[side]["usage"]) for x in rs) / len(rs)
        t.add_row(q["id"], q["kind"], cell(rc, BLUE), cell(gc, GOLD),
                  f"{avg('rag', tok):,.0f} · {avg('rag', lambda u: u['seconds']):.0f}",
                  f"{avg('graphrag', tok):,.0f} · {avg('graphrag', lambda u: u['seconds']):.0f}")
        rows.append({"id": q["id"], "kind": q["kind"], "runs": len(rs), "rag_avg": round(ra, 2), "graphrag_avg": round(ga, 2),
                     "rag_pass": sum(c["pass"] for c in rc), "graphrag_pass": sum(c["pass"] for c in gc), "of": rc[0]["of"]})
    console.print(t)
    vs = json.loads((INDEX / "vector_stats.json").read_text()); gs = json.loads((INDEX / "graph_stats.json").read_text())
    console.print(f"[{BLUE}]index · vector RAG[/]  {vs['chunks']} chunks, 0 LLM calls, {vs['seconds']:.1f} s")
    console.print(f"[{GOLD}]index · GraphRAG  [/]  {gs['entities']} entities, {gs['relationships']} relationships, "
                  f"{gs['reports']} community reports, {gs['llm_calls']} LLM calls, "
                  f"{gs['prompt_tokens'] + gs['completion_tokens']:,} tokens, {gs['seconds'] / 60:.1f} min")
    console.print(f"wins: vector RAG {wins['rag']} · GraphRAG {wins['graph']} · tie {wins['tie']}")
    (CHECKS / "scorecard.json").write_text(json.dumps({"questions": rows, "wins": wins, "index": {"vector": vs, "graph": gs}}, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
