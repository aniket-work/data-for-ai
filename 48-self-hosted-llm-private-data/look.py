"""A first look at the synthetic notes: what is inside, and how much of it is personal."""
from collections import Counter
from rich.console import Console
from rich.table import Table
from common import load_notes

con = Console(width=110)
notes = load_notes()
n = notes[0]
con.print(f"[bold #C77DFF]Brindlecove Physiotherapy[/] (fictional), {len(notes)} synthetic intake notes. Note {n['id']}:")
con.print(n["text"], style="#E2E8F0")
c = Counter(g["type"] for x in notes for g in x["gold"])
t = Table(title=f"{sum(c.values())} personal details hidden in {len(notes)} notes")
t.add_column("type"); t.add_column("count", justify="right"); t.add_column("example (all invented)")
ex = {}
for g in n["gold"]:
    ex.setdefault(g["type"], g["text"])
for k, v in c.most_common():
    t.add_row(k, str(v), ex.get(k, ""))
con.print(t)
con.print("Also in the notes, and [bold #B8E986]not[/] personal: visit dates, invoice numbers, pain scores, exercises.")
