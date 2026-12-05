#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Generate the synthetic Northvane Appliances data (fictional company).

Writes small CSV files to data/. The numbers are deterministic (seed 32), so
every run of the lesson gives the same KPIs.
"""
from __future__ import annotations

import csv
import random
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data"
RNG = random.Random(32)

MONTHS = [f"2026-{m:02d}" for m in range(1, 10)]  # Jan..Sep 2026
REGIONS = {"East": 0.40, "Central": 0.35, "West": 0.25}

SUPPLIERS = [
    ("SUP-CORVEL", "Corvel Pumps"),
    ("SUP-HALDEN", "Halden Fluidics"),
    ("SUP-ARKWRIGHT", "Arkwright Compressors"),
    ("SUP-BEXLEY", "Bexley Thermal"),
    ("SUP-LUMEN", "Lumen Circuits"),
]
COMPONENTS = [
    ("DP-22", "Drain pump DP-22", "Drain pump", "SUP-CORVEL"),
    ("DP-30", "Drain pump DP-30", "Drain pump", "SUP-HALDEN"),
    ("CM-8", "Compressor CM-8", "Compressor", "SUP-ARKWRIGHT"),
    ("HE-15", "Heater element HE-15", "Heater", "SUP-BEXLEY"),
    ("CB-1", "Control board CB-1", "Control board", "SUP-LUMEN"),
]
# product_id, name, line, base units per month, components
PRODUCTS = [
    ("DW-400", "Quiet 400 Dishwasher", "Dishwashing", 4000, ["DP-22", "CB-1"]),
    ("DW-600", "Studio 600 Dishwasher", "Dishwashing", 2500, ["DP-30", "CB-1"]),
    ("WM-210", "FrontLoad 210 Washer", "Laundry", 3500, ["DP-22", "CB-1"]),
    ("DR-150", "Breeze 150 Dryer", "Laundry", 3000, ["HE-15", "CB-1"]),
    ("RF-800", "ColdCore 800 Refrigerator", "Cooling", 2000, ["CM-8", "CB-1"]),
]
FAILURE_MODES = [
    ("E24", "Drain fault", "Drain pump"),
    ("E09", "Heating fault", "Heater"),
    ("C3", "Compressor overheat", "Compressor"),
    ("B1", "Control board reset", "Control board"),
]
UNIT_COST = {"E24": 185.0, "E09": 140.0, "C3": 420.0, "B1": 95.0}

# Claims per 1,000 units shipped in the month, by product and failure code.
BASE_RATE = {
    "DW-400": {"E24": 3.0, "B1": 2.0},
    "DW-600": {"E24": 2.5, "B1": 2.0},
    "WM-210": {"E24": 2.5, "B1": 2.0},
    "DR-150": {"E09": 3.0, "B1": 2.0},
    "RF-800": {"C3": 2.5, "B1": 2.0},
}
# The pump seal problem: DP-22 lot 26-07 enters production in July 2026.
SURGE = {
    ("DW-400", "2026-07"): 12.0,
    ("DW-400", "2026-08"): 24.0,
    ("DW-400", "2026-09"): 28.0,
    ("WM-210", "2026-08"): 3.0,
    ("WM-210", "2026-09"): 7.0,
}


def month_days(month: str) -> list[date]:
    y, m = map(int, month.split("-"))
    d = date(y, m, 1)
    out = []
    while d.month == m:
        out.append(d)
        d += timedelta(days=1)
    return out


def write(name: str, header: list[str], rows: list[list]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / name).open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)
    print(f"wrote data/{name} ({len(rows)} rows)")


def main() -> None:
    write("suppliers.csv", ["supplier_id", "supplier_name"], [list(s) for s in SUPPLIERS])
    write("components.csv", ["component_id", "component_name", "component_type", "supplier_id"],
          [list(c) for c in COMPONENTS])
    write("products.csv", ["product_id", "product_name", "product_line"],
          [[p[0], p[1], p[2]] for p in PRODUCTS])
    write("product_components.csv", ["product_id", "component_id"],
          [[p[0], c] for p in PRODUCTS for c in p[4]])
    write("failure_modes.csv", ["failure_code", "failure_name", "component_type"],
          [list(f) for f in FAILURE_MODES])

    comp_by_type = {}
    for p in PRODUCTS:
        for c in p[4]:
            ctype = next(x[2] for x in COMPONENTS if x[0] == c)
            comp_by_type[(p[0], ctype)] = c
    fm_type = {f[0]: f[2] for f in FAILURE_MODES}

    shipments, claims, faults = [], [], []
    seq = 1
    for mi, month in enumerate(MONTHS):
        days = month_days(month)
        for pid, _name, _line, base, _comps in PRODUCTS:
            for region, share in REGIONS.items():
                units = int(round(base * share * (1 + 0.02 * mi)))
                shipments.append([f"{month}-01", pid, region, units])
                rates = dict(BASE_RATE[pid])
                if (pid, month) in SURGE:
                    rates["E24"] = rates.get("E24", 0) + SURGE[(pid, month)]
                for code, rate in rates.items():
                    n = int(round(units * rate / 1000))
                    comp = comp_by_type[(pid, fm_type[code])]
                    for _ in range(n):
                        d = RNG.choice(days)
                        cost = round(UNIT_COST[code] * RNG.uniform(0.9, 1.1), 2)
                        lot = ""  # the service team only records pump lots from July 2026
                        if comp == "DP-22" and month >= "2026-07":
                            lot = "26-07" if RNG.random() < 0.85 else "26-04"
                        claims.append([f"WC-{seq:05d}", d.isoformat(), pid, region, code, comp, cost, lot])
                        seq += 1
                    # connected-appliance telemetry: fault events reported by units in the field
                    events = int(round(n * 2.6 + units * 0.004))
                    faults.append([month, pid, region, code, events])
    claims.sort(key=lambda r: (r[1], r[0]))
    write("shipments.csv", ["ship_month", "product_id", "region", "units_shipped"], shipments)
    write("warranty_claims.csv",
          ["claim_id", "claim_date", "product_id", "region", "failure_code", "component_id", "claim_cost", "pump_lot"],
          claims)
    write("fault_events.csv", ["event_month", "product_id", "region", "fault_code", "event_count"], faults)


if __name__ == "__main__":
    main()
