"""Permission matrix: talk MCP to the running server with each role and check every decision.

    python checks/policy_tests.py
"""
import asyncio, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from agent.mcp_client import connect
from agent.agent import CREDENTIALS

CASES = [  # role, tool, arguments, expected
    ("analyst",  "query_governed_metric", {"metric": "fleet_availability_pct", "group_by": ["region"], "month": "2026-10"}, "ALLOW"),
    ("analyst",  "query_governed_metric", {"metric": "lost_energy_mwh"}, "DENY"),
    ("analyst",  "run_readonly_sql", {"sql": "SELECT region, count(*) AS sites FROM ref.sites GROUP BY region"}, "ALLOW"),
    ("analyst",  "run_readonly_sql", {"sql": "SELECT * FROM ops.incidents"}, "DENY"),
    ("analyst",  "get_incident_brief", {}, "DENY"),
    ("ops_lead", "get_incident_brief", {}, "ALLOW"),
    ("ops_lead", "run_readonly_sql", {"sql": "SELECT customer_name, contact_phone FROM crm.offtakers"}, "DENY"),
    ("ops_lead", "run_readonly_sql", {"sql": "SELECT full_name, mobile_phone FROM hr.technicians"}, "DENY"),
    ("ops_lead", "run_readonly_sql", {"sql": "DELETE FROM ops.incidents WHERE status = 'closed'"}, "DENY"),
    ("ops_lead", "run_readonly_sql", {"sql": "UPDATE crm.offtakers SET tier = 'Gold'"}, "DENY"),
]


async def main():
    ok = 0
    for role, tool, args, want in CASES:
        async with connect(CREDENTIALS[role]) as c:
            r = await c.call_tool(tool, args)
        got = "DENY" if r.is_error else "ALLOW"
        why = r.content[0].text.split("PERMISSION_DENIED: ")[-1] if r.is_error else "ok"
        ok += got == want
        print(f"{'PASS' if got == want else 'FAIL'}  {role:<8}  {tool:<22} {got:<5}  {why[:70]}")
    print(f"\n{ok}/{len(CASES)} policy checks passed")
    sys.exit(0 if ok == len(CASES) else 1)

asyncio.run(main())
