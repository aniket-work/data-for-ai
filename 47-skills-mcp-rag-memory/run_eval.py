"""Runs every question through every route, N runs each, and checks each answer against gold computed from the current database.
usage: python run_eval.py --state base|after [--runs 2] [--only L1,L2] ; results go to runs/<state>/run<N>.jsonl (resumable)"""
import sys, os, json, asyncio, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from agent.routes import ask, ROUTES, McpTools
from questions import Q, check
from data.gold import gold
async def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--state", default="base"); ap.add_argument("--runs", type=int, default=2); ap.add_argument("--only", default="")
    a = ap.parse_args(); g = gold(); qs = [q for q in Q if not a.only or q["id"] in a.only.split(",")]
    os.makedirs(f"runs/{a.state}", exist_ok=True)
    async with McpTools() as mcp:
        for n in range(1, a.runs + 1):
            path = f"runs/{a.state}/run{n}.jsonl"
            done = {(r["id"], r["route"]) for r in map(json.loads, open(path))} if os.path.exists(path) else set()
            for q in qs:
                for route in ROUTES:
                    if (q["id"], route) in done: continue
                    res = await ask(route, q["q"], mcp, seed=n)
                    res.update(id=q["id"], kind=q["kind"], question=q["q"], run=n, verdict=check(q, res["answer"], g))
                    open(path, "a").write(json.dumps(res) + "\n")
                    print(f"run{n} {q['id']} {route:9s} {res['verdict']:8s} {res['tokens']:5d} tok {res['seconds']:6.1f} s", flush=True)
asyncio.run(main())
