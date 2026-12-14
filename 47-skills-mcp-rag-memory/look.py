"""Step 1: look at what the agent can use. One company, four kinds of context."""
import sys, os, json, glob, sqlite3
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rich.console import Console; from rich.table import Table
from agent.routes import skills, chunks, memories
from questions import Q
C = Console(highlight=False); T, A = "#FF8C42", "#5CE1E6"
db = sqlite3.connect("data/kettlewick.db")
t = Table(title=f"[bold {T}]Live database[/] (via MCP)", title_justify="left", header_style=f"bold {A}"); t.add_column("table"); t.add_column("rows", justify="right")
for (n,) in db.execute("select name from sqlite_master where type='table' order by name"): t.add_row(n, str(db.execute(f"select count(*) from {n}").fetchone()[0]))
s = Table(title=f"[bold {T}]Skills[/] (name + description always visible)", title_justify="left", header_style=f"bold {A}"); s.add_column("skill"); s.add_column("description", max_width=70)
for n, v in skills().items(): s.add_row(n, v["description"])
C.print(t); C.print(s)
docs = sorted({c["doc"] for c in chunks()})
C.print(f"[bold {T}]Documents[/] (via RAG): {len(docs)} files, {len(chunks())} chunks: [dim]" + ", ".join(d[:-3] for d in docs) + "[/]")
ms = memories(); C.print(f"[bold {T}]Memory[/] (from earlier sessions): {len(ms)} facts, for example:")
for m in ms[:2]: C.print(f"   [dim]({m['date']})[/] {m['fact']}")
from collections import Counter
C.print(f"\n[bold]{len(Q)} questions:[/] " + ", ".join(f"[{A}]{k}[/] {v}" for k, v in Counter(q['kind'] for q in Q).items()))
