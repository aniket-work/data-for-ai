"""Write reports/summary.json: the numbers behind the slides and the README (critical path, tokens per agent, before vs after)."""
import json
from collections import Counter, defaultdict
from common import load_spans, traces_for, critical_path, category, dur, root, pct, llm_spans, cost, runs, ROOT


def run_stats(run, spans):
    tr = {k: v for k, v in traces_for(run, spans).items() if v}
    if not tr:
        return None
    cp = Counter(); tok = defaultdict(lambda: [0, 0, 0]); walls = []
    est_calls = 0
    for sp in tr.values():
        by_id = {s["id"]: s for s in sp}
        walls.append(dur(root(sp)))
        for s, sec in critical_path(sp):
            cp[category(s, by_id)] += sec
        for s in llm_spans(sp):
            t = tok[s["service"]]; t[0] += s["attrs"].get("gen_ai.usage.input_tokens", 0); t[1] += s["attrs"].get("gen_ai.usage.output_tokens", 0); t[2] += 1
        est_calls += sum(1 for s in sp if s["name"] == "invoke_agent Estimator")
    n = len(tr); tin = sum(t[0] for t in tok.values()); tout = sum(t[1] for t in tok.values()); total = sum(walls)
    rr = runs(run)
    return {"n": n, "p50": round(pct(walls, .5), 1), "p95": round(pct(walls, .95), 1), "mean": round(total / n, 1),
            "cp_share": {k: round(v / total, 3) for k, v in cp.most_common()},
            "tokens": {k: {"in": v[0], "out": v[1], "calls": v[2]} for k, v in tok.items()},
            "tin_per_req": round(tin / n), "tok_per_req": round((tin + tout) / n), "calls_per_req": round(sum(t[2] for t in tok.values()) / n, 1),
            "estimator_runs_per_req": round(est_calls / n, 2), "cost_per_1k": round(cost(tin, tout) / n * 1000, 2),
            "spans_per_trace": round(sum(len(v) for v in tr.values()) / n), "ok": sum(r["ok"] for r in rr),
            "error_traces": sum(any(s["error"] for s in v) for v in tr.values())}


def main():
    spans = load_spans()
    S = {r: run_stats(r, spans) for r in ("before", "after", "before_r2", "after_r2")}
    (ROOT / "reports").mkdir(exist_ok=True)
    json.dump(S, open(ROOT / "reports" / "summary.json", "w"), indent=1)
    for k, v in S.items():
        if v:
            print(k, {x: v[x] for x in ("n", "p50", "p95", "tok_per_req", "calls_per_req", "cost_per_1k", "ok", "estimator_runs_per_req")})


if __name__ == "__main__":
    main()
