"""Ask the reconciliation agent from the terminal: python ask.py "question" """
import json, sys
from agent.agent import run
for ev in run(" ".join(sys.argv[1:]) or "Which reconciliation breaks do we have and how much money is at risk?"):
    if ev["step"] == "tools": print(f"[tools] {ev['count']} MCP tools from DataSQRL")
    elif ev["step"] == "plan": print(f"[plan]  {json.dumps(ev['calls'])}  ({ev['secs']} s)")
    elif ev["step"] == "call": print(f"[call]  {ev['tool']} {json.dumps(ev['args'])} -> {ev['rows']} rows, {ev['ms']} ms")
    else:
        print("[answer]", ev["text"])
        for row in ev["table"]: print("   ", " | ".join(str(x) for x in row))
        for f in ev["fix"]: print("[fix]  ", f)
