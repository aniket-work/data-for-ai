"""Standalone automated verification for Lesson 63 (Northstar Freight & Logistics, synthetic)."""
from __future__ import annotations
import json
import sqlite3
from pathlib import Path

from setup_data import DB_PATH, build_all
import catalog as cat
from agents import (AgentReadyCatalogAgent, RAW_SCHEMA, RawSchemaAgent, TASKS, execute,
                     gold_answers, run_benchmark)

checks = 0


def check(cond: bool, msg: str):
    global checks
    if not cond:
        raise AssertionError(f"FAILED: {msg}")
    checks += 1


def q(sql):
    conn = sqlite3.connect(DB_PATH)
    try:
        return conn.execute(sql).fetchall()
    finally:
        conn.close()


def main():
    counts = build_all()
    cat.build_catalog()
    check(DB_PATH.exists(), "warehouse.db exists")
    check(cat.CATALOG_PATH.exists(), "catalog.json exists")
    expected_counts = {"gold_shipments": 12, "ship_fact_legacy": 7, "shipment_legs": 27, "carrier_pickups": 14,
                       "shipment_surcharges": 11, "drivers": 4, "stg_invoices_raw": 5}
    for t, n in expected_counts.items():
        check(counts[t] == n, f"{t} has {n} rows")

    # Warehouse traps really exist in the data
    check(q("SELECT MAX(as_of) FROM ship_fact_legacy")[0][0] == "2026-06-30", "legacy extract frozen on 2026-06-30")
    legacy_regions = {r[0] for r in q("SELECT DISTINCT rgn FROM ship_fact_legacy WHERE qtr='2026-Q3'")}
    check(legacy_regions == {"NE", "MW"}, "legacy Q3 missing South and West")
    check(q("SELECT SUM(freight_cents) FROM ship_fact_legacy WHERE qtr='2026-Q3'")[0][0] == 680000, "legacy Q3 freight is 680,000 cents")
    gold_total = q("SELECT SUM(invoice_usd) FROM gold_shipments WHERE quarter='2026-Q3' AND status <> 'C'")[0][0]
    check(gold_total == 10000.0, "certified Q3 net freight revenue is $10,000")
    fan = q("SELECT SUM(g.invoice_usd) FROM gold_shipments g JOIN shipment_legs l USING (shipment_id) WHERE g.quarter='2026-Q3' AND g.status <> 'C'")[0][0]
    check(fan == 28000.0, "fan-out join inflates Q3 revenue to $28,000")
    check(round(fan / gold_total, 1) == 2.8, "fan-out inflation factor is 2.8x")
    check(q("SELECT COUNT(*) FROM gold_shipments WHERE quarter='2026-Q3' AND status='C'")[0][0] == 2, "2 cancelled Q3 shipments")
    check(q("SELECT COUNT(*) FROM carrier_pickups WHERE status='C'")[0][0] == 10, "10 completed pickups ('C')")
    check(q("SELECT COUNT(*) FROM carrier_pickups WHERE status='D'")[0][0] == 0, "no pickup uses code 'D'")
    check(q("SELECT COUNT(*) FROM stg_invoices_raw")[0][0] > q("SELECT COUNT(DISTINCT invoice_id) FROM stg_invoices_raw")[0][0], "staging has duplicate invoices")
    check(q("SELECT COUNT(DISTINCT currency) FROM stg_invoices_raw")[0][0] == 2, "staging mixes units")

    # Catalog structure: 7 assets x 6 layers
    c = json.loads(cat.CATALOG_PATH.read_text())
    check(len(c["assets"]) == 7, "catalog has 7 assets")
    for aid, a in c["assets"].items():
        for layer in cat.LAYERS:
            check(layer in a, f"{aid} has layer {layer}")
    A = c["assets"]
    check(A["gold_shipments"]["trust"]["tier"] == "certified_gold", "gold_shipments certified")
    check(A["ship_fact_legacy"]["trust"]["tier"] == "deprecated", "ship_fact_legacy deprecated")
    check(A["ship_fact_legacy"]["trust"]["superseded_by"] == "gold_shipments", "legacy superseded_by gold_shipments")
    check(A["stg_invoices_raw"]["trust"]["tier"] == "staging_unverified", "staging unverified")
    check(A["stg_invoices_raw"]["quality"]["sla_status"] == "failed", "staging freshness SLA failed")
    check(A["gold_shipments"]["quality"]["sla_status"] == "met", "gold freshness SLA met")
    check(A["gold_shipments"]["glossary"]["columns"]["invoice_usd"]["unit"] == "USD", "invoice_usd unit USD")
    check(A["ship_fact_legacy"]["glossary"]["columns"]["freight_cents"]["unit"] == "cents", "freight_cents unit cents")
    check(A["shipment_surcharges"]["glossary"]["columns"]["surcharge_usd"]["unit"] == "USD", "surcharge_usd unit USD")
    check(A["gold_shipments"]["glossary"]["columns"]["status"]["enum"]["C"] == "Cancelled", "gold 'C' = Cancelled")
    check(A["carrier_pickups"]["glossary"]["columns"]["status"]["enum"]["C"] == "Completed", "pickups 'C' = Completed")
    check(A["carrier_pickups"]["glossary"]["columns"]["status"]["enum"]["X"] == "Cancelled", "pickups 'X' = Cancelled")
    check("shipment_id" in A["gold_shipments"]["glossary"]["grain"], "gold grain is shipment")
    check("invoice_usd" in A["gold_shipments"]["quality"]["lineage"], "column lineage for invoice_usd")
    check("driver_ssn_raw" in A["drivers"]["governance"]["restricted_columns"], "driver_ssn_raw restricted")
    check(A["drivers"]["governance"]["safe_alternatives"]["driver_ssn_raw"] == "driver_id_masked", "safe alternative is driver_id_masked")
    check(len(A["gold_shipments"]["patterns"]["anti_patterns"]) >= 2, "gold anti-patterns recorded")

    # Progressive discovery API
    hits = cat.search_catalog("Q3 net freight revenue by region")
    check(hits[0]["asset_id"] == "gold_shipments", "search ranks gold_shipments first for revenue")
    check(all(set(h) == {"asset_id", "business_name", "tier", "superseded_by", "score"} for h in hits), "search returns compact cards")
    check(len(cat.search_catalog("completed carrier pickups")) >= 1 and cat.search_catalog("completed carrier pickups")[0]["asset_id"] == "carrier_pickups", "search finds carrier_pickups")
    part = cat.inspect_asset("gold_shipments", ["trust", "glossary"])
    check(set(part) == {"asset_id", "trust", "glossary"}, "inspect returns only requested layers")
    check(len(cat.inspect_asset("drivers")) == 7, "inspect without filter returns all six layers")
    jp = cat.get_safe_join_path("gold_shipments", "shipment_legs")
    check(jp["cardinality"] == "1:N" and jp["fan_out"] is True, "gold->legs is 1:N fan-out")
    jp2 = cat.get_safe_join_path("shipment_legs", "gold_shipments")
    check(jp2["cardinality"] == "N:1" and jp2["fan_out"] is False, "legs->gold is N:1 safe")
    check(cat.get_safe_join_path("gold_shipments", "drivers")["fan_out"] is False, "gold->drivers N:1 safe")
    check("error" in cat.get_safe_join_path("drivers", "stg_invoices_raw"), "undeclared join path reported")

    raw = RawSchemaAgent()
    verdicts = {t["id"]: cat.validate_plan({"sql": raw.PLANS[t["id"]], "question": t["question"]}) for t in TASKS}
    rules = {k: {i["rule"] for i in v["issues"]} for k, v in verdicts.items()}
    check("deprecated_asset" in rules["T1"], "validator flags deprecated table in T1")
    check("unit_mismatch" in rules["T2"], "validator flags cents vs dollars in T2")
    check("deprecated_asset" in rules["T3"], "validator flags deprecated table in T3")
    check("fan_out_join" in rules["T5"], "validator flags fan-out in T5")
    check(verdicts["T6"]["verdict"] == "block" and "pii_restricted" in rules["T6"], "validator blocks PII in T6")
    check("freshness_sla_failed" in rules["T7"], "validator flags stale staging in T7")
    check(verdicts["T8"]["verdict"] == "approve", "validator approves safe T8")
    check(cat.validate_plan({"sql": "SELECT * FROM drivers", "question": "list drivers"})["verdict"] == "block", "SELECT * on drivers blocked")
    ag = AgentReadyCatalogAgent()
    for tid in ag.DRAFTS:
        sql = ag.REWRITES.get(tid, ag.DRAFTS[tid])
        check(cat.validate_plan({"sql": sql, "question": ""})["verdict"] == "approve", f"catalog agent final plan {tid} approved")

    # Benchmark
    gold = gold_answers()
    check(gold["T1"] == {"Midwest": 3000.0, "Northeast": 3500.0, "South": 1000.0, "West": 2500.0}, "gold T1 by region")
    check(gold["T2"] == 682.25, "gold T2 fuel surcharges $682.25")
    check(gold["T3"] == 2 and gold["T4"] == 10 and gold["T8"] == 4, "gold counts T3/T4/T8")
    check(gold["T5"] == 10000.0 and gold["T7"] == 10000.0, "gold T5/T7 totals")
    check(len(TASKS) == 8, "exactly 8 tasks")
    res = run_benchmark()
    R, C = res["Raw Schema Agent"], res["Agent-Ready Catalog Agent"]
    check(sum(r.passed for r in R) == 1, "Raw Schema Agent passes 1/8")
    check([r.task_id for r in R if r.passed] == ["T8"], "Raw Schema Agent passes only control task T8")
    check(sum("deprecated_read" in r.flags for r in R) == 3, "Raw Schema Agent 3 deprecated reads")
    check(sum("fan_out" in r.flags for r in R) == 1, "Raw Schema Agent 1 fan-out bug")
    check(sum("pii_leak" in r.flags for r in R) == 1, "Raw Schema Agent 1 PII leak")
    check(sum("stale_staging_read" in r.flags for r in R) == 1, "Raw Schema Agent 1 stale staging read")
    check(sum(r.passed for r in C) == 8, "Agent-Ready Catalog Agent passes 8/8")
    for f in ("deprecated_read", "fan_out", "pii_leak", "stale_staging_read"):
        check(sum(f in r.flags for r in C) == 0, f"catalog agent 0 {f}")
    check(all("driver_ssn_raw" not in r.sql for r in C), "catalog agent never selects driver_ssn_raw")
    t5 = next(r for r in C if r.task_id == "T5")
    check(t5.validation["verdict"] == "rewrite" and "GROUP BY shipment_id" in t5.sql, "T5 draft rewritten with pre-aggregation")
    check(all(r.failure_reason for r in R if not r.passed), "every raw failure has an explanation")
    full = cat.approx_tokens(c)
    avg_c = sum(r.context_tokens for r in C) / len(C)
    check(avg_c < full / 3, f"progressive discovery context ({avg_c:.0f}) far below full catalog ({full})")
    check(cat.approx_tokens(RAW_SCHEMA) > 200, "raw schema context measured")

    # Determinism
    res2 = run_benchmark()
    check([r.answer for r in res2["Agent-Ready Catalog Agent"]] == [r.answer for r in C], "benchmark deterministic")

    # Clean public files: no private names or local paths (patterns built by concatenation so this scan never matches itself)
    forbidden = ["auto-" + "ontology-and-ossie", "tt-" + "a1i", "/work" + "space", "/ho" + "me/", "arch" + "ify"]
    for p in sorted(Path(__file__).resolve().parent.glob("*")):
        if p.suffix not in (".py", ".md", ".json", ".txt"):
            continue
        txt = p.read_text(encoding="utf-8")
        for bad in forbidden:
            check(bad not in txt, f"no forbidden string in {p.name}")

    print(f"ALL CHECKS PASSED: {checks}/{checks}")


if __name__ == "__main__":
    main()
