# Which kitchen has the largest unexplained ingredient loss?

Find where ingredient usage needs review. Compare stock movement to the recipe version used on each order. The fixture deducts returned quantities under its stated reconciliation policy. Keep recorded waste separate from unexplained usage.

This lesson uses synthetic data.

**Verified result** · 225 grams for `unexplained_ingredient_grams`.

[![Watch Restaurant Chain on YouTube](https://i.ytimg.com/vi/7RWPn04tGMk/maxresdefault.jpg)](https://www.youtube.com/watch?v=7RWPn04tGMk)

## Quickstart

Use Git to check out the lesson folder. If you have already cloned the repository, enter the lesson folder and continue with Python setup.

```bash
git clone --branch semantic-models-in-practice --filter=blob:none --sparse https://github.com/aniket-work/data-for-ai.git
cd data-for-ai
git sparse-checkout set semantic-models-in-practice/restaurant-chain
cd semantic-models-in-practice/restaurant-chain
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
| L1 | 200 grams |
| L2 | 25 grams |

If the replay fails, compare the model metric, output order, and expected rows before editing the assertions.

## How it works

The decision uses **one ingredient, location and reporting day**. The Apache OSSIE model defines the calculation. The ontology and mapping give the decision record context in the Agentic Analytics platform.

![Source tables flow through the Apache OSSIE model to the decision workflow](architecture.png)

| File | Role |
| --- | --- |
| [`decision.sql`](decision.sql) | Builds the decision fact from the source tables |
| [`ossie/semantic_model.yaml`](ossie/semantic_model.yaml) | Defines the datasets and decision metric |
| [`ossie/ontology.yaml`](ossie/ontology.yaml) | Defines the business vocabulary |
| [`ossie/mapping.yaml`](ossie/mapping.yaml) | Binds business concepts to model fields |
| [`ingredient_day_movements.csv`](data/ingredient_day_movements.csv), [`orders.csv`](data/orders.csv), [`recipe_versions.csv`](data/recipe_versions.csv) | Synthetic source tables |
| [`checks/expected.json`](checks/expected.json) | Pins the expected metric and grouped totals |
| [`checks/notebooks.json`](checks/notebooks.json) | Pairs every SQL notebook with its expected rows |
| [`verify.py`](verify.py) | Runs the replay and reports mismatches |

## Notebook checks

- Decision total
- Location breakdown
- Records to review
- Excluded or offsetting records
- Source reconciliation

## Try the result

Audit ingredient handling at Location L1 before changing the recipe or order forecast.
