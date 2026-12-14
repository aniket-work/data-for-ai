"""Builds data/kettlewick.db: a fictional online tea shop (Kettlewick Tea Co.) with retail and wholesale orders.
Everything is synthetic. The database state matches the 08:00 morning snapshot on 2026-12-14 (docs/morning_report.md)."""
import sqlite3, random, os, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__)); DB = os.path.join(HERE, "kettlewick.db")
R = random.Random(47)
TEAS = [("T01", "Sencha Morning", "green", 78), ("T02", "Assam Breakfast", "black", 54), ("T03", "Earl Grey Cream", "black", 62),
        ("T04", "Darjeeling First Flush", "black", 88), ("T05", "Jasmine Pearl", "green", 110), ("T06", "Tieguanyin Oolong", "oolong", 96),
        ("T07", "Smoky Lapsang", "black", 58), ("T08", "Rooibos Vanilla", "herbal", 46), ("T09", "Chamomile Calm", "herbal", 42), ("T10", "Genmaicha", "green", 50)]
POP = [9, 8, 8, 3, 3, 3, 2, 4, 3, 2]
CAFES = ["Lark & Pine Cafe", "Harbor Bean Roasters", "Copper Spoon Bakery", "Northgate Books & Brew", "Willow Street Deli", "Bluehill Hotel Lounge"]
CITIES = ["Toronto", "Ottawa", "Montreal", "Kingston", "Hamilton", "Halifax", "Calgary", "Vancouver"]
def tier(kg): return 0.20 if kg >= 50 else 0.15 if kg >= 20 else 0.10 if kg >= 5 else 0.0
def build():
    if os.path.exists(DB): os.remove(DB)
    c = sqlite3.connect(DB); x = c.execute
    x("create table products(sku text primary key, name text, category text, price_per_kg real)")
    x("create table customers(customer_id text primary key, name text, segment text, city text)")
    x("create table orders(order_id integer primary key, order_ts text, customer_id text, channel text, status text)")
    x("create table order_lines(order_id integer, sku text, qty_kg real, unit_price real, discount real)")
    x("create table refunds(order_id integer, refund_date text, amount real)")
    x("create table inventory(sku text primary key, on_hand_kg real, updated_ts text)")
    x("create table subscriptions(sub_id integer primary key, customer_id text, plan text, status text, start_date text)")
    c.executemany("insert into products values(?,?,?,?)", TEAS)
    custs = [(f"W{i+1:02d}", n, "wholesale", R.choice(CITIES[:5])) for i, n in enumerate(CAFES)]
    custs += [(f"R{i+1:04d}", f"Retail customer {i+1:04d}", "retail", R.choice(CITIES)) for i in range(420)]
    c.executemany("insert into customers values(?,?,?,?)", custs)
    retail = [k for k, _, s, _ in custs if s == "retail"]
    oid = 1000; day = dt.date(2026, 9, 1); end = dt.date(2026, 12, 13)
    while day <= end:
        n = R.randint(6, 11) + (4 if day.month == 11 and day.day >= 24 else 0)
        for _ in range(n):
            oid += 1; who = R.choice(retail); ts = f"{day} {R.randint(7, 22):02d}:{R.randint(0, 59):02d}"
            x("insert into orders values(?,?,?,?,?)", (oid, ts, who, "web", "shipped"))
            for sku in set(R.choices([t[0] for t in TEAS], POP, k=R.choice([1, 1, 2, 3]))):
                p = dict((t[0], t[3]) for t in TEAS)[sku]; kg = R.choice([0.1, 0.1, 0.25, 0.25, 0.5, 1.0])
                disc = round(kg * p * 0.1, 2) if R.random() < 0.15 else 0.0
                x("insert into order_lines values(?,?,?,?,?)", (oid, sku, kg, p, disc))
            if R.random() < 0.03: x("insert into refunds values(?,?,?)", (oid, str(day + dt.timedelta(days=R.randint(3, 12))), round(R.uniform(8, 40), 2)))
        if day.weekday() in (1, 3):
            for cafe in R.sample([k for k, _, s, _ in custs if s == "wholesale"], 2):
                oid += 1; x("insert into orders values(?,?,?,?,?)", (oid, f"{day} 10:{R.randint(0, 59):02d}", cafe, "wholesale", "shipped"))
                for sku in R.sample(["T01", "T02", "T03", "T08", "T09"], 2):
                    p = dict((t[0], t[3]) for t in TEAS)[sku]; kg = R.choice([5, 8, 10, 12, 20, 25])
                    x("insert into order_lines values(?,?,?,?,?)", (oid, sku, kg, p, round(kg * p * tier(kg), 2)))
        day += dt.timedelta(days=1)
    # refunds dated in the future of the window are trimmed to the window
    x("delete from refunds where refund_date > '2026-12-13'")
    # the last two days: some orders are still pending
    x("update orders set status='pending' where order_ts >= '2026-12-12 12:00' and order_id % 3 = 0")
    # this morning (2026-12-14, before 08:00): four early orders, all pending
    for k, (sku, kg) in enumerate([("T01", 0.5), ("T03", 0.25), ("T08", 0.25), ("T02", 1.0)]):
        oid += 1; x("insert into orders values(?,?,?,?,?)", (oid, f"2026-12-14 0{6 + k // 2}:{10 + 11 * k:02d}", R.choice(retail), "web", "pending"))
        p = dict((t[0], t[3]) for t in TEAS)[sku]; x("insert into order_lines values(?,?,?,?,?)", (oid, sku, kg, p, 0.0))
    stock = {"T01": 38.5, "T02": 61.0, "T03": 44.0, "T04": 12.0, "T05": 9.5, "T06": 15.0, "T07": 22.0, "T08": 30.0, "T09": 26.5, "T10": 18.0}
    c.executemany("insert into inventory values(?,?,?)", [(k, v, "2026-12-14 08:00") for k, v in stock.items()])
    sid = 0
    for who in R.sample(retail, 300):
        sid += 1; st = R.choices(["active", "paused", "cancelled"], [70, 10, 20])[0]
        x("insert into subscriptions values(?,?,?,?,?)", (sid, who, R.choice(["monthly 100 g", "monthly 250 g", "quarterly 500 g"]), st, str(dt.date(2025, 6, 1) + dt.timedelta(days=R.randint(0, 520)))))
    c.commit(); return c
if __name__ == "__main__":
    c = build()
    for t in ["products", "customers", "orders", "order_lines", "refunds", "inventory", "subscriptions"]:
        print(f"{t:14s}", c.execute(f"select count(*) from {t}").fetchone()[0])
