#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Deterministic, fictional warranty data for Halden Cycleworks (January to November 2026).

Writes data/bike_models.csv, data/retailers.csv and data/warranty_claims.csv.
The documents in docs/ tell the story; this table is what the dealer portal records:
model, retail partner, failure category and part number, but no pack revision.
"""
from __future__ import annotations

import csv
import random
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
MODELS = [("STRATA_C3", "Strata C3", "City", "PX-48"), ("RIDGELINE_T2", "Ridgeline T2", "Trail", "PX-48"),
          ("PORTAGE_L1", "Portage L1", "Cargo", "PX-52")]
RETAILERS = [("HARBORLINE", "Harborline Cycles", "Portland"), ("PINEGATE", "Pinegate Bikes", "Denver"),
             ("CEDARSPOKE", "Cedar & Spoke", "Austin"), ("LAKESHORE", "Lakeshore E-Mobility", "Chicago"),
             ("NORTHFORK", "Northfork Cycle Co.", "Boise")]
SELLS = {"STRATA_C3": ["HARBORLINE", "PINEGATE", "NORTHFORK"], "RIDGELINE_T2": ["PINEGATE", "CEDARSPOKE"],
         "PORTAGE_L1": ["HARBORLINE", "LAKESHORE"]}
# claims per month (Jan..Nov) by model and failure category
THERMAL = {"STRATA_C3": [1, 0, 1, 1, 0, 1, 6, 9, 12, 14, 8], "RIDGELINE_T2": [0, 1, 0, 0, 1, 1, 4, 6, 8, 9, 5],
           "PORTAGE_L1": [0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0]}
BMS = {"STRATA_C3": [2, 1, 2, 2, 1, 2, 2, 4, 5, 5, 3], "RIDGELINE_T2": [1, 1, 1, 0, 1, 1, 1, 3, 3, 4, 2],
       "PORTAGE_L1": [1, 0, 1, 1, 0, 1, 1, 0, 1, 1, 0]}
RACK = {"STRATA_C3": [0, 1, 0, 0, 1, 0, 0, 1, 0, 0, 0], "RIDGELINE_T2": [1, 0, 1, 1, 0, 1, 0, 1, 1, 0, 1],
        "PORTAGE_L1": [1, 1, 0, 1, 1, 1, 1, 2, 5, 6, 3]}
FLAT = {"Motor": (3, 380, 520), "Electrical": (2, 60, 180), "Other": (2, 40, 120)}
COST = {"Battery thermal": (640, 780), "BMS fault": (300, 700), "Frame and rack": (150, 260)}


def main() -> int:
    rng = random.Random(34)
    DATA.mkdir(exist_ok=True)
    with open(DATA / "bike_models.csv", "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["model_id", "model_name", "segment", "pack_part"]); w.writerows(MODELS)
    with open(DATA / "retailers.csv", "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["retailer_id", "retailer_name", "city"]); w.writerows(RETAILERS)
    pack = {m[0]: m[3] for m in MODELS}
    rows = []
    for mi in range(11):
        month = mi + 1
        last_day = 20 if month == 11 else 28
        for model, *_ in MODELS:
            plan = [("Battery thermal", THERMAL[model][mi], pack[model]), ("BMS fault", BMS[model][mi], pack[model]),
                    ("Frame and rack", RACK[model][mi], "RK-" + model[:3])]
            for cat, (n, lo, hi) in FLAT.items():
                plan.append((cat, rng.choice([n - 1, n, n]) if model != "PORTAGE_L1" else max(0, n - 1), "VAR"))
            for cat, n, part in plan:
                for _ in range(n):
                    lo, hi = COST.get(cat) or FLAT[cat][1:]
                    d = date(2026, month, rng.randint(1, last_day))
                    rows.append({"claim_date": d.isoformat(), "claim_month": f"2026-{month:02d}",
                                 "claim_quarter": f"2026-Q{(month - 1) // 3 + 1}", "model_id": model,
                                 "retailer_id": rng.choice(SELLS[model]), "failure_category": cat,
                                 "part_number": {"VAR": {"Motor": "MD-250", "Electrical": "HX-WIRE", "Other": "MISC"}.get(cat, "MISC")}.get(part, part),
                                 "claim_count": 1, "claim_cost_usd": round(rng.uniform(lo, hi), 2)})
    rows.sort(key=lambda r: (r["claim_date"], r["model_id"]))
    for i, r in enumerate(rows, 1):
        r["claim_id"] = f"WC-26-{i:04d}"
    cols = ["claim_id", "claim_date", "claim_month", "claim_quarter", "model_id", "retailer_id", "failure_category",
            "part_number", "claim_count", "claim_cost_usd"]
    with open(DATA / "warranty_claims.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols); w.writeheader(); w.writerows(rows)
    thermal = sum(1 for r in rows if r["failure_category"] == "Battery thermal")
    print(f"ok  data/: {len(MODELS)} bike models, {len(RETAILERS)} retail partners, {len(rows)} warranty claims "
          f"({thermal} battery thermal)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
