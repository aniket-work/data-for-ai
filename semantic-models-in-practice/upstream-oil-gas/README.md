# Which facility should investigate its lost production?

Locate the facility with the largest deferred volume. Compare actual output with the stated well-day baseline. Shared shutdown and well events can overlap. The production gap is measured once at the well-day grain.

This lesson uses synthetic data.

**Verified result** · 220 barrels for `deferred_production_barrels`.

[![Watch Upstream Oil Gas on YouTube](https://i.ytimg.com/vi/5KMak6rnlUk/maxresdefault.jpg)](https://www.youtube.com/watch?v=5KMak6rnlUk)

## Quickstart

Use Git to check out the lesson folder. If you have already cloned the repository, enter the lesson folder and continue with Python setup.

```bash
git clone --branch semantic-models-in-practice --filter=blob:none --sparse https://github.com/aniket-work/data-for-ai.git
cd data-for-ai
git sparse-checkout set semantic-models-in-practice/upstream-oil-gas
cd semantic-models-in-practice/upstream-oil-gas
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
| P1 | 190 barrels |
| P2 | 30 barrels |

If the replay fails, compare the model metric, output order, and expected rows before editing the assertions.

## How it works

The decision uses **one well and production day**. The Apache OSSIE model defines the calculation. The ontology and mapping give the decision record context in the Agentic Analytics platform.

![Source tables flow through the Apache OSSIE model to the decision workflow](architecture.png)

| File | Role |
| --- | --- |
| [`decision.sql`](decision.sql) | Builds the decision fact from the source tables |
| [`ossie/semantic_model.yaml`](ossie/semantic_model.yaml) | Defines the datasets and decision metric |
| [`ossie/ontology.yaml`](ossie/ontology.yaml) | Defines the business vocabulary |
| [`ossie/mapping.yaml`](ossie/mapping.yaml) | Binds business concepts to model fields |
| [`asset_outages.csv`](data/asset_outages.csv), [`well_day_output.csv`](data/well_day_output.csv) | Synthetic source tables |
| [`checks/expected.json`](checks/expected.json) | Pins the expected metric and grouped totals |
| [`checks/notebooks.json`](checks/notebooks.json) | Pairs every SQL notebook with its expected rows |
| [`verify.py`](verify.py) | Runs the replay and reports mismatches |

## Notebook checks

- Decision total
- Facility breakdown
- Records to review
- Excluded or offsetting records
- Source reconciliation

## Try the result

Review the common facility shutdown before assigning a separate well-level cause.
