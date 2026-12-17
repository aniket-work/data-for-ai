"""Show a short, syntax-colored excerpt of a project file for the video:  python show_code.py rls | masking | identity | validator | gateway | audit"""
import sys

from rich.console import Console
from rich.syntax import Syntax
from rich.text import Text

PARTS = {
    "rls": ("setup_data.py", "-- Row-Level Security: enabled AND forced", 18, "sql", "PostgreSQL: forced RLS policies that trust only the signed context"),
    "masking": ("setup_data.py", "-- Column-level security: masking views", 30, "sql", "PostgreSQL: masking views and column privileges"),
    "identity": ("identity.py", "def verify_token(", 30, "python", "identity.py: every check a token must pass"),
    "validator": ("sql_validator.py", "def validate(", 36, "python", "sql_validator.py: checks on the syntax tree"),
    "gateway": ("governed_gateway.py", "        # 4. engine:", 16, "python", "governed_gateway.py: read only, timeout, signed identity"),
    "audit": ("audit_log.py", "    def append(", 18, "python", "audit_log.py: every entry stores the previous hash"),
}
name, marker, n, lang, title = PARTS[sys.argv[1]]
lines = open(name).read().splitlines()
start = next(i for i, l in enumerate(lines) if l.startswith(marker))
pick = list(range(start, min(start + n, len(lines))))
code = "\n".join(lines[i] for i in pick)
con = Console(highlight=False)
con.print(f"[bold #FCD34D]{name}[/]  [#94A3B8]{title}  (lines {pick[0] + 1} to {pick[-1] + 1})[/]")
syn = Syntax(code, lang, theme="github-dark", line_numbers=False, background_color="#0B1120")
t = Text()
for i, line in zip(pick, syn.highlight(code).split("\n")):
    t.append(f"{i + 1:>4} ", style="#475569"); t.append_text(line); t.append("\n")
con.print(t)
