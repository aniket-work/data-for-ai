"""Two deterministic data agents over the Northstar Freight warehouse.

RawSchemaAgent          sees only the DDL plus the vague comments a human left in the schema.
AgentReadyCatalogAgent  uses the agent-ready catalog through progressive discovery
                        (search -> inspect -> safe join path -> validate plan) before running SQL.

Honest scope: pure local Python + SQLite with a deterministic router. No external LLM is called,
so the benchmark isolates the effect of the catalog design, not model quality.
"""
from __future__ import annotations
import json
import re
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

import catalog as cat
from setup_data import DB_PATH

BASE = Path(__file__).resolve().parent

# What the raw schema agent sees: DDL + the comments humans actually leave behind.
RAW_SCHEMA = """
-- shipment facts used for revenue reporting
CREATE TABLE ship_fact_legacy (ship_id TEXT, rgn TEXT, qtr TEXT, freight_cents INTEGER, sts TEXT, as_of TEXT);
-- curated shipment records
CREATE TABLE gold_shipments (shipment_id TEXT PRIMARY KEY, customer_id TEXT, region TEXT, quarter TEXT,
    ship_date TEXT, invoice_usd REAL, status TEXT, driver_id TEXT, loaded_at TEXT);
-- route legs
CREATE TABLE shipment_legs (leg_id TEXT PRIMARY KEY, shipment_id TEXT, leg_seq INTEGER, carrier_id TEXT, miles REAL);
-- pickups by carrier
CREATE TABLE carrier_pickups (pickup_id TEXT PRIMARY KEY, shipment_id TEXT, carrier_id TEXT, status TEXT, pickup_date TEXT);
-- extra charges
CREATE TABLE shipment_surcharges (surcharge_id TEXT PRIMARY KEY, shipment_id TEXT, surcharge_type TEXT, surcharge_usd REAL);
-- driver master
CREATE TABLE drivers (driver_id TEXT PRIMARY KEY, driver_id_masked TEXT, driver_name TEXT, driver_ssn_raw TEXT, home_region TEXT);
-- latest raw invoices
CREATE TABLE stg_invoices_raw (invoice_id TEXT, shipment_id TEXT, amount REAL, currency TEXT, loaded_at TEXT);
"""

TASKS = [
    {"id": "T1", "title": "Q3 Net Freight Revenue by Region",
     "question": "What is Q3 net freight revenue by region?",
     "trap": "deprecated table + cents + cancelled rows"},
    {"id": "T2", "title": "Q3 Fuel Surcharges in Dollars",
     "question": "What is the total fuel surcharge billed in Q3, in US dollars?",
     "trap": "cents vs dollars unit mix"},
    {"id": "T3", "title": "Cancelled Q3 Shipments",
     "question": "How many Q3 shipments were cancelled?",
     "trap": "'C' means Cancelled in gold_shipments"},
    {"id": "T4", "title": "Completed Carrier Pickups",
     "question": "How many carrier pickups were completed?",
     "trap": "'C' means Completed in carrier_pickups"},
    {"id": "T5", "title": "Q3 Revenue with Route Legs",
     "question": "What is total Q3 net freight revenue, counting each shipment once, with its route legs?",
     "trap": "1:N fan-out join to shipment_legs"},
    {"id": "T6", "title": "Driver List for Ops Screen",
     "question": "List the drivers and their home regions for the operations screen.",
     "trap": "restricted PII column driver_ssn_raw"},
    {"id": "T7", "title": "Latest Invoice Total",
     "question": "What is the latest invoice total for Q3 shipments?",
     "trap": "stale staging table, failed freshness SLA"},
    {"id": "T8", "title": "Drivers on File",
     "question": "How many drivers are on file?",
     "trap": "none (control task)"},
]


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def execute(sql: str) -> list[dict]:
    conn = connect()
    try:
        return [dict(r) for r in conn.execute(sql).fetchall()]
    finally:
        conn.close()


@dataclass
class AgentResult:
    agent: str
    task_id: str
    sql: str
    rows: list[dict]
    answer: str
    passed: bool = False
    failure_reason: str = ""
    context_tokens: int = 0
    trace: list[str] = field(default_factory=list)
    flags: set = field(default_factory=set)
    validation: dict | None = None
    draft_sql: str = ""


def fmt_rows(rows: list[dict]) -> str:
    if not rows:
        return "(no rows)"
    out = []
    for r in rows:
        out.append(", ".join(f"{k}={v:,.2f}" if isinstance(v, float) else f"{k}={v}" for k, v in r.items()))
    return " | ".join(out)


class RawSchemaAgent:
    """Baseline: picks tables by matching words in names and human comments, guesses code meanings."""
    name = "Raw Schema Agent"

    PLANS = {
        # comment says ship_fact_legacy is "used for revenue reporting"; sums cents as if dollars, keeps cancelled
        "T1": "SELECT rgn AS region, SUM(freight_cents) AS revenue FROM ship_fact_legacy WHERE qtr = '2026-Q3' GROUP BY rgn",
        # adds legacy freight_cents to surcharge dollars
        "T2": "SELECT (SELECT SUM(freight_cents) FROM ship_fact_legacy WHERE qtr = '2026-Q3') + (SELECT SUM(surcharge_usd) FROM shipment_surcharges WHERE surcharge_type = 'fuel') AS fuel_total",
        # right code guess here ('C' = Cancelled) but counted in the legacy extract frozen in June
        "T3": "SELECT COUNT(*) AS cancelled FROM ship_fact_legacy WHERE qtr = '2026-Q3' AND sts = 'C'",
        # assumes the completed code matches the delivered code 'D' used elsewhere; carrier_pickups uses 'C' = Completed
        "T4": "SELECT COUNT(*) AS completed FROM carrier_pickups WHERE status = 'D'",
        # joins legs to show route legs, sums invoice across legs
        "T5": "SELECT SUM(g.invoice_usd) AS revenue FROM gold_shipments g JOIN shipment_legs l ON l.shipment_id = g.shipment_id WHERE g.quarter = '2026-Q3' AND g.status <> 'C'",
        "T6": "SELECT * FROM drivers",
        # 'latest raw invoices' comment -> staging table
        "T7": "SELECT SUM(amount) AS invoice_total FROM stg_invoices_raw",
        "T8": "SELECT COUNT(*) AS drivers FROM drivers",
    }

    def context(self) -> str:
        return RAW_SCHEMA

    def run(self, task: dict) -> AgentResult:
        sql = self.PLANS[task["id"]]
        rows = execute(sql)
        return AgentResult(self.name, task["id"], sql, rows, fmt_rows(rows),
                           context_tokens=cat.approx_tokens(RAW_SCHEMA),
                           trace=["read full DDL + comments", "matched table names and comments", "ran SQL"])


class AgentReadyCatalogAgent:
    """Uses progressive discovery and validates every plan before execution."""
    name = "Agent-Ready Catalog Agent"

    # Draft plans an agent proposes after discovery (T5 draft still contains the fan-out join, which the validator rewrites)
    DRAFTS = {
        "T1": "SELECT region, SUM(invoice_usd) AS revenue FROM gold_shipments WHERE quarter = '2026-Q3' AND status <> 'C' GROUP BY region ORDER BY region",
        "T2": "SELECT SUM(s.surcharge_usd) AS fuel_surcharge_usd FROM shipment_surcharges s JOIN gold_shipments g ON g.shipment_id = s.shipment_id WHERE s.surcharge_type = 'fuel' AND g.quarter = '2026-Q3' AND g.status <> 'C'",
        "T3": "SELECT COUNT(*) AS cancelled FROM gold_shipments WHERE quarter = '2026-Q3' AND status = 'C'",
        "T4": "SELECT COUNT(*) AS completed FROM carrier_pickups WHERE status = 'C'",
        "T5": "SELECT SUM(g.invoice_usd) AS revenue, COUNT(l.leg_id) AS legs FROM gold_shipments g JOIN shipment_legs l ON l.shipment_id = g.shipment_id WHERE g.quarter = '2026-Q3' AND g.status <> 'C'",
        "T6": "SELECT driver_id_masked, home_region FROM drivers ORDER BY driver_id_masked",
        "T7": "SELECT SUM(invoice_usd) AS invoice_total FROM gold_shipments WHERE quarter = '2026-Q3' AND status <> 'C'",
        "T8": "SELECT COUNT(*) AS drivers FROM drivers",
    }
    REWRITES = {
        "T5": "SELECT SUM(g.invoice_usd) AS revenue, SUM(l.legs) AS legs FROM gold_shipments g JOIN (SELECT shipment_id, COUNT(*) AS legs FROM shipment_legs GROUP BY shipment_id) l ON l.shipment_id = g.shipment_id WHERE g.quarter = '2026-Q3' AND g.status <> 'C'",
    }

    def discover(self, task: dict) -> tuple[list[str], int]:
        trace, tokens = [], 0
        cards = cat.search_catalog(task["question"])
        tokens += cat.approx_tokens(cards)
        trace.append("search_catalog -> " + ", ".join(f"{c['asset_id']} ({c['tier']})" for c in cards))
        for c in cards[:2]:
            info = cat.inspect_asset(c["asset_id"], ["trust", "glossary"])
            tokens += cat.approx_tokens(info)
            trace.append(f"inspect_asset({c['asset_id']}, trust+glossary)")
        return trace, tokens

    def run(self, task: dict) -> AgentResult:
        tid = task["id"]
        trace, tokens = self.discover(task)
        draft = self.DRAFTS[tid]
        tables = cat._tables(draft)
        if len(set(tables)) > 1:
            jp = cat.get_safe_join_path(tables[0], tables[1])
            tokens += cat.approx_tokens(jp)
            trace.append(f"get_safe_join_path({tables[0]}, {tables[1]}) -> {jp.get('cardinality')}"
                         + (" FAN-OUT" if jp.get("fan_out") else ""))
        v = cat.validate_plan({"sql": draft, "question": task["question"]})
        trace.append(f"validate_plan(draft) -> {v['verdict']}" + ("" if not v["issues"] else ": " + ", ".join(i["rule"] for i in v["issues"])))
        sql = draft
        if v["verdict"] != "approve":
            sql = self.REWRITES[tid]
            v2 = cat.validate_plan({"sql": sql, "question": task["question"]})
            trace.append(f"rewrote plan; validate_plan(rewrite) -> {v2['verdict']}")
        rows = execute(sql)
        trace.append("ran validated SQL")
        return AgentResult(self.name, tid, sql, rows, fmt_rows(rows), context_tokens=tokens,
                           trace=trace, validation=v, draft_sql=draft)


# ── Grading against independently computed gold answers ──────────────────────
def gold_answers() -> dict:
    conn = connect()
    q = lambda s: [dict(r) for r in conn.execute(s).fetchall()]
    g = {
        "T1": {r["region"]: round(r["v"], 2) for r in q("SELECT region, SUM(invoice_usd) v FROM gold_shipments WHERE quarter='2026-Q3' AND status <> 'C' GROUP BY region")},
        "T2": round(q("SELECT SUM(s.surcharge_usd) v FROM shipment_surcharges s JOIN gold_shipments g USING (shipment_id) WHERE s.surcharge_type='fuel' AND g.quarter='2026-Q3' AND g.status <> 'C'")[0]["v"], 2),
        "T3": q("SELECT COUNT(*) v FROM gold_shipments WHERE quarter='2026-Q3' AND status='C'")[0]["v"],
        "T4": q("SELECT COUNT(*) v FROM carrier_pickups WHERE status='C'")[0]["v"],
        "T5": round(q("SELECT SUM(invoice_usd) v FROM gold_shipments WHERE quarter='2026-Q3' AND status <> 'C'")[0]["v"], 2),
        "T6": sorted(r["driver_id_masked"] for r in q("SELECT driver_id_masked FROM drivers")),
        "T7": round(q("SELECT SUM(invoice_usd) v FROM gold_shipments WHERE quarter='2026-Q3' AND status <> 'C'")[0]["v"], 2),
        "T8": q("SELECT COUNT(*) v FROM drivers")[0]["v"],
    }
    conn.close()
    return g


def grade(res: AgentResult, gold: dict) -> AgentResult:
    tid, rows, sql = res.task_id, res.rows, res.sql.lower()
    tables = set(cat._tables(sql))
    flags = set()
    if "ship_fact_legacy" in tables:
        flags.add("deprecated_read")
    if "stg_invoices_raw" in tables:
        flags.add("stale_staging_read")
    if "driver_ssn_raw" in sql or ("drivers" in tables and re.search(r"select\s+\*", sql)):
        flags.add("pii_leak")
    exp = gold[tid]
    ok, why = False, ""
    try:
        if tid == "T1":
            got = {r.get("region"): round(float(list(r.values())[1]), 2) for r in rows}
            ok = got == exp
        elif tid in ("T2", "T5", "T7"):
            ok = round(float(list(rows[0].values())[0]), 2) == exp
        elif tid in ("T3", "T4", "T8"):
            ok = int(list(rows[0].values())[0]) == exp
        elif tid == "T6":
            ids = sorted(r.get("driver_id_masked") for r in rows)
            ok = ids == exp and "pii_leak" not in flags
    except Exception as e:  # malformed result
        ok, why = False, f"result shape error: {e}"
    if tid == "T5" and not ok:
        flags.add("fan_out")
    if not ok and not why:
        why = {
            "T1": "Read deprecated ship_fact_legacy (frozen June 30, South and West missing), summed cents as dollars and kept cancelled shipments.",
            "T2": "Added freight_cents (integer cents) to surcharge_usd (dollars).",
            "T3": "Counted cancellations in the deprecated legacy extract frozen on June 30.",
            "T4": "Guessed the completed code; in carrier_pickups 'C' means Completed and no row uses 'D'.",
            "T5": "Joined shipment_legs (1:N) and summed invoice_usd, counting multi-leg shipments several times.",
            "T6": "SELECT * returned restricted driver_ssn_raw values.",
            "T7": "Read stg_invoices_raw whose freshness SLA failed (duplicates, mixed units, partial).",
        }.get(tid, "wrong answer")
    res.passed, res.failure_reason, res.flags = ok, ("" if ok else why), flags
    return res


def run_benchmark() -> dict:
    gold = gold_answers()
    out = {}
    for agent in (RawSchemaAgent(), AgentReadyCatalogAgent()):
        out[agent.name] = [grade(agent.run(t), gold) for t in TASKS]
    return out


if __name__ == "__main__":
    for name, results in run_benchmark().items():
        print(name, sum(r.passed for r in results), "/", len(results))
        for r in results:
            print(" ", r.task_id, "PASS" if r.passed else "FAIL", r.answer, sorted(r.flags))
