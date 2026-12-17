"""Load the Calder Lift & Escalator demo data (all synthetic, seed 56).

Two very different sources, on purpose:
  * Apache Iceberg (REST catalog, Parquet files)  -> iceberg.analytics.*   12 months of history
      downtime_events       one row per elevator/escalator incident, partitioned by month(event_date) + region
      site_monthly_uptime   curated monthly rollup per site (the table an AI agent should use first)
  * PostgreSQL (live operational database)        -> postgres.ops.*        what is true right now
      sites, contracts (with two PII columns), open_work_orders, technician_payroll (not for agents)

Today in the story is 2026-12-17. History covers December 2025 to November 2026.
"""
from __future__ import annotations

import calendar
import datetime as dt
import json
import os
import shutil

import numpy as np
import psycopg
import pyarrow as pa
from pyiceberg.catalog import load_catalog
from pyiceberg.partitioning import PartitionField, PartitionSpec
from pyiceberg.schema import Schema
from pyiceberg.transforms import IdentityTransform, MonthTransform
from pyiceberg.types import BooleanType, DateType, DoubleType, IntegerType, LongType, NestedField, StringType, TimestampType

HERE = os.path.dirname(os.path.abspath(__file__))
REST_URI = os.environ.get("REST_URI", "http://127.0.0.1:18561")
PG_DSN = os.environ.get("PG_DSN", "host=127.0.0.1 port=18563 dbname=calder_ops user=ops")
LAKE = "/lake56"                      # same path on the host (symlink) and inside the containers
MONTHS = [(2025, 12)] + [(2026, m) for m in range(1, 12)]
TODAY = dt.datetime(2026, 12, 17, 8, 0)
SEED = 56

REGIONS = {
    "harbour": ["Harborview Medical Tower", "Pier Nine Offices", "Saltmarsh Condos", "Anchorage Hotel",
                "Ferry Terminal West", "Lantern Wharf Lofts", "Gull Point Residences", "Dockside Market Hall"],
    "midtown": ["Centrepoint Transit Hub", "Mercer Plaza", "Juniper Court", "Granary Lofts",
                "Civic Library", "Oakline Mall", "Beacon Office Park", "Tamsin Towers"],
    "uptown": ["Millrace Lofts", "Ridgecrest Senior Living", "Hillside Clinic", "Maple Row Apartments",
               "Summit Tower", "Cobalt Labs", "Laurel Gardens", "Northgate Campus"],
    "airport": ["Terminal Link Parkade", "Runway Business Park", "Skyline Hotel", "Cargo Hall East",
                "Hangar Row Offices", "Aviator Suites", "Jetway Plaza", "Flightpath Centre"],
}
GOLD = {"Harborview Medical Tower", "Centrepoint Transit Hub", "Anchorage Hotel", "Oakline Mall",
        "Hillside Clinic", "Summit Tower", "Skyline Hotel", "Terminal Link Parkade"}
SILVER = {"Pier Nine Offices", "Ferry Terminal West", "Dockside Market Hall", "Mercer Plaza", "Civic Library",
          "Beacon Office Park", "Millrace Lofts", "Ridgecrest Senior Living", "Northgate Campus",
          "Runway Business Park", "Cargo Hall East", "Jetway Plaza"}
TIER = {"Gold": (99.5, 10.0), "Silver": (99.0, 6.0), "Bronze": (98.5, 3.0)}   # SLA uptime %, service credit % of monthly fee
FAULTS = ["DOOR-OP", "LEVELING", "CONTROLLER", "BRAKE", "HOIST-ROPE", "POWER", "VANDALISM"]
ESC_FAULTS = ["ESC-STEP", "HANDRAIL", "CONTROLLER", "POWER", "COMB-PLATE"]


def build_sites(rng):
    sites, contracts, n = [], [], 0
    for region, names in REGIONS.items():
        for name in names:
            n += 1
            sid = f"S{n:02d}"
            tier = "Gold" if name in GOLD else "Silver" if name in SILVER else "Bronze"
            units = {"Harborview Medical Tower": 10, "Centrepoint Transit Hub": 14, "Millrace Lofts": 6}.get(
                name, int(rng.integers(8 if tier == "Gold" else 6, 15)))
            escal = {"Centrepoint Transit Hub": 8, "Oakline Mall": 4, "Terminal Link Parkade": 2}.get(name, 0)
            fee = {"Harborview Medical Tower": 28400, "Centrepoint Transit Hub": 31200, "Millrace Lofts": 9600}.get(
                name, int(rng.integers(70, 120 if tier == "Gold" else 90)) * 100 * (3 if tier == "Gold" else 1))
            sla, credit = TIER[tier]
            sites.append(dict(site_id=sid, site_name=name, region=region, unit_count=units, escalators=escal,
                              building_type="hospital" if "Medical" in name or "Clinic" in name else
                              "transit" if "Transit" in name or "Terminal" in name else "commercial"))
            slug = name.lower().replace(" ", "")
            contracts.append(dict(contract_id=f"CT-{2400 + n}", site_id=sid, customer_name=f"{name} Owners Group",
                                  tier=tier, sla_uptime_pct=sla, monthly_fee_cad=float(fee), service_credit_pct=credit,
                                  renewal_date=dt.date(2027, int(rng.integers(1, 13)), 1),
                                  contact_email=f"facilities@{slug}.example",
                                  billing_iban=f"XX{int(rng.integers(10, 99))} TEST {int(rng.integers(1000, 9999))} {int(rng.integers(1000, 9999))}"))
    return sites, contracts


def build_events(rng, sites):
    rows, k = [], 0
    for (y, m) in MONTHS:
        days = calendar.monthrange(y, m)[1]
        for s in sites:
            for u in range(1, s["unit_count"] + 1):
                esc = u > s["unit_count"] - s["escalators"]
                unit_id = f"{s['site_id']}-{'X' if esc else 'E'}{u:02d}"
                extra = []
                n = int(rng.poisson(0.9))
                name = s["site_name"]
                # planted story 1: door operators at the hospital tower wear out from September
                if name == "Harborview Medical Tower" and not esc:
                    extra = [("DOOR-OP", 100)] * {9: 1, 10: 1, 11: 2}.get(m, 0) if y == 2026 else []
                # planted story 2: escalator step chain failures at the transit hub in November
                if name == "Centrepoint Transit Hub" and esc and (y, m) == (2026, 11) and u % 2 == 0:
                    extra = [("ESC-STEP", 330)] * 2 + [("ESC-STEP", 300)]
                # planted story 3: one long controller outage at a Silver residential site in November
                if name == "Millrace Lofts" and (y, m) == (2026, 11) and u <= 3:
                    extra = [("CONTROLLER", 900)]
                for i in range(n + len(extra)):
                    if i < n:
                        fault = (ESC_FAULTS if esc else FAULTS)[int(rng.integers(0, 5 if esc else 7))]
                        mins = int(np.clip(rng.lognormal(np.log(50), 0.6), 8, 360))
                    else:
                        fault, base = extra[i - n]
                        mins = int(base + rng.integers(-20, 60))
                    day = int(rng.integers(1, days + 1))
                    ts = dt.datetime(y, m, day, int(rng.integers(0, 24)), int(rng.integers(0, 60)))
                    p_trap = 0 if esc else (0.30 if fault == "DOOR-OP" and extra else 0.05)
                    k += 1
                    rows.append(dict(incident_id=f"INC-{k:06d}", site_id=s["site_id"], unit_id=unit_id,
                                     region=s["region"], event_date=ts.date(), event_ts=ts, fault_code=fault,
                                     downtime_minutes=mins, entrapment=bool(rng.random() < p_trap)))
    return rows


def rollup(events, sites):
    by = {}
    for e in events:
        key = (dt.date(e["event_date"].year, e["event_date"].month, 1), e["site_id"])
        a = by.setdefault(key, [0, 0, 0]); a[0] += 1; a[1] += e["downtime_minutes"]; a[2] += int(e["entrapment"])
    out = []
    for (y, m) in MONTHS:
        mins_in_month = calendar.monthrange(y, m)[1] * 1440
        for s in sites:
            inc, dm, trap = by.get((dt.date(y, m, 1), s["site_id"]), [0, 0, 0])
            out.append(dict(month=dt.date(y, m, 1), site_id=s["site_id"], region=s["region"], unit_count=s["unit_count"],
                            incidents=inc, downtime_minutes=dm, entrapments=trap,
                            uptime_pct=round(100.0 * (1 - dm / (s["unit_count"] * mins_in_month)), 3)))
    return out


def build_work_orders(rng, sites, events):
    planted = {"Harborview Medical Tower": [("P1", "DOOR-OP", "dispatched"), ("P1", "DOOR-OP", "open"), ("P2", "LEVELING", "open")],
               "Centrepoint Transit Hub": [("P1", "ESC-STEP", "on_site")],
               "Millrace Lofts": [("P3", "CONTROLLER", "open")]}
    wos, n = [], 0
    for s in sites:
        items = planted.get(s["site_name"])
        if items is None:
            items = []
            for _ in range(int(rng.poisson(0.9))):
                pr = ["P1", "P2", "P3"][int(rng.choice(3, p=[0.12, 0.38, 0.50]))]
                items.append((pr, FAULTS[int(rng.integers(0, 7))], ["open", "dispatched", "on_site"][int(rng.integers(0, 3))]))
        for pr, fault, status in items:
            n += 1
            wos.append(dict(wo_id=f"WO-{88100 + n}", site_id=s["site_id"], unit_id=f"{s['site_id']}-E{int(rng.integers(1, s['unit_count'] - s['escalators'] + 1)):02d}"
                            if fault != "ESC-STEP" else f"{s['site_id']}-X{s['unit_count']:02d}",
                            opened_at=TODAY - dt.timedelta(hours=int(rng.integers(1, 70))), priority=pr, status=status, fault_code=fault))
    return wos


def load_postgres(sites, contracts, wos, rng):
    with psycopg.connect(PG_DSN, autocommit=True) as c:
        c.execute("DROP SCHEMA IF EXISTS ops CASCADE; CREATE SCHEMA ops")
        c.execute("""CREATE TABLE ops.sites (site_id text PRIMARY KEY, site_name text NOT NULL, region text NOT NULL,
                     building_type text NOT NULL, unit_count integer NOT NULL)""")
        c.execute("""CREATE TABLE ops.contracts (contract_id text PRIMARY KEY, site_id text REFERENCES ops.sites,
                     customer_name text, tier text, sla_uptime_pct numeric(5,2), monthly_fee_cad numeric(10,2),
                     service_credit_pct numeric(4,1), renewal_date date, contact_email text, billing_iban text)""")
        c.execute("""CREATE TABLE ops.open_work_orders (wo_id text PRIMARY KEY, site_id text REFERENCES ops.sites, unit_id text,
                     opened_at timestamp, priority text, status text, fault_code text)""")
        c.execute("CREATE TABLE ops.technician_payroll (tech_code text PRIMARY KEY, region text, hourly_rate_cad numeric(6,2), overtime_hours_ytd integer)")
        with c.cursor() as cur:
            cur.executemany("INSERT INTO ops.sites VALUES (%s,%s,%s,%s,%s)",
                            [(s["site_id"], s["site_name"], s["region"], s["building_type"], s["unit_count"]) for s in sites])
            cur.executemany("INSERT INTO ops.contracts VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                            [tuple(k[f] for f in ["contract_id", "site_id", "customer_name", "tier", "sla_uptime_pct", "monthly_fee_cad",
                                                   "service_credit_pct", "renewal_date", "contact_email", "billing_iban"]) for k in contracts])
            cur.executemany("INSERT INTO ops.open_work_orders VALUES (%s,%s,%s,%s,%s,%s,%s)",
                            [tuple(w[f] for f in ["wo_id", "site_id", "unit_id", "opened_at", "priority", "status", "fault_code"]) for w in wos])
            cur.executemany("INSERT INTO ops.technician_payroll VALUES (%s,%s,%s,%s)",
                            [(f"T-{100 + i}", list(REGIONS)[i % 4], float(rng.integers(3800, 5600)) / 100, int(rng.integers(20, 240))) for i in range(24)])
        c.execute("ANALYZE")


EVENT_SCHEMA = Schema(
    NestedField(1, "incident_id", StringType(), required=False), NestedField(2, "site_id", StringType(), required=False),
    NestedField(3, "unit_id", StringType(), required=False), NestedField(4, "region", StringType(), required=False),
    NestedField(5, "event_date", DateType(), required=False), NestedField(6, "event_ts", TimestampType(), required=False),
    NestedField(7, "fault_code", StringType(), required=False), NestedField(8, "downtime_minutes", IntegerType(), required=False),
    NestedField(9, "entrapment", BooleanType(), required=False))
EVENT_SPEC = PartitionSpec(PartitionField(5, 1000, MonthTransform(), "event_date_month"),
                           PartitionField(4, 1001, IdentityTransform(), "region"))
UPTIME_SCHEMA = Schema(
    NestedField(1, "month", DateType(), required=False), NestedField(2, "site_id", StringType(), required=False),
    NestedField(3, "region", StringType(), required=False), NestedField(4, "unit_count", IntegerType(), required=False),
    NestedField(5, "incidents", IntegerType(), required=False), NestedField(6, "downtime_minutes", LongType(), required=False),
    NestedField(7, "entrapments", IntegerType(), required=False), NestedField(8, "uptime_pct", DoubleType(), required=False))


def arrow(rows, schema):
    return pa.Table.from_pylist(rows, schema=schema.as_arrow())


def load_iceberg(events, uptime):
    cat = load_catalog("calder", type="rest", uri=REST_URI)
    if ("analytics",) not in cat.list_namespaces():
        cat.create_namespace("analytics")
    for t in ["downtime_events", "site_monthly_uptime"]:
        if cat.table_exists(f"analytics.{t}"):
            cat.drop_table(f"analytics.{t}")
        shutil.rmtree(f"{LAKE}/warehouse/analytics/{t}", ignore_errors=True)
    ev = cat.create_table("analytics.downtime_events", schema=EVENT_SCHEMA, partition_spec=EVENT_SPEC,
                          properties={"comment": "One row per elevator or escalator incident. Downtime in minutes."})
    for (y, m) in MONTHS:          # one append per month, like a monthly load job -> one snapshot per month
        part = [e for e in events if (e["event_date"].year, e["event_date"].month) == (y, m)]
        part.sort(key=lambda e: (e["region"], e["event_ts"]))
        ev.append(arrow(part, EVENT_SCHEMA))
    up = cat.create_table("analytics.site_monthly_uptime", schema=UPTIME_SCHEMA,
                          properties={"comment": "Curated monthly uptime per site. uptime_pct = 100 * (1 - downtime / unit minutes)."})
    up.append(arrow(uptime, UPTIME_SCHEMA))
    return ev, up


def gold_numbers(sites, contracts, events, uptime, wos):
    site = {s["site_id"]: s for s in sites}
    con = {c["site_id"]: c for c in contracts}
    nov = [u for u in uptime if u["month"] == dt.date(2026, 11, 1)]
    breach = sorted([u for u in nov if u["uptime_pct"] < con[u["site_id"]]["sla_uptime_pct"]], key=lambda u: u["uptime_pct"])
    p1 = {}
    for w in wos:
        if w["priority"] == "P1":
            p1[w["site_id"]] = p1.get(w["site_id"], 0) + 1
    at_risk = [dict(site_id=u["site_id"], site_name=site[u["site_id"]]["site_name"], tier=con[u["site_id"]]["tier"],
                    sla_uptime_pct=con[u["site_id"]]["sla_uptime_pct"], uptime_pct=u["uptime_pct"], open_p1=p1[u["site_id"]],
                    credit_at_risk_cad=round(con[u["site_id"]]["monthly_fee_cad"] * con[u["site_id"]]["service_credit_pct"] / 100, 2))
               for u in breach if p1.get(u["site_id"])]
    hn = [e for e in events if e["region"] == "harbour" and (e["event_date"].year, e["event_date"].month) == (2026, 11)]
    hv = [u for u in uptime if site[u["site_id"]]["site_name"] == "Harborview Medical Tower"]
    return dict(
        today=str(TODAY.date()), events=len(events), event_files_expected=len(MONTHS) * len(REGIONS),
        events_by_region={r: sum(1 for e in events if e["region"] == r) for r in REGIONS},
        sites=len(sites), contracts=len(contracts), open_work_orders=len(wos), open_p1=sum(p1.values()),
        uptime_rows=len(uptime),
        nov_breaches=[dict(site_name=site[u["site_id"]]["site_name"], tier=con[u["site_id"]]["tier"], uptime_pct=u["uptime_pct"],
                           sla_uptime_pct=con[u["site_id"]]["sla_uptime_pct"], open_p1=p1.get(u["site_id"], 0)) for u in breach],
        at_risk=at_risk,
        harbour_nov=dict(rows=len(hn), entrapments=sum(e["entrapment"] for e in hn),
                         entrapment_minutes=sum(e["downtime_minutes"] for e in hn if e["entrapment"]),
                         downtime_minutes=sum(e["downtime_minutes"] for e in hn)),
        harborview_trend={str(u["month"])[:7]: u["uptime_pct"] for u in hv},
        harborview_doorop={f"2026-{m:02d}": sum(1 for e in events if site[e["site_id"]]["site_name"] == "Harborview Medical Tower"
                                                and e["fault_code"] == "DOOR-OP" and (e["event_date"].year, e["event_date"].month) == (2026, m))
                           for m in (8, 9, 10, 11)},
    )


def main():
    rng = np.random.default_rng(SEED)
    sites, contracts = build_sites(rng)
    events = build_events(rng, sites)
    uptime = rollup(events, sites)
    wos = build_work_orders(rng, sites, events)
    load_postgres(sites, contracts, wos, rng)
    load_iceberg(events, uptime)
    gold = gold_numbers(sites, contracts, events, uptime, wos)
    os.makedirs(f"{HERE}/runs", exist_ok=True)
    if os.path.exists(f"{HERE}/runs/audit.jsonl"):
        os.remove(f"{HERE}/runs/audit.jsonl")          # fresh audit trail for a fresh dataset
    json.dump(gold, open(f"{HERE}/runs/gold.json", "w"), indent=1, default=str)
    print(f"PostgreSQL ops : {len(sites)} sites, {len(contracts)} contracts, {len(wos)} open work orders, 24 payroll rows")
    print(f"Iceberg history: {len(events):,} downtime events (12 monthly snapshots), {len(uptime)} monthly uptime rows")
    print("November SLA misses:", ", ".join(f"{b['site_name']} {b['uptime_pct']}% < {b['sla_uptime_pct']}%" for b in gold["nov_breaches"]))
    print("At risk now (missed SLA + open P1):", ", ".join(a["site_name"] for a in gold["at_risk"]))


if __name__ == "__main__":
    main()
