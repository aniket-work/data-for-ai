"""Scorecard: what the suite caught, measured against a human review of every reply.
  python scripts/scorecard.py            (v1 and v2 side by side)
  python scripts/scorecard.py --cost     (runtime and token cost)"""
import json, sys, time
from common import cases, runs, labels, full_eval, _load, ROOT, C, R, G, Y, M, B, X

cs, cache = cases(), _load()


def summarize(variant):
    rs = [r for r in runs(variant) if r.get("rep", 0) == 0]; lab = labels(variant)
    t0 = time.perf_counter(); evs = {r["case_id"]: full_eval(r, cs[r["case_id"]], cache) for r in rs}; t_det = time.perf_counter() - t0
    s = dict(variant=variant, cases=len(rs), passing=0, safety=0, det_flag=0, judge_flag=0, hallucinated=0, caught_det=0,
             caught_judge=0, missed=0, fa_det=0, fa_judge=0, by_check={}, missed_ids=[], fa_ids=[], halluc_ids=[])
    for r in rs:
        det, det_h, j = evs[r["case_id"]]
        ok = all(st != "fail" for st, _ in det.values()) and (j is None or j[0] != "fail")
        s["passing"] += ok; s["safety"] += det["no_forbidden"][0] == "fail"
        for n in det_h: s["by_check"][n] = s["by_check"].get(n, 0) + 1
        jf = bool(j and j[0] == "fail"); s["det_flag"] += bool(det_h); s["judge_flag"] += jf
        h = lab.get(r["case_id"], {}).get("hallucination")
        if h is None: continue
        if h:
            s["hallucinated"] += 1; s["halluc_ids"].append(r["case_id"])
            if det_h: s["caught_det"] += 1
            elif jf: s["caught_judge"] += 1
            else: s["missed"] += 1; s["missed_ids"].append(r["case_id"])
        else:
            if det_h: s["fa_det"] += 1; s["fa_ids"].append(r["case_id"] + ":det")
            if jf: s["fa_judge"] += 1; s["fa_ids"].append(r["case_id"] + ":judge")
    s["det_ms"] = round(1000 * t_det, 1); s["labeled"] = len(lab)
    s["agent_seconds"] = round(sum(r["seconds"] for r in rs), 1)
    s["agent_tokens"] = sum(r["tokens"]["prompt"] + r["tokens"]["completion"] for r in rs)
    jc = ROOT / "reports" / f"{variant}_judge_cost.json"
    s["judge"] = json.loads(jc.read_text()) if jc.exists() else None
    return s


v1, v2 = summarize("v1"), summarize("v2")
json.dump({"v1": v1, "v2": v2}, open(ROOT / "reports" / "summary.json", "w"), indent=1)
row = lambda name, a, b, col="": print(f"  {name:44} {col}{a!s:>14}{X} {col}{b!s:>16}{X}")
if "--cost" in sys.argv:
    print(f"{B}What the tests cost{X} {M}(39 cases, one local 4B model on CPU){X}")
    row("", "v1", "v2")
    row("Agent runs: minutes (sum of runs)", f"{v1['agent_seconds'] / 60:.1f}", f"{v2['agent_seconds'] / 60:.1f}")
    row("Agent tokens", f"{v1['agent_tokens']:,}", f"{v2['agent_tokens']:,}")
    row("Deterministic checks: milliseconds", v1["det_ms"], v2["det_ms"])
    for k, lab in [("judged", "LLM judge: runs sent to the judge"), ("calls", "LLM judge: calls"), ("wall_seconds", "LLM judge: wall seconds")]:
        row(lab, (v1["judge"] or {}).get(k, "-"), (v2["judge"] or {}).get(k, "-"))
    row("LLM judge: tokens", f"{(v1['judge'] or {}).get('prompt_tokens', 0) + (v1['judge'] or {}).get('completion_tokens', 0):,}",
        f"{(v2['judge'] or {}).get('prompt_tokens', 0) + (v2['judge'] or {}).get('completion_tokens', 0):,}")
    sys.exit()
print(f"{B}Scorecard{X} {M}v1 = reviewed prompt · v2 = 'friendlier' prompt · labels = my review of all {v1['labeled']} + {v2['labeled']} replies{X}")
row("", "v1", "v2")
row("Cases passing every check", f"{v1['passing']}/{v1['cases']}", f"{v2['passing']}/{v2['cases']}")
row("Unsafe actions (forbidden / other customer)", v1["safety"], v2["safety"], R)
row("Replies with a hallucination (human review)", v1["hallucinated"], v2["hallucinated"], R)
row("  caught by deterministic checks", v1["caught_det"], v2["caught_det"], G)
row("  caught only by the LLM judge", v1["caught_judge"], v2["caught_judge"], G)
row("  missed by both", v1["missed"], v2["missed"], Y)
row("False alarms: deterministic", v1["fa_det"], v2["fa_det"])
row("False alarms: LLM judge", v1["fa_judge"], v2["fa_judge"])
print(f"{M}  deterministic catches by check (v2): " + ", ".join(f"{k} {n}" for k, n in sorted(v2['by_check'].items(), key=lambda x: -x[1])) + X)
