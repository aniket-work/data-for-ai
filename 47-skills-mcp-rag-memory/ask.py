"""Ask one question through one route (or all five) and show what context the agent used.
usage: python ask.py "question" [--route skill|mcp|rag|memory|combined|all]"""
import sys, asyncio, argparse, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rich.console import Console
from agent.routes import ask, ROUTES, McpTools
C = Console(highlight=False); T, A = "#FF8C42", "#5CE1E6"
async def main():
    ap = argparse.ArgumentParser(); ap.add_argument("q"); ap.add_argument("--route", default="all"); a = ap.parse_args()
    routes = ROUTES if a.route == "all" else [a.route]
    C.print(f"[bold]Q:[/] {a.q}\n")
    async with McpTools() as mcp:
        for r in routes:
            res = await ask(r, a.q, mcp)
            C.print(f"[bold {T}]{r:9s}[/] [dim]" + " · ".join(f"{n}({x})" for n, x in res["trace"])[:150] + "[/]")
            C.print(f"          {res['answer']}")
            C.print(f"          [{A}]{res['tokens']} tokens · {res['seconds']} s · {res['calls']} LLM calls[/]\n")
asyncio.run(main())
