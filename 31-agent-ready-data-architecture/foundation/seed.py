#!/usr/bin/env python3
"""Seed Quillfield Medical Supply's two separate sources (fictional data, seed 31).

Source 1  Finance ledger   -> data/finance.duckdb   (owned by Finance Controllership)
Source 2  Order management -> data/oms.sqlite       (owned by Sales Operations, served by foundation/oms_api.py)
"""
import os, random, sqlite3, datetime as dt
import duckdb

HERE = os.path.dirname(os.path.abspath(__file__)); DATA = os.path.join(HERE, "..", "data")
os.makedirs(DATA, exist_ok=True)
rnd = random.Random(31)
D = dt.date

NAMES_E = ["Harbor Point Clinic", "Elmstead Family Health", "Bayside Imaging Lab", "Northgate Pediatrics", "Cobble Hill Dental Group",
           "Riverside Urgent Care", "Marlowe Cardiology", "Brookfield Women's Health", "Ashby Dialysis Center", "Kingsley Orthopedics",
           "Westport Sleep Lab", "Linden Physiotherapy", "Saltmeadow Hospital", "Corbin Eye Institute", "Tallow Creek Clinic",
           "Fairhaven Oncology", "Pemberton Labs", "Greywater Rehab", "Orchard Lane Clinic", "Hollis Surgical Center", "Mercer Valley Hospital", "Dunmore Allergy"]
NAMES_W = ["St. Aurelia Health", "Copper Canyon Clinic", "Sierra Vista Labs", "Pinecrest Pediatrics", "Redwood Imaging", "Juniper Family Medicine",
           "Mesa Verde Hospital", "Coastline Urgent Care", "Alder Grove Dental", "Sunridge Cardiology", "Tamarack Dialysis", "Cascade Orthopedics",
           "Larkspur Sleep Center", "Willow Bend Clinic", "Granite Peak Oncology", "Driftwood Labs", "Highmark Rehab", "Bluebonnet Clinic",
           "Ironwood Surgical", "Seabright Hospital", "Canyon Rim Allergy", "Palisade Eye Care"]
FIRST = ["Ana", "Ben", "Chloe", "Dev", "Elena", "Farid", "Grace", "Hugo", "Isla", "Jonah", "Keiko", "Luis", "Maya", "Nate", "Omar", "Priya", "Quinn", "Rosa", "Sam", "Tara"]
LAST = ["Reyes", "Okafor", "Lindqvist", "Patel", "Moreau", "Nakamura", "Brennan", "Haddad", "Kowalski", "Santos", "Fischer", "Abbott"]
AMS = {"East": ["Jordan Vale", "Imani Brooks"], "West": ["Rafael Ortiz", "Mei Tanaka"]}

customers = []
for i, n in enumerate(NAMES_E + NAMES_W):
    region = "East" if n in NAMES_E else "West"
    seg = "Hospital" if "Hospital" in n or n == "St. Aurelia Health" else ("Lab" if "Lab" in n or "Imaging" in n else "Clinic")
    cid = f"C-{1001 + i}"
    if n == "St. Aurelia Health": cid = "C-1007"
    customers.append(dict(customer_id=cid, name=n, region=region, segment=seg, account_manager=rnd.choice(AMS[region]),
                          contact_name=f"{rnd.choice(FIRST)} {rnd.choice(LAST)}", contact_phone=f"555-01{rnd.randint(10, 99)}",
                          is_intercompany=False))
# fix id collision for St. Aurelia (C-1007 was also assigned to an East customer by index)
seen = set()
for c in customers:
    if c["customer_id"] in seen or (c["customer_id"] == "C-1007" and c["name"] != "St. Aurelia Health"):
        c["customer_id"] = f"C-{1101 + len(seen)}"
    seen.add(c["customer_id"])
customers.append(dict(customer_id="C-9000", name="Quillfield Internal Logistics", region="East", segment="Internal", account_manager="n/a",
                      contact_name="Ops Desk", contact_phone="555-0100", is_intercompany=True))
by_id = {c["customer_id"]: c for c in customers}

orders, invoices, memos = [], [], []
start, end = D(2026, 6, 10), D(2026, 9, 30)
oid = 50000
day = start
while day <= end:
    for _ in range(rnd.randint(7, 11)):
        c = rnd.choice(customers)
        big = c["name"] == "St. Aurelia Health"
        if c["is_intercompany"] and rnd.random() > 0.35: continue
        amt = round(rnd.uniform(4200, 9800) if big else rnd.uniform(700, 4200), 2)
        status = "cancelled" if rnd.random() < 0.05 else "booked"
        oid += 1
        freight = round(amt * rnd.uniform(0.03, 0.06), 2)
        ship = day + dt.timedelta(days=rnd.randint(1, 3)); deliv = ship + dt.timedelta(days=rnd.randint(1, 6))
        if status != "cancelled":
            status = "delivered" if deliv <= D(2026, 10, 5) else "shipped"
            if ship > D(2026, 10, 5): status = "booked"
        orders.append(dict(order_id=f"SO-{oid}", customer_id=c["customer_id"], order_date=day, status=status,
                           order_total=round(amt + freight, 2), region=c["region"]))
        if status in ("delivered", "shipped"):
            tax = round(amt * rnd.choice([0.05, 0.07, 0.0825, 0.13]), 2)
            inv_status = "void" if rnd.random() < 0.02 else "posted"
            dd = deliv if status == "delivered" else None
            invoices.append(dict(invoice_id=f"INV-{oid - 40000}", order_id=f"SO-{oid}", customer_id=c["customer_id"], invoice_date=ship,
                                 delivered_date=dd, product_amount=amt, freight_amount=freight, tax_amount=tax,
                                 revenue=round(amt + freight + tax, 2), status=inv_status, is_intercompany=c["is_intercompany"]))
            if inv_status == "posted" and rnd.random() < 0.07:
                memos.append(dict(memo_id=f"CM-{len(memos) + 7001}", invoice_id=invoices[-1]["invoice_id"], customer_id=c["customer_id"],
                                  memo_date=ship + dt.timedelta(days=rnd.randint(5, 20)), amount=round(amt * rnd.uniform(0.1, 0.4), 2),
                                  reason=rnd.choice(["damaged in transit", "pricing correction", "returned items"])))
    day += dt.timedelta(days=1)
# a known data-quality wrinkle: two delivered orders whose delivery confirmation has not reached the ledger yet
k = 0
for inv in invoices:
    if inv["delivered_date"] and inv["delivered_date"].month == 9 and inv["customer_id"] != "C-1007" and k < 2:
        inv["delivered_date"] = None; k += 1

terms = [dict(customer_id=c["customer_id"], credit_limit=(250000 if c["name"] == "St. Aurelia Health" else rnd.choice([25000, 40000, 60000, 80000])),
              contract_margin_pct=round(rnd.uniform(18, 34), 1), payment_terms=("Net 45" if c["name"] == "St. Aurelia Health" else rnd.choice(["Net 30", "Net 45"])))
         for c in customers]

# ---------------- Source 1: Finance ledger (DuckDB)
fp = os.path.join(DATA, "finance.duckdb")
if os.path.exists(fp): os.remove(fp)
con = duckdb.connect(fp)
con.execute("CREATE SCHEMA ledger")
con.execute("""CREATE TABLE ledger.invoices(invoice_id VARCHAR PRIMARY KEY, order_id VARCHAR, customer_id VARCHAR, invoice_date DATE, delivered_date DATE,
  product_amount DECIMAL(12,2), freight_amount DECIMAL(12,2), tax_amount DECIMAL(12,2), revenue DECIMAL(12,2), status VARCHAR, is_intercompany BOOLEAN)""")
con.executemany("INSERT INTO ledger.invoices VALUES (?,?,?,?,?,?,?,?,?,?,?)", [tuple(i.values()) for i in invoices])
con.execute("CREATE TABLE ledger.credit_memos(memo_id VARCHAR PRIMARY KEY, invoice_id VARCHAR, customer_id VARCHAR, memo_date DATE, amount DECIMAL(12,2), reason VARCHAR)")
con.executemany("INSERT INTO ledger.credit_memos VALUES (?,?,?,?,?,?)", [tuple(m.values()) for m in memos])
con.execute("CREATE TABLE ledger.customer_terms(customer_id VARCHAR PRIMARY KEY, credit_limit DECIMAL(12,2), contract_margin_pct DECIMAL(5,1), payment_terms VARCHAR)")
con.executemany("INSERT INTO ledger.customer_terms VALUES (?,?,?,?)", [tuple(t.values()) for t in terms])
con.execute("""CREATE VIEW ledger.invoice_net AS SELECT i.*, COALESCE(m.credited, 0)::DECIMAL(12,2) AS credited_amount
  FROM ledger.invoices i LEFT JOIN (SELECT invoice_id, SUM(amount) credited FROM ledger.credit_memos GROUP BY 1) m USING (invoice_id)""")
con.execute("CREATE TABLE ledger.load_audit(table_name VARCHAR, loaded_at TIMESTAMP, row_count INTEGER)")
for t, n in [("invoices", len(invoices)), ("credit_memos", len(memos)), ("customer_terms", len(terms))]:
    con.execute("INSERT INTO ledger.load_audit VALUES (?, TIMESTAMP '2026-10-06 02:10:00', ?)", [t, n])
con.close()

# ---------------- Source 2: Order management system (SQLite behind a REST API)
op = os.path.join(DATA, "oms.sqlite")
if os.path.exists(op): os.remove(op)
s = sqlite3.connect(op)
s.execute("CREATE TABLE customers(customer_id TEXT PRIMARY KEY, name TEXT, region TEXT, segment TEXT, account_manager TEXT, contact_name TEXT, contact_phone TEXT, is_intercompany INTEGER)")
s.executemany("INSERT INTO customers VALUES (?,?,?,?,?,?,?,?)", [(c["customer_id"], c["name"], c["region"], c["segment"], c["account_manager"], c["contact_name"], c["contact_phone"], int(c["is_intercompany"])) for c in customers])
s.execute("CREATE TABLE orders(order_id TEXT PRIMARY KEY, customer_id TEXT, order_date TEXT, status TEXT, order_total REAL, region TEXT)")
s.executemany("INSERT INTO orders VALUES (?,?,?,?,?,?)", [(o["order_id"], o["customer_id"], o["order_date"].isoformat(), o["status"], o["order_total"], o["region"]) for o in orders])
s.execute("CREATE TABLE sync_status(source TEXT, last_event_at TEXT)")
s.execute("INSERT INTO sync_status VALUES ('oms', '2026-10-06T08:58:00')")
s.commit(); s.close()
print(f"customers {len(customers)}  orders {len(orders)}  invoices {len(invoices)}  credit memos {len(memos)}")
