"""Memory has a write path and a read path. Session 1 ends: the model saves durable facts. Session 2 (a new process) recalls them."""
import sys, os, asyncio
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rich.console import Console
from agent.common import Meter
from agent.routes import remember, MEM, ask
C = Console(highlight=False); T, A = "#FF8C42", "#5CE1E6"
if os.path.exists(MEM[1]): os.remove(MEM[1])
session1 = ("user: Quick update from today's call: Willow Street Deli wants one combined invoice at the end of each month from now on.\n"
            "assistant: Noted.\nuser: Also, what's the weather like in Kingston?\nassistant: I can't check the weather.")
C.print(f"[bold {T}]Session 1[/] ends. Transcript:\n[dim]{session1}[/]\n")
m = Meter(); facts = remember(session1, m)
C.print(f"[bold {T}]Saved to memory[/] [{A}]({m.tokens} tokens)[/]:")
for f in facts: C.print(f"   + {f}")
C.print(f"\n[bold {T}]Session 2[/], a new day, a fresh context window:")
q = "How does Willow Street Deli want to be invoiced?"
res = asyncio.run(ask("memory", q)); C.print(f"[bold]Q:[/] {q}\n[bold]A:[/] {res['answer']}  [{A}]{res['tokens']} tokens · {res['seconds']} s[/]")
