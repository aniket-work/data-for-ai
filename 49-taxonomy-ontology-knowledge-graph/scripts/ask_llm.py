#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Ask the local LLM all twelve questions four times over: with no context, with the taxonomy,
with taxonomy + ontology, and with taxonomy + ontology + knowledge graph. Three runs each.

  python scripts/ask_llm.py              run everything (skips answers already in checks/runs/llm.jsonl)
  python scripts/ask_llm.py --show K1    ask one question at every level and print the answers
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402
from questions import questions  # noqa: E402

OUT = common.ROOT / "checks" / "runs" / "llm.jsonl"
RUNS = 3


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--show")
    ap.add_argument("--levels", default=",".join(common.LEVELS))
    a = ap.parse_args()
    qs = questions()
    if a.show:
        from rich.console import Console
        con = Console(width=118, highlight=False)
        q = next(x for x in qs if x["id"] == a.show)
        con.print(f"[bold #FFC145]{q['id']}[/]  {q['q']}")
        con.print(f"[#94A3B8]gold:[/] {q['gold'] if q['kind'] != 'contains' else ' + '.join(g[0] for g in q['gold'])}\n")
        for lv in a.levels.split(","):
            t = time.time()
            ans, use = common.ask_llm(lv, q["q"])
            ok = common.score(q["kind"], q["gold"], ans)
            mark = "[bold #FFC145]correct[/]" if ok else "[bold #FF7A8A]wrong[/]"
            con.print(f"{common.LEVEL_NAME[lv]:<38} {mark:<30} {', '.join(ans)[:60]}   [#94A3B8]{use['prompt_tokens']} tok, {time.time() - t:.1f} s[/]")
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if OUT.exists():
        for line in OUT.read_text().splitlines():
            r = json.loads(line)
            done.add((r["level"], r["qid"], r["run"]))
    with OUT.open("a") as f:
        for lv in a.levels.split(","):
            for run in range(1, RUNS + 1):
                for q in qs:
                    if (lv, q["id"], run) in done:
                        continue
                    t = time.time()
                    ans, use = common.ask_llm(lv, q["q"], seed=run)
                    rec = {"level": lv, "qid": q["id"], "qlevel": q["level"], "run": run, "answer": ans,
                           "correct": common.score(q["kind"], q["gold"], ans), "seconds": round(time.time() - t, 2), **use}
                    f.write(json.dumps(rec) + "\n")
                    f.flush()
                    print(lv, run, q["id"], rec["correct"], ans[:6], rec["seconds"], flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
