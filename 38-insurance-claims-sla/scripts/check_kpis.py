# SPDX-License-Identifier: MIT
import argparse
import json
import math
import sys
from pathlib import Path

import duckdb
import yaml

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_KEYS = ["open_claims_count", "avg_settlement_days", "sla_breach_rate"]


def main():
    parser = argparse.ArgumentParser(description="Check KPIs against expected values")
    parser.add_argument("--db", required=True, help="Path to DuckDB database")
    args = parser.parse_args()

    model_path = ROOT / "ossie" / "semantic_model.yaml"
    with open(model_path, "r") as f:
        model = yaml.safe_load(f)

    metrics = {m["name"]: m["expression"]["sql"] for m in model["metrics"]}

    expected_path = ROOT / "checks" / "expected_kpis.json"
    with open(expected_path, "r") as f:
        expected_data = json.load(f)

    with duckdb.connect(args.db, read_only=True) as con:
        total = con.execute("SELECT COUNT(*) FROM claim").fetchone()[0]
        closed = con.execute("SELECT COUNT(*) FROM claim WHERE claim_status = 'closed'").fetchone()[0]
        breached = con.execute("SELECT COUNT(*) FROM claim WHERE claim_status = 'closed' AND service_level_agreement_breached = TRUE").fetchone()[0]

        print(f"Counts: total={total:g}, closed={closed:g}, breached_where_closed={breached:g}")

        failed = False
        for key in EXPECTED_KEYS:
            sql = metrics[key]
            result = con.execute(f"SELECT ({sql}) FROM claim").fetchone()[0]
            exp = expected_data["metrics"][key]["expected"]
            tol = expected_data["metrics"][key]["tolerance"]
            status = "PASS" if math.isclose(result, exp, rel_tol=0, abs_tol=tol) else "FAIL"
            if status == "FAIL":
                failed = True
            print(f"{key}: calculated={result:g}, expected={exp:g}, tolerance={tol:g}, status={status}")

    if not failed:
        print("PASS all three metrics")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
