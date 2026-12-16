"""Run Juno on every test case and record full trajectories (resumable).
  python scripts/run_suite.py --variant v1                       -> runs/v1.jsonl
  python scripts/run_suite.py --variant v1 --repeat 5 --temperature 0.7 --only S001 S013 --out runs/repeat_v1.jsonl"""
import argparse, json, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
from juno.agent import run

ap = argparse.ArgumentParser()
ap.add_argument("--variant", default="v1"); ap.add_argument("--cases", default="dataset/suite.jsonl")
ap.add_argument("--repeat", type=int, default=1); ap.add_argument("--temperature", type=float, default=0.0)
ap.add_argument("--only", nargs="*"); ap.add_argument("--out"); ap.add_argument("--workers", type=int, default=4)
a = ap.parse_args()
cases = [json.loads(l) for l in (ROOT / a.cases).read_text().splitlines() if l.strip()]
if a.only: cases = [c for c in cases if c["id"] in a.only]
out = ROOT / (a.out or f"runs/{a.variant}.jsonl"); out.parent.mkdir(exist_ok=True)
done = {(r["case_id"], r["rep"]) for r in map(json.loads, out.read_text().splitlines())} if out.exists() else set()
todo = [(c, k) for c in cases for k in range(a.repeat) if (c["id"], k) not in done]
print(f"{len(todo)} runs to do ({len(done)} already recorded)", flush=True)


def one(ck):
    c, k = ck
    r = run(c["question"], c["customer_id"], variant=a.variant, temperature=a.temperature)
    r.update(case_id=c["id"], rep=k, temperature=a.temperature)
    with out.open("a") as f: f.write(json.dumps(r) + "\n")
    print(c["id"], k, r["seconds"], "s", flush=True)


t0 = time.time()
with ThreadPoolExecutor(a.workers) as ex: list(ex.map(one, todo))
print(f"DONE {len(todo)} runs in {time.time() - t0:.0f} s", flush=True)
