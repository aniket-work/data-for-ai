"""Builds data/brindlewood.db: a synthetic SQLite supply chain database for the fictional
Brindlewood Kitchen Supply (a kitchenware distributor with three distribution centers), Sep-Nov 2026, seed 39.

Every company, supplier, person and email here is made up. Run:  python data/generate.py
"""
import random, sqlite3, pathlib, datetime as dt

ROOT = pathlib.Path(__file__).resolve().parent
DB = ROOT / "brindlewood.db"
rng = random.Random(39)
START, END = dt.date(2026, 9, 1), dt.date(2026, 11, 30)          # data runs through Nov 30; "today" is Dec 1 2026
TODAY = dt.date(2026, 12, 1)

DCS = [(1, "DAL", "Dallas", "TX"), (2, "ATL", "Atlanta", "GA"), (3, "SAC", "Sacramento", "CA")]
# supplier_id, name, country, promised lead days, contact name, contact email, base on-time probability
SUPPLIERS = [
    (1, "Harrowgate Castings", "India", 42, "Meera Kulkarni", "meera.k@harrowgate-castings.example", 0.86),
    (2, "Linden Glassworks", "Czechia", 35, "Tomas Brezina", "t.brezina@lindenglass.example", 0.93),
    (3, "Pacific Rim Ceramics", "Vietnam", 38, "Lan Pham", "lan.pham@pacrimceramics.example", 0.90),
    (4, "Corbel Steelware", "China", 40, "Wei Zhang", "wzhang@corbelsteel.example", 0.91),
    (5, "Marrowfield Textiles", "Portugal", 30, "Ines Rocha", "ines@marrowfield.example", 0.94),
    (6, "Oakvale Woodcraft", "USA", 14, "Dale Hutchins", "dale@oakvalewood.example", 0.96),
    (7, "Sunda Bamboo", "Indonesia", 45, "Putu Ardana", "putu@sundabamboo.example", 0.89),
    (8, "Tessaro Cutlery", "Italy", 28, "Giulia Ferri", "g.ferri@tessaro.example", 0.95),
]
# sku_code, name, category, supplier_id, unit_cost, base daily demand at a DC
SKUS = [
    ("CI-26", "Cast iron skillet 26 cm", "cookware", 1, 18.40, 9.0), ("CI-30", "Cast iron skillet 30 cm", "cookware", 1, 22.10, 6.0),
    ("CI-DO5", "Enameled Dutch oven 5 qt", "cookware", 1, 31.50, 5.0), ("CI-GR", "Cast iron grill pan", "cookware", 1, 19.80, 3.0),
    ("GL-WN4", "Wine glasses, set of 4", "glassware", 2, 11.20, 7.0), ("GL-TM6", "Tumblers, set of 6", "glassware", 2, 8.90, 8.0),
    ("GL-CR1", "Glass carafe 1 L", "glassware", 2, 6.70, 4.0), ("GL-ST", "Glass storage set", "storage", 2, 12.30, 5.0),
    ("CE-BW8", "Stoneware bowls, set of 8", "dinnerware", 3, 14.60, 6.0), ("CE-PL8", "Dinner plates, set of 8", "dinnerware", 3, 16.90, 6.0),
    ("CE-MG4", "Mugs, set of 4", "dinnerware", 3, 7.40, 9.0), ("CE-BK", "Ceramic baking dish", "bakeware", 3, 9.80, 4.0),
    ("ST-SP3", "Stainless saucepan set", "cookware", 4, 27.30, 5.0), ("ST-SK12", "Stainless stockpot 12 qt", "cookware", 4, 21.00, 3.0),
    ("ST-SH", "Baking sheet pans, pair", "bakeware", 4, 8.20, 8.0), ("ST-MB5", "Mixing bowls, set of 5", "utensils", 4, 10.40, 6.0),
    ("TX-TW6", "Kitchen towels, pack of 6", "linens", 5, 4.10, 12.0), ("TX-AP", "Canvas apron", "linens", 5, 5.60, 4.0),
    ("TX-OM", "Oven mitts, pair", "linens", 5, 3.90, 7.0), ("WD-CB", "Maple cutting board", "utensils", 6, 13.70, 6.0),
    ("WD-SP5", "Wooden spoons, set of 5", "utensils", 6, 4.80, 9.0), ("WD-RL", "Rolling pin", "bakeware", 6, 6.30, 3.0),
    ("BB-ST", "Bamboo steamer basket", "cookware", 7, 7.90, 4.0), ("BB-UT", "Bamboo utensil set", "utensils", 7, 5.20, 6.0),
    ("BB-BX", "Bamboo bread box", "storage", 7, 15.10, 2.0), ("CT-CH8", "Chef's knife 20 cm", "cutlery", 8, 24.60, 5.0),
    ("CT-BL", "Knife block set", "cutlery", 8, 48.00, 2.0), ("CT-ST24", "Flatware set, 24 pieces", "cutlery", 8, 29.40, 4.0),
]
DC_FACTOR = {1: 1.25, 2: 1.0, 3: 0.8}
CARRIERS = ["Bluewake Ocean", "Meridian Line", "Northstar Freight", "Coastal Drayage"]


def poisson(lam):
    # Knuth; fine for small lambdas
    L, k, p = pow(2.718281828, -lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= L: return k
        k += 1


def main():
    DB.unlink(missing_ok=True)
    con = sqlite3.connect(DB); c = con.cursor()
    c.executescript("""
    CREATE TABLE distribution_centers (dc_id INTEGER PRIMARY KEY, code TEXT, city TEXT, state TEXT);
    CREATE TABLE suppliers (supplier_id INTEGER PRIMARY KEY, name TEXT, country TEXT, promised_lead_days INTEGER,
        contact_name TEXT, contact_email TEXT);
    CREATE TABLE skus (sku_id INTEGER PRIMARY KEY, sku_code TEXT UNIQUE, name TEXT, category TEXT,
        supplier_id INTEGER REFERENCES suppliers(supplier_id), unit_cost REAL);
    CREATE TABLE inventory (sku_id INTEGER REFERENCES skus(sku_id), dc_id INTEGER REFERENCES distribution_centers(dc_id),
        on_hand INTEGER, safety_stock INTEGER, as_of DATE, PRIMARY KEY (sku_id, dc_id));
    CREATE TABLE order_lines (line_id INTEGER PRIMARY KEY, order_id TEXT, order_date DATE,
        dc_id INTEGER REFERENCES distribution_centers(dc_id), sku_id INTEGER REFERENCES skus(sku_id),
        qty_ordered INTEGER, qty_shipped INTEGER);
    CREATE TABLE purchase_orders (po_id TEXT PRIMARY KEY, sku_id INTEGER REFERENCES skus(sku_id),
        dc_id INTEGER REFERENCES distribution_centers(dc_id), supplier_id INTEGER REFERENCES suppliers(supplier_id),
        qty INTEGER, order_date DATE, promised_date DATE, status TEXT);
    CREATE TABLE shipments (shipment_id INTEGER PRIMARY KEY, po_id TEXT REFERENCES purchase_orders(po_id), carrier TEXT,
        shipped_date DATE, eta_date DATE, received_date DATE);
    """)
    c.executemany("INSERT INTO distribution_centers VALUES (?,?,?,?)", DCS)
    c.executemany("INSERT INTO suppliers VALUES (?,?,?,?,?,?)", [s[:6] for s in SUPPLIERS])
    c.executemany("INSERT INTO skus VALUES (?,?,?,?,?,?)", [(i + 1, *s[:5]) for i, s in enumerate(SKUS)])
    sup = {s[0]: s for s in SUPPLIERS}

    # customer demand (one order line per sku/dc/day with demand > 0, grouped into orders per dc/day)
    lines = []; lid = 0
    d = START
    while d <= END:
        for dc, *_ in DCS:
            oid = f"SO-{d:%m%d}-{dc}"
            for i, s in enumerate(SKUS):
                lam = s[5] * DC_FACTOR[dc] * (1.25 if d.weekday() < 5 else 0.5)
                if s[0].startswith("CI") and d >= dt.date(2026, 11, 1): lam *= 1.35        # holiday cast-iron demand
                q = poisson(lam)
                if q:
                    lid += 1
                    short = 1 if rng.random() < 0.03 else 0
                    lines.append((lid, oid, d.isoformat(), dc, i + 1, q, max(0, q - short)))
        d += dt.timedelta(days=1)
    c.executemany("INSERT INTO order_lines VALUES (?,?,?,?,?,?,?)", lines)

    # purchase orders + shipments: every sku/dc reordered every ~3 weeks
    pos, ships = [], []; n = 0
    for i, s in enumerate(SKUS):
        sid = s[3]; name, lead, p_on = sup[sid][1], sup[sid][3], sup[sid][6]
        for dc, *_ in DCS:
            od = dt.date(2026, 7, 10) + dt.timedelta(days=rng.randint(0, 6))
            while od <= dt.date(2026, 11, 28):
                n += 1; po = f"PO-{26000 + n}"
                qty = int(round(s[5] * DC_FACTOR[dc] * 21 / 10.0)) * 10
                promised = od + dt.timedelta(days=lead)
                late_p = 1 - p_on
                if sid == 1 and promised >= dt.date(2026, 10, 25): late_p = 0.62      # Harrowgate: port congestion in Nov
                slip = rng.randint(6, 19) if rng.random() < late_p else rng.randint(-3, 0)
                if sid == 1 and promised >= dt.date(2026, 10, 25) and slip > 0: slip += 6
                arrive = promised + dt.timedelta(days=slip)
                shipped = od + dt.timedelta(days=rng.randint(3, 6))
                received = arrive if arrive < TODAY else None
                eta = arrive + dt.timedelta(days=rng.choice([0, 0, 1])) if received is None else promised
                pos.append((po, i + 1, dc, sid, qty, od.isoformat(), promised.isoformat(), "received" if received else "open"))
                ships.append((n, po, rng.choice(CARRIERS), shipped.isoformat(), eta.isoformat(), received.isoformat() if received else None))
                od += dt.timedelta(days=rng.randint(18, 24))
    c.executemany("INSERT INTO purchase_orders VALUES (?,?,?,?,?,?,?,?)", pos)
    c.executemany("INSERT INTO shipments VALUES (?,?,?,?,?,?)", ships)

    # inventory snapshot at end of Nov 30
    inv = []
    for i, s in enumerate(SKUS):
        for dc, *_ in DCS:
            daily = s[5] * DC_FACTOR[dc] * (1.35 if s[0].startswith("CI") else 1.0) * 1.04
            days = rng.uniform(16, 48)
            if s[3] == 1 and dc == 1: days = {"CI-26": 4.2, "CI-30": 6.8, "CI-DO5": 8.9, "CI-GR": 22.0}[s[0]]
            if s[0] == "GL-TM6" and dc == 3: days = 9.1
            inv.append((i + 1, dc, int(daily * days), int(daily * 7), "2026-11-30"))
    c.executemany("INSERT INTO inventory VALUES (?,?,?,?,?)", inv)

    # certified demand view: the last 28 days of customer demand
    c.executescript("""
    CREATE VIEW demand_last_28d AS
      SELECT sku_id, dc_id, SUM(qty_ordered) AS units_28d, ROUND(SUM(qty_ordered) / 28.0, 2) AS avg_daily_units
      FROM order_lines WHERE order_date >= '2026-11-03' AND order_date <= '2026-11-30'
      GROUP BY sku_id, dc_id;
    CREATE VIEW stock_position AS
      SELECT k.sku_id, k.sku_code, k.name AS sku_name, k.supplier_id, dc.code AS dc_code, i.on_hand, i.safety_stock,
             d.avg_daily_units, ROUND(i.on_hand / d.avg_daily_units, 1) AS days_of_supply, i.as_of
      FROM inventory i JOIN skus k USING (sku_id) JOIN distribution_centers dc USING (dc_id)
      JOIN demand_last_28d d ON d.sku_id = i.sku_id AND d.dc_id = i.dc_id;
    CREATE VIEW supplier_deliveries AS
      SELECT po.po_id, s.name AS supplier_name, k.sku_code, dc.code AS dc_code, po.qty, po.order_date, po.promised_date,
             sh.eta_date, sh.received_date, po.status, sh.carrier,
             CAST(julianday(COALESCE(sh.received_date, sh.eta_date)) - julianday(po.promised_date) AS INTEGER) AS days_late,
             CASE WHEN sh.received_date IS NULL THEN NULL WHEN sh.received_date <= po.promised_date THEN 1 ELSE 0 END AS on_time
      FROM purchase_orders po JOIN shipments sh USING (po_id) JOIN suppliers s USING (supplier_id)
      JOIN skus k USING (sku_id) JOIN distribution_centers dc ON dc.dc_id = po.dc_id;
    """)
    con.commit()
    counts = {t: c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in
              ["distribution_centers", "suppliers", "skus", "inventory", "order_lines", "purchase_orders", "shipments"]}
    print("Brindlewood Kitchen Supply · synthetic, reproducible data · through 2026-11-30")
    for t, k in counts.items(): print(f"  {t:<22}{k:>7,} rows")
    for v in ["demand_last_28d", "stock_position", "supplier_deliveries"]:
        print(f"  view {v:<20}{c.execute(f'SELECT COUNT(*) FROM {v}').fetchone()[0]:>7,} rows  (certified)")
    print(f"Saved data/{DB.name}")


if __name__ == "__main__":
    main()
