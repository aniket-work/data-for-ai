#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Scorecard: share of correct answers per context level and question group (3 runs each),
next to plain queries (no LLM) over what each level holds."""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402
import graph_answers  # noqa: E402
from questions import questions  # noqa: E402
from rich.console import Console  # noqa: E402
from rich.table import Table  # noqa: E402

GOLD, ROSE, SLATE = "#FFC145", "#FF7A8A", "#94A3B8"
GROUPS = [("taxonomy", "taxonomy Qs"), ("ontology", "ontology Qs"), ("kg", "knowledge graph Qs")]


def pct(c, n):
    return f"{100 * c / n:.0f}%" if n else "-"


def main() -> int:
    con = Console(width=118, highlight=False)
    qs = {q["id"]: q for q in questions()}
    rows = [json.loads(x) for x in (common.ROOT / "checks" / "runs" / "llm.jsonl").read_text().splitlines()]
    cnt = defaultdict(lambda: [0, 0])
    toks = defaultdict(list)
    for r in rows:
        cnt[(r["level"], r["qlevel"])][0] += r["correct"]
        cnt[(r["level"], r["qlevel"])][1] += 1
        cnt[(r["level"], "all")][0] += r["correct"]
        cnt[(r["level"], "all")][1] += 1
        toks[r["level"]].append(r.get("prompt_tokens") or 0)
    t = Table(title="Local LLM (Qwen3 4B), 12 questions x 3 runs, scored against hand-written gold", title_justify="left",
              header_style=f"bold {GOLD}", border_style="#334155")
    t.add_column("what the model was given", min_width=40, no_wrap=True)
    for _, name in GROUPS:
        t.add_column(name, justify="right")
    t.add_column("all", justify="right")
    t.add_column("prompt tokens", justify="right")
    out = {"llm": {}, "queries": {}}
    for lv in common.LEVELS:
        cells = [pct(*cnt[(lv, g)]) for g, _ in GROUPS] + [pct(*cnt[(lv, "all")])]
        avg = sum(toks[lv]) / max(1, len(toks[lv]))
        t.add_row(common.LEVEL_NAME[lv], *cells, f"{avg:,.0f}")
        out["llm"][lv] = {g: cnt[(lv, g)] for g, _ in GROUPS + [("all", "")]} | {"prompt_tokens": round(avg)}
    con.print(t)
    res = graph_answers.answers_by_level()
    q2 = Table(title="Plain queries, no LLM (SPARQL + SHACL), using only what each level holds", title_justify="left",
               header_style=f"bold {GOLD}", border_style="#334155")
    q2.add_column("graph queried", min_width=40, no_wrap=True)
    for _, name in GROUPS:
        q2.add_column(name, justify="right")
    for lv in ["taxonomy", "ontology", "kg"]:
        cells = []
        for g, _ in GROUPS:
            ids = [i for i in qs if qs[i]["level"] == g]
            ok = 0
            for i in ids:
                v = res[lv][i]
                if v is None:
                    continue
                vals = [str(x) for x in v] if isinstance(v, list) else [str(v)]
                ok += common.score(qs[i]["kind"], qs[i]["gold"], vals)
            cells.append(f"{ok}/{len(ids)}" if any(res[lv][i] is not None for i in ids) else f"[{SLATE}]cannot answer[/]")
            out["queries"].setdefault(lv, {})[g] = cells[-1].replace(f"[{SLATE}]", "").replace("[/]", "")
        q2.add_row(common.LEVEL_NAME[lv], *cells)
    con.print(q2)
    (common.ROOT / "checks" / "scorecard.json").write_text(json.dumps(out, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
