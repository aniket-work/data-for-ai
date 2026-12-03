"""Create topics, seed the history, and build the 02:00 overnight snapshot (the 'yesterday's data' the batch agent reads).
Everything before 02:00 goes into the snapshot; sales between 02:00 and 10:00 happen only in the live stream."""
import json, random, datetime as dt, duckdb, os, subprocess, sys
from confluent_kafka import Producer
from confluent_kafka.admin import AdminClient, NewTopic
from common import *
random.seed(30)
adm = AdminClient({"bootstrap.servers": BOOT})
import time
try:
    for t,f in adm.delete_topics(TOPICS).items():
        try: f.result()
        except Exception: pass
    time.sleep(3)
except Exception: pass
fs = adm.create_topics([NewTopic(t, 1, 1) for t in TOPICS])
for t, f in fs.items():
    try: f.result()
    except Exception as e: print("topic", t, "exists/ok:", str(e)[:60])
p = Producer({"bootstrap.servers": BOOT})
def send(topic, obj, key=None): p.produce(topic, json.dumps(obj).encode(), key=key)
F = lambda d: d.strftime("%Y-%m-%d %H:%M:%S")
D1 = dt.datetime(2026, 12, 2, 8, 0, 0)   # yesterday morning
events = []   # (ts, sku, dc, delta, reason)
# opening stock received yesterday morning
stock = {("TRL-45","RNO"):66, ("TRL-45","CMH"):122, ("STV-1","RNO"):310, ("STV-1","CMH"):240, ("BAG-20","RNO"):95,
         ("BAG-20","CMH"):80, ("TNT-2","RNO"):60, ("TNT-2","CMH"):75, ("LMP-3","RNO"):400, ("LMP-3","CMH"):380}
for (s,d),q in stock.items(): events.append((D1, s, d, q, "RECEIPT"))
# yesterday's sales (before the 02:00 snapshot) -> RNO TRL-45 ends the night at 40, CMH at 120
def sale(ts, s, d, q): events.append((ts, s, d, -q, "SALE"))
sale(D1+dt.timedelta(hours=3), "TRL-45","RNO",14); sale(D1+dt.timedelta(hours=7), "TRL-45","RNO",12)
sale(D1+dt.timedelta(hours=9), "TRL-45","CMH",2)
for s,d,q in [("STV-1","RNO",40),("STV-1","CMH",31),("BAG-20","RNO",12),("TNT-2","CMH",9),("LMP-3","RNO",57),("LMP-3","CMH",44)]:
    sale(D1+dt.timedelta(hours=11), s, d, q)
# today 02:00-10:00 sales (NOT in the snapshot): RNO TRL-45 40 -> 14, CMH 120 -> 118
T0 = dt.datetime(2026, 12, 3, 2, 0, 0)
for i, q in enumerate([3,2,4,2,3,5,2,3,2]): sale(T0+dt.timedelta(minutes=20+i*47), "TRL-45","RNO",q)   # = 26
sale(T0+dt.timedelta(hours=5), "TRL-45","CMH",2)
sale(T0+dt.timedelta(hours=4), "STV-1","RNO",18); sale(T0+dt.timedelta(hours=6), "BAG-20","RNO",5)
events.sort()
for ts,s,d,q,r in events:
    send("inventory_events", {"sku":s,"dc":d,"delta":q,"reason":r,"event_ts":F(ts)})
# the inbound shipment (on time as of the snapshot)
send("shipment_events", {"event_id":"EVT-0001","shipment_id":SHIPMENT,"status":"IN_TRANSIT","sku":"TRL-45","qty":500,"dc":"RNO",
     "supplier":"Pinecrest Mills","eta":OLD_ETA,"new_eta":OLD_ETA,"reason":"On schedule","event_ts":F(D1+dt.timedelta(hours=2))})
# open orders: 34 lines on TRL-45 shipping from RNO, each reserved against the inbound shipment
tiers = ["Gift","Standard","Standard","Plus","Standard","Plus"]
methods = ["Ground","Ground","Ground","Express"]
promise_days = [4,4,5,5,5,6,6,7,7,8,8,8,9,9,10,10,11]
orders = []
for i in range(34):
    pd = dt.date(2026,12,3) + dt.timedelta(days=promise_days[i % len(promise_days)] - 2)
    o = {"order_id": f"FH-{48210+i}", "customer": f"C-{1000+random.randint(0,899)}", "tier": tiers[i % 6], "sku": "TRL-45", "qty": random.choice([1,1,1,2,2,3]),
         "dc": "RNO", "ship_method": methods[i % 4], "promise_date": pd.isoformat(), "allocated_shipment_id": SHIPMENT,
         "placed_ts": F(D1 + dt.timedelta(hours=random.randint(1, 30)))}
    orders.append(o)
for o in orders: send("order_lines", o)
# a few unrelated orders (not tied to the delayed shipment)
for i in range(12):
    send("order_lines", {"order_id": f"FH-{48300+i}", "customer": f"C-{1000+i*7}", "tier": "Standard", "sku": random.choice(["STV-1","BAG-20","LMP-3"]), "qty": 1,
         "dc": "RNO", "ship_method": "Ground", "promise_date": "2026-12-06", "allocated_shipment_id": "SHP-7702", "placed_ts": F(D1)})
p.flush()
json.dump(orders, open(f"{DATA}/orders_seed.json", "w"), indent=1)
# 02:00 snapshot = events before 02:00 + open orders as they were + inbound ETA as of then
if os.path.exists(SNAPSHOT_DB): os.remove(SNAPSHOT_DB)
c = duckdb.connect(SNAPSHOT_DB)
c.execute("CREATE TABLE inventory(sku VARCHAR, dc VARCHAR, on_hand INT, as_of TIMESTAMP)")
inv = {}
for ts,s,d,q,r in events:
    if ts < T0: inv[(s,d)] = inv.get((s,d),0)+q
for (s,d),q in sorted(inv.items()): c.execute("INSERT INTO inventory VALUES (?,?,?,?)", [s,d,q,T0])
c.execute("CREATE TABLE inbound(shipment_id VARCHAR, sku VARCHAR, qty INT, dc VARCHAR, eta TIMESTAMP, status VARCHAR, as_of TIMESTAMP)")
c.execute("INSERT INTO inbound VALUES (?,?,?,?,?,?,?)", [SHIPMENT,"TRL-45",500,"RNO",OLD_ETA,"IN_TRANSIT",T0])
c.execute("CREATE TABLE orders(order_id VARCHAR, customer VARCHAR, tier VARCHAR, sku VARCHAR, qty INT, dc VARCHAR, ship_method VARCHAR, promise_date DATE, allocated_shipment_id VARCHAR)")
for o in orders: c.execute("INSERT INTO orders VALUES (?,?,?,?,?,?,?,?,?)", [o[k] for k in ["order_id","customer","tier","sku","qty","dc","ship_method","promise_date","allocated_shipment_id"]])
print("snapshot inventory:", c.execute("SELECT * FROM inventory WHERE sku='TRL-45'").fetchall())
print("open TRL-45 units:", sum(o["qty"] for o in orders), "orders:", len(orders))
for o in orders: print(o["order_id"], o["tier"], o["qty"], o["ship_method"], o["promise_date"])
