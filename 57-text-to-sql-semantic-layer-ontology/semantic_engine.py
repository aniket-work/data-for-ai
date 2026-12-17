"""A small semantic query engine for Alderbrook Industrial Supply.

It loads the SAME governed definitions that the dbt Semantic Layer (MetricFlow) YAML and the Cube YAML
declare: measures, governed filters and relationships. It compiles a metric request into fan-out-proof SQL:
every measure is aggregated in its own CTE at its own grain, then the CTEs are combined.

The enterprise ontology (ontology/enterprise.ttl, RDF/OWL via rdflib) adds what flat tables miss:
corporate group roll-ups across subsidiaries, strategic account inheritance and product equivalence.

Usage:
  python semantic_engine.py defs                                   show the dbt and Cube definitions side by side
  python semantic_engine.py query net_revenue --month 2026-11 [--by region|account]
  python semantic_engine.py query active_customers --as-of 2026-11-30
  python semantic_engine.py query net_revenue --month 2026-11 --group "Northstar Holding"
  python semantic_engine.py query net_revenue --month 2026-11 --strategic
  python semantic_engine.py ontology                               show the ontology classes, rules and group
"""
from __future__ import annotations

import argparse
import os
import re
import sys

import duckdb
import yaml
from rdflib import Graph, Namespace
from rich.console import Console
from rich.syntax import Syntax
from rich.table import Table

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "warehouse.duckdb")
con_out = Console(width=int(os.environ["L57_WIDTH"]) if "L57_WIDTH" in os.environ else None)
A = Namespace("https://alderbrook.example/ontology#")
MONTHS = {"2026-11": ("2026-11-01", "2026-11-30")}


def load_yaml(rel):
    with open(os.path.join(HERE, rel)) as f:
        return yaml.safe_load(f)


def dbt_metrics():
    return {m["name"]: m for m in load_yaml("metrics/revenue_metrics.yml")["metrics"]}


def cube_measures():
    out = {}
    for c in load_yaml("cube_model/invoices.yml")["cubes"]:
        for m in c.get("measures", []):
            out[m["name"]] = dict(m, cube=c["name"])
    return out


def ontology():
    g = Graph()
    g.parse(os.path.join(HERE, "ontology", "enterprise.ttl"), format="turtle")
    return g


def group_members(g, group_name):
    """Group parent plus every account it owns or controls, directly or indirectly (transitive)."""
    q = """PREFIX : <https://alderbrook.example/ontology#>
    PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
    SELECT DISTINCT ?id ?label WHERE {
      ?grp rdfs:label ?gname . FILTER(STR(?gname) = ?name)
      { ?grp :accountId ?id ; rdfs:label ?label }
      UNION
      { ?grp :ownsOrControls+ ?m . ?m :accountId ?id ; rdfs:label ?label }
    } ORDER BY ?id"""
    from rdflib.plugins.sparql import prepareQuery
    rows = g.query(prepareQuery(q), initBindings={"name": __import__("rdflib").Literal(group_name)})
    return [(int(r.id), str(r.label)) for r in rows]


def strategic_accounts(g):
    """Accounts flagged strategic, plus every account they own or control (StrategicInheritanceRule)."""
    q = """PREFIX : <https://alderbrook.example/ontology#>
    SELECT DISTINCT ?id ?label WHERE {
      ?s :strategicAccount true .
      { ?s :accountId ?id ; <http://www.w3.org/2000/01/rdf-schema#label> ?label }
      UNION
      { ?s :ownsOrControls+ ?m . ?m :accountId ?id ; <http://www.w3.org/2000/01/rdf-schema#label> ?label }
    } ORDER BY ?id"""
    return [(int(r.id), str(r.label)) for r in g.query(q)]


# ---- compilation: governed filters are READ from the dbt MetricFlow metric definitions ----
DIM_SQL = {
    "invoice__invoice_status": "i.status",
    "credit_memo__credit_status": "c.status",
    "account__is_internal": "a.is_internal",
    "subscription__subscription_status": "s.status",
    "subscription__end_date": "s.end_date",
}


def metric_where(metric, as_of=None):
    """Translate a MetricFlow metric filter ({{ Dimension('x') }} ...) into a SQL WHERE clause."""
    f = " ".join(dbt_metrics()[metric].get("filter", "").split())
    if not f:
        return "TRUE"
    def rep(m):
        key = m.group(1)
        if key not in DIM_SQL:
            raise ValueError(f"unknown dimension {key}")
        return DIM_SQL[key]
    f = re.sub(r"\{\{\s*Dimension\('([a-z_]+)'\)\s*\}\}", rep, f)
    if as_of:
        f = f.replace("as_of_date", f"DATE '{as_of}'")
    if "{{" in f:
        raise ValueError(f"untranslated filter: {f}")
    return f
def governed_filters(metric):
    f = dbt_metrics()[metric].get("filter", "")
    return " ".join(f.split())


def compile_revenue(metric, month, by=None, account_ids=None):
    start, end = MONTHS[month]
    scope = ""
    if account_ids is not None:
        scope = " AND a.account_id IN (" + ", ".join(str(i) for i in account_ids) + ")"
    dims = {"region": "a.region", "account": "a.account_name"}
    d = dims.get(by)
    sel = f"{d} AS {by}, " if d else ""
    grp = f" GROUP BY {d}" if d else ""
    gross = f"""gross AS (
  SELECT {sel}SUM(i.amount) AS gross_revenue
  FROM invoices i JOIN accounts a ON a.account_id = i.account_id
  WHERE {metric_where('gross_revenue')}
    AND i.invoice_date BETWEEN DATE '{start}' AND DATE '{end}'{scope}{grp}
)"""
    credits = f"""credits AS (
  SELECT {sel}SUM(c.amount) AS credits_issued
  FROM credit_memos c JOIN accounts a ON a.account_id = c.account_id
  WHERE {metric_where('credits_issued')}
    AND c.credit_date BETWEEN DATE '{start}' AND DATE '{end}'{scope}{grp}
)"""
    if metric == "gross_revenue":
        return f"WITH {gross}\nSELECT * FROM gross" + (f" ORDER BY {by}" if d else "")
    if metric == "credits_issued":
        return f"WITH {credits}\nSELECT * FROM credits" + (f" ORDER BY {by}" if d else "")
    if d:
        return (f"WITH {gross},\n{credits}\nSELECT COALESCE(g.{by}, c.{by}) AS {by},\n"
                f"       COALESCE(g.gross_revenue, 0) - COALESCE(c.credits_issued, 0) AS net_revenue\n"
                f"FROM gross g FULL OUTER JOIN credits c ON g.{by} = c.{by}\nORDER BY {by}")
    return (f"WITH {gross},\n{credits}\nSELECT COALESCE((SELECT gross_revenue FROM gross), 0)\n"
            f"     - COALESCE((SELECT credits_issued FROM credits), 0) AS net_revenue")


def compile_active(as_of, account_ids=None):
    scope = ""
    if account_ids is not None:
        scope = " AND a.account_id IN (" + ", ".join(str(i) for i in account_ids) + ")"
    return f"""WITH eligible AS (
  SELECT DISTINCT s.account_id
  FROM subscriptions s JOIN accounts a ON a.account_id = s.account_id
  WHERE {metric_where('active_customers', as_of)}{scope}
)
SELECT COUNT(*) AS active_customers FROM eligible"""


def show_sql(sql):
    con_out.print(Syntax(sql, "sql", theme="ansi_dark", word_wrap=True))


def run(sql):
    con = duckdb.connect(DB, read_only=True)
    cur = con.execute(sql)
    cols = [d[0] for d in cur.description]
    rows = cur.fetchall()
    con.close()
    t = Table(show_header=True, header_style="bold")
    for c in cols:
        t.add_column(c, justify="right" if c not in ("region", "account") else "left")
    for r in rows:
        t.add_row(*[f"{v:,.2f}" if hasattr(v, "quantize") else str(v) for v in r])
    con_out.print(t)
    return cols, rows


def cmd_defs(_):
    dm, cm = dbt_metrics(), cube_measures()
    t = Table(title="One governed definition, two semantic layer formats", show_lines=True)
    t.add_column("Metric", style="bold")
    t.add_column("dbt Semantic Layer (MetricFlow)")
    t.add_column("Cube")
    for name in ["gross_revenue", "credits_issued", "net_revenue", "active_customers"]:
        d = dm[name]
        tp = d["type_params"]
        left = f"type: {d['type']}\n" + (f"expr: {tp['expr']}\n" if d["type"] == "derived" else f"measure: {tp['measure']}\n")
        if "filter" in d:
            left += "filter: " + " ".join(d["filter"].split())
        c = cm[name]
        right = f"cube: {c['cube']}\ntype: {c['type']}\nsql: {c['sql']}"
        for f in c.get("filters", []):
            right += "\nfilter: " + f["sql"]
        t.add_row(name, left, right)
    con_out.print(t)
    sm = load_yaml("semantic_models/revenue.yml")["semantic_models"]
    con_out.print("dbt semantic models: " + ", ".join(s["name"] for s in sm))
    con_out.print("Relationships (entities): invoice -> account, credit_memo -> invoice and account, subscription -> account")


def cmd_ontology(_):
    g = ontology()
    con_out.print(f"ontology/enterprise.ttl loaded with rdflib: {len(g)} triples")
    t = Table(title="Business rules in the enterprise ontology", show_lines=False)
    t.add_column("Rule", style="bold"); t.add_column("Meaning")
    for r in g.query("""PREFIX : <https://alderbrook.example/ontology#> PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
                        SELECT ?r ?c WHERE { ?r a :BusinessRule ; rdfs:comment ?c } ORDER BY ?r"""):
        t.add_row(str(r.r).split("#")[1], str(r.c))
    con_out.print(t)
    for grp in ["Northstar Holding", "Bluewater Fabrication"]:
        ms = group_members(g, grp)
        con_out.print(f"{grp} group (:ownsOrControls+): " + ", ".join(f"{n} [{i}]" for i, n in ms))
    con_out.print("Strategic accounts incl. inheritance: " + ", ".join(n for _, n in strategic_accounts(g)))
    eq = list(g.query("""PREFIX : <https://alderbrook.example/ontology#> SELECT ?a ?b WHERE { ?a :equivalentProduct ?b }"""))
    con_out.print("Equivalent products: " + "; ".join(f"{a.split('#')[1]} = {b.split('#')[1]}" for a, b in eq))


def cmd_query(a):
    ids, label = None, ""
    g = ontology()
    if a.group:
        ms = group_members(g, a.group)
        if not ms:
            sys.exit(f"unknown group {a.group}")
        ids = [i for i, _ in ms]
        label = f"  scope: {a.group} group via ontology = " + ", ".join(n for _, n in ms)
    if a.strategic:
        ms = strategic_accounts(g)
        ids = [i for i, _ in ms]
        label = "  scope: strategic accounts via ontology (with inheritance) = " + ", ".join(n for _, n in ms)
    if a.metric == "active_customers":
        sql = compile_active(a.as_of, ids)
    else:
        sql = compile_revenue(a.metric, a.month, a.by, ids)
    con_out.print(f"[bold]Semantic layer request:[/bold] {a.metric}" + (f" by {a.by}" if a.by else "") + (f", month {a.month}" if a.metric != "active_customers" else f", as of {a.as_of}"))
    if label:
        con_out.print(label)
    con_out.print(f"[bold]Governed definition (dbt MetricFlow):[/bold] {' '.join(dbt_metrics()[a.metric]['description'].split())}")
    con_out.print("[bold]Compiled SQL:[/bold]")
    show_sql(sql)
    run(sql)


def main():
    p = argparse.ArgumentParser()
    sp = p.add_subparsers(dest="cmd", required=True)
    sp.add_parser("defs"); sp.add_parser("ontology")
    q = sp.add_parser("query")
    q.add_argument("metric", choices=["gross_revenue", "credits_issued", "net_revenue", "active_customers"])
    q.add_argument("--month", default="2026-11")
    q.add_argument("--as-of", default="2026-11-30")
    q.add_argument("--by", choices=["region", "account"])
    q.add_argument("--group")
    q.add_argument("--strategic", action="store_true")
    a = p.parse_args()
    {"defs": cmd_defs, "ontology": cmd_ontology, "query": cmd_query}[a.cmd](a)


if __name__ == "__main__":
    main()
