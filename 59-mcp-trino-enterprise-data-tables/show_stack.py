"""Show the three containers, the Trino coordinator and its catalogs:  python show_stack.py"""
import json
import subprocess

import httpx
import trino
from rich.console import Console
from rich.table import Table

TEAL = "#2DD4BF"
con = Console(highlight=False)
out = subprocess.run(["docker", "ps", "--filter", "name=l59-", "--format", "{{.Names}}|{{.Image}}|{{.Status}}"],
                     capture_output=True, text=True).stdout.strip().splitlines()
t = Table(title="Docker containers for Lesson 59", title_style=f"bold {TEAL}", border_style="#334155")
t.add_column("container", style=f"bold {TEAL}"); t.add_column("image"); t.add_column("status")
for line in sorted(out):
    t.add_row(*line.split("|"))
con.print(t)
info = httpx.get("http://127.0.0.1:18592/v1/info").json()
con.print(f"Trino {info['nodeVersion']['version']} coordinator: [bold {TEAL}]{info['state']}[/]   Iceberg REST /v1/config: "
          f"[bold {TEAL}]{httpx.get('http://127.0.0.1:18591/v1/config').status_code}[/]")
c = trino.dbapi.connect(host="127.0.0.1", port=18592, user="mcp_agent").cursor()
c.execute("SHOW CATALOGS")
names = [r[0] for r in c.fetchall()]
kind = {"lakehouse": "Apache Iceberg lakehouse (REST catalog)", "ops": "PostgreSQL 16 operational database",
        "reference": "Trino memory catalog (reference tables)", "system": "Trino internals (blocked for the agent)"}
t = Table(title="Trino catalogs the agent's user can list", title_style=f"bold {TEAL}", border_style="#334155")
t.add_column("catalog", style=f"bold {TEAL}"); t.add_column("what it is")
for n in names:
    t.add_row(n, kind.get(n, ""))
con.print(t)
