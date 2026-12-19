"""Rich CLI benchmark for Northstar Freight & Logistics (fictional, synthetic data).

Usage:
  python benchmark.py traps         # The six catalog traps hidden in the warehouse
  python benchmark.py schema        # What the Raw Schema Agent sees (DDL + human comments)
  python benchmark.py catalog NAME  # The six catalog layers of one asset
  python benchmark.py discover T1   # Progressive discovery trace of the catalog agent
  python benchmark.py inspect T1    # Deep dive: both agents on one task
  python benchmark.py validate      # Plans checked by validate_plan before execution
  python benchmark.py scorecard     # Full 8-task head-to-head scorecard
"""
from __future__ import annotations
import sys
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich import box
import catalog as cat
from agents import (AgentReadyCatalogAgent, RAW_SCHEMA, RawSchemaAgent, TASKS, connect,
                     execute, gold_answers, run_benchmark)

console = Console(width=146, height=45)
AMBER = "#F59E0B"
MINT = "#34D399"
SLATE = "#94A3B8"
HDR = "bold #F8FAFC on #1E293B"
RAW, CAT = "Raw Schema Agent", "Agent-Ready Catalog Agent"


def show_traps():
    c = connect()
    one = lambda s: c.execute(s).fetchone()[0]
    legacy_q3 = one("SELECT SUM(freight_cents) FROM ship_fact_legacy WHERE qtr='2026-Q3'")
    gold_q3 = one("SELECT SUM(invoice_usd) FROM gold_shipments WHERE quarter='2026-Q3' AND status <> 'C'")
    fan = one("SELECT SUM(g.invoice_usd) FROM gold_shipments g JOIN shipment_legs l USING (shipment_id) WHERE g.quarter='2026-Q3' AND g.status <> 'C'")
    t = Table(title=f"[bold {AMBER}]Six Catalog Traps Hidden in the Northstar Freight Warehouse[/]",
              box=box.ROUNDED, border_style=AMBER, header_style=HDR, show_lines=True)
    t.add_column("#", style=f"bold {AMBER}", width=3)
    t.add_column("Trap", style="bold", width=24)
    t.add_column("What the Schema Shows", width=40)
    t.add_column("What Actually Happens", style=MINT, width=43)
    t.add_row("1", "Deprecated vs certified", "ship_fact_legacy: \"shipment facts used for revenue reporting\"",
              "Frozen 2026-06-30; South and West Q3 rows missing; gold_shipments is certified")
    t.add_row("2", "Unit trap", "freight_cents INTEGER next to surcharge_usd REAL",
              f"Q3 legacy freight = {legacy_q3:,} cents = ${legacy_q3/100:,.2f}, not ${legacy_q3:,}")
    t.add_row("3", "Cryptic status codes", "status = 'C' in two tables",
              "gold_shipments: 'C' = Cancelled; carrier_pickups: 'C' = Completed")
    t.add_row("4", "Fan-out join", "gold_shipments JOIN shipment_legs ON shipment_id",
              f"1:N join inflates Q3 revenue from ${gold_q3:,.2f} to ${fan:,.2f} ({fan/gold_q3:.1f}x)")
    t.add_row("5", "PII governance", "drivers.driver_ssn_raw beside driver_id_masked",
              "driver_ssn_raw is restricted; analytics must use driver_id_masked")
    t.add_row("6", "Stale staging", "stg_invoices_raw: \"latest raw invoices\"",
              "Freshness SLA failed (last load 2026-09-12); duplicates and mixed units")
    console.print(t)
    c.close()


def show_schema():
    console.print(Panel(RAW_SCHEMA.strip(), title=f"[bold {AMBER}]Raw Schema Agent Context: DDL + Human Comments[/]",
                        border_style=AMBER))
    console.print(f"[{SLATE}]Context size: ~{cat.approx_tokens(RAW_SCHEMA)} tokens. No units, no code meanings, no trust tiers, no join cardinality.[/]")


def show_catalog(name: str):
    a = cat.inspect_asset(name)
    tr = a["trust"]
    head = f"[bold #F8FAFC]{name}[/]   tier=[{MINT if tr['tier']=='certified_gold' else AMBER}]{tr['tier']}[/]"
    if tr.get("superseded_by"):
        head += f"   superseded_by=[{MINT}]{tr['superseded_by']}[/]"
    t = Table(title=f"[bold {MINT}]Agent-Ready Catalog: Six Layers for {name}[/]", box=box.ROUNDED,
              border_style=MINT, header_style=HDR, show_lines=True)
    t.add_column("Layer", style=f"bold {AMBER}", width=22)
    t.add_column("Machine-Readable Content", width=88)
    g = a["glossary"]
    cols = []
    for cn, m in g["columns"].items():
        s = f"{cn} ({m.get('unit')})"
        if "enum" in m:
            s += ": " + ", ".join(f"{k}={v}" for k, v in m["enum"].items())
        cols.append(s)
    t.add_row("1 Trust & lifecycle", head.replace("[bold #F8FAFC]", "").replace("[/]", "") and
              f"tier={tr['tier']}" + (f"; superseded_by={tr['superseded_by']}" if tr.get("superseded_by") else "") + f"; {tr.get('note','')}")
    t.add_row("2 Glossary & contracts", f"{g['description']} Grain: {g['grain']}\n" + "\n".join(cols)
              + ("\nMetric: " + "; ".join(g["metric_rules"].values()) if g.get("metric_rules") else ""))
    t.add_row("3 Join graph", "\n".join(f"-> {j['to']}  {j['cardinality']}{'  FAN-OUT' if j['fan_out'] else ''}  guard: {j['guard']}" for j in a["joins"]) or "(no declared joins)")
    q = a["quality"]
    t.add_row("4 Freshness & lineage", f"SLA {q['freshness_sla_hours']}h; last loaded {q['last_loaded']}; SLA {q['sla_status']}\n"
              + "; ".join(f"{k}: {v}" for k, v in q["lineage"].items()))
    gv = a["governance"]
    t.add_row("5 Governance & PII", f"classification={gv['classification']}; restricted={gv['restricted_columns'] or 'none'}"
              + (f"; safe alternative: {gv['safe_alternatives']}" if gv.get("safe_alternatives") else ""))
    p = a["patterns"]
    t.add_row("6 Verified patterns", ("OK: " + "\nOK: ".join(p["verified"]) + "\n" if p["verified"] else "")
              + "AVOID: " + "\nAVOID: ".join(p["anti_patterns"]))
    console.print(t)


def show_discover(tid: str):
    task = next(t for t in TASKS if t["id"] == tid.upper())
    ag = AgentReadyCatalogAgent()
    r = ag.run(task)
    body = f"[bold #F8FAFC]{task['id']}: {task['question']}[/]\n\n"
    for i, s in enumerate(r.trace, 1):
        body += f"[{AMBER}]{i}.[/] {s}\n"
    body += f"\n[{SLATE}]Catalog context used: ~{r.context_tokens} tokens (progressive discovery)[/]"
    console.print(Panel(body.rstrip(), title=f"[bold {MINT}]Progressive Discovery Trace[/]", border_style=MINT))
    console.print(Panel(r.sql, title=f"[bold {MINT}]Validated SQL[/]", border_style=MINT))


def show_inspect(tid: str):
    tid = tid.upper()
    task = next((t for t in TASKS if t["id"] == tid), None)
    if not task:
        console.print(f"Unknown task {tid}. Use T1..T8."); sys.exit(1)
    res = run_benchmark()
    gold = gold_answers()[tid]
    console.print(Panel(f"[bold #F8FAFC]{task['id']}: {task['title']}[/]\n[{SLATE}]Question:[/] {task['question']}\n"
                        f"[{SLATE}]Trap:[/] [{AMBER}]{task['trap']}[/]\n[{SLATE}]Gold answer:[/] [{MINT}]{gold}[/]",
                        border_style=AMBER, title="[bold #F8FAFC]Task Deep Dive[/]"))
    t = Table(box=box.ROUNDED, border_style=MINT, header_style=HDR, show_lines=True)
    t.add_column("Agent", style="bold", width=20)
    t.add_column("Verdict", width=8)
    t.add_column("SQL & Result", width=82)
    for name in (RAW, CAT):
        r = next(x for x in res[name] if x.task_id == tid)
        v = f"[bold {MINT}]PASS[/]" if r.passed else f"[bold {AMBER}]FAIL[/]"
        body = f"[{SLATE}]{r.sql}[/]\n{r.answer}"
        if r.failure_reason:
            body += f"\n[{AMBER}]Why it failed:[/] {r.failure_reason}"
        if name == CAT and r.validation and r.validation["issues"]:
            body += f"\n[{MINT}]Validator caught:[/] " + ", ".join(i["rule"] for i in r.validation["issues"]) + " (plan rewritten before running)"
        t.add_row(name, v, body)
    console.print(t)


def show_validate():
    raw = RawSchemaAgent()
    t = Table(title=f"[bold {MINT}]validate_plan: Raw Schema Agent Plans Checked Against the Catalog[/]",
              box=box.ROUNDED, border_style=MINT, header_style=HDR, show_lines=True)
    t.add_column("Task", style="bold", width=6)
    t.add_column("Plan Tables", width=34)
    t.add_column("Verdict", width=9)
    t.add_column("Rules Triggered", width=60)
    for task in TASKS:
        sql = raw.PLANS[task["id"]]
        v = cat.validate_plan({"sql": sql, "question": task["question"]})
        col = MINT if v["verdict"] == "approve" else AMBER
        t.add_row(task["id"], ", ".join(dict.fromkeys(cat._tables(sql))), f"[{col}]{v['verdict']}[/]",
                  ", ".join(i["rule"] for i in v["issues"]) or "none")
    console.print(t)


def show_scorecard():
    res = run_benchmark()
    t = Table(title=f"[bold {AMBER}]Head-to-Head Scorecard: 8 Freight Analytics Tasks (Northstar Freight & Logistics)[/]",
              box=box.ROUNDED, border_style=AMBER, header_style=HDR, show_lines=True)
    t.add_column("Task", style="bold", width=50)
    t.add_column(RAW, justify="center", width=28)
    t.add_column(CAT, justify="center", width=28)
    label = {"deprecated_read": "DEPRECATED", "fan_out": "FAN-OUT", "pii_leak": "PII", "stale_staging_read": "STALE"}
    for i, task in enumerate(TASKS):
        cells = []
        for name in (RAW, CAT):
            r = res[name][i]
            if r.passed:
                cells.append(f"[bold {MINT}]PASS[/]")
            else:
                tags = "+".join(label[f] for f in sorted(r.flags)) or "WRONG"
                cells.append(f"[bold {AMBER}]FAIL ({tags})[/]")
        t.add_row(f"{task['id']}: {task['title']}", *cells)
    console.print(t)
    s = Table(title=f"[bold {MINT}]Summary Metrics (Local Python + SQLite + Deterministic Router, No External LLM)[/]",
              box=box.ROUNDED, border_style=MINT, header_style=HDR)
    s.add_column("Agent", style="bold", width=28)
    for h in ("Passed", "Deprecated Reads", "Fan-out Bugs", "PII Leaks", "Stale Reads", "Avg Context Tokens"):
        s.add_column(h, justify="center", width=13)
    for name in (RAW, CAT):
        rs = res[name]
        cnt = lambda f: sum(f in r.flags for r in rs)
        style = MINT if name == CAT else AMBER
        s.add_row(f"[{style}]{name}[/]", f"[{style}]{sum(r.passed for r in rs)} / {len(rs)}[/]",
                  str(cnt("deprecated_read")), str(cnt("fan_out")), str(cnt("pii_leak")), str(cnt("stale_staging_read")),
                  str(round(sum(r.context_tokens for r in rs) / len(rs))))
    console.print(s)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "scorecard"
    arg = sys.argv[2] if len(sys.argv) > 2 else None
    if cmd == "traps": show_traps()
    elif cmd == "schema": show_schema()
    elif cmd == "catalog": show_catalog(arg or "gold_shipments")
    elif cmd == "discover": show_discover(arg or "T1")
    elif cmd == "inspect": show_inspect(arg or "T1")
    elif cmd == "validate": show_validate()
    elif cmd == "scorecard": show_scorecard()
    else:
        print(__doc__); sys.exit(1)
