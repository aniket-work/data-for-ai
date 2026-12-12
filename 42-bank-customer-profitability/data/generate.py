"""Builds larkhaven.db: synthetic, reproducible Larkhaven Bank data for Q3 2026 (fictional bank, fake people)."""
import random, sqlite3, pathlib
R = random.Random(42)
DB = pathlib.Path(__file__).with_name("larkhaven.db")
SEGMENTS = [("RET", "Retail", "individual"), ("PRV", "Private Banking", "individual"),
            ("SME", "Small Business", "business"), ("CMB", "Commercial", "business")]
PRODUCTS = [  # code, name, family, revenue stream, yearly rate / fee hint
 ("CHK", "Everyday Chequing", "deposit"), ("SAV", "High Interest Savings", "deposit"),
 ("MTG", "Residential Mortgage", "lending"), ("CRD", "Credit Card", "lending"),
 ("BLN", "Business Term Loan", "lending"), ("TRS", "Treasury and Cash Management", "service"),
 ("WLT", "Wealth Advisory", "service")]
FIRST = "Ava Liam Noah Mia Ethan Zoe Lucas Ella Owen Ivy Leo Maya Jack Nora Eli Ruby Finn Lila Theo Iris".split()
LAST = "Hartley Okafor Brennan Castillo Lindqvist Moreau Tanaka Whitlow Abara Fennimore Kowal Rasmussen Delacroix Pryor Sato".split()
BIZ = ["Northgate Timber", "Cobalt Harbour Foods", "Ridgeline Clinics", "Quayside Logistics", "Ember Valley Farms",
       "Pinecrest Dental", "Halden Machine Works", "Saltbrook Breweries", "Marlow Print House", "Tidewater Marine",
       "Copperfield Builders", "Aster Lane Bakery", "Granite Row Legal", "Brightwell Pharmacy", "Juniper Auto Repair",
       "Oakmere Hotels", "Silverpine Software", "Fairhaven Florists", "Kestrel Air Freight", "Thornfield Dairy"]
REGIONS = ["Atlantic", "Central", "Prairie", "Pacific", "North"]
PERIODS = ["2026-07", "2026-08", "2026-09"]

def main():
    if DB.exists(): DB.unlink()
    c = sqlite3.connect(DB)
    c.executescript("""
    CREATE TABLE segments(segment_code TEXT PRIMARY KEY, segment_name TEXT, customer_type TEXT);
    CREATE TABLE products(product_code TEXT PRIMARY KEY, product_name TEXT, product_family TEXT);
    CREATE TABLE customers(customer_id TEXT PRIMARY KEY, display_name TEXT, email TEXT, phone TEXT, segment_code TEXT, region TEXT,
                           is_pep INTEGER, is_restricted INTEGER, since_year INTEGER);
    CREATE TABLE accounts(account_id TEXT PRIMARY KEY, customer_id TEXT, product_code TEXT, opened_date TEXT, avg_balance REAL);
    CREATE TABLE revenue_lines(line_id INTEGER PRIMARY KEY, account_id TEXT, period TEXT, stream TEXT, amount REAL);
    CREATE TABLE cost_lines(line_id INTEGER PRIMARY KEY, account_id TEXT, period TEXT, component TEXT, amount REAL);
    """)
    c.executemany("INSERT INTO segments VALUES (?,?,?)", SEGMENTS)
    c.executemany("INSERT INTO products VALUES (?,?,?)", PRODUCTS)
    custs = []; n = 0
    plan = [("RET", 150), ("PRV", 24), ("SME", 14), ("CMB", 6)]
    bi = 0
    for seg, k in plan:
        for i in range(k):
            n += 1; cid = f"C-{1000+n}"
            if seg in ("SME", "CMB"):
                name = BIZ[bi]; bi += 1; email = None; phone = None
            else:
                fn, ln = R.choice(FIRST), R.choice(LAST); name = f"{fn} {ln}"
                email = f"{fn.lower()}.{ln.lower()}{n}@mail.invalid"; phone = f"555-01{n%100:02d}"
            region = "North" if (seg == "PRV" and i < 4) else R.choice(REGIONS[:4])
            custs.append((cid, name, email, phone, seg, region, 0, 0, R.randint(2004, 2025)))
    # governance flags (fixed so the demo is stable)
    flag = {"C-1153": (1, 1), "C-1160": (1, 0), "C-1189": (0, 1)}
    custs = [(c0, *rest[:5], *flag.get(c0, (rest[5], rest[6])), rest[7]) for c0, *rest in custs]
    c.executemany("INSERT INTO customers VALUES (?,?,?,?,?,?,?,?,?)", custs)
    mix = {"RET": ["CHK", "SAV", "CRD", "MTG"], "PRV": ["CHK", "SAV", "MTG", "WLT"], "SME": ["CHK", "BLN", "TRS", "CRD"], "CMB": ["CHK", "BLN", "TRS"]}
    scale = {"RET": 1.0, "PRV": 6.0, "SME": 9.0, "CMB": 40.0}
    acc_n = 0; rl = []; cl = []
    for cid, name, _, _, seg, region, pep, rst, _ in custs:
        prods = [p for p in mix[seg] if p == "CHK" or R.random() < 0.7] or ["CHK"]
        for p in prods:
            acc_n += 1; aid = f"A-{50000+acc_n}"
            base = {"CHK": 4000, "SAV": 15000, "CRD": 3000, "MTG": 260000, "BLN": 180000, "TRS": 0, "WLT": 0}[p]
            bal = round(base * scale[seg] * R.uniform(0.5, 1.5), 2)
            c.execute("INSERT INTO accounts VALUES (?,?,?,?,?)", (aid, cid, p, f"{R.randint(2010,2026)}-0{R.randint(1,6)}-15", bal))
            for per in PERIODS:
                m = bal / 12
                if p in ("MTG", "BLN", "CRD"):
                    ii = m * {"MTG": 0.055, "BLN": 0.075, "CRD": 0.19}[p] * R.uniform(0.95, 1.05)
                    fc = m * 0.038; prov = m * {"MTG": 0.002, "BLN": 0.009, "CRD": 0.045}[p] * R.uniform(0.5, 1.6)
                elif p in ("CHK", "SAV"):  # deposits earn the bank a spread: modelled as interest income on funds, small funding credit cost
                    ii = m * 0.042; fc = m * {"CHK": 0.004, "SAV": 0.031}[p]; prov = 0.0
                else:
                    ii = 0.0; fc = 0.0; prov = 0.0
                fee = {"CHK": 14, "SAV": 0, "CRD": 22, "MTG": 8, "BLN": 120, "TRS": 950, "WLT": 1400}[p] * scale[seg] ** 0.5 * R.uniform(0.7, 1.3)
                svc = {"CHK": 9, "SAV": 4, "CRD": 11, "MTG": 30, "BLN": 85, "TRS": 260, "WLT": 520}[p] * (scale[seg] ** 0.3) * R.uniform(0.8, 1.2)
                if seg == "RET" and p == "CHK" and R.random() < 0.15: svc += 45  # branch-heavy customers
                for stream, amt in (("interest_income", ii), ("fee_income", fee)):
                    if amt > 0: rl.append((aid, per, stream, round(amt, 2)))
                for comp, amt in (("funding_cost", fc), ("servicing_cost", svc), ("credit_provision", prov)):
                    if amt > 0: cl.append((aid, per, comp, round(amt, 2)))
    c.executemany("INSERT INTO revenue_lines(account_id,period,stream,amount) VALUES (?,?,?,?)", rl)
    c.executemany("INSERT INTO cost_lines(account_id,period,component,amount) VALUES (?,?,?,?)", cl)
    c.commit()
    for t in ("customers", "accounts", "revenue_lines", "cost_lines"):
        print(f"{t:14s}", c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])
    print("Larkhaven Bank, Q3 2026: synthetic, reproducible data written.")

if __name__ == "__main__":
    main()
