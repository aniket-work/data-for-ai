# Which production line lost the most time?

Pick the line whose unplanned downtime deserves attention. Merge overlapping unplanned stops before counting their minutes. Planned changeover goes into a separate bucket. Keep first-pass yield independent of availability.

This lesson uses synthetic data.

**Verified result** · 60 minutes for `unplanned_downtime_minutes`.

[![Watch Smart Factory on YouTube](https://i.ytimg.com/vi/DZNkfqH2Fks/maxresdefault.jpg)](https://www.youtube.com/watch?v=DZNkfqH2Fks)

## Quickstart

Use Git to check out the lesson folder. If you have already cloned the repository, enter the lesson folder and continue with Python setup.

```bash
git clone --branch semantic-models-in-practice --filter=blob:none --sparse https://github.com/aniket-work/data-for-ai.git
cd data-for-ai
git sparse-checkout set semantic-models-in-practice/smart-factory
cd semantic-models-in-practice/smart-factory
```

Use Python 3.12. Open the lesson folder containing `verify.py` and run these commands in Bash or Zsh.

```bash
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
| L1 | 45 minutes |
| L2 | 15 minutes |

If the replay fails, compare the model metric, output order, and expected rows before editing the assertions.

## How it works

The decision uses **one machine and shift**. The Apache OSSIE model defines the calculation. The ontology and mapping give the decision record context in the Agentic Analytics platform.

![Source tables flow through the Apache OSSIE model to the decision workflow](architecture.png)

| File | Role |
| --- | --- |
| [`decision.sql`](decision.sql) | Builds the decision fact from the source tables |
| [`ossie/semantic_model.yaml`](ossie/semantic_model.yaml) | Defines the datasets and decision metric |
| [`ossie/ontology.yaml`](ossie/ontology.yaml) | Defines the business vocabulary |
| [`ossie/mapping.yaml`](ossie/mapping.yaml) | Binds business concepts to model fields |
| [`machine_shifts.csv`](data/machine_shifts.csv), [`machine_stops.csv`](data/machine_stops.csv) | Synthetic source tables |
| [`checks/expected.json`](checks/expected.json) | Pins the expected metric and grouped totals |
| [`checks/notebooks.json`](checks/notebooks.json) | Pairs every SQL notebook with its expected rows |
| [`verify.py`](verify.py) | Runs the replay and reports mismatches |

## Notebook checks

- Decision total
- Line breakdown
- Records to review
- Excluded or offsetting records
- Source reconciliation

## Try the result

Investigate the overlapping stop records for Line L1 first.
