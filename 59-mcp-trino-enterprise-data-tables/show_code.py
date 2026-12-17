"""Show a few lines of a project file with syntax colors, for the demo:  python show_code.py server | guard"""
import sys
from rich.console import Console
from rich.syntax import Syntax

PARTS = {
    "server": ("mcp_trino_server.py", [138, 143, 144, 145, 147, 148, 149, 150, 153, 165, 166, 167, 185, 186, 187, 202, 203, 204, 208, 211],
               "The MCP server: a tool is a decorated Python function"),
    "guard": ("sql_guard.py", list(range(25, 35)) + list(range(57, 76)),
              "The SQL guard: policy, forbidden statements, parse and read-only checks"),
}
name, pick, title = PARTS[sys.argv[1]]
lines = open(name).read().splitlines()
code = "\n".join(lines[i - 1] for i in pick)
a, b = pick[0], pick[-1]
con = Console(width=150, highlight=False)
con.print(f"[bold #2DD4BF]{name}[/]  [#94A3B8]{title}  (lines {a} to {b})[/]")
syn = Syntax(code, "python", theme="github-dark", line_numbers=False, background_color="#0B1120")
from rich.text import Text
t = Text()
for n, line in zip(pick, syn.highlight(code).split("\n")):
    t.append(f"{n:>4} ", style="#475569"); t.append_text(line); t.append("\n")
con.print(t)
