"""python ask.py "question"  - prints every step of the agent."""
import json, sys
from agent.agent import Agent
for e in Agent().ask(" ".join(sys.argv[1:]) or "Who are our 5 most profitable customers?"):
    e = {k: v for k, v in e.items() if k != "sql"}
    print(json.dumps(e)[:900])
