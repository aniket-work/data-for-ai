"""Build the fictional Tidewind Renewables warehouse (DuckDB, synthetic data only).

Three kinds of enterprise systems live in one local file, each in its own schema:
  ref.*        reference data      (sites, assets)
  telemetry.*  data platform       (daily generation per asset)
  ops.*        business app: CMMS  (incidents, work orders)
  crm.*        business app: CRM   (power purchase customers, with PII contact columns)
  hr.*         business app: HR    (field technicians, with PII columns)
"""
import random, datetime as dt, pathlib, duckdb

random.seed(28)
HERE = pathlib.Path(__file__).resolve().parent
DB = HERE / "tidewind.duckdb"
START, END = dt.date(2026, 8, 1), dt.date(2026, 10, 31)

SITES = [  # site_id, name, region, technology, capacity_mw, is_test
    ("S01", "Gannet Ridge Wind", "Coastal", "wind", 96.0, False),
    ("S02", "Saltmarsh Wind", "Coastal", "wind", 72.0, False),
    ("S03", "Prairie Crown Wind", "Prairie", "wind", 120.0, False),
    ("S04", "Bluestem Solar", "Prairie", "solar", 60.0, False),
    ("S05", "Copper Mesa Solar", "Desert", "solar", 110.0, False),
    ("S06", "Dry Lake Storage", "Desert", "battery", 40.0, False),
    ("S07", "Cedar Notch Wind", "North", "wind", 84.0, False),
    ("S08", "Commissioning Lab", "North", "solar", 2.0, True),   # test site: guardrail excludes it
]
ASSET_KIND = {"wind": ("turbine", "TW-4.2", 4.2), "solar": ("inverter", "SV-2500", 2.5), "battery": ("battery rack", "BR-10", 10.0)}
FIRST = ["Maya", "Liam", "Noor", "Owen", "Priya", "Mateo", "Aiko", "Jonah", "Elena", "Kofi", "Sofia", "Ravi", "Hana", "Theo"]
LAST = ["Okafor", "Brennan", "Haddad", "Lindqvist", "Ramos", "Tanaka", "Moreau", "Kowalski", "Mensah", "Varga", "Duarte", "Iqbal", "Nakamura", "Fitzroy"]
CUSTOMERS = [  # customer_id, name, tier, region, min_availability_pct
    ("C01", "Harbourline Rail", "Strategic", "Coastal", 96.0),
    ("C02", "Northgate Data Centers", "Strategic", "North", 98.5),
    ("C03", "Prairie Grain Co-op", "Standard", "Prairie", 93.0),
    ("C04", "Mesa Copper Works", "Strategic", "Desert", 95.0),
    ("C05", "Saltmarsh Water Authority", "Standard", "Coastal", 92.0),
    ("C06", "Bluestem Schools District", "Standard", "Prairie", 90.0),
]

def build():
    if DB.exists(): DB.unlink()
    con = duckdb.connect(str(DB))
    for s in ["ref", "telemetry", "ops", "crm", "hr"]: con.execute(f"CREATE SCHEMA {s}")
    con.execute("CREATE TABLE ref.sites(site_id VARCHAR PRIMARY KEY, site_name VARCHAR, region VARCHAR, technology VARCHAR, capacity_mw DOUBLE, is_test BOOLEAN)")
    con.executemany("INSERT INTO ref.sites VALUES (?,?,?,?,?,?)", SITES)

    assets = []
    for sid, _, region, tech, cap, test in SITES:
        kind, model, unit = ASSET_KIND[tech]
        for i in range(max(1, int(cap / unit))):
            status = "decommissioned" if (not test and random.random() < 0.03) else "active"
            assets.append((f"{sid}-{kind[0].upper()}{i+1:02d}", sid, kind, model, unit, status))
    con.execute("CREATE TABLE ref.assets(asset_id VARCHAR PRIMARY KEY, site_id VARCHAR, asset_type VARCHAR, model VARCHAR, rated_mw DOUBLE, status VARCHAR)")
    con.executemany("INSERT INTO ref.assets VALUES (?,?,?,?,?,?)", assets)

    # incidents first, so generation can reflect the downtime they cause
    techs = [(f"T{i+1:02d}", f"{FIRST[i]} {LAST[i]}", f"+1-555-01{i+10:02d}", ["Coastal", "Prairie", "Desert", "North"][i % 4]) for i in range(14)]
    con.execute("CREATE TABLE hr.technicians(technician_id VARCHAR PRIMARY KEY, full_name VARCHAR, mobile_phone VARCHAR, home_region VARCHAR)")
    con.executemany("INSERT INTO hr.technicians VALUES (?,?,?,?)", techs)
    region_of = {s[0]: s[2] for s in SITES}
    cats = {"turbine": ["gearbox vibration", "pitch system fault", "yaw misalignment", "blade icing", "converter trip"],
            "inverter": ["inverter overtemperature", "string ground fault", "tracker motor stall", "IGBT failure"],
            "battery rack": ["cell imbalance", "HVAC failure", "BMS communication loss"]}
    incidents, wos, down = [], [], {}
    live = [a for a in assets if a[5] == "active"]
    for n in range(1, 73):
        a = random.choice(live)
        opened = dt.datetime.combine(START + dt.timedelta(days=random.randint(0, (END - START).days)), dt.time(random.randint(0, 23), random.choice([0, 15, 30, 45])))
        sev = random.choices(["P1", "P2", "P3"], [0.18, 0.37, 0.45])[0]
        hours = {"P1": random.uniform(30, 140), "P2": random.uniform(8, 48), "P3": random.uniform(2, 16)}[sev]
        closed = opened + dt.timedelta(hours=hours)
        status = "closed"
        if closed.date() > END or (opened.date() > dt.date(2026, 10, 24) and random.random() < 0.6):
            closed, status = None, "open"
        end_dt = closed or dt.datetime.combine(END, dt.time(23, 59))
        lost = round(a[4] * ((end_dt - opened).total_seconds() / 3600) * random.uniform(0.25, 0.45), 1)
        iid = f"INC-{2600 + n}"
        cat = random.choice(cats[a[2]])
        incidents.append((iid, a[0], opened, closed, sev, status, cat, lost, f"{cat.capitalize()} on {a[0]}"))
        d = opened.date()
        while d <= end_dt.date():
            down[(a[0], d)] = down.get((a[0], d), 0) + min(24.0, (min(end_dt, dt.datetime.combine(d, dt.time(23, 59))) - max(opened, dt.datetime.combine(d, dt.time(0)))).total_seconds() / 3600)
            d += dt.timedelta(days=1)
        reg = region_of[a[1]]
        tech = random.choice([t for t in techs if t[3] == reg])
        wos.append((f"WO-{8800 + n}", iid, tech[0], "in progress" if status == "open" else "completed", round(random.uniform(900, 4200) * {"P1": 6, "P2": 2.2, "P3": 1}[sev], 2)))
    con.execute("CREATE TABLE ops.incidents(incident_id VARCHAR PRIMARY KEY, asset_id VARCHAR, opened_at TIMESTAMP, closed_at TIMESTAMP, severity VARCHAR, status VARCHAR, category VARCHAR, lost_mwh DOUBLE, summary VARCHAR)")
    con.executemany("INSERT INTO ops.incidents VALUES (?,?,?,?,?,?,?,?,?)", incidents)
    con.execute("CREATE TABLE ops.work_orders(work_order_id VARCHAR PRIMARY KEY, incident_id VARCHAR, technician_id VARCHAR, status VARCHAR, cost_usd DOUBLE)")
    con.executemany("INSERT INTO ops.work_orders VALUES (?,?,?,?,?)", wos)

    cf = {"wind": 0.36, "solar": 0.24, "battery": 0.10}
    tech_of = {s[0]: s[3] for s in SITES}
    gen = []
    d = START
    while d <= END:
        for a in assets:
            if a[5] != "active": continue
            t = tech_of[a[1]]
            season = 1.0 + (0.12 if t == "wind" else -0.10) * (d.month - 8) / 2
            exp = a[4] * 24 * cf[t] * season * random.uniform(0.85, 1.15)
            dn = down.get((a[0], d), 0.0)
            if random.random() < 0.02: dn = min(24, dn + random.uniform(1, 6))   # small unlogged curtailments
            avail = round(24 - dn, 2)
            act = exp * (avail / 24) * random.uniform(0.93, 1.0)
            gen.append((d, a[0], round(exp, 3), round(act, 3), avail))
        d += dt.timedelta(days=1)
    con.execute("CREATE TABLE telemetry.generation_daily(day DATE, asset_id VARCHAR, expected_mwh DOUBLE, actual_mwh DOUBLE, available_hours DOUBLE)")
    con.executemany("INSERT INTO telemetry.generation_daily VALUES (?,?,?,?,?)", gen)

    cust = []
    for i, (cid, name, tier, reg, mina) in enumerate(CUSTOMERS):
        cust.append((cid, name, tier, reg, mina, f"{FIRST[13 - i]} {LAST[i * 2 % 14]}", f"+1-555-02{i+10:02d}"))
    con.execute("CREATE TABLE crm.offtakers(customer_id VARCHAR PRIMARY KEY, customer_name VARCHAR, tier VARCHAR, region VARCHAR, min_availability_pct DOUBLE, contact_name VARCHAR, contact_phone VARCHAR)")
    con.executemany("INSERT INTO crm.offtakers VALUES (?,?,?,?,?,?,?)", cust)
    con.close()
    print(f"built {DB.name}: {len(SITES)} sites, {len(assets)} assets, {len(gen)} generation rows, {len(incidents)} incidents, {len(techs)} technicians, {len(cust)} customers")

if __name__ == "__main__":
    build()
