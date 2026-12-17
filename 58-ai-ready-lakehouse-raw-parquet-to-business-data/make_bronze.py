
# Build Cindercrest Grid Storage bronze: three raw Parquet drops with lake hazards (deterministic, fixed random generator).
import json, os, random, datetime as dt
import pyarrow as pa, pyarrow.parquet as pq
HERE = os.path.dirname(os.path.abspath(__file__))
B = os.path.join(HERE, "bronze")
d = json.load(open(os.path.join(HERE, "data", "base_events.json")))
rng = random.Random(5801)

def mk_bad(eid, site, ts, mwh, price, status, market=None):
    r = dict(event_id=eid, site_id=site, event_ts=ts, energy_mwh=mwh, price_usd_per_mwh=price, status=status)
    if market is not None: r["market"] = market
    return r

b1 = [dict(r) for r in d["b1"]]
b2 = [dict(r) for r in d["b2"]]
b3 = [dict(r) for r in d["b3"]]

# duplicates: exact retried copies of earlier events (b2 repeats b1 events, b3 repeats b2 and b1 events)
dups2 = [dict(r) for r in rng.sample(b1, 12)] + [dict(r) for r in b1]   # plus a full re-send of the batch 1 export after a pipeline retry
dups3 = [dict(r) for r in rng.sample(b2, 9)] + [dict(r) for r in rng.sample(b1, 5)]
# corrupt: negative energy (sign flip from a meter fault), negative price
negs2 = [dict(r, energy_mwh=-abs(r["energy_mwh"])) for r in rng.sample(b2, 3)]
negs3 = [dict(r, energy_mwh=-abs(r["energy_mwh"])) for r in rng.sample(b3, 2)]
negp3 = [dict(r, price_usd_per_mwh=-abs(r["price_usd_per_mwh"])) for r in rng.sample(b3, 2)]
for i, r in enumerate(negs2): r["event_id"] = f"X2{i:03d}"
for i, r in enumerate(negs3): r["event_id"] = f"X3{i:03d}"
for i, r in enumerate(negp3): r["event_id"] = f"P3{i:03d}"
# bad timestamps: null, and unparsed text formats
src = rng.sample(b1, 2) + rng.sample(b2, 3) + rng.sample(b3, 3)
tsbad = []
fmts = [None, "11/03/2026 14:05", None, "2026-11-14 09:30 PM", "not_a_time", None, "11/25/2026 03:15", "2026/11/28"]
for i, (r, f) in enumerate(zip(src, fmts)):
    t = dict(r); t["event_id"] = f"T{i:03d}"; t["event_ts"] = f; tsbad.append(t)
# unknown site id
unk = [dict(rng.choice(b3), event_id="U000", site_id="CDS-99")]

b1 += [t for t in tsbad[:2]]
b2 += dups2 + negs2 + tsbad[2:5]
b3 += dups3 + negs3 + negp3 + tsbad[5:] + unk
for rows in (b1, b2, b3): rng.shuffle(rows)

S1 = pa.schema([("event_id", pa.string()), ("site_id", pa.string()), ("event_ts", pa.string()),
                ("energy_mwh", pa.float64()), ("price_usd_per_mwh", pa.float64()), ("status", pa.string())])
S3 = S1.append(pa.field("market", pa.string()))
for r in b3: r["market"] = rng.choice(["DAY_AHEAD", "REAL_TIME"])
def write(rows, schema, name):
    cols = {f.name: [r.get(f.name) for r in rows] for f in schema}
    pq.write_table(pa.table(cols, schema=schema), os.path.join(B, name), compression="snappy")
os.makedirs(B, exist_ok=True)
write(b1, S1, "shipments_batch_01.parquet")
write(b2, S1, "shipments_batch_02.parquet")
write(b3, S3, "shipments_batch_03.parquet")
# reference: sites
sites = pa.table({"site_id": ["CDS-01", "CDS-02", "CDS-03", "CDS-04"],
                  "site_name": ["Cindercrest North Array", "Cindercrest Ridge Battery", "Cindercrest South Mesa", "Cindercrest West Flats"],
                  "region": ["North", "North", "South", "West"],
                  "capacity_mwh": [220.0, 180.0, 260.0, 150.0]})
pq.write_table(sites, os.path.join(B, "sites.parquet"))
for f in sorted(os.listdir(B)): print(f, pq.read_metadata(os.path.join(B, f)).num_rows)
