"""Ask both agents the same question from the terminal.

    python ask.py "What was our Q3 Net Revenue Retention and active Enterprise ARR?"
    python ask.py --agent semantic "What is our CAC payback?"
"""
import argparse
import json

from agent.agents import ask_raw, ask_semantic

p = argparse.ArgumentParser()
p.add_argument("question")
p.add_argument("--agent", choices=["raw", "semantic", "both"], default="both")
p.add_argument("--json", action="store_true")
a = p.parse_args()

for name, fn in [("raw", ask_raw), ("semantic", ask_semantic)]:
    if a.agent not in (name, "both"):
        continue
    r = fn(a.question)
    if a.json:
        print(json.dumps(r, indent=2, default=str))
        continue
    title = "RAW TEXT-TO-SQL (schema only)" if name == "raw" else "SEMANTIC-LAYER AGENT (governed metrics)"
    print(f"\n=== {title}  [{r['seconds']} s]")
    if r.get("plan"):
        print("plan:", json.dumps(r["plan"]))
    if r.get("refused"):
        print("refused:", r["refused"])
        continue
    print(r.get("sql", ""))
    if r.get("error"):
        print("ERROR:", r["error"])
    for part in r.get("parts") or [{"result": r.get("result")}]:
        res = part.get("result")
        if res:
            print(" | ".join(res["columns"]))
            for row in res["rows"][:8]:
                print(" | ".join(f"{v:,.4f}" if isinstance(v, float) else str(v) for v in row))
