"""Generate Vespera Grid Mobility DuckDB warehouse (vespera_warehouse.duckdb)."""
from datetime import datetime, timedelta, timezone
import hashlib
import random
from pathlib import Path
import duckdb

BASE = Path(__file__).resolve().parent.parent
DB_PATH = BASE / "data" / "vespera_warehouse.duckdb"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

ANCHOR_UTC = datetime(2026, 12, 23, 6, 0, 0, tzinfo=timezone.utc)


def sha16(val: str) -> str:
    return "sha256:" + hashlib.sha256(val.encode("utf-8")).hexdigest()[:16]


def tok(prefix: str, val: str) -> str:
    return prefix + hashlib.sha256(val.encode("utf-8")).hexdigest()[:12]


def build_warehouse(db_path: Path = DB_PATH):
    if db_path.exists():
        db_path.unlink()
    rng = random.Random(20261286)
    con = duckdb.connect(str(db_path))

    # 1. dim_hub_01 (24 charging hubs)
    con.execute("""
        CREATE TABLE dim_hub_01 (
            h_id VARCHAR PRIMARY KEY,
            hub_nm VARCHAR,
            rg_cd VARCHAR,
            cap_kw DOUBLE,
            st_flg INTEGER,
            mgr_em VARCHAR,
            updated_utc TIMESTAMP
        )
    """)
    regions = ["NA-EAST", "NA-WEST", "EU-CENTRAL", "EU-NORTH"]
    cities = {
        "NA-EAST": ["Harbor Dock", "Midtown Depot", "Riverfront Bay", "Canal Yard", "Eastside Terminal", "Foundry Hub"],
        "NA-WEST": ["Pacific Pier", "Mission Yard", "Cascade Depot", "Bayview Hub", "Cedar Terminal", "Sunset Dock"],
        "EU-CENTRAL": ["Rhine Depot", "Danube Yard", "Alpen Hub", "Linden Terminal", "Elbe Dock", "Spree Bay"],
        "EU-NORTH": ["Fjord Pier", "Nordic Yard", "Baltic Depot", "Birch Hub", "Sound Terminal", "Aurora Dock"],
    }
    hub_rows = []
    idx = 1
    for rg in regions:
        for city in cities[rg]:
            hid = f"HUB-{idx:03d}"
            cap = round(rng.choice([120.0, 180.0, 240.0, 360.0, 480.0]), 1)
            st = 1 if idx % 11 != 0 else 2
            mgr = sha16(f"mgr.{hid.lower()}@example.invalid")
            upd = (ANCHOR_UTC - timedelta(hours=rng.randint(1, 12))).replace(tzinfo=None)
            hub_rows.append((hid, f"{city} {idx:02d}", rg, cap, st, mgr, upd))
            idx += 1
    con.executemany("INSERT INTO dim_hub_01 VALUES (?, ?, ?, ?, ?, ?, ?)", hub_rows)

    # 2. dim_flt_03 (45 fleet accounts)
    con.execute("""
        CREATE TABLE dim_flt_03 (
            fl_id VARCHAR PRIMARY KEY,
            org_nm VARCHAR,
            tier_cd VARCHAR,
            bill_ccy VARCHAR,
            tax_id VARCHAR,
            updated_utc TIMESTAMP
        )
    """)
    prefixes = ["Metro", "Velox", "Greenline", "Urban", "Swift", "Kestrel", "Boreal", "Cinder", "Stratos"]
    suffixes = ["Couriers", "Cargo", "Freight", "Parcel", "Express"]
    fleet_rows = []
    f_idx = 1
    for p in prefixes:
        for s in suffixes:
            fid = f"FLT-{f_idx:03d}"
            tier = rng.choices(["T1", "T2", "T3"], weights=[0.25, 0.40, 0.35])[0]
            ccy = rng.choice(["USD", "EUR"])
            tid = tok("tok_tax_", f"TAX-{fid}")
            upd = (ANCHOR_UTC - timedelta(hours=rng.randint(1, 18))).replace(tzinfo=None)
            fleet_rows.append((fid, f"{p} {s}", tier, ccy, tid, upd))
            f_idx += 1
    con.executemany("INSERT INTO dim_flt_03 VALUES (?, ?, ?, ?, ?, ?)", fleet_rows)

    # 3. fct_chg_02 (6,000 charging sessions)
    con.execute("""
        CREATE TABLE fct_chg_02 (
            s_id VARCHAR PRIMARY KEY,
            h_id VARCHAR,
            fl_id VARCHAR,
            drv_id VARCHAR,
            e_wh INTEGER,
            amt_c INTEGER,
            dur_s INTEGER,
            st_cd INTEGER,
            ts_utc TIMESTAMP,
            drv_em VARCHAR,
            drv_ph VARCHAR
        )
    """)
    hub_ids = [r[0] for r in hub_rows]
    fleet_ids = [r[0] for r in fleet_rows]
    driver_ids = [f"DRV-{i:04d}" for i in range(1, 321)]

    session_rows = []
    faulted_sessions = []
    for i in range(1, 6001):
        sid = f"SES-{i:06d}"
        hid = rng.choice(hub_ids)
        fid = rng.choice(fleet_ids)
        did = rng.choice(driver_ids)
        st = rng.choices([1, 2, 3, 4], weights=[0.78, 0.11, 0.07, 0.04])[0]
        if st == 1:
            e_wh = rng.randint(4500, 32000)      # 4.5 to 32.0 kWh in Watt-hours
            dur_s = rng.randint(900, 5400)       # 15 to 90 min in seconds
            # ~$0.28 - $0.42 per kWh -> cents
            rate_c_per_kwh = rng.uniform(28.0, 42.0)
            amt_c = int(round((e_wh / 1000.0) * rate_c_per_kwh))
        elif st == 2:
            e_wh = rng.randint(200, 3500)
            dur_s = rng.randint(60, 720)
            amt_c = 0
        elif st == 3:
            e_wh = rng.randint(100, 2200)
            dur_s = rng.randint(45, 480)
            amt_c = 0
        else:
            e_wh = 0
            dur_s = rng.randint(30, 300)
            amt_c = 0

        # Freshness: most recent sessions within 5..12 minutes of ANCHOR_UTC
        if i <= 30:
            age_min = rng.randint(5, 18)
        else:
            age_min = rng.randint(19, 30 * 24 * 60)
        ts = (ANCHOR_UTC - timedelta(minutes=age_min)).replace(tzinfo=None)
        em = sha16(f"{did.lower()}@example.invalid")
        ph = tok("tok_ph_", f"555-{did}")
        session_rows.append((sid, hid, fid, did, e_wh, amt_c, dur_s, st, ts, em, ph))
        if st in (1, 3):
            faulted_sessions.append((sid, hid, st, ts))

    con.executemany(
        "INSERT INTO fct_chg_02 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        session_rows,
    )

    # 4. fct_inc_04 (420 battery thermal & fault incidents)
    con.execute("""
        CREATE TABLE fct_inc_04 (
            inc_id VARCHAR PRIMARY KEY,
            s_id VARCHAR,
            h_id VARCHAR,
            sev_lv INTEGER,
            tmp_dc INTEGER,
            ts_utc TIMESTAMP
        )
    """)
    inc_candidates = [x for x in faulted_sessions if x[2] == 3] + rng.sample(
        [x for x in faulted_sessions if x[2] == 1], 120
    )
    rng.shuffle(inc_candidates)
    inc_rows = []
    for j in range(1, 421):
        sid, hid, st, ts = inc_candidates[j % len(inc_candidates)]
        sev = rng.choices([1, 2, 3, 4], weights=[0.30, 0.35, 0.23, 0.12])[0]
        if sev == 4:
            tmp_dc = rng.randint(580, 740)   # 58.0 - 74.0 C in deci-Celsius
        elif sev == 3:
            tmp_dc = rng.randint(480, 579)
        elif sev == 2:
            tmp_dc = rng.randint(390, 479)
        else:
            tmp_dc = rng.randint(290, 389)
        inc_ts = ts if j > 5 else (ANCHOR_UTC - timedelta(minutes=rng.randint(6, 15))).replace(tzinfo=None)
        inc_rows.append((f"INC-{j:05d}", sid, hid, sev, tmp_dc, inc_ts))
    con.executemany("INSERT INTO fct_inc_04 VALUES (?, ?, ?, ?, ?, ?)", inc_rows)

    counts = {
        t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        for t in ["dim_hub_01", "dim_flt_03", "fct_chg_02", "fct_inc_04"]
    }
    con.close()
    print("Built vespera_warehouse.duckdb:", counts)
    return counts


if __name__ == "__main__":
    build_warehouse()
