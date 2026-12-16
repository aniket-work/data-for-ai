"""One line per quote request: latency, total, crew, checks. Usage: python scripts/show_runs.py before"""
import sys
from rich.console import Console
from common import runs, pct

C = Console(width=146, highlight=False)
run = sys.argv[1] if len(sys.argv) > 1 else "before"
rows = runs(run)
for r in rows:
    p = r.get("plan", {}); e = r.get("estimate", {}); s = r.get("schedule", {})
    bad = [k for k, v in r["checks"].items() if not v]
    C.print(f'{r["id"]}  {p.get("job_type", "?"):<9} {str(p.get("city", "?")):<10} {r["seconds"]:6.1f} s   total USD {e.get("total", 0):>9,.0f}   '
            f'crew {s.get("crew_id")} from {s.get("start_week")}   trace {r["trace_id"][:12]}  ' + ("[green]checks ok[/]" if not bad else f"[red]failed: {', '.join(bad)}[/]"))
secs = [r["seconds"] for r in rows]
C.print(f"\n{len(rows)} requests, HTTP 200 for all {sum(r['status'] == 200 for r in rows)}; median {pct(secs, .5):.1f} s, slowest {max(secs):.1f} s; checks ok {sum(r['ok'] for r in rows)}/{len(rows)}")
