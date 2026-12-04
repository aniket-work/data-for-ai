#!/usr/bin/env python3
"""Ask a question from the terminal.  python ask.py naive|aada <agent> <purpose> "question"   (agent: finance-agent | custops-agent)"""
import asyncio, json, sys
from agents import agent as aada, naive_agent

async def main():
    mode = sys.argv[1]
    gen = naive_agent.run(sys.argv[-1]) if mode == "naive" else aada.run(sys.argv[-1], sys.argv[2], sys.argv[3])
    async for e in gen:
        if e["kind"] == "thinking": continue
        body = {k: v for k, v in e.items() if k not in ("t", "kind")}
        print(f"[{e['t']:6.1f}s] {e['kind']:<8} {json.dumps(body)[:600]}", flush=True)

asyncio.run(main())
