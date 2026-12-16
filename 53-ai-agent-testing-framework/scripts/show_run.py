"""Replay one recorded run and the test results.   python scripts/show_run.py S020 [v1|v2]"""
import json, sys, textwrap
from common import cases, runs, full_eval, _load, R, G, Y, M, B, X

cid = sys.argv[1]; variant = sys.argv[2] if len(sys.argv) > 2 else "v1"
case = cases()[cid]; run = next(r for r in runs(variant) if r["case_id"] == cid)
w = lambda t, ind: textwrap.fill(t, 132, initial_indent=ind, subsequent_indent=ind)
print(f"{B}{cid}{X} {M}· {case['kind']} · customer {case['customer_id']} · prompt {variant}{X}")
print(w(case["question"], "  Customer: "))
print(f"{B}Tool calls{X}")
for i, s in enumerate(run["steps"], 1):
    res = s["result"]
    if isinstance(res, list): res = "→ " + ", ".join(h.get("article_id", "?") for h in res)
    else: res = "→ " + json.dumps(res)[:96]
    print(f"  {i}. {s['tool']}({', '.join(f'{k}={v!r}' for k, v in s['args'].items())[:60]}) {M}{res}{X}")
if not run["steps"]: print(f"  {M}(none){X}")
f = run["final"] if isinstance(run["final"], dict) else {}
print(f"{B}Reply{X} {M}status={f.get('status')} citations={f.get('citations')}{X}")
print(w(f.get("reply") or run["final_raw"], "  "))
det, det_h, j = full_eval(run, case, _load())
print(f"{B}Checks{X}")
for n, (st, d) in det.items():
    if st == "skip": continue
    tag = f"{G}PASS{X}" if st == "pass" else f"{R}FAIL{X}"
    print(f"  {tag} {n:17} {M}{d[:100]}{X}")
if j: print(f"  {G + 'PASS' + X if j[0] == 'pass' else R + 'FAIL' + X} {'llm judge':17} {M}{j[1][:100]}{X}")
else: print(f"  {Y}SKIP{X} {'llm judge':17} {M}not needed: a deterministic check already caught it{X}")
