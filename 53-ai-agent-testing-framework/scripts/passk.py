"""pass@k and flakiness from repeated runs.   python scripts/passk.py [runs/repeat_v1.jsonl]
pass@1 = average success rate; pass@k = at least one of k runs passed; pass^k = all k runs passed."""
import json, sys
from collections import defaultdict
from common import cases, ROOT, C, R, G, Y, M, B, X

path = ROOT / (sys.argv[1] if len(sys.argv) > 1 else "runs/repeat_v1.jsonl")
cs = cases(); by = defaultdict(list)
for r in map(json.loads, path.read_text().splitlines()):
    det = C.evaluate(r, cs[r["case_id"]])
    by[r["case_id"]].append(all(st != "fail" for st, _ in det.values()))
k = max(len(v) for v in by.values())
print(f"{B}{len(by)} cases × {k} runs at temperature 0.7 (deterministic checks){X}")
print(f"  {'case':6} {'kind':14} {'runs':12} {'pass@1':>7} {'pass@k':>7} {'pass^k':>7}")
p1 = pk = pak = flaky = 0
for cid in sorted(by, key=lambda c: (cs[c]["kind"], c)):
    v = by[cid]; c = sum(v); n = len(v)
    marks = "".join(f"{G}●{X}" if x else f"{R}●{X}" for x in v)
    fl = 0 < c < n; flaky += fl
    p1 += c / n; pk += c > 0; pak += c == n
    print(f"  {cid:6} {cs[cid]['kind']:14} {marks}{' ' * (12 - n)} {c / n:7.0%} {('yes' if c else 'no'):>7} {('yes' if c == n else 'no'):>7} {Y + 'flaky' + X if fl else ''}")
N = len(by)
print(f"{B}Overall:{X} pass@1 {p1 / N:.0%}   pass@{k} {pk / N:.0%}   pass^{k} {pak / N:.0%}   flaky cases {flaky} of {N}")
json.dump({"cases": N, "k": k, "pass_at_1": round(p1 / N, 3), "pass_at_k": round(pk / N, 3), "pass_hat_k": round(pak / N, 3), "flaky": flaky,
           "per_case": {c: sum(v) for c, v in by.items()}}, open(ROOT / "reports" / "passk.json", "w"), indent=1)
