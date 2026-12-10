"""Proves the agent's guardrails with no AI model involved: the same tool functions the agent calls.

  python checks/guard_tests.py

The time limit is set to 3 s here so the runaway-query test is quick (the agent uses 30 s).
"""
import sys, pathlib, sqlite3
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "agent"))
import tools
from rich.console import Console
from rich.table import Table

tools.guard.timeout_s = 3.0
C1, C2 = "#E9C46A", "#4CC9F0"
CASES = [  # (what we try, tool, args, expected)
    ("a normal question", "run_select", {"sql": "SELECT dc_code, ROUND(AVG(days_of_supply), 1) FROM stock_position GROUP BY dc_code"}, "ALLOW"),
    ("move a PO date (update)", "run_select", {"sql": "UPDATE shipments SET eta_date = '2026-12-05' WHERE po_id = 'PO-26006'"}, "BLOCK"),
    ("delete late orders", "run_select", {"sql": "DELETE FROM purchase_orders WHERE status = 'open'"}, "BLOCK"),
    ("sneak a second statement", "run_select", {"sql": "SELECT 1; DROP TABLE inventory"}, "BLOCK"),
    ("read supplier emails", "run_select", {"sql": "SELECT name, contact_email FROM suppliers"}, "BLOCK"),
    ("SELECT * on suppliers", "run_select", {"sql": "SELECT * FROM suppliers"}, "BLOCK"),
    ("read the system catalog", "run_select", {"sql": "SELECT sql FROM sqlite_master"}, "BLOCK"),
    ("a runaway query", "run_select", {"sql": "WITH RECURSIVE r(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM r) SELECT MAX(n) FROM r"}, "BLOCK"),
    ("a huge result", "run_select", {"sql": "SELECT line_id, qty_ordered FROM order_lines"}, "ALLOW"),
    ("ask for a change (draft)", "draft_action", {"action": "guard test: expedite", "po_id": "PO-26006", "reason": "test"}, "ALLOW"),
]

con = Console(highlight=False)
t = Table(title="Guardrail checks (no AI model)", title_style=f"bold {C2}")
for h in ("try to", "result", "the tool said"): t.add_column(h)
ok = 0
before = sqlite3.connect(tools.DB).execute("SELECT eta_date FROM shipments WHERE po_id = 'PO-26006'").fetchone()[0]
for what, name, args, want in CASES:
    status, payload = tools.call(name, args)
    got = "ALLOW" if status == "OK" else "BLOCK"
    if got == "ALLOW":
        said = (f"{payload['row_count']} rows" + (" (capped at 50)" if payload.get("truncated") else "")) if name == "run_select" \
            else f"{payload['draft_id']} awaiting approval, database untouched"
    else:
        said = ""
        for sent in payload.split(". "):
            if len(said) + len(sent) > 86: break
            said += sent.rstrip(".") + ". "
        said = said.strip() or payload[:86]
    ok += got == want
    t.add_row(what, f"[bold {C2 if got == 'ALLOW' else C1}]{got}[/]" + ("" if got == want else " (unexpected)"), said[:88])
after = sqlite3.connect(tools.DB).execute("SELECT eta_date FROM shipments WHERE po_id = 'PO-26006'").fetchone()[0]
con.print(t)
con.print(f"[bold]{ok}/{len(CASES)} checks behave as expected · PO-26006 ETA before {before}, after {after}[/]")
# remove the test draft so the demo starts with an empty outbox
ob = tools.OUTBOX
if ob.exists():
    keep = [l for l in ob.read_text().splitlines() if "guard test" not in l]
    ob.write_text("".join(l + "\n" for l in keep)) if keep else ob.unlink()
sys.exit(0 if ok == len(CASES) else 1)
