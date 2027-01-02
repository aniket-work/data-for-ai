# Which vehicles still need recall service?

Allocate recall outreach between dealerships. Deduplicate completed remedies at vehicle and campaign grain. Use active ownership when contacting customers. Eligibility and completed service remain separate.

This lesson uses synthetic data.

**Verified result** · 2 vehicles for `outstanding_recall_vehicles`.

[![Watch Vehicle Lifecycle on YouTube](https://i.ytimg.com/vi/VXP89kKOtf4/maxresdefault.jpg)](https://www.youtube.com/watch?v=VXP89kKOtf4)

## Quickstart

Use Git to check out the lesson folder. If you have already cloned the repository, enter the lesson folder and continue with Python setup.

```bash
git clone --branch semantic-models-in-practice --filter=blob:none --sparse https://github.com/aniket-work/data-for-ai.git
cd data-for-ai
git sparse-checkout set semantic-models-in-practice/vehicle-lifecycle
cd semantic-models-in-practice/vehicle-lifecycle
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
| D1 | 1 vehicle |
| D2 | 1 vehicle |

If the replay fails, compare the model metric, output order, and expected rows before editing the assertions.

## How it works

The decision uses **one eligible vehicle and campaign**. The Apache OSSIE model defines the calculation. The ontology and mapping give the decision record context in the Agentic Analytics platform.

![Source tables flow through the Apache OSSIE model to the decision workflow](architecture.png)

| File | Role |
| --- | --- |
| [`decision.sql`](decision.sql) | Builds the decision fact from the source tables |
| [`ossie/semantic_model.yaml`](ossie/semantic_model.yaml) | Defines the datasets and decision metric |
| [`ossie/ontology.yaml`](ossie/ontology.yaml) | Defines the business vocabulary |
| [`ossie/mapping.yaml`](ossie/mapping.yaml) | Binds business concepts to model fields |
| [`ownership_changes.csv`](data/ownership_changes.csv), [`recall_eligibility.csv`](data/recall_eligibility.csv), [`vehicle_remedies.csv`](data/vehicle_remedies.csv) | Synthetic source tables |
| [`checks/expected.json`](checks/expected.json) | Pins the expected metric and grouped totals |
| [`checks/notebooks.json`](checks/notebooks.json) | Pairs every SQL notebook with its expected rows |
| [`verify.py`](verify.py) | Runs the replay and reports mismatches |

## Notebook checks

- Decision total
- Dealer breakdown
- Records to review
- Excluded or offsetting records
- Source reconciliation

## Try the result

Assign one outstanding vehicle to each dealer and confirm the current contact record.
