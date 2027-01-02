# Which construction milestone needs intervention?

Review forecast variance and identify a permit blocker. Use the current actual cost plus remaining cost and compare it to approved budget. Summing cumulative monthly snapshots overstates the work. A permit can block delivery even with a tracked budget.

This lesson uses synthetic data.

**Verified result** · $210 for `net_forecast_overrun`.

[![Watch Construction Projects on YouTube](https://i.ytimg.com/vi/4Eopfx13AQg/maxresdefault.jpg)](https://www.youtube.com/watch?v=4Eopfx13AQg)

## Quickstart

Use Git to check out the lesson folder. If you have already cloned the repository, enter the lesson folder and continue with Python setup.

```bash
git clone --branch semantic-models-in-practice --filter=blob:none --sparse https://github.com/aniket-work/data-for-ai.git
cd data-for-ai
git sparse-checkout set semantic-models-in-practice/construction-projects
cd semantic-models-in-practice/construction-projects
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
| W1 | $50 |
| W2 | $200 |
| W3 | $-40 |

If the replay fails, compare the model metric, output order, and expected rows before editing the assertions.

## How it works

The decision uses **one work package in the September reporting cut**. The Apache OSSIE model defines the calculation. The ontology and mapping give the decision record context in the Agentic Analytics platform.

![Source tables flow through the Apache OSSIE model to the decision workflow](architecture.png)

| File | Role |
| --- | --- |
| [`decision.sql`](decision.sql) | Builds the decision fact from the source tables |
| [`ossie/semantic_model.yaml`](ossie/semantic_model.yaml) | Defines the datasets and decision metric |
| [`ossie/ontology.yaml`](ossie/ontology.yaml) | Defines the business vocabulary |
| [`ossie/mapping.yaml`](ossie/mapping.yaml) | Binds business concepts to model fields |
| [`change_orders.csv`](data/change_orders.csv), [`work_package_forecasts.csv`](data/work_package_forecasts.csv) | Synthetic source tables |
| [`checks/expected.json`](checks/expected.json) | Pins the expected metric and grouped totals |
| [`checks/notebooks.json`](checks/notebooks.json) | Pairs every SQL notebook with its expected rows |
| [`verify.py`](verify.py) | Runs the replay and reports mismatches |

## Notebook checks

- Decision total
- Work package breakdown
- Records to review
- Excluded or offsetting records
- Source reconciliation

## Try the result

Escalate the structural frame package with the pending permit and largest overrun.
