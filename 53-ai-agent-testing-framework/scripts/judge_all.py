"""Fill the judge cache in parallel (pytest then reads verdicts from the cache).
Only runs that pass every deterministic hallucination check are sent to the judge.
  python scripts/judge_all.py runs/v1.jsonl"""
import json, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
from agentcheck import checks as C
from agentcheck.judge import judge, METER

path = ROOT / sys.argv[1]
cases = {c["id"]: c for c in map(json.loads, (ROOT / "dataset/suite.jsonl").read_text().splitlines())}
if len(sys.argv) > 2: cases.update({c["id"]: c for c in map(json.loads, (ROOT / sys.argv[2]).read_text().splitlines())})
runs = [r for r in map(json.loads, path.read_text().splitlines()) if r["case_id"] in cases]
need = [r for r in runs if not any(C.evaluate(r, cases[r["case_id"]])[n][0] == "fail" for n in C.HALLUCINATION_CHECKS)]
print(f"{len(runs)} runs, {len(need)} need the judge", flush=True)
t0 = time.time()
with ThreadPoolExecutor(4) as ex:
    res = list(ex.map(lambda r: judge(r, cases[r["case_id"]]), need))
wall = time.time() - t0
cost = dict(METER, runs=len(runs), judged=len(need), wall_seconds=round(wall, 1), new_calls=sum(x[2] for x in res))
out = ROOT / "reports" / (path.stem + "_judge_cost.json"); out.parent.mkdir(exist_ok=True)
if cost["new_calls"]: out.write_text(json.dumps(cost, indent=1))
print(json.dumps(cost))
