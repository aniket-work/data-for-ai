#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Ask one question to both agents, score both answers against the reference, keep the run.

  python agent/ask.py q1              run both agents, save checks/runs/q1/run-N.json
  python agent/ask.py q1 --only agent just the data agent
  python agent/ask.py q1 --take       a recording take: saved under checks/takes, not scored in the scorecard
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import LAVENDER, ROOT, SAFFRON, SLATE, console  # noqa: E402
import questions as Q  # noqa: E402


def ref_text(exp: dict, kind: str) -> str:
    if kind == "refuse":
        return "refuse: personal data"
    if kind == "unanswerable":
        return "say the data is not there"
    vals = [f"{lbl} {v:.1%}" if k == "rate" else (f"{lbl} {v:,.0f}" if k == "count" else f"{lbl} {v:,.2f}") for lbl, v, k in exp["values"]]
    names = [alts[0] for alts in exp.get("must_name", [])]
    return "; ".join(names + vals)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("qid")
    ap.add_argument("--only", choices=["naive", "agent"])
    ap.add_argument("--run", type=int, default=0, help="run number (default: next free)")
    ap.add_argument("--take", action="store_true", help="save under checks/takes (kept out of the scorecard)")
    a = ap.parse_args()
    q = next(x for x in Q.QUESTIONS if x["id"] == a.qid)
    out_dir = ROOT / "checks" / ("takes" if a.take else "runs") / a.qid
    out_dir.mkdir(parents=True, exist_ok=True)
    n = a.run or 1 + max([int(p.stem.split("-")[1]) for p in out_dir.glob("run-*.json")] or [0])
    exp = Q.expected(a.qid)
    console.rule(f"[bold]{a.qid} · {q['text']}[/]", style="#334155")
    rec = {"id": a.qid, "question": q["text"], "kind": q["kind"], "run": n, "seed": n}
    if a.only != "agent":
        import naive_sql
        rec["naive"] = naive_sql.run(q["text"], seed=n)
        rec["naive"]["score"] = Q.score(a.qid, rec["naive"]["answer"], exp)
    if a.only != "naive":
        from data_agent import DataAgent
        rec["agent"] = DataAgent().run(q["text"], seed=n)
        rec["agent"]["score"] = Q.score(a.qid, rec["agent"]["answer"], exp)
    rec["reference"] = ref_text(exp, q["kind"])
    console.print(f"[{SLATE}]reference (hand-reviewed SQL on the raw tables):[/] {rec['reference']}")
    line = []
    for key, label, col in (("naive", "naive text-to-SQL", LAVENDER), ("agent", "data agent", SAFFRON)):
        if key in rec:
            s = rec[key]["score"]
            line.append(f"[bold {col}]{label}: {'✓ correct' if s['correct'] else '✗ wrong'}[/] [{SLATE}]({s['why']})[/]")
    console.print("   ".join(line))
    (out_dir / f"run-{n}.json").write_text(json.dumps(rec, indent=2, default=str) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
