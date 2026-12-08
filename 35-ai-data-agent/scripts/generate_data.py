#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Generate the fictional Wrenfield Hotels warehouse (seeded, reproducible).

Writes data/*.csv and warehouse/wrenfield.duckdb with the raw operational tables an
analyst (or an agent) would find in a typical hotel data warehouse:

  properties, room_inventory, channels, guests, reservations, folio_charges

Stays run from 2026-07-01 to 2026-10-31. Everything is invented: hotels, guests, phone
numbers (555-01xx, a range reserved for fiction) and rates.
"""
from __future__ import annotations

import csv
import random
from datetime import date, timedelta
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
SEED = 35
START, END = date(2026, 7, 1), date(2026, 10, 31)

PROPERTIES = [  # id, name, city, region, rooms, base rate CAD, base occupancy
    ("WHB", "Wrenfield Harbourside", "Port Allard", "Coastal", 220, 239.0, 0.84),
    ("WOT", "Wrenfield Old Town", "Port Allard", "Coastal", 160, 199.0, 0.78),
    ("WAP", "Wrenfield Airport", "Kelloway", "Inland", 180, 159.0, 0.81),
    ("WRV", "Wrenfield Ridgeview", "Ashby Falls", "Mountain", 120, 219.0, 0.70),
    ("WMS", "Wrenfield Market Square", "Kelloway", "Inland", 140, 179.0, 0.75),
]
CHANNELS = [("DIR", "Direct web"), ("CCT", "Call centre"), ("OTA", "Bookora (online travel agency)"),
            ("CORP", "Corporate"), ("GRP", "Group sales")]
CH_WEIGHTS = [0.30, 0.08, 0.34, 0.18, 0.10]
TIERS = [("", 0.55), ("Silver", 0.22), ("Gold", 0.15), ("Platinum", 0.08)]


def out_of_order(pid: str, d: date) -> int:
    """Rooms closed for maintenance. Old Town renovates a whole floor in September."""
    if pid == "WOT" and date(2026, 9, 1) <= d <= date(2026, 9, 30):
        return 32
    if pid == "WRV" and date(2026, 10, 12) <= d <= date(2026, 10, 18):
        return 12
    return 2 if d.day % 7 == 0 else 0


def main() -> int:
    rnd = random.Random(SEED)
    (ROOT / "data").mkdir(exist_ok=True)
    (ROOT / "warehouse").mkdir(exist_ok=True)

    guests = []
    for i in range(1, 9001):
        tier = rnd.choices([t for t, _ in TIERS], [w for _, w in TIERS])[0]
        guests.append((f"G{i:05d}", tier, rnd.choice(["CA", "CA", "CA", "US", "US", "GB", "FR", "DE", "JP"]),
                       f"555-01{rnd.randint(0, 99):02d}"))

    inventory, reservations, folio = [], [], []
    rid = 0
    for pid, _name, _city, _reg, rooms, base, occ in PROPERTIES:
        booked = {}  # date -> rooms already sold
        d = START - timedelta(days=6)
        while d <= END:
            month_adj = {6: 0.0, 7: 0.06, 8: 0.08, 9: -0.03, 10: -0.05}[d.month]
            target = occ + month_adj + (0.07 if d.weekday() in (4, 5) else 0.0)
            avail = rooms - out_of_order(pid, d)
            # keep creating arrivals until the night is close to its target
            tries = 0
            while booked.get(d, 0) < min(avail, int(avail * min(target, 0.98))) and tries < 400:
                tries += 1
                nights = rnd.choices([1, 2, 3, 4, 5, 7], [0.28, 0.30, 0.20, 0.10, 0.07, 0.05])[0]
                stay = [d + timedelta(days=k) for k in range(nights)]
                if any(booked.get(s, 0) >= rooms - out_of_order(pid, s) for s in stay):
                    nights = 1
                    stay = [d]
                ch = rnd.choices(CHANNELS, CH_WEIGHTS)[0][0]
                rate_code = {"CORP": "CORP", "GRP": "GRP"}.get(ch, rnd.choices(["BAR", "PKG"], [0.8, 0.2])[0])
                if rnd.random() < 0.035:
                    rate_code = rnd.choice(["COMP", "STAFF"])
                factor = {"BAR": 1.0, "PKG": 1.12, "CORP": 0.86, "GRP": 0.78, "COMP": 0.0, "STAFF": 0.0}[rate_code]
                season = {6: 1.0, 7: 1.10, 8: 1.14, 9: 0.97, 10: 0.94}[d.month]
                weekend = 1.12 if d.weekday() in (4, 5) else 1.0
                rate = round(base * factor * season * weekend * rnd.uniform(0.92, 1.08), 2) if factor else 0.0
                guest = rnd.choice(guests)[0]
                booked_on = d - timedelta(days=rnd.randint(0, 75))
                rid += 1
                res_id = f"R{rid:06d}"
                status = "checked_out"
                if d + timedelta(days=nights) > END + timedelta(days=1):
                    status = "in_house"
                reservations.append([res_id, pid, guest, ch, booked_on.isoformat(), d.isoformat(),
                                     (d + timedelta(days=nights)).isoformat(), nights, rate, rate_code, status])
                for s in stay:
                    booked[s] = booked.get(s, 0) + 1
                for s in stay:
                    folio.append([res_id, s.isoformat(), "ROOM", rate])
                    if rnd.random() < 0.45:
                        folio.append([res_id, s.isoformat(), "FNB", round(rnd.uniform(18, 140), 2)])
                    if rnd.random() < 0.20:
                        folio.append([res_id, s.isoformat(), "PARKING", 28.0])
            # cancellations and no-shows: they never occupy a room, but they stay in the table
            for _ in range(int(avail * 0.11)):
                nights = rnd.choice([1, 2, 3])
                ch = rnd.choices(CHANNELS, [0.20, 0.05, 0.55, 0.12, 0.08])[0][0]
                rate = round(base * rnd.uniform(0.95, 1.2), 2)
                rid += 1
                status = rnd.choices(["cancelled", "no_show"], [0.85, 0.15])[0]
                reservations.append([f"R{rid:06d}", pid, rnd.choice(guests)[0], ch, (d - timedelta(days=rnd.randint(3, 60))).isoformat(),
                                     d.isoformat(), (d + timedelta(days=nights)).isoformat(), nights, rate, "BAR", status])
                if status == "no_show":
                    folio.append([f"R{rid:06d}", d.isoformat(), "NO_SHOW_FEE", rate])
            if d >= START:
                inventory.append([pid, d.isoformat(), rooms, out_of_order(pid, d)])
            d += timedelta(days=1)
    def write(name, header, rows):
        with (ROOT / "data" / f"{name}.csv").open("w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(header)
            w.writerows(rows)

    write("properties", ["property_id", "property_name", "city", "region", "rooms_total"], [p[:5] for p in PROPERTIES])
    write("channels", ["channel_id", "channel_name"], CHANNELS)
    write("guests", ["guest_id", "loyalty_tier", "home_country", "phone"], guests)
    write("room_inventory", ["property_id", "inv_date", "rooms_total", "rooms_out_of_order"], inventory)
    write("reservations", ["res_id", "property_id", "guest_id", "channel_id", "booked_on", "arrival_date", "departure_date",
                           "nights", "nightly_rate", "rate_code", "status"], reservations)
    write("folio_charges", ["res_id", "charge_date", "charge_type", "amount"], folio)

    db = ROOT / "warehouse" / "wrenfield.duckdb"
    if db.exists():
        db.unlink()
    con = duckdb.connect(str(db))
    for name in ["properties", "channels", "guests", "room_inventory", "reservations", "folio_charges"]:
        con.execute(f"CREATE TABLE {name} AS SELECT * FROM read_csv_auto('data/{name}.csv', header=true)"
                    .replace("data/", str(ROOT / "data") + "/"))
    counts = {t: con.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in ["reservations", "folio_charges", "room_inventory"]}
    con.close()
    print(f"ok  warehouse/wrenfield.duckdb: 6 tables ({counts['reservations']:,} reservations, "
          f"{counts['folio_charges']:,} folio charges, {counts['room_inventory']:,} inventory days)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
