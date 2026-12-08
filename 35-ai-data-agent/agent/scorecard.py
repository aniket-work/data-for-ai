#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Scorecard over every saved run in checks/runs/ (or checks/recorded_runs/ with --recorded)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from rich.table import Table  # noqa: E402

from common import LAVENDER, ROOT, SAFFRON, SLATE, console  # noqa: E402
import questions as Q  # noqa: E402


def main() -> int:
    base = ROOT / "checks" / ("recorded_runs" if "--recorded" in sys.argv else "runs")
    t = Table(title="Scorecard · correct answers per question over every run", title_justify="left",
              header_style="bold", border_style="#334155")
    t.add_column("question")
    t.add_column("naive text-to-SQL", justify="center", style=LAVENDER)
    t.add_column("data agent", justify="center", style=SAFFRON)
    t.add_column("agent tool calls", justify="right", style=SLATE)
    tot = {"naive": [0, 0], "agent": [0, 0]}
    summary = {"questions": []}
    for q in Q.QUESTIONS:
        runs = [json.loads(p.read_text()) for p in sorted((base / q["id"]).glob("run-*.json"))] if (base / q["id"]).is_dir() else []
        row = {"id": q["id"], "question": q["text"]}
        cells = []
        for key in ("naive", "agent"):
            rs = [r[key] for r in runs if key in r]
            ok = sum(1 for r in rs if r["score"]["correct"])
            tot[key][0] += ok
            tot[key][1] += len(rs)
            row[key] = {"correct": ok, "runs": len(rs)}
            cells.append(f"{ok}/{len(rs)}" if rs else "-")
        calls = [r["agent"]["tool_calls"] for r in runs if "agent" in r]
        fixes = sum(r["agent"].get("self_corrections", 0) for r in runs if "agent" in r)
        row["agent_tool_calls"] = calls
        row["agent_self_corrections"] = fixes
        summary["questions"].append(row)
        t.add_row(f"{q['id']} {q['text'][:70]}", *cells, (", ".join(map(str, calls)) + (f"  ({fixes} fixed)" if fixes else "")) if calls else "-")
    t.add_section()
    t.add_row("total", f"{tot['naive'][0]}/{tot['naive'][1]}", f"{tot['agent'][0]}/{tot['agent'][1]}", "")
    console.print(t)
    summary["total"] = {k: {"correct": v[0], "answers": v[1]} for k, v in tot.items()}
    (base / "scorecard.json").write_text(json.dumps(summary, indent=2) + "\n")
    console.print(f"[{SLATE}]A small local model (Qwen3 4B) at temperature {0.3}; every run is kept in {base.relative_to(ROOT)}/.[/]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
