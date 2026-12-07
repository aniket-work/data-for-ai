#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Ask one question to both pipelines, side by side, and check the answers.

  python graphrag/ask.py q3            a question from checks/questions.yaml
  python graphrag/ask.py "free text"   your own question (GraphRAG mode: --global or local)
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BLUE, CHECKS, GOLD, SLATE, load_questions, score  # noqa: E402
from rich.console import Console  # noqa: E402
from rich.markup import escape  # noqa: E402
from rich.table import Table  # noqa: E402

import search  # noqa: E402

console = Console(width=134, highlight=False)


def verdict(s: dict | None) -> str:
    if s is None:
        return ""
    mark = "[bold]✓[/]" if s["pass"] else "✗"
    extra = (f"  missing: {', '.join(s['missing'])}" if s["missing"] else "") + (f"  wrong: {', '.join(s['wrong'])}" if s["wrong"] else "")
    return f"{mark} facts {s['score']}/{s['of']}{extra}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("q")
    ap.add_argument("--global", dest="glob", action="store_true", help="GraphRAG global search for a free-text question")
    args = ap.parse_args()
    qs = {q["id"]: q for q in load_questions()}
    q = qs.get(args.q) or {"id": "custom", "kind": "global" if args.glob else "custom", "question": args.q, "facts": []}
    mode = "global" if q["kind"] == "global" else "local"
    console.print(f"[bold]{q['id']} · {q['kind']}[/]  {escape(q['question'])}")
    console.print(f"[{BLUE}]● vector RAG[/] [{SLATE}]top-4 chunks by embedding similarity …[/]")
    r = search.rag(q["question"])
    console.print(f"[{SLATE}]  chunks: {', '.join(r['evidence'])}[/]")
    console.print(f"[{SLATE}]  {r['usage_short']}[/]")
    console.print(f"[{GOLD}]● GraphRAG {mode} search[/] [{SLATE}]…[/]")
    g = search.global_search(q["question"]) if mode == "global" else search.local_search(q["question"])
    ev = g["evidence"]
    if mode == "local":
        console.print(f"[{SLATE}]  {len(ev['seeds'])} entry entities → {ev['entities']} entities, {ev['relationships']} relationships[/]")
        for p in ev["paths"][:3]:
            console.print(f"  [{GOLD}]path[/] [{SLATE}]{escape(p)}[/]")
    else:
        console.print(f"[{SLATE}]  map: {ev['communities_mapped']} community reports → {ev['points']} points; "
                      f"reduce: top {ev['points_kept']} points[/]")
    console.print(f"[{SLATE}]  {g['usage_short']}[/]")
    sr = score(r["answer"], q) if q["facts"] else None
    sg = score(g["answer"], q) if q["facts"] else None
    t = Table(show_lines=False, expand=True, border_style="#334155", header_style="bold", pad_edge=False)
    t.add_column(f"[{BLUE}]Vector RAG[/]", ratio=1, style="#E2E8F0")
    t.add_column(f"[{GOLD}]GraphRAG ({mode})[/]", ratio=1, style="#E2E8F0")
    t.add_row(escape(r["answer"]), escape(g["answer"]))
    if sr:
        t.add_row(f"[{BLUE}]{verdict(sr)}[/]", f"[{GOLD}]{verdict(sg)}[/]")
    console.print(t)
    out = CHECKS / "runs" / q["id"]; out.mkdir(parents=True, exist_ok=True)
    n = len(list(out.glob("run-*.json"))) + 1   # every run is kept: small local models vary between runs
    (out / f"run-{n}.json").write_text(json.dumps({"question": q, "graphrag_mode": mode,
        "rag": {**r, "check": sr}, "graphrag": {**g, "check": sg}}, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
