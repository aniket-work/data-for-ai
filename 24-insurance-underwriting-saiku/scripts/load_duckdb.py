#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Load underwriting CSVs into DuckDB and expose OSSIE field-name views."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

try:
    import duckdb
except ImportError:  # pragma: no cover
    print("error: duckdb required (see requirements.txt)", file=sys.stderr)
    sys.exit(1)

ROOT = Path(__file__).resolve().parents[1]

# CSV stem → list of (view_column, physical_column) for simple dimension views.
SIMPLE_VIEWS: dict[str, tuple[str, list[tuple[str, str]]]] = {
    "product": (
        "products",
        [
            ("product_id", "product_id"),
            ("product_name", "product_name"),
            ("line_of_business", "line_of_business"),
        ],
    ),
    "coverage": (
        "coverages",
        [
            ("coverage_id", "coverage_id"),
            ("coverage_name", "coverage_name"),
            ("product_id", "product_id"),
        ],
    ),
    "peril": (
        "perils",
        [
            ("peril_id", "peril_id"),
            ("peril_name", "peril_name"),
            ("peril_class", "peril_class"),
        ],
    ),
    "party": (
        "parties",
        [
            ("party_id", "party_id"),
            ("party_name", "party_name"),
            ("party_type", "party_type"),
        ],
    ),
    "party_role": (
        "party_roles",
        [
            ("policy_id", "policy_id"),
            ("role", "role"),
            ("party_id", "party_id"),
        ],
    ),
    "policy_coverage": (
        "policy_coverages",
        [
            ("policy_id", "policy_id"),
            ("coverage_id", "coverage_id"),
        ],
    ),
    "insurance_policy": (
        "policies",
        [
            ("policy_id", "policy_id"),
            ("product_id", "product_id"),
            ("policyholder_id", "policyholder_id"),
            ("insured_id", "insured_id"),
            ("underwriter_id", "underwriter_id"),
            ("term_premium", "term_premium"),
            ("effective_date", "effective_date"),
            ("expiration_date", "expiration_date"),
            ("written_premium_cy", "written_premium_cy"),
            ("earned_premium_cy", "earned_premium_cy"),
            ("earned_exposure_cy", "earned_exposure_cy"),
            ("renewal_eligible", "renewal_eligible"),
            ("renewed", "renewed"),
            ("predecessor_policy_id", "predecessor_policy_id"),
            ("policy_status", "policy_status"),
        ],
    ),
    "claim": (
        "claims",
        [
            ("claim_id", "claim_id"),
            ("policy_id", "policy_id"),
            ("coverage_id", "coverage_id"),
            ("peril_id", "peril_id"),
            ("incurred_loss", "incurred_loss"),
            ("report_date", "report_date"),
            ("claim_status", "claim_status"),
        ],
    ),
    "expense": (
        "expenses",
        [
            ("expense_id", "expense_id"),
            ("product_id", "product_id"),
            ("expense_category", "expense_category"),
            ("amount", "amount"),
        ],
    ),
}


def load(data_dir: Path, db_path: Path) -> None:
    data_dir = data_dir.resolve()
    db_path = db_path.resolve()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()

    con = duckdb.connect(str(db_path))
    try:
        for dataset, (csv_stem, columns) in SIMPLE_VIEWS.items():
            csv_path = data_dir / f"{csv_stem}.csv"
            if not csv_path.is_file():
                raise FileNotFoundError(f"missing CSV: {csv_path}")
            base = f"_{csv_stem}_raw"
            con.execute(
                f"CREATE TABLE {base} AS SELECT * FROM read_csv_auto(?, header=true)",
                [str(csv_path)],
            )
            con.execute(f"CREATE OR REPLACE VIEW {csv_stem} AS SELECT * FROM {base}")
            selects = ", ".join(f'{phys} AS "{ossie}"' for ossie, phys in columns)
            con.execute(f'CREATE OR REPLACE VIEW "{dataset}" AS SELECT {selects} FROM {base}')
            n = con.execute(f'SELECT COUNT(*) FROM "{dataset}"').fetchone()[0]
            print(f"  view {dataset}: {n} rows ← {csv_path.name}")

        con.execute(
            """
            CREATE OR REPLACE VIEW party_role AS
            SELECT
                (policy_id || ':' || role || ':' || party_id) AS party_role_id,
                policy_id, role, party_id
            FROM party_roles
            """
        )
        con.execute(
            """
            CREATE OR REPLACE VIEW policy_coverage AS
            SELECT
                (policy_id || ':' || coverage_id) AS policy_coverage_id,
                policy_id, coverage_id
            FROM policy_coverages
            """
        )
        print("  view party_role / policy_coverage: added surrogate keys")

        # Verify earned premium matches month pro-rata on the stored dates.
        chk = con.execute(
            """
            SELECT policy_id, earned_premium_cy, term_premium,
                   (date_diff('month',
                        greatest(effective_date, DATE '2025-01-01'),
                        least(expiration_date, DATE '2026-01-01'))
                    * 1.0
                    / nullif(date_diff('month', effective_date, expiration_date), 0)
                   ) * term_premium AS recomputed
            FROM insurance_policy
            WHERE abs(earned_premium_cy
                      - coalesce((date_diff('month',
                            greatest(effective_date, DATE '2025-01-01'),
                            least(expiration_date, DATE '2026-01-01'))
                          * 1.0
                          / nullif(date_diff('month', effective_date, expiration_date), 0)
                         ) * term_premium, 0)
                     ) > 0.02
            """
        ).fetchall()
        if chk:
            raise SystemExit(f"error: earned premium mismatch on {len(chk)} policies, e.g. {chk[0]}")

        # Policy-grain fact used by the underwriting ratio metrics.
        # Expenses are allocated by CY written premium within product.
        con.execute(
            """
            CREATE OR REPLACE VIEW policy_result AS
            SELECT
                p.policy_id,
                p.product_id,
                p.policyholder_id,
                p.insured_id,
                p.underwriter_id,
                p.written_premium_cy,
                p.earned_premium_cy,
                p.earned_exposure_cy,
                p.renewal_eligible,
                p.renewed,
                p.policy_status,
                p.effective_date,
                p.expiration_date,
                pr.line_of_business,
                pr.product_name,
                coalesce(c.incurred_loss, 0) AS incurred_loss,
                coalesce(c.natural_incurred_loss, 0) AS natural_incurred_loss,
                coalesce(c.manmade_incurred_loss, 0) AS manmade_incurred_loss,
                coalesce(c.claim_count, 0) AS claim_count,
                CASE
                    WHEN pw.product_written > 0
                    THEN e.amount * p.written_premium_cy / pw.product_written
                    ELSE 0
                END AS allocated_expense
            FROM insurance_policy p
            LEFT JOIN product pr ON pr.product_id = p.product_id
            LEFT JOIN (
                SELECT cl.policy_id,
                       sum(cl.incurred_loss) AS incurred_loss,
                       sum(CASE WHEN pr.peril_class = 'Natural' THEN cl.incurred_loss ELSE 0 END) AS natural_incurred_loss,
                       sum(CASE WHEN pr.peril_class = 'Manmade' THEN cl.incurred_loss ELSE 0 END) AS manmade_incurred_loss,
                       count(*) AS claim_count
                FROM claim cl
                LEFT JOIN peril pr ON pr.peril_id = cl.peril_id
                GROUP BY cl.policy_id
            ) c ON c.policy_id = p.policy_id
            LEFT JOIN (
                SELECT product_id, sum(written_premium_cy) AS product_written
                FROM insurance_policy
                GROUP BY product_id
            ) pw ON pw.product_id = p.product_id
            LEFT JOIN (
                SELECT product_id, sum(amount) AS amount
                FROM expense
                GROUP BY product_id
            ) e ON e.product_id = p.product_id
            """
        )
        n = con.execute("SELECT COUNT(*) FROM policy_result").fetchone()[0]
        print(f"  view policy_result: {n} rows (fact)")

    finally:
        con.close()
    print(f"ok  duckdb → {os.path.relpath(db_path)}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--db", type=Path, default=ROOT / "insurance.duckdb")
    args = parser.parse_args()
    load(args.data_dir, args.db)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
