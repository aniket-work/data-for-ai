"""Verify every gold number, every raw SQL vs semantic layer discrepancy, the YAML definitions and the ontology.

Usage: python verify.py
"""
import os
import sys
from decimal import Decimal

import duckdb
import yaml

import semantic_engine as se
import text2sql_demo as td

HERE = os.path.dirname(os.path.abspath(__file__))
con = duckdb.connect(os.path.join(HERE, "warehouse.duckdb"), read_only=True)
passed, failed = 0, 0


def check(name, got, want):
    global passed, failed
    ok = got == want
    passed += ok
    failed += (not ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: {got}" + ("" if ok else f"  (expected {want})"))


def one(sql):
    return con.execute(sql).fetchone()[0]


D = Decimal
tables = ["accounts", "subscriptions", "invoices", "credit_memos", "corporate_hierarchy"]
have = {r[0] for r in con.execute("SELECT table_name FROM duckdb_tables()").fetchall()}
check("five warehouse tables exist", all(t in have for t in tables), True)
check("every table has a SQL comment", all(con.execute("SELECT comment FROM duckdb_tables() WHERE table_name = ?", [t]).fetchone()[0] for t in tables), True)
check("every column has a SQL comment", one("SELECT count(*) FROM duckdb_columns() WHERE comment IS NULL AND database_name = current_database() AND table_name IN ('accounts', 'subscriptions', 'invoices', 'credit_memos', 'corporate_hierarchy')"), 0)
check("row counts accounts/subscriptions/invoices/credit_memos/hierarchy",
      tuple(one(f"SELECT count(*) FROM {t}") for t in tables), (12, 16, 33, 10, 12))

# YAML definitions
sm = yaml.safe_load(open(os.path.join(HERE, "semantic_models/revenue.yml")))["semantic_models"]
dm = se.dbt_metrics()
cm = se.cube_measures()
check("dbt semantic models parse", sorted(s["name"] for s in sm), ["accounts", "credit_memos", "invoices", "subscriptions"])
check("dbt metrics parse", sorted(dm), ["active_customers", "credits_issued", "gross_revenue", "net_revenue"])
check("dbt net_revenue is derived gross minus credits", dm["net_revenue"]["type_params"]["expr"], "gross_revenue - credits_issued")
cubes = yaml.safe_load(open(os.path.join(HERE, "cube_model/invoices.yml")))["cubes"]
check("Cube model parses", sorted(c["name"] for c in cubes), ["accounts", "credits", "invoices", "subscriptions"])
check("Cube defines the same four metrics", all(m in cm for m in ["gross_revenue", "credits_issued", "net_revenue", "active_customers"]), True)
check("Cube net_revenue = gross_revenue - credits.credits_issued", cm["net_revenue"]["sql"], "{gross_revenue} - {credits.credits_issued}")
check("Cube gross_revenue filters posted and not internal",
      sorted(f["sql"] for f in cm["gross_revenue"]["filters"]), sorted(["{CUBE}.status = 'posted'", "{accounts.is_internal} = false"]))
check("dbt gross_revenue filter names posted and not internal",
      "invoice_status') }} = 'posted'" in dm["gross_revenue"]["filter"] and "is_internal') }} = false" in dm["gross_revenue"]["filter"], True)
check("engine compiles governed filters from the dbt YAML", se.metric_where("gross_revenue"), "i.status = 'posted' AND a.is_internal = false")
check("engine compiles the 30 day grace rule from the dbt YAML",
      se.metric_where("active_customers", "2026-11-30"),
      "a.is_internal = false AND (s.status = 'active' OR (s.status = 'cancelled' AND s.end_date >= DATE '2026-11-30' - INTERVAL 30 DAY))")
sql = se.compile_revenue("net_revenue", "2026-11")
check("compiled net_revenue SQL is fan-out proof (separate CTEs, no join of invoices to credit memos)",
      "gross AS" in sql and "credits AS" in sql and "JOIN credit_memos" not in sql, True)

# Gold numbers, semantic layer
g = lambda m, **k: one(se.compile_revenue(m, "2026-11", k.get("by"), k.get("ids")))
check("semantic gross_revenue Nov 2026", g("gross_revenue"), D("478500.00"))
check("semantic credits_issued Nov 2026", g("credits_issued"), D("25500.00"))
check("semantic net_revenue Nov 2026", g("net_revenue"), D("453000.00"))
byreg = dict(con.execute(se.compile_revenue("net_revenue", "2026-11", "region")).fetchall())
check("semantic net_revenue by region", byreg, {"Central": D("88500.00"), "East": D("93000.00"), "National": D("30000.00"), "West": D("241500.00")})
check("regions add up to the total", sum(byreg.values()), D("453000.00"))
check("semantic active_customers as of 2026-11-30", one(se.compile_active("2026-11-30")), 9)

# Raw Text-to-SQL failures
check("F1 raw fan-out net revenue (wrong)", td.q(td.RAW["f1"][1])[0][0], D("737000.00"))
check("F1 semantic net revenue (right)", td.semantic_value("f1"), D("453000.00"))
check("F2 raw gross revenue leaks draft, void, internal (wrong)", td.q(td.RAW["f2"][1])[0][0], D("624500.00"))
check("F2 semantic gross revenue (right)", td.semantic_value("f2"), D("478500.00"))
check("F3 raw Northstar Holding by name (wrong)", td.q(td.RAW["f3"][1])[0][0], D("30000.00"))
check("F3 semantic layer + ontology Northstar group (right)", td.semantic_value("f3"), D("212500.00"))
naive = {r[1] for r in con.execute("SELECT DISTINCT a.account_id, a.account_name FROM subscriptions s JOIN accounts a USING(account_id) WHERE s.status = 'active'").fetchall()}
gov = {r[1] for r in con.execute("SELECT DISTINCT a.account_id, a.account_name FROM subscriptions s JOIN accounts a USING(account_id) WHERE " + se.metric_where("active_customers", "2026-11-30")).fetchall()}
check("active customers: naive and governed counts are equal", (len(naive), len(gov)), (9, 9))
check("active customers: naive counts internal accounts", len([n for n in naive if n.startswith("Alderbrook")]), 2)
check("active customers: governed includes grace period customers", {"Northstar Logistics", "Harbor & Pine Contractors"} <= gov, True)

# Ontology
onto = se.ontology()
check("ontology loaded (triples > 80)", len(onto) > 80, True)
check("Northstar Holding group via :ownsOrControls+ includes grandchild",
      se.group_members(onto, "Northstar Holding"),
      [(1, "Northstar Holding"), (2, "Northstar Mining"), (3, "Northstar Logistics"), (4, "Northstar Energy Services")])
check("Bluewater Fabrication group", se.group_members(onto, "Bluewater Fabrication"), [(5, "Bluewater Fabrication"), (6, "Bluewater Marine Parts")])
check("strategic accounts with inheritance", [i for i, _ in se.strategic_accounts(onto)], [1, 2, 3, 4, 12])
check("strategic flag alone in the table", one("SELECT count(*) FROM accounts WHERE is_strategic"), 2)
ids = [i for i, _ in se.strategic_accounts(onto)]
check("semantic + ontology net revenue for strategic accounts", g("net_revenue", ids=ids), D("271500.00"))
check("four business rules in the ontology", int(len(list(onto.query("PREFIX : <https://alderbrook.example/ontology#> SELECT ?r WHERE { ?r a :BusinessRule }")))), 4)
check("product equivalence Vending Standard = Managed Inventory Pro",
      len(list(onto.query("PREFIX : <https://alderbrook.example/ontology#> SELECT ?b WHERE { :VendingStandard :equivalentProduct ?b }"))), 1)
check("subclass hierarchy CustomerAccount < Organization",
      bool(onto.query("PREFIX : <https://alderbrook.example/ontology#> PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#> ASK { :CustomerAccount rdfs:subClassOf :Organization }""").askAnswer), True)

print(f"\n{passed}/{passed + failed} checks passed")
sys.exit(0 if failed == 0 else 1)
