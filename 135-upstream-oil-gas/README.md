# Which facility should investigate its lost production?

A synthetic walkthrough of the Agentic Analytics decision model that identifies which facility carries the largest deferred production gap.

This lesson uses synthetic data.

**Verified result** · 220 for `deferred_production_barrels`.

[Watch the video](https://youtu.be/5KMak6rnlUk) · [Read the full walkthrough](ARTICLE.md) · [Download the replay](agentic-analytics-replay.zip)

## Quickstart

Use Python 3.12. Open the lesson folder containing `verify.py` and run these commands in Bash or Zsh.

```bash
cd code
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install duckdb==2.0.0 PyYAML==6.0.3
python verify.py
```

## Verify the result

```text
Verified model total, grouped result and five notebooks.
```

| Segment | Expected contribution |
| --- | ---: |
| P1 | 190 |
| P2 | 30 |

If the replay fails, compare the model metric, output order, and expected rows before editing the assertions.

## How it works

![Source tables flow through the Apache OSSIE model to the decision workflow](media/architecture.png)

| File | Role |
| --- | --- |
| [`decision.sql`](code/decision.sql) | Builds the decision fact from the source tables |
| [`ossie/semantic_model.yaml`](code/ossie/semantic_model.yaml) | Defines the datasets and decision metric |
| [`ossie/ontology.yaml`](code/ossie/ontology.yaml) | Defines the business vocabulary |
| [`ossie/mapping.yaml`](code/ossie/mapping.yaml) | Binds business concepts to model fields |
| [`asset_outages.csv`](code/data/asset_outages.csv), [`well_day_output.csv`](code/data/well_day_output.csv) | Synthetic source tables |
| [`checks/expected.json`](code/checks/expected.json) | Pins the expected metric and grouped totals |
| [`checks/notebooks.json`](code/checks/notebooks.json) | Pairs every SQL notebook with its expected rows |
| [`verify.py`](code/verify.py) | Runs the replay and reports mismatches |

## Notebook checks

- Decision total
- Facility breakdown
- Records to review
- Excluded or offsetting records
- Source reconciliation
