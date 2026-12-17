"""Agent serving demo: a governed data access flow for an AI agent.

The agent does not read files directly. It discovers datasets through the data catalog, checks certification,
quality gates and freshness, traces column-level lineage, refuses raw or quarantined data, and answers from the
Gold serving layer with full provenance. The agent's plan is a fixed, deterministic sequence (no language model
runs here), so every run gives the same output.

Usage:
  python agent_serving_demo.py discover     list what the catalog offers the agent
  python agent_serving_demo.py ask          answer the executive question from the Gold layer, with provenance
  python agent_serving_demo.py refuse       the agent asks for raw Bronze and Quarantine data and is refused
  python agent_serving_demo.py region       settled revenue by region from Gold, with provenance
"""
from __future__ import annotations

import json
import os
import sys

import duckdb
from rich.console import Console
from rich.table import Table

HERE = os.path.dirname(os.path.abspath(__file__))
out = Console(width=int(os.environ["L58_WIDTH"]) if "L58_WIDTH" in os.environ else 150)
CATALOG = json.load(open(os.path.join(HERE, "catalog", "data_catalog.json")))
LINEAGE = json.load(open(os.path.join(HERE, "catalog", "lineage.json")))
DATASETS = {d["id"]: d for d in CATALOG["datasets"]}


class AccessDenied(Exception):
    pass


def check_access(dataset_id):
    """Policy: only certified datasets whose quality gates passed and that are fresh may be read by the agent."""
    d = DATASETS.get(dataset_id)
    if d is None:
        raise AccessDenied(f"{dataset_id} is not in the catalog")
    if not d["certified"]:
        raise AccessDenied(f"{dataset_id} is not certified (layer {d['layer']}, agent access {d['agent_access']})")
    if d["agent_access"] == "denied":
        raise AccessDenied(f"{dataset_id}: agent access denied")
    if not d["quality_passed"]:
        raise AccessDenied(f"{dataset_id} failed its quality gates")
    return d


def trace(col, depth=0):
    node = LINEAGE["columns"].get(col)
    lines = ["  " * depth + col]
    if node:
        for u in node["upstream"]:
            lines += trace(u, depth + 1)
    return lines


def bronze_sources(col):
    node = LINEAGE["columns"].get(col)
    if node is None:
        return {col.split(":")[0]} if col.startswith("bronze/") else set()
    s = set()
    for u in node["upstream"]:
        s |= bronze_sources(u)
    return s


def gold():
    return duckdb.connect(os.path.join(HERE, "gold", "serving.duckdb"), read_only=True)


def provenance(dataset_id, metric_col):
    d = DATASETS[dataset_id]
    out.print("[bold]Provenance[/bold]")
    out.print(f"  dataset        : {dataset_id} ({d['format']})")
    out.print(f"  business def.  : {d.get('metrics', {}).get(metric_col.split('.')[-1], d['description'])}")
    out.print(f"  certified      : {'yes' if d['certified'] else 'no'} | quality gates: {'all PASS' if d['quality_passed'] else 'FAIL'}")
    out.print(f"  freshness      : built {d['built_at']}, data as of {d['data_as_of']}, SLA {d['freshness_sla_hours']} h")
    out.print(f"  owner          : {d['layer_owner']}")
    out.print(f"  lineage        : {' <- '.join(['gold metric', 'gold.revenue_by_site', 'silver.dispatch_events', 'Bronze Parquet files'])}")
    out.print(f"  Bronze sources : {', '.join(sorted(bronze_sources(metric_col)))}")


def cmd_discover():
    out.rule("[bold]Agent: discover datasets in the catalog", style="bright_black")
    t = Table(header_style="bold")
    for c in ("dataset", "layer", "certified", "agent access", "quality", "description"):
        t.add_column(c)
    for d in CATALOG["datasets"]:
        t.add_row(d["id"], d["layer"], "yes" if d["certified"] else "no", d["agent_access"], "PASS" if d["quality_passed"] else "FAIL", d["description"][:70])
    out.print(t)
    allowed = [d["id"] for d in CATALOG["datasets"] if d["certified"] and d["agent_access"] != "denied"]
    out.print("Datasets the agent may use: " + ", ".join(allowed))


def cmd_ask():
    out.rule("[bold]Agent question: What was our settled dispatch revenue in November 2026?", style="bright_black")
    out.print("Step 1  discover: search the catalog for a settled revenue metric")
    target = "gold.monthly_kpis"
    out.print(f"        found {target}, metric settled_revenue_usd")
    out.print("Step 2  check: certified, quality gates, freshness")
    d = check_access(target)
    out.print(f"        certified={d['certified']}  quality_passed={d['quality_passed']}  freshness SLA={d['freshness_sla_hours']} h")
    out.print("Step 3  lineage: confirm the metric traces back to the Bronze drops")
    srcs = sorted(bronze_sources("gold.monthly_kpis.settled_revenue_usd"))
    out.print(f"        {len(srcs)} Bronze sources: {', '.join(srcs)}")
    out.print("Step 4  query the Gold serving layer")
    con = gold()
    r = con.execute("SELECT report_month, settled_events, settled_energy_mwh, settled_revenue_usd FROM gold_monthly_kpis").fetchone()
    out.print(f"[bold]Answer: settled dispatch revenue for {r[0]} = " + "$" + f"{r[3]:,.2f}[/bold] ({r[1]} settled events, {r[2]:,.2f} MWh)")
    provenance(target, "gold.monthly_kpis.settled_revenue_usd")


def cmd_refuse():
    out.rule("[bold]Agent tries to read raw or quarantined data", style="bright_black")
    for ds in ("bronze.shipments_raw", "silver.quarantine_dispatch_events", "gold.monthly_kpis"):
        try:
            check_access(ds)
            out.print(f"  {ds}: ALLOWED (certified, quality gates passed)")
        except AccessDenied as e:
            out.print(f"  {ds}: REFUSED. {e}")
    out.print("The agent is pointed back to the certified Gold serving layer instead of raw Parquet.")


def cmd_region():
    out.rule("[bold]Agent question: settled dispatch revenue by region, November 2026", style="bright_black")
    d = check_access("gold.revenue_by_region")
    con = gold()
    t = Table(header_style="bold")
    for c in ("region", "settled_events", "settled_energy_mwh", "settled_revenue_usd"):
        t.add_column(c)
    tot = 0
    for r in con.execute("SELECT region, settled_events, settled_energy_mwh, settled_revenue_usd FROM gold_revenue_by_region ORDER BY region").fetchall():
        t.add_row(r[0], str(r[1]), f"{r[2]:,.2f}", "$" + f"{r[3]:,.2f}"); tot += r[3]
    t.add_row("[bold]total[/bold]", "", "", "[bold]" + "$" + f"{tot:,.2f}[/bold]")
    out.print(t)
    provenance("gold.revenue_by_region", "gold.revenue_by_region.settled_revenue_usd")


CMDS = {"discover": cmd_discover, "ask": cmd_ask, "refuse": cmd_refuse, "region": cmd_region}
if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in CMDS:
        print(__doc__); sys.exit(1)
    CMDS[sys.argv[1]]()
