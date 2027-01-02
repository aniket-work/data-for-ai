# Which hotel rooms need service first?

Plan room allocation and housekeeping using occupancy. Use actual check-in for occupied room-nights. A no-show stays outside occupancy. The out-of-service room stays outside sellable inventory.

This lesson uses synthetic data.

**Verified result** · 2 room-nights for `occupied_room_nights`.

[![Watch Hotel Operations on YouTube](https://i.ytimg.com/vi/OqeTsojV93c/maxresdefault.jpg)](https://www.youtube.com/watch?v=OqeTsojV93c)

## Quickstart

Use Git to check out the lesson folder. If you have already cloned the repository, enter the lesson folder and continue with Python setup.

```bash
git clone --branch semantic-models-in-practice --filter=blob:none --sparse https://github.com/aniket-work/data-for-ai.git
cd data-for-ai
git sparse-checkout set semantic-models-in-practice/hotel-operations
cd semantic-models-in-practice/hotel-operations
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
| P1 | 2 room-nights |

If the replay fails, compare the model metric, output order, and expected rows before editing the assertions.

## How it works

The decision uses **one sellable room-night**. The Apache OSSIE model defines the calculation. The ontology and mapping give the decision record context in the Agentic Analytics platform.

![Source tables flow through the Apache OSSIE model to the decision workflow](architecture.png)

| File | Role |
| --- | --- |
| [`decision.sql`](decision.sql) | Builds the decision fact from the source tables |
| [`ossie/semantic_model.yaml`](ossie/semantic_model.yaml) | Defines the datasets and decision metric |
| [`ossie/ontology.yaml`](ossie/ontology.yaml) | Defines the business vocabulary |
| [`ossie/mapping.yaml`](ossie/mapping.yaml) | Binds business concepts to model fields |
| [`reservations.csv`](data/reservations.csv), [`room_inventory.csv`](data/room_inventory.csv) | Synthetic source tables |
| [`checks/expected.json`](checks/expected.json) | Pins the expected metric and grouped totals |
| [`checks/notebooks.json`](checks/notebooks.json) | Pairs every SQL notebook with its expected rows |
| [`verify.py`](verify.py) | Runs the replay and reports mismatches |

## Notebook checks

- Decision total
- Hotel breakdown
- Records to review
- Excluded or offsetting records
- Source reconciliation

## Try the result

Prioritize the late-checkout room for service and leave the repair room out of allocation.
