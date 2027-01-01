# SPDX-License-Identifier: MIT
"""Replay the OSSIE decision total, grouped result, and five notebook queries."""

import json
from pathlib import Path

import duckdb
import yaml

root = Path(__file__).resolve().parent
expected = json.loads((root / "checks/expected.json").read_text())
notebooks = json.loads((root / "checks/notebooks.json").read_text())
model = yaml.safe_load((root / "ossie/semantic_model.yaml").read_text())
fact = next(dataset for dataset in model["datasets"] if dataset["name"] == "decision_fact")
metric = next(metric for metric in model["metrics"] if metric["name"] == expected["metric"])
assert fact["primary_key"] == ["item"]
expression = metric["expression"]["dialects"][0]["expression"]

with duckdb.connect() as db:
    for source in sorted((root / "data").glob("*.csv")):
        db.from_csv_auto(str(source)).create(source.stem)
    db.execute("CREATE TABLE decision_fact AS " + (root / "decision.sql").read_text())
    total = db.execute(f"SELECT {expression} FROM decision_fact").fetchone()[0]
    by_segment = dict(
        db.execute(f"SELECT segment,{expression} FROM decision_fact GROUP BY segment").fetchall()
    )
    assert total == expected["total"]
    assert by_segment == expected["bySegment"]
    for label, _, query, rows in notebooks:
        actual = json.loads(json.dumps(db.execute(query).fetchall(), default=str))
        assert actual == rows, (label, actual, rows)
print("Verified model total, grouped result and five notebooks.")
