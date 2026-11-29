#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Assert expected underwriting KPIs directly against the DuckDB views."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

try:
    import duckdb
except ImportError:
    print("error: duckdb required", file=sys.stderr)
    sys.exit(1)

ROOT = Path(__file__).resolve().parents[1]
SQL = {
    "written_premium": "SELECT SUM(written_premium_cy) FROM policy_result",
    "earned_premium": "SELECT SUM(earned_premium_cy) FROM policy_result",
    "incurred_losses": "SELECT SUM(incurred_loss) FROM policy_result",
    "underwriting_expenses": "SELECT SUM(allocated_expense) FROM policy_result",
    "loss_ratio": "SELECT CAST(SUM(incurred_loss) AS DOUBLE) / NULLIF(CAST(SUM(earned_premium_cy) AS DOUBLE), 0) FROM policy_result",
    "expense_ratio": "SELECT CAST(SUM(allocated_expense) AS DOUBLE) / NULLIF(CAST(SUM(written_premium_cy) AS DOUBLE), 0) FROM policy_result",
    "combined_ratio": "SELECT CAST(SUM(incurred_loss) AS DOUBLE) / NULLIF(CAST(SUM(earned_premium_cy) AS DOUBLE), 0) + CAST(SUM(allocated_expense) AS DOUBLE) / NULLIF(CAST(SUM(written_premium_cy) AS DOUBLE), 0) FROM policy_result",
    "claim_frequency": "SELECT CAST(SUM(claim_count) AS DOUBLE) / NULLIF(CAST(SUM(earned_exposure_cy) AS DOUBLE), 0) FROM policy_result",
    "claim_severity": "SELECT CAST(SUM(incurred_loss) AS DOUBLE) / NULLIF(CAST(SUM(claim_count) AS DOUBLE), 0) FROM policy_result",
    "retention_rate": "SELECT CAST(SUM(CASE WHEN renewal_eligible AND renewed THEN 1 ELSE 0 END) AS DOUBLE) / NULLIF(CAST(SUM(CASE WHEN renewal_eligible THEN 1 ELSE 0 END) AS DOUBLE), 0) FROM policy_result",
    "natural_peril_losses": "SELECT SUM(natural_incurred_loss) FROM policy_result",
    "manmade_peril_losses": "SELECT SUM(manmade_incurred_loss) FROM policy_result",
}
SLICE_SQL = {
    "personal_lines_combined_ratio": """
        SELECT CAST(SUM(pr.incurred_loss) AS DOUBLE) / NULLIF(CAST(SUM(pr.earned_premium_cy) AS DOUBLE), 0)
             + CAST(SUM(pr.allocated_expense) AS DOUBLE) / NULLIF(CAST(SUM(pr.written_premium_cy) AS DOUBLE), 0)
        FROM policy_result pr JOIN product p ON p.product_id = pr.product_id
        WHERE p.line_of_business = 'Personal Lines'
    """,
    "commercial_lines_combined_ratio": """
        SELECT CAST(SUM(pr.incurred_loss) AS DOUBLE) / NULLIF(CAST(SUM(pr.earned_premium_cy) AS DOUBLE), 0)
             + CAST(SUM(pr.allocated_expense) AS DOUBLE) / NULLIF(CAST(SUM(pr.written_premium_cy) AS DOUBLE), 0)
        FROM policy_result pr JOIN product p ON p.product_id = pr.product_id
        WHERE p.line_of_business = 'Commercial Lines'
    """,
}


def main() -> int:
    expected = json.loads((ROOT / "checks" / "expected_kpis.json").read_text(encoding="utf-8"))
    db = ROOT / "insurance.duckdb"
    if not db.is_file():
        print("error: missing insurance.duckdb — run load_duckdb.py first", file=sys.stderr)
        return 1
    con = duckdb.connect(str(db), read_only=True)
    ok = True
    try:
        for group, mapping, bucket in (
            ("metrics", SQL, expected.get("metrics") or {}),
            ("slices", SLICE_SQL, expected.get("slices") or {}),
        ):
            for name, sql in mapping.items():
                spec = bucket.get(name) or {}
                if not spec:
                    continue
                got = con.execute(sql).fetchone()[0]
                exp = float(spec["expected"])
                tol = float(spec.get("tolerance") or 0)
                status = "ok" if abs(float(got) - exp) <= tol else "FAIL"
                if status != "ok":
                    ok = False
                print(f"{status} {group}.{name}: got={got} expected={exp} (±{tol})")
    finally:
        con.close()
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
