# Which station had the greatest customer impact?

Prioritize maintenance review using customer impact. Count a point once per interrupted minute, even across overlapping incident logs. Exclude the scheduled maintenance window from this unplanned impact measure.

This lesson uses synthetic data.

**Verified result** · 70 customer-minutes for `customer_interruption_minutes`.

[![Watch Electricity Grid on YouTube](https://i.ytimg.com/vi/C1yP0M4F6xk/maxresdefault.jpg)](https://www.youtube.com/watch?v=C1yP0M4F6xk)

## Quickstart

Use Git to check out the lesson folder. If you have already cloned the repository, enter the lesson folder and continue with Python setup.

```bash
git clone --branch semantic-models-in-practice --filter=blob:none --sparse https://github.com/aniket-work/data-for-ai.git
cd data-for-ai
git sparse-checkout set semantic-models-in-practice/electricity-grid
cd semantic-models-in-practice/electricity-grid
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
| Northern | 60 customer-minutes |
| Southern | 10 customer-minutes |

If the replay fails, compare the model metric, output order, and expected rows before editing the assertions.

## How it works

The decision uses **one service point and interrupted minute**. The Apache OSSIE model defines the calculation. The ontology and mapping give the decision record context in the Agentic Analytics platform.

![Source tables flow through the Apache OSSIE model to the decision workflow](architecture.png)

| File | Role |
| --- | --- |
| [`decision.sql`](decision.sql) | Builds the decision fact from the source tables |
| [`ossie/semantic_model.yaml`](ossie/semantic_model.yaml) | Defines the datasets and decision metric |
| [`ossie/ontology.yaml`](ossie/ontology.yaml) | Defines the business vocabulary |
| [`ossie/mapping.yaml`](ossie/mapping.yaml) | Binds business concepts to model fields |
| [`service_interruptions.csv`](data/service_interruptions.csv) | Synthetic source tables |
| [`checks/expected.json`](checks/expected.json) | Pins the expected metric and grouped totals |
| [`checks/notebooks.json`](checks/notebooks.json) | Pairs every SQL notebook with its expected rows |
| [`verify.py`](verify.py) | Runs the replay and reports mismatches |

## Notebook checks

- Decision total
- Station breakdown
- Records to review
- Excluded or offsetting records
- Source reconciliation

## Try the result

Review the Northern station’s highest-impact equipment history.
