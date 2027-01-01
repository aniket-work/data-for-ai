# SPDX-License-Identifier: MIT
"""Replay the lesson's SQL and semantic-model expressions against its fixture."""

import json
from pathlib import Path
import re

import duckdb
import yaml

ROOT = Path(__file__).resolve().parent


def main():
    model = yaml.safe_load((ROOT / "ossie/semantic_model.yaml").read_text())
    expected = json.loads((ROOT / "checks/expected.json").read_text())
    with duckdb.connect() as warehouse:
        for name in ("loan_snapshot", "loan_applications"):
            warehouse.from_csv_auto(str(ROOT / "data" / (name + ".csv"))).create(name)
        warehouse.execute(
            """CREATE VIEW loan_snapshot_semantic AS
               SELECT *, outstanding_principal_usd AS outstanding_principal
               FROM loan_snapshot"""
        )
        fact = next(table for table in model["datasets"] if table["name"] == "loan_snapshot")
        assert fact["source"] == "loan_snapshot_semantic"
        expected_metrics = {
            "early_intervention_principal_usd": expected["01-portfolio"][0][1],
            "early_intervention_loan_count": expected["01-portfolio"][0][0],
            "defaulted_principal_usd": expected["04-default-queue"][0][1],
        }
        for metric in model["metrics"]:
            name = metric["name"]
            assert re.fullmatch("[a-z_]+", name)
            expression = metric["expression"]["sql"]
            result = warehouse.execute(
                f"SELECT {expression} FROM loan_snapshot_semantic AS loan_snapshot"
            ).fetchone()[0]
            assert result == expected_metrics[name], (name, result)
        for path in sorted((ROOT / "notebooks").glob("*.sql")):
            actual = [list(row) for row in warehouse.execute(path.read_text()).fetchall()]
            assert actual == expected[path.stem], path.name
    print("Verified three model metrics and five notebook checks.")


if __name__ == "__main__":
    main()
