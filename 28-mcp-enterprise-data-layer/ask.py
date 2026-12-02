"""Ask the MCP agent from the terminal:  python ask.py --role analyst "What was fleet availability by region last month?" """
import argparse, asyncio, json
from agent.agent import run

p = argparse.ArgumentParser(); p.add_argument("--role", default="analyst", choices=["analyst", "ops_lead"]); p.add_argument("question")
a = p.parse_args()

async def main():
    async for e in run(a.question, a.role):
        k = e["kind"]
        if k == "handshake": print(f"[{e['t']:5.1f}s] connected to {e['server']} (MCP {e['protocol']}) as {e['role']}")
        elif k == "tools/list": print(f"[{e['t']:5.1f}s] tools/list     -> {', '.join(t['name'] for t in e['tools'])}")
        elif k == "resources/list": print(f"[{e['t']:5.1f}s] resources/list -> {', '.join(e['resources'])}")
        elif k == "resources/read": print(f"[{e['t']:5.1f}s] resources/read -> {e['uri']}")
        elif k == "tools/call": print(f"[{e['t']:5.1f}s] tools/call     -> {e['name']} {json.dumps(e['arguments'])}")
        elif k == "result": print(f"[{e['t']:5.1f}s] result         <- {json.dumps(e['data'].get('rows', e['data']))[:300]}")
        elif k == "denied": print(f"[{e['t']:5.1f}s] DENIED         <- {e['error']}")
        elif k == "answer": print(f"\nAgent: {e['text']}")

asyncio.run(main())
