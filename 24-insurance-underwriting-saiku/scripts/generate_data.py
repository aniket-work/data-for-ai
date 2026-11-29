#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Write the fictional CY-2025 P&C underwriting CSVs (deterministic)."""

from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"

ASOF = date(2025, 12, 31)
CY0, CY1 = date(2025, 1, 1), date(2026, 1, 1)


def earned_fraction(eff: date, exp: date) -> float:
    """Month pro-rata for annual terms aligned to the first of the month."""
    start = max(eff, CY0)
    end = min(exp, CY1)
    if start >= end:
        return 0.0
    months = (end.year - start.year) * 12 + (end.month - start.month)
    term_months = (exp.year - eff.year) * 12 + (exp.month - eff.month)
    if term_months <= 0:
        return 0.0
    return months / term_months


def write_csv(name: str, rows: list[dict], fieldnames: list[str]) -> None:
    path = DATA / name
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames, lineterminator="\n")
        w.writeheader()
        for row in rows:
            w.writerow(row)
    print(f"  {name}: {len(rows)} rows")


def main() -> int:
    products = [
        {"product_id": "PRD-PA", "product_name": "Personal Auto", "line_of_business": "Personal Lines"},
        {"product_id": "PRD-HO", "product_name": "Homeowners", "line_of_business": "Personal Lines"},
        {"product_id": "PRD-CP", "product_name": "Commercial Property", "line_of_business": "Commercial Lines"},
        {"product_id": "PRD-CA", "product_name": "Commercial Auto", "line_of_business": "Commercial Lines"},
    ]
    coverages = [
        {"coverage_id": "CVG-PA-COLL", "coverage_name": "Collision", "product_id": "PRD-PA"},
        {"coverage_id": "CVG-PA-COMP", "coverage_name": "Comprehensive", "product_id": "PRD-PA"},
        {"coverage_id": "CVG-PA-LIAB", "coverage_name": "Auto Liability", "product_id": "PRD-PA"},
        {"coverage_id": "CVG-HO-DWL", "coverage_name": "Dwelling", "product_id": "PRD-HO"},
        {"coverage_id": "CVG-HO-PP", "coverage_name": "Personal Property", "product_id": "PRD-HO"},
        {"coverage_id": "CVG-HO-LIAB", "coverage_name": "Personal Liability", "product_id": "PRD-HO"},
        {"coverage_id": "CVG-CP-BLDG", "coverage_name": "Building", "product_id": "PRD-CP"},
        {"coverage_id": "CVG-CP-BPP", "coverage_name": "Business Personal Property", "product_id": "PRD-CP"},
        {"coverage_id": "CVG-CA-LIAB", "coverage_name": "Auto Liability", "product_id": "PRD-CA"},
        {"coverage_id": "CVG-CA-PHYS", "coverage_name": "Physical Damage", "product_id": "PRD-CA"},
    ]
    perils = [
        {"peril_id": "PRL-WIND", "peril_name": "Wind", "peril_class": "Natural"},
        {"peril_id": "PRL-HAIL", "peril_name": "Hail", "peril_class": "Natural"},
        {"peril_id": "PRL-FIRE-W", "peril_name": "Wildfire", "peril_class": "Natural"},
        {"peril_id": "PRL-FLOOD", "peril_name": "Flood", "peril_class": "Natural"},
        {"peril_id": "PRL-COLL", "peril_name": "Collision", "peril_class": "Manmade"},
        {"peril_id": "PRL-THEFT", "peril_name": "Theft", "peril_class": "Manmade"},
        {"peril_id": "PRL-FIRE", "peril_name": "Fire", "peril_class": "Manmade"},
        {"peril_id": "PRL-LIAB", "peril_name": "Liability", "peril_class": "Manmade"},
    ]
    parties = [
        {"party_id": "PTY-101", "party_name": "Maya Okonkwo", "party_type": "Person"},
        {"party_id": "PTY-102", "party_name": "Henrik Dahl", "party_type": "Person"},
        {"party_id": "PTY-103", "party_name": "Priya Sundaram", "party_type": "Person"},
        {"party_id": "PTY-104", "party_name": "Louis Marchand", "party_type": "Person"},
        {"party_id": "PTY-105", "party_name": "Elena Rossi", "party_type": "Person"},
        {"party_id": "PTY-106", "party_name": "Kenji Watanabe", "party_type": "Person"},
        {"party_id": "PTY-107", "party_name": "Amara Diallo", "party_type": "Person"},
        {"party_id": "PTY-108", "party_name": "Tomasz Krajewski", "party_type": "Person"},
        {"party_id": "PTY-109", "party_name": "Sofia Berg", "party_type": "Person"},
        {"party_id": "PTY-110", "party_name": "Noah Ikehara", "party_type": "Person"},
        {"party_id": "PTY-111", "party_name": "Leila Haddad", "party_type": "Person"},
        {"party_id": "PTY-112", "party_name": "Owen Braddock", "party_type": "Person"},
        {"party_id": "PTY-201", "party_name": "Birch & Co. Logistics", "party_type": "Organization"},
        {"party_id": "PTY-202", "party_name": "Redtree Clinics", "party_type": "Organization"},
        {"party_id": "PTY-203", "party_name": "Summit Warehousing Ltd", "party_type": "Organization"},
        {"party_id": "PTY-301", "party_name": "Quinn Harper", "party_type": "Person"},
        {"party_id": "PTY-302", "party_name": "Samir El-Sayed", "party_type": "Person"},
        {"party_id": "PTY-401", "party_name": "Ravi Menon", "party_type": "Person"},
        {"party_id": "PTY-113", "party_name": "Clara Voss", "party_type": "Person"},
        {"party_id": "PTY-204", "party_name": "Pebble Creek Bakery", "party_type": "Organization"},
    ]

    # (policy_id, product_id, holder, insured, underwriter, term_premium, eff, exp, predecessor)
    specs = [
        ("POL-2501", "PRD-PA", "PTY-101", "PTY-101", "PTY-301", 55000, date(2025, 1, 1), date(2026, 1, 1), ""),
        ("POL-2502", "PRD-PA", "PTY-102", "PTY-102", "PTY-301", 55000, date(2025, 1, 1), date(2026, 1, 1), ""),
        ("POL-2503", "PRD-PA", "PTY-103", "PTY-103", "PTY-301", 55000, date(2025, 1, 1), date(2026, 1, 1), ""),
        ("POL-2504", "PRD-PA", "PTY-104", "PTY-104", "PTY-301", 55000, date(2025, 1, 1), date(2026, 1, 1), ""),
        ("POL-2505", "PRD-PA", "PTY-105", "PTY-105", "PTY-301", 55000, date(2025, 1, 1), date(2026, 1, 1), ""),
        ("POL-2506", "PRD-HO", "PTY-106", "PTY-106", "PTY-301", 60000, date(2025, 1, 1), date(2026, 1, 1), ""),
        ("POL-2507", "PRD-HO", "PTY-107", "PTY-107", "PTY-301", 60000, date(2025, 1, 1), date(2026, 1, 1), ""),
        ("POL-2508", "PRD-HO", "PTY-108", "PTY-108", "PTY-301", 55000, date(2025, 1, 1), date(2026, 1, 1), ""),
        ("POL-2509", "PRD-CP", "PTY-201", "PTY-201", "PTY-302", 40000, date(2025, 1, 1), date(2026, 1, 1), ""),
        ("POL-2510", "PRD-CP", "PTY-202", "PTY-202", "PTY-302", 35000, date(2025, 1, 1), date(2026, 1, 1), ""),
        ("POL-2511", "PRD-CP", "PTY-203", "PTY-203", "PTY-302", 35000, date(2025, 1, 1), date(2026, 1, 1), ""),
        ("POL-2512", "PRD-CA", "PTY-201", "PTY-401", "PTY-302", 40000, date(2025, 1, 1), date(2026, 1, 1), ""),
        ("POL-2401", "PRD-PA", "PTY-109", "PTY-109", "PTY-301", 25000, date(2024, 7, 1), date(2025, 7, 1), ""),
        ("POL-2402", "PRD-PA", "PTY-110", "PTY-110", "PTY-301", 25000, date(2024, 7, 1), date(2025, 7, 1), ""),
        ("POL-2403", "PRD-PA", "PTY-111", "PTY-111", "PTY-301", 25000, date(2024, 7, 1), date(2025, 7, 1), ""),
        ("POL-2404", "PRD-HO", "PTY-112", "PTY-112", "PTY-301", 40000, date(2024, 7, 1), date(2025, 7, 1), ""),
        ("POL-2405", "PRD-HO", "PTY-101", "PTY-101", "PTY-301", 35000, date(2024, 7, 1), date(2025, 7, 1), ""),
        ("POL-2406", "PRD-CP", "PTY-201", "PTY-201", "PTY-302", 15000, date(2024, 7, 1), date(2025, 7, 1), ""),
        ("POL-2407", "PRD-CP", "PTY-202", "PTY-202", "PTY-302", 15000, date(2024, 7, 1), date(2025, 7, 1), ""),
        ("POL-2408", "PRD-CA", "PTY-201", "PTY-401", "PTY-302", 20000, date(2024, 7, 1), date(2025, 7, 1), ""),
        ("POL-2513", "PRD-PA", "PTY-109", "PTY-109", "PTY-301", 60000, date(2025, 7, 1), date(2026, 7, 1), "POL-2401"),
        ("POL-2514", "PRD-PA", "PTY-110", "PTY-110", "PTY-301", 60000, date(2025, 7, 1), date(2026, 7, 1), "POL-2402"),
        ("POL-2515", "PRD-PA", "PTY-111", "PTY-111", "PTY-301", 55000, date(2025, 7, 1), date(2026, 7, 1), "POL-2403"),
        ("POL-2516", "PRD-HO", "PTY-112", "PTY-112", "PTY-301", 90000, date(2025, 7, 1), date(2026, 7, 1), "POL-2404"),
        ("POL-2517", "PRD-HO", "PTY-101", "PTY-101", "PTY-301", 85000, date(2025, 7, 1), date(2026, 7, 1), "POL-2405"),
        ("POL-2518", "PRD-CP", "PTY-201", "PTY-201", "PTY-302", 75000, date(2025, 7, 1), date(2026, 7, 1), "POL-2406"),
        ("POL-2519", "PRD-CP", "PTY-202", "PTY-202", "PTY-302", 75000, date(2025, 7, 1), date(2026, 7, 1), "POL-2407"),
        ("POL-2520", "PRD-CA", "PTY-201", "PTY-401", "PTY-302", 100000, date(2025, 7, 1), date(2026, 7, 1), "POL-2408"),
        ("POL-2409", "PRD-PA", "PTY-113", "PTY-113", "PTY-301", 18000, date(2024, 1, 1), date(2025, 1, 1), ""),
        ("POL-2410", "PRD-CP", "PTY-204", "PTY-204", "PTY-302", 22000, date(2024, 1, 1), date(2025, 1, 1), ""),
    ]

    successor = {pred: pid for pid, *rest, pred in specs if pred}

    policies = []
    roles = []
    seen_roles: set[tuple[str, str, str]] = set()
    for pid, product, holder, insured, uw, premium, eff, exp, pred in specs:
        frac = earned_fraction(eff, exp)
        written_cy = premium if eff.year == 2025 else 0
        earned = round(premium * frac, 2)
        exposure = round(frac, 6)
        eligible = 1 if CY0 <= exp < CY1 else 0
        renewed = 1 if eligible and pid in successor else 0
        policies.append(
            {
                "policy_id": pid,
                "product_id": product,
                "policyholder_id": holder,
                "insured_id": insured,
                "underwriter_id": uw,
                "term_premium": f"{premium:.2f}",
                "effective_date": eff.isoformat(),
                "expiration_date": exp.isoformat(),
                "written_premium_cy": f"{written_cy:.2f}",
                "earned_premium_cy": f"{earned:.2f}",
                "earned_exposure_cy": f"{exposure:.6f}",
                "renewal_eligible": "true" if eligible else "false",
                "renewed": "true" if renewed else "false",
                "predecessor_policy_id": pred,
                "policy_status": "expired" if exp <= ASOF else "active",
            }
        )
        for role, party in (("policyholder", holder), ("insured", insured), ("underwriter", uw)):
            key = (pid, role, party)
            if key not in seen_roles:
                seen_roles.add(key)
                roles.append({"policy_id": pid, "role": role, "party_id": party})

    cov_by_product = {
        "PRD-PA": ["CVG-PA-COLL", "CVG-PA-COMP", "CVG-PA-LIAB"],
        "PRD-HO": ["CVG-HO-DWL", "CVG-HO-PP", "CVG-HO-LIAB"],
        "PRD-CP": ["CVG-CP-BLDG", "CVG-CP-BPP"],
        "PRD-CA": ["CVG-CA-LIAB", "CVG-CA-PHYS"],
    }
    policy_coverages = []
    for p in policies:
        for cid in cov_by_product[p["product_id"]]:
            policy_coverages.append({"policy_id": p["policy_id"], "coverage_id": cid})

    claims = [
        {"claim_id": "CLM-2501", "policy_id": "POL-2501", "coverage_id": "CVG-PA-COLL", "peril_id": "PRL-COLL", "incurred_loss": "40000.00", "report_date": "2025-02-11", "claim_status": "closed"},
        {"claim_id": "CLM-2502", "policy_id": "POL-2502", "coverage_id": "CVG-PA-COLL", "peril_id": "PRL-COLL", "incurred_loss": "50000.00", "report_date": "2025-03-04", "claim_status": "closed"},
        {"claim_id": "CLM-2503", "policy_id": "POL-2503", "coverage_id": "CVG-PA-COLL", "peril_id": "PRL-COLL", "incurred_loss": "60000.00", "report_date": "2025-04-19", "claim_status": "open"},
        {"claim_id": "CLM-2504", "policy_id": "POL-2401", "coverage_id": "CVG-PA-COMP", "peril_id": "PRL-THEFT", "incurred_loss": "40000.00", "report_date": "2025-05-02", "claim_status": "closed"},
        {"claim_id": "CLM-2505", "policy_id": "POL-2514", "coverage_id": "CVG-PA-COLL", "peril_id": "PRL-COLL", "incurred_loss": "50000.00", "report_date": "2025-08-21", "claim_status": "closed"},
        {"claim_id": "CLM-2506", "policy_id": "POL-2506", "coverage_id": "CVG-HO-DWL", "peril_id": "PRL-FIRE-W", "incurred_loss": "80000.00", "report_date": "2025-07-14", "claim_status": "closed"},
        {"claim_id": "CLM-2507", "policy_id": "POL-2507", "coverage_id": "CVG-HO-DWL", "peril_id": "PRL-WIND", "incurred_loss": "60000.00", "report_date": "2025-06-08", "claim_status": "closed"},
        {"claim_id": "CLM-2508", "policy_id": "POL-2516", "coverage_id": "CVG-HO-PP", "peril_id": "PRL-FIRE", "incurred_loss": "40000.00", "report_date": "2025-09-03", "claim_status": "open"},
        {"claim_id": "CLM-2509", "policy_id": "POL-2510", "coverage_id": "CVG-CP-BLDG", "peril_id": "PRL-WIND", "incurred_loss": "160000.00", "report_date": "2025-03-22", "claim_status": "closed"},
        {"claim_id": "CLM-2510", "policy_id": "POL-2512", "coverage_id": "CVG-CA-PHYS", "peril_id": "PRL-COLL", "incurred_loss": "80000.00", "report_date": "2025-05-30", "claim_status": "closed"},
    ]

    expenses = [
        {"expense_id": "EXP-PA", "product_id": "PRD-PA", "expense_category": "underwriting", "amount": "81000.00"},
        {"expense_id": "EXP-HO", "product_id": "PRD-HO", "expense_category": "underwriting", "amount": "63000.00"},
        {"expense_id": "EXP-CP", "product_id": "PRD-CP", "expense_category": "underwriting", "amount": "62400.00"},
        {"expense_id": "EXP-CA", "product_id": "PRD-CA", "expense_category": "underwriting", "amount": "33600.00"},
    ]

    write_csv("products.csv", products, list(products[0].keys()))
    write_csv("coverages.csv", coverages, list(coverages[0].keys()))
    write_csv("perils.csv", perils, list(perils[0].keys()))
    write_csv("parties.csv", parties, list(parties[0].keys()))
    write_csv("policies.csv", policies, list(policies[0].keys()))
    write_csv("party_roles.csv", roles, ["policy_id", "role", "party_id"])
    write_csv("policy_coverages.csv", policy_coverages, ["policy_id", "coverage_id"])
    write_csv("claims.csv", claims, list(claims[0].keys()))
    write_csv("expenses.csv", expenses, list(expenses[0].keys()))

    wp = sum(float(p["written_premium_cy"]) for p in policies)
    ep = sum(float(p["earned_premium_cy"]) for p in policies)
    ex = sum(float(p["earned_exposure_cy"]) for p in policies)
    loss = sum(float(c["incurred_loss"]) for c in claims)
    expn = sum(float(e["amount"]) for e in expenses)
    elig = sum(1 for p in policies if p["renewal_eligible"] == "true")
    ren = sum(1 for p in policies if p["renewed"] == "true")
    print(
        f"ok  WP={wp:.0f} EP={ep:.0f} loss={loss:.0f} exp={expn:.0f} "
        f"LR={loss/ep:.4f} ER={expn/wp:.4f} CR={loss/ep + expn/wp:.4f} "
        f"freq={len(claims)/ex:.4f} sev={loss/len(claims):.0f} ret={ren}/{elig}={ren/elig:.2f} "
        f"exposure={ex:.4f}"
    )
    assert wp == 1_200_000, wp
    assert ep == 1_000_000, ep
    assert loss == 660_000, loss
    assert expn == 240_000, expn
    assert abs(ex - 20.0) < 1e-6, ex
    assert elig == 10 and ren == 8
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
