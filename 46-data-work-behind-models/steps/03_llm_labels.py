"""Step 3: label with a small local model (Qwen3 4B on llama.cpp) following the written guidelines.
Results are cached in runs/llm_cache.jsonl, so a re-run costs nothing."""
import sys, time, random
from common import *

def run_all():
    rows, hold = pool(), holdout()
    audit = random.Random(46).sample(rows, 150)
    t0, n = time.time(), 0
    jobs = [(r, "v2") for r in rows] + [(r, "v1") for r in audit] + [(h, "v2") for h in hold]
    for r, v in jobs:
        llm_label(r["text"], v); n += 1
        if n % 50 == 0:
            print(f"{n}/{len(jobs)} labels, {time.time()-t0:.0f}s", flush=True)
    out = [{"ticket_id": r["ticket_id"], "llm_v2": llm_label(r["text"], "v2")} for r in rows]
    write_csv(RUNS / "llm_labels_pool.csv", out)
    write_csv(RUNS / "llm_labels_audit_v1_v2.csv", [{"ticket_id": r["ticket_id"], "llm_v1": llm_label(r["text"], "v1"), "llm_v2": llm_label(r["text"], "v2")} for r in audit])
    write_csv(RUNS / "llm_labels_holdout.csv", [{"ticket_id": h["ticket_id"], "llm_v2": llm_label(h["text"], "v2")} for h in hold])
    print("done", time.time() - t0)

def demo(n=3):
    """Live: label a few tickets now (uncached), then summarize the cached run."""
    head("Labeling with the local model, guideline v2")
    rows = random.Random(7).sample(pool(), n)
    for r in rows:
        t = time.time()
        lab = parse_label(chat(label_prompt("v2"), "Ticket: " + r["text"], use_cache=False))
        print(f"  {DIM}{r['text'][:88]}{R}\n    -> {B}{lab}{R}  {DIM}({time.time()-t:.1f}s on CPU){R}")
    done = read_csv(RUNS / "llm_labels_pool.csv")
    print(f"\n  full run (cached): {B}{len(done)}{R} pool tickets labeled, also 150 audit tickets with guideline v1, 200 holdout tickets")

if __name__ == "__main__":
    demo() if "--demo" in sys.argv else run_all()
