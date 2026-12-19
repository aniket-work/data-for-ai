"""verify.py: automated checks for Lesson 61. Exit code 0 only when every check passes.

Checks the data, every pillar (Write, Select, Compress, Isolate), token reductions, stale fact eviction,
the isolation boundary, determinism, and the head to head scorecard invariants.
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys

from rich.console import Console

import agents
import setup_data
from context_engine import (BUDGET_B, WINDOW_A, Scratchpad, compact_telemetry, db, depot_dump, isolate_hub_check, ntok,
                            select, telemetry_dump)
from setup_data import RUNS, SHIPMENT

con = Console(highlight=False)
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append(dict(check=name, ok=bool(ok), detail=str(detail)))
    color = "#A3E635" if ok else "#818CF8"
    con.print(f"[{color}]{'PASS' if ok else 'FAIL'}[/] {name}" + (f"  [#94A3B8]{detail}[/]" if detail != "" else ""))


def main():
    c1 = setup_data.build()
    check("synthetic database built", c1["reefer_telemetry"] == 400 and c1["depot_events"] == 150 and c1["policies"] == 12, c1)
    d = db()
    hot = d.execute("SELECT COUNT(*) FROM reefer_telemetry WHERE temp_c > 8").fetchone()[0]
    hotter = d.execute("SELECT COUNT(*) FROM reefer_telemetry WHERE temp_c > 10").fetchone()[0]
    peak = d.execute("SELECT MAX(temp_c) FROM reefer_telemetry").fetchone()[0]
    check("telemetry: 10 readings above 8 C (50 minutes), none above 10 C, peak 9.1 C", (hot, hotter, peak) == (10, 0, 9.1), (hot, hotter, peak))
    pol = dict(((r[0], r[1]), r[2]) for r in d.execute("SELECT policy_key, version, status FROM policies"))
    check("policy register keeps v1 superseded and v2 active", pol[("COLD-CHAIN-REJECT", 1)] == "superseded" and pol[("COLD-CHAIN-REJECT", 2)] == "active")
    d.close()

    # prompts
    ma, mb = ntok(agents.MEGA_PROMPT), ntok(agents.CONCISE_PROMPT)
    check("Baseline A tuned system prompt is about 800 tokens", 780 <= ma <= 860, ma)
    check("System B concise system prompt is well under half of A", mb < ma / 2, mb)
    check("tuned prompt pins the stale cold chain rule v1", "above 10 C for more than 60 minutes" in agents.MEGA_PROMPT)

    a = agents.run_baseline_a()
    b = agents.run_system_b()
    sc = agents.scorecard(a, b)
    A, B = sc["A"], sc["B"]

    # WRITE
    sp = b["scratchpad"]
    check("Write: scratchpad persisted in SQLite outside the chat log", os.path.exists(os.path.join(RUNS, "scratchpad.db")))
    check("Write: v2 is the active cold chain constraint", any(r[0] == "COLD-CHAIN-REJECT" and r[1] == 2 for r in sp["active_constraints"]), sp["active_constraints"])
    check("Write: stale v1 evicted to superseded", any(r[0] == "COLD-CHAIN-REJECT" and r[1] == 1 and r[3] == 2 for r in sp["superseded"]), sp["superseded"])
    check("Write: verified facts carry provenance ids", len(sp["verified_facts"]) >= 3 and all(r[2] for r in sp["verified_facts"]), sp["verified_facts"])
    check("Write: decisions recorded for reject, alarm and hub", {r[1] for r in sp["decisions"]} >= {"reject", "alarm", "hub"}, sp["decisions"])
    check("Write: stale v1 text absent from every B context after turn 2",
          all("above 10 C for more than 60 minutes" not in x["context"] for x in b["trace"][2:]))
    p2 = Scratchpad(os.path.join(RUNS, "verify_scratchpad.db"))
    p2.constrain(1, "K", 1, "old", "t")
    ev = p2.constrain(2, "K", 2, "new", "t")
    ev_old = p2.constrain(3, "K", 1, "old again", "t")
    dd = p2.dump()
    check("Write: an older version arriving late never overwrites the active newer version",
          ev == [("K", 1)] and dd["active_constraints"][0][1] == 2, dd["active_constraints"])

    # SELECT
    for x in b["trace"]:
        kept = [s for s in x["selected"] if s["kept"]]
        per = {}
        for s in kept:
            per[s["kind"]] = per.get(s["kind"], 0) + 1
        check(f"Select: turn {x['turn']} keeps at most top 3 per kind", all(v <= 3 for v in per.values()), per)
    check("Select: irrelevant tables (payroll, fuel cards) never selected",
          all(s["id"] not in ("SC-09", "SC-11") for x in b["trace"] for s in x["selected"] if s["kept"]))
    check("Select: turn 4 selects the active cold chain rule v2", "policy COLD-CHAIN-REJECT v2" in b["trace"][3]["context"])
    picked, trace = select("goodwill credit cap", 20)
    check("Select: a tiny budget keeps the selection within budget", sum(s["tokens"] for s in trace if s["kept"]) <= 20, trace)
    check("Select: superseded policy versions are never candidates", all("v1]" not in p.render() or "COLD" not in p.ident for p in picked))

    # COMPRESS
    raw, summ = telemetry_dump(SHIPMENT), compact_telemetry(SHIPMENT)
    rb, ra = ntok(raw), ntok(summ["text"])
    check("Compress: 400 row raw telemetry collapsed to 6 lines", summ["rows"] == 400 and len(summ["lines"]) == 6, len(summ["lines"]))
    check("Compress: telemetry token reduction at least 90 percent", 1 - ra / rb >= 0.90, f"{rb} -> {ra} ({100 * (1 - ra / rb):.1f}%)")
    check("Compress: critical alarm codes kept", "CMP-E17" in summ["text"] and "DOR-W02" in summ["text"])
    check("Compress: provenance event ids kept", "EV-0212" in summ["text"] and summ["peak_id"] in summ["text"] and "EV-0351..EV-0360" in summ["text"], summ["peak_id"])
    check("Compress: excursion measured exactly (10 readings, 50 minutes, 0 above 10 C)",
          (summ["hot"], summ["hot_minutes"], summ["hotter"]) == (10, 50, 0), (summ["hot"], summ["hot_minutes"], summ["hotter"]))
    check("Compress: raw JSON dump never enters a B context", all('"device_meta"' not in x["context"] for x in b["trace"]))
    check("Compress: rolling summary on turn 8 is smaller than the verbatim history",
          b["trace"][7]["parts"]["rolling summary"] < a["trace"][7]["parts"]["full chat history"],
          (a["trace"][7]["parts"]["full chat history"], b["trace"][7]["parts"]["rolling summary"]))

    # ISOLATE
    v = isolate_hub_check("Calgary")
    check("Isolate: worker scans all 150 diagnostic lines", v["lines_scanned"] == 150)
    check("Isolate: latest status wins, stale closure notice DG-0001 superseded", v["open"] and v["provenance"] == "DG-0077" and v["superseded"] == ["DG-0001"], v["text"])
    check("Isolate: verdict is at least 90 percent smaller than the worker window", 1 - v["returned_tokens"] / v["worker_tokens"] >= 0.9,
          f"{v['worker_tokens']} -> {v['returned_tokens']}")
    check("Isolate: raw depot log never enters a B context", all("heartbeat ok" not in x["context"] and '"subsystem"' not in x["context"] for x in b["trace"]))
    check("Isolate: raw depot log does enter the A context on turns 7 and 8", all("heartbeat ok" in x["context"] for x in a["trace"][6:]))
    check("Isolate: B turn 7 answers from the worker verdict", b["trace"][6]["why"] == "worker verdict" and b["trace"][6]["correct"])

    # budget
    check("Budget: every B turn stays within the 1,500 token budget", all(x["tokens"] <= BUDGET_B for x in b["trace"]), [x["tokens"] for x in b["trace"]])
    check("Budget: A exceeds the 12,000 token window on 6 of 8 turns", A["over_budget"] == 6, A["over_budget"])
    check("Budget: A peak context is above 12,000 tokens", A["peak_tokens"] > WINDOW_A, A["peak_tokens"])

    # scorecard
    check("Scorecard: Baseline A answers 4 of 8 correctly", A["correct"] == 4, A["correct"])
    check("Scorecard: System B answers 8 of 8 correctly", B["correct"] == 8, B["correct"])
    check("Scorecard: A turn 4 fails on the stale rule v1", a["trace"][3]["answer"] == "do not reject" and a["trace"][3]["stale_leak"])
    check("Scorecard: A turn 5 fails, alarm code lost in the middle", a["trace"][4]["answer"] == "DOR-W02" and a["trace"][4]["why"] == "lost in the middle")
    check("Scorecard: A turn 7 fails on the stale closure notice", a["trace"][6]["answer"] == "no, Calgary closed" and a["trace"][6]["stale_leak"])
    check("Scorecard: A turn 8 handover carries the earlier wrong decisions", not a["trace"][7]["correct"])
    check("Scorecard: A has 2 stale fact leaks, B has 0", A["stale_leaks"] == 2 and B["stale_leaks"] == 0, (A["stale_leaks"], B["stale_leaks"]))
    check("Scorecard: B uses at least 95 percent fewer input tokens", B["token_reduction_pct"] >= 95, B["token_reduction_pct"])
    check("Scorecard: B context efficiency beats A", B["efficiency"] > A["efficiency"], (A["efficiency"], B["efficiency"]))
    check("Scorecard: every B answer matches the gold answer", all(x["answer"] == t["gold"] for x, t in zip(b["trace"], agents.TURNS)))

    # determinism
    a2, b2 = agents.run_baseline_a(), agents.run_system_b()
    check("Determinism: a second run gives identical contexts and answers",
          [x["context"] for x in a["trace"]] == [x["context"] for x in a2["trace"]] and
          [x["context"] for x in b["trace"]] == [x["context"] for x in b2["trace"]])

    # leak scan of project sources
    bad = []
    for fn in os.listdir(os.path.dirname(os.path.abspath(__file__))):
        if fn.endswith(".py"):
            txt = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), fn)).read().lower()
            for pat in ["auto-" + "ontology", "tt-" + "a1i", "arch" + "ify", "/work" + "space"]:
                if pat in txt:
                    bad.append((fn, pat))
    check("Project sources contain no private tool or repo names", not bad, bad)

    n_ok = sum(r["ok"] for r in RESULTS)
    con.rule()
    color = "#A3E635" if n_ok == len(RESULTS) else "#818CF8"
    con.print(f"[bold {color}]{n_ok} / {len(RESULTS)} checks passed[/]  [#94A3B8]A {A['correct']}/8, B {B['correct']}/8, "
              f"tokens {A['total_tokens']:,} vs {B['total_tokens']:,}[/]")
    os.makedirs(RUNS, exist_ok=True)
    json.dump(dict(passed=n_ok, total=len(RESULTS), results=RESULTS, scorecard=sc), open(os.path.join(RUNS, "verify_results.json"), "w"), indent=1)
    sys.exit(0 if n_ok == len(RESULTS) else 1)


if __name__ == "__main__":
    main()
