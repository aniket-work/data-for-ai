"""Ferncastle Electric (fictional utility): synthetic, reproducible outage data in DuckDB."""
import random, datetime as dt, pathlib, duckdb

rng = random.Random(44)
OUT = pathlib.Path(__file__).with_name("ferncastle.duckdb")
REGIONS = [("R1", "Northshore"), ("R2", "Millbrook"), ("R3", "Cedar Valley"), ("R4", "Lakeport")]
CAUSES = [("TREE", 0.28), ("EQUIPMENT", 0.27), ("ANIMAL", 0.16), ("LIGHTNING", 0.10), ("VEHICLE", 0.07), ("UNKNOWN", 0.12)]
MED = {dt.date(2026, 8, 14): "Derecho windstorm", dt.date(2026, 8, 15): "Derecho windstorm (restoration)"}

def pick(pairs):
    x, acc = rng.random(), 0.0
    for k, w in pairs:
        acc += w
        if x <= acc:
            return k
    return pairs[-1][0]

feeders = []
n = 0
for rid, rname in REGIONS:
    for i in range(12):
        n += 1
        feeders.append((f"F{n:03d}", rid, f"{rname} SS{i // 4 + 1}", rng.randrange(4000, 12001, 50)))

outages = []
oid = 70000
start = dt.datetime(2026, 1, 1)
for day in range(334):  # Jan 1 .. Nov 30, 2026
    d = start + dt.timedelta(days=day)
    for _ in range(rng.choice([1, 2, 2, 3, 3, 4])):
        f = rng.choice(feeders)
        cause = pick(CAUSES)
        planned = rng.random() < 0.08
        if planned:
            cause = "PLANNED"
        r = rng.random()
        if r < 0.27 and not planned:
            dur = rng.randint(1, 4)          # momentary (< 5 min)
        else:
            dur = int(min(900, rng.lognormvariate(4.3, 0.7)))
            dur = max(dur, 6)
        if d.month == 10 and f[1] == "R2" and cause == "EQUIPMENT":
            dur = int(dur * 2.6)              # aging switchgear in Millbrook
        cust = max(20, int(f[3] * rng.uniform(0.02, 0.25)))
        oid += 1
        ts = d + dt.timedelta(minutes=rng.randint(0, 1439))
        outages.append((f"OUT-{oid}", f[0], ts, ts + dt.timedelta(minutes=dur), cust, cause, planned))
    if d.month == 10 and rng.random() < 0.5:   # extra Millbrook equipment failures in October
        f = rng.choice([x for x in feeders if x[1] == "R2"])
        dur = int(rng.lognormvariate(5.0, 0.5)); cust = int(f[3] * rng.uniform(0.15, 0.4))
        oid += 1; ts = d + dt.timedelta(minutes=rng.randint(0, 1439))
        outages.append((f"OUT-{oid}", f[0], ts, ts + dt.timedelta(minutes=dur), cust, "EQUIPMENT", False))
    if d.date() in MED:                       # the storm: many long outages, mostly Cedar Valley
        for _ in range(30):
            f = rng.choice([x for x in feeders if x[1] in ("R3", "R3", "R1")])
            dur = int(rng.uniform(240, 1900)); cust = int(f[3] * rng.uniform(0.2, 0.6))
            oid += 1; ts = d + dt.timedelta(minutes=rng.randint(0, 600))
            outages.append((f"OUT-{oid}", f[0], ts, ts + dt.timedelta(minutes=dur), cust, rng.choice(["TREE", "TREE", "LIGHTNING"]), False))

OUT.unlink(missing_ok=True)
con = duckdb.connect(str(OUT))
con.execute("CREATE TABLE regions(region_id VARCHAR PRIMARY KEY, region_name VARCHAR)")
con.executemany("INSERT INTO regions VALUES (?,?)", REGIONS)
con.execute("CREATE TABLE feeders(feeder_id VARCHAR PRIMARY KEY, region_id VARCHAR, substation VARCHAR, customers_served INTEGER)")
con.executemany("INSERT INTO feeders VALUES (?,?,?,?)", feeders)
con.execute("CREATE TABLE outages(outage_id VARCHAR PRIMARY KEY, feeder_id VARCHAR, start_ts TIMESTAMP, restore_ts TIMESTAMP, customers_interrupted INTEGER, cause VARCHAR, is_planned BOOLEAN)")
con.executemany("INSERT INTO outages VALUES (?,?,?,?,?,?,?)", outages)
con.execute("CREATE TABLE major_event_days(event_date DATE PRIMARY KEY, reason VARCHAR)")
con.executemany("INSERT INTO major_event_days VALUES (?,?)", list(MED.items()))
tot = con.execute("SELECT SUM(customers_served) FROM feeders").fetchone()[0]
print(f"Ferncastle Electric, synthetic, reproducible data: {len(feeders)} feeders, {tot:,} customers, {len(outages):,} outage records")

# certified view built by the data engineering team (one row per interruption, enriched)
con.execute("""
CREATE VIEW outage_events AS
SELECT o.outage_id, o.feeder_id, f.region_id, r.region_name, o.start_ts, o.restore_ts,
       CAST(o.start_ts AS DATE) AS outage_date,
       date_diff('minute', o.start_ts, o.restore_ts) AS duration_min,
       o.customers_interrupted,
       o.customers_interrupted * date_diff('minute', o.start_ts, o.restore_ts) AS customer_minutes,
       o.cause, o.is_planned,
       (m.event_date IS NOT NULL) AS on_major_event_day
FROM outages o
JOIN feeders f USING (feeder_id)
JOIN regions r USING (region_id)
LEFT JOIN major_event_days m ON m.event_date = CAST(o.start_ts AS DATE)
""")
con.close()
