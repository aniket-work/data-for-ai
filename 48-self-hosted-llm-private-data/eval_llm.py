"""Run the model over all 40 notes (a few at a time) and save what it found.

usage: python eval_llm.py --out runs/q4_llm.jsonl [--workers 4]
"""
import argparse, json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from common import load_notes, llm_find

ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True)
ap.add_argument("--workers", type=int, default=4)
a = ap.parse_args()
out = Path(a.out)
out.parent.mkdir(exist_ok=True)
done = {json.loads(l)["id"] for l in out.read_text().splitlines() if l.strip()} if out.exists() else set()
todo = [n for n in load_notes() if n["id"] not in done]

def work(n):
    items, usage, secs, raw = llm_find(n["text"])
    return {"id": n["id"], "items": items, "usage": usage, "seconds": round(secs, 2), "raw": raw}

with ThreadPoolExecutor(a.workers) as ex:
    for row in ex.map(work, todo):
        with open(out, "a") as f:
            f.write(json.dumps(row) + "\n")
        print(row["id"], row["seconds"], flush=True)
