"""Lesson 58 demo commands: Bronze hazards, the raw agent answer, Silver, Delta Lake, Iceberg, Gold, catalog, lineage.

Usage:
  python lakehouse_demo.py bronze       Bronze drops, schemas and the hazards inside
  python lakehouse_demo.py raw          an agent answers the executive question straight from raw Bronze Parquet
  python lakehouse_demo.py contract     the Silver schema contract
  python lakehouse_demo.py silver       Silver curation summary and quarantine reasons
  python lakehouse_demo.py quarantine   the Quarantine table
  python lakehouse_demo.py formats      plain Parquet vs Delta Lake _delta_log vs Iceberg metadata, side by side
  python lakehouse_demo.py delta        the real Delta Lake transaction log
  python lakehouse_demo.py iceberg      the real Iceberg metadata.json and snapshot
  python lakehouse_demo.py parity       identical Silver results from Parquet, Delta Lake and Iceberg
  python lakehouse_demo.py gold         the Gold serving tables
  python lakehouse_demo.py catalog      the data catalog
  python lakehouse_demo.py lineage      column-level lineage of the Gold revenue metric
  python lakehouse_demo.py compare      raw Bronze answer vs Gold answer
"""
from __future__ import annotations

import glob
import json
import os
import sys

import duckdb
import pyarrow.parquet as pq
from deltalake import DeltaTable
from rich.console import Console
from rich.syntax import Syntax
from rich.table import Table

HERE = os.path.dirname(os.path.abspath(__file__))
out = Console(width=int(os.environ["L58_WIDTH"]) if "L58_WIDTH" in os.environ else 150)
RAW_GLOB = os.path.join(HERE, "bronze", "shipments_batch_0*.parquet")


def h(title):
    out.rule(f"[bold]{title}", style="bright_black")


def bronze_files():
    return sorted(glob.glob(RAW_GLOB))


def raw_relation(con):
    con.execute(f"CREATE VIEW raw AS SELECT *, regexp_extract(filename, '[^/]+$') AS source_file FROM read_parquet('{RAW_GLOB}', union_by_name = true, filename = true)")


def delta(name="dispatch_events"):
    return DeltaTable(os.path.join(HERE, "silver", "delta", name)).to_pyarrow_table(engine="datafusion")


def cmd_bronze():
    h("Bronze: raw Parquet drops as they landed")
    t = Table(header_style="bold")
    for c in ("file", "rows", "columns", "schema"):
        t.add_column(c)
    for f in bronze_files() + [os.path.join(HERE, "bronze", "sites.parquet")]:
        md = pq.read_metadata(f)
        names = pq.read_schema(f).names
        t.add_row(os.path.basename(f), str(md.num_rows), str(len(names)), ", ".join(names))
    out.print(t)
    out.print("Schema drift: batch 3 adds a new column, [bold]market[/bold]. union_by_name fills it with NULL for batches 1 and 2.")
    con = duckdb.connect(); raw_relation(con)
    h("Hazards hiding in the raw files")
    sites = os.path.join(HERE, "bronze", "sites.parquet")
    q = [
        ("rows in total", "SELECT count(*) FROM raw"),
        ("distinct event_id", "SELECT count(DISTINCT event_id) FROM raw"),
        ("duplicated rows (same event_id repeated)", "SELECT count(*) - count(DISTINCT event_id) FROM raw"),
        ("negative energy_mwh", "SELECT count(*) FROM raw WHERE energy_mwh < 0"),
        ("negative price_usd_per_mwh", "SELECT count(*) FROM raw WHERE price_usd_per_mwh < 0"),
        ("missing timestamp (NULL)", "SELECT count(*) FROM raw WHERE event_ts IS NULL"),
        ("unparseable timestamp", "SELECT count(*) FROM raw WHERE event_ts IS NOT NULL AND try_strptime(event_ts, '%Y-%m-%dT%H:%M:%S') IS NULL"),
        ("unknown site_id", f"SELECT count(*) FROM raw WHERE site_id NOT IN (SELECT site_id FROM read_parquet('{sites}'))"),
    ]
    t = Table(header_style="bold"); t.add_column("check"); t.add_column("rows", justify="right")
    for label, sql in q:
        t.add_row(label, str(con.execute(sql).fetchone()[0]))
    out.print(t)
    h("Sample of suspicious raw rows")
    t = Table(header_style="bold")
    for c in ("event_id", "site_id", "event_ts", "energy_mwh", "price", "status", "source_file"):
        t.add_column(c)
    for r in con.execute("""SELECT event_id, site_id, event_ts, energy_mwh, price_usd_per_mwh, status, source_file FROM raw
            WHERE energy_mwh < 0 OR price_usd_per_mwh < 0 OR event_ts IS NULL OR try_strptime(event_ts, '%Y-%m-%dT%H:%M:%S') IS NULL OR site_id = 'CDS-99'
            ORDER BY event_id""").fetchall():
        t.add_row(*[("NULL" if v is None else str(v)) for v in r])
    out.print(t)
    out.print("Duplicates: the same event_id lands again when a pipeline retries or re-sends an export.")
    t = Table(header_style="bold")
    for c in ("event_id", "copies", "files"):
        t.add_column(c)
    for r in con.execute("SELECT event_id, count(*), string_agg(source_file, ', ' ORDER BY source_file) FROM raw GROUP BY 1 HAVING count(*) > 1 ORDER BY 1 LIMIT 3").fetchall():
        t.add_row(r[0], str(r[1]), r[2])
    out.print(t)


RAW_SQL = """SELECT round(sum(energy_mwh * price_usd_per_mwh), 2) AS dispatch_revenue_usd
FROM read_parquet('bronze/shipments_batch_0*.parquet', union_by_name = true)"""


def raw_answer(con):
    return con.execute(RAW_SQL.replace("'bronze/", "'" + HERE + "/bronze/")).fetchone()[0]


def gold_answer():
    return pq.read_table(os.path.join(HERE, "gold", "monthly_kpis.parquet")).to_pylist()[0]


def cmd_raw():
    h("Agent question: What was our settled dispatch revenue in November 2026?")
    out.print("The agent finds the raw Bronze Parquet drops and writes this SQL:")
    out.print(Syntax(RAW_SQL, "sql", theme="ansi_dark", background_color="default"))
    con = duckdb.connect()
    a = raw_answer(con)
    g = gold_answer()["settled_revenue_usd"]
    out.print(f"[bold]Answer from raw Bronze Parquet : #A{a:,.2f}[/bold]".replace("#A", "$"))
    out.print(f"[bold]Correct Gold business answer    : #A{g:,.2f}[/bold]".replace("#A", "$"))
    out.print(f"The raw answer is #A{a - g:,.2f} too high ({(a - g) / g * 100:.1f}% over). The SQL ran without any error.".replace("#A", "$"))
    out.print("Why: duplicated events from a re-sent export, negative meter readings, bad timestamps, an unknown site, and curtailed events all counted.")


def cmd_contract():
    h("Silver schema contract: contracts/silver_dispatch_events.json")
    c = json.load(open(os.path.join(HERE, "contracts", "silver_dispatch_events.json")))
    out.print(f"{c['contract']}  version {c['version']}  owner: {c['owner']}")
    out.print(c["description"])
    t = Table(header_style="bold"); t.add_column("rule"); t.add_column("action")
    for r in c["rules"]:
        t.add_row(r["rule"], r["action"])
    out.print(t)


def cmd_silver():
    h("Silver: curated and validated dispatch events")
    s = json.load(open(os.path.join(HERE, "silver", "curation_stats.json")))
    t = Table(header_style="bold"); t.add_column("step"); t.add_column("rows", justify="right")
    t.add_row("Bronze raw rows", str(s["bronze_rows"]))
    t.add_row("duplicate rows removed", str(s["duplicates_removed"]))
    t.add_row("invalid rows quarantined", str(s["quarantine_invalid"]))
    t.add_row("Silver curated rows", str(s["silver_rows"]))
    out.print(t)
    out.print(f"Reconciliation: {s['silver_rows']} Silver + {s['quarantine_total']} Quarantine = {s['silver_rows'] + s['quarantine_total']} Bronze rows.")
    con = duckdb.connect(); con.register("s", delta())
    out.print(con.sql("SELECT status, market, count(*) AS events, round(sum(revenue_usd), 2) AS revenue_usd FROM s GROUP BY ALL ORDER BY status, market").to_arrow_table().to_pandas().to_string(index=False))
    out.print("Silver keeps CURTAILED events (valid records) but marks them by status; Gold counts SETTLED only.")


def cmd_quarantine():
    h("Quarantine: rows that failed the schema contract")
    con = duckdb.connect(); con.register("q", delta("quarantine_dispatch_events"))
    t = Table(header_style="bold"); t.add_column("quarantine_reason"); t.add_column("rows", justify="right")
    for r in con.execute("SELECT quarantine_reason, count(*) FROM q GROUP BY 1 ORDER BY 2 DESC, 1").fetchall():
        t.add_row(r[0], str(r[1]))
    t.add_row("[bold]total[/bold]", f"[bold]{con.execute('SELECT count(*) FROM q').fetchone()[0]}[/bold]")
    out.print(t)
    t = Table(header_style="bold")
    for c in ("event_id", "site_id", "event_ts", "energy_mwh", "price", "source_file", "reason"):
        t.add_column(c)
    for r in con.execute("""SELECT event_id, site_id, event_ts, energy_mwh, price_usd_per_mwh, source_file, quarantine_reason FROM q
                            WHERE quarantine_reason <> 'duplicate_event_id' ORDER BY quarantine_reason, event_id""").fetchall():
        t.add_row(*[("NULL" if v is None else str(v)) for v in r])
    out.print(t)


def cmd_delta():
    h("Delta Lake: the real transaction log  silver/delta/dispatch_events/_delta_log/00000000000000000000.json")
    p = os.path.join(HERE, "silver", "delta", "dispatch_events", "_delta_log", "00000000000000000000.json")
    acts = [json.loads(l) for l in open(p)]
    out.print(f"{len(acts)} JSON actions, one per line:")
    ci = [a for a in acts if "commitInfo" in a][0]["commitInfo"]
    pr = [a for a in acts if "protocol" in a][0]["protocol"]
    md = [a for a in acts if "metaData" in a][0]["metaData"]
    ad = [a for a in acts if "add" in a][0]["add"]
    sch = json.loads(md["schemaString"])
    st = json.loads(ad["stats"])
    t = Table(header_style="bold", show_lines=True)
    t.add_column("action", style="bold"); t.add_column("what it records")
    t.add_row("commitInfo", f"operation {ci['operation']} ({ci['operationParameters'].get('mode')}), engine {ci['engineInfo']}, rows added {ci['operationMetrics']['num_added_rows']}")
    t.add_row("protocol", f"minReaderVersion {pr['minReaderVersion']}, minWriterVersion {pr['minWriterVersion']}, features {', '.join(pr.get('writerFeatures', []))}")
    t.add_row("metaData", f"format {md['format']['provider']}, schema: " + ", ".join(f"{f['name']}:{f['type']}" for f in sch["fields"]))
    t.add_row("add", f"data file {ad['path']}\nnumRecords {st['numRecords']}, size {ad['size']:,} bytes\nevent_ts from {st['minValues']['event_ts']} to {st['maxValues']['event_ts']}\nrevenue_usd from {st['minValues']['revenue_usd']} to {st['maxValues']['revenue_usd']}")
    out.print(t)
    out.print("[bold]Raw JSON of the add action (stats decoded):[/bold]")
    ad2 = dict(ad); ad2["stats"] = {"numRecords": st["numRecords"], "minValues": {k: st["minValues"][k] for k in ("event_id", "event_ts")}, "maxValues": {k: st["maxValues"][k] for k in ("event_id", "event_ts")}}
    out.print(Syntax(json.dumps({"add": ad2}), "json", theme="ansi_dark", background_color="default", word_wrap=True))
    out.print("Readers replay these actions to find exactly which Parquet files belong to the current version of the table.")


def iceberg_table():
    from build_silver import iceberg_catalog
    return iceberg_catalog().load_table("silver.dispatch_events")


def short(u):
    return u.replace("file://", "").split("/silver/iceberg_warehouse/")[-1]


def cmd_iceberg():
    h("Apache Iceberg: the real table metadata")
    t = iceberg_table()
    m = t.metadata
    out.print(f"metadata file     : {short(t.metadata_location)}")
    out.print(f"format-version    : {m.format_version}")
    out.print(f"table uuid        : {m.table_uuid}")
    out.print(f"current-snapshot  : {m.current_snapshot_id}")
    out.print("schema            : " + ", ".join(f"{f.name}:{f.field_type}" for f in m.schema().fields))
    tb = Table(header_style="bold")
    for c in ("snapshot-id", "operation", "added-records", "total-records", "manifest-list"):
        tb.add_column(c)
    for s in m.snapshots:
        op = s.summary.operation
        tb.add_row(str(s.snapshot_id), str(getattr(op, "value", op)),
                   str(s.summary.get("added-records")), str(s.summary.get("total-records")), os.path.basename(s.manifest_list))
    out.print(tb)
    snap = m.snapshot_by_id(m.current_snapshot_id)
    tb = Table(header_style="bold")
    for c in ("manifest", "data file", "records"):
        tb.add_column(c)
    for mf in snap.manifests(t.io):
        for e in mf.fetch_manifest_entry(t.io):
            tb.add_row(os.path.basename(mf.manifest_path), os.path.basename(e.data_file.file_path), str(e.data_file.record_count))
    out.print("Manifest list -> manifests -> data files:")
    out.print(tb)


def cmd_formats():
    h("Same Silver data, three layouts on disk")
    t = Table(header_style="bold")
    for c in ("layout", "what is on disk", "where the schema lives", "how a reader finds current files"):
        t.add_column(c)
    t.add_row("Plain Parquet", "silver/parquet/dispatch_events.parquet", "footer of the file", "list the folder; no transaction log")
    t.add_row("Delta Lake", "Parquet files + _delta_log/ JSON commits", "_delta_log metaData action", "replay _delta_log add / remove actions")
    t.add_row("Apache Iceberg", "Parquet files + metadata.json + manifests", "metadata.json schemas", "current snapshot -> manifest list -> manifests")
    out.print(t)
    for label, path in (("Plain Parquet", "silver/parquet"), ("Delta Lake", "silver/delta/dispatch_events"), ("Apache Iceberg", "silver/iceberg_warehouse/silver/dispatch_events")):
        out.print(f"[bold]{label}[/bold]")
        base = os.path.join(HERE, path)
        for root, dirs, files in os.walk(base):
            dirs.sort()
            for f in sorted(files):
                rel = os.path.relpath(os.path.join(root, f), base)
                out.print(f"   {rel}  ({os.path.getsize(os.path.join(root, f)):,} bytes)")


def cmd_parity():
    h("Parity: Silver read three ways")
    con = duckdb.connect()
    con.register("p", pq.read_table(os.path.join(HERE, "silver", "parquet", "dispatch_events.parquet")))
    con.register("d", delta())
    con.register("i", iceberg_table().scan().to_arrow())
    t = Table(header_style="bold")
    for c in ("Silver read from", "rows", "distinct event_id", "sum energy_mwh", "sum revenue_usd", "settled revenue_usd"):
        t.add_column(c)
    for label, v in (("plain Parquet", "p"), ("Delta Lake", "d"), ("Apache Iceberg", "i")):
        r = con.execute(f"SELECT count(*), count(DISTINCT event_id), round(sum(energy_mwh),2), round(sum(revenue_usd),2), round(sum(revenue_usd) FILTER (WHERE status='SETTLED'),2) FROM {v}").fetchone()
        t.add_row(label, str(r[0]), str(r[1]), f"{r[2]:,.2f}", f"{r[3]:,.2f}", f"{r[4]:,.2f}")
    out.print(t)
    out.print("Identical results: the table format changes the metadata, not the business data.")


def cmd_gold():
    h("Gold: AI-ready serving tables (gold/serving.duckdb)")
    con = duckdb.connect(os.path.join(HERE, "gold", "serving.duckdb"), read_only=True)
    for t in ("gold_revenue_by_site", "gold_revenue_by_region", "gold_monthly_kpis"):
        out.print(f"[bold]{t}[/bold]")
        out.print(con.sql(f"SELECT * FROM {t}").to_arrow_table().to_pandas().to_string(index=False))
    s = json.load(open(os.path.join(HERE, "gold", "gold_summary.json")))
    out.print("Quality gates: " + ", ".join(f"{k}={'PASS' if v else 'FAIL'}" for k, v in s["gates"].items()))


def cmd_catalog():
    h("Data catalog: catalog/data_catalog.json")
    c = json.load(open(os.path.join(HERE, "catalog", "data_catalog.json")))
    t = Table(header_style="bold")
    for col in ("dataset", "layer", "format", "rows", "certified", "agent access", "quality"):
        t.add_column(col)
    for d in c["datasets"]:
        t.add_row(d["id"], d["layer"], d["format"], str(d["rows"]), "yes" if d["certified"] else "no", d["agent_access"], "PASS" if d["quality_passed"] else "FAIL")
    out.print(t)
    g = [d for d in c["datasets"] if d["id"] == "gold.monthly_kpis"][0]
    out.print(f"gold.monthly_kpis: {g['description']}")
    out.print(f"owner: {g['layer_owner']} | built_at: {g['built_at']} | data_as_of: {g['data_as_of']} | freshness SLA: {g['freshness_sla_hours']} h")
    for k, v in g["metrics"].items():
        out.print(f"  {k}: {v}")


def trace(lineage, col, depth=0):
    node = lineage["columns"].get(col)
    lines = ["  " * depth + col + (f"   ({node['transform']})" if node else "")]
    if node:
        for u in node["upstream"]:
            lines += trace(lineage, u, depth + 1)
    return lines


def cmd_lineage():
    h("Column-level lineage: catalog/lineage.json")
    l = json.load(open(os.path.join(HERE, "catalog", "lineage.json")))
    for line in trace(l, "gold.monthly_kpis.settled_revenue_usd"):
        out.print(line)


def cmd_compare():
    h("Raw Bronze answer vs Gold business answer")
    con = duckdb.connect()
    a = raw_answer(con); g = gold_answer()["settled_revenue_usd"]
    t = Table(header_style="bold")
    for c in ("source", "November 2026 dispatch revenue", "what it counts"):
        t.add_column(c)
    t.add_row("raw Bronze Parquet", "$" + f"{a:,.2f}", "every row: duplicates, negatives, bad timestamps, curtailed events")
    t.add_row("Gold monthly_kpis", "$" + f"{g:,.2f}", "SETTLED events only, deduplicated, contract checked")
    out.print(t)
    out.print("Difference: $" + f"{a - g:,.2f} ({(a - g) / g * 100:.1f}% over).")


CMDS = {k[4:]: v for k, v in dict(globals()).items() if k.startswith("cmd_")}
if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in CMDS:
        print(__doc__); sys.exit(1)
    CMDS[sys.argv[1]]()
