# Which inbound order should we expedite?

Choose a delivery commitment to expedite. Roll split-container receipts up to the order line. A late completed delivery has zero open quantity. A partial receipt still needs follow-up.

This lesson uses synthetic data.

**Verified result** · 25 units for `open_inbound_units`.

[![Watch Global Logistics on YouTube](https://i.ytimg.com/vi/EIYiprYG9-4/maxresdefault.jpg)](https://www.youtube.com/watch?v=EIYiprYG9-4)

## Quickstart

Use Git to check out the lesson folder. If you have already cloned the repository, enter the lesson folder and continue with Python setup.

```bash
git clone --branch semantic-models-in-practice --filter=blob:none --sparse https://github.com/aniket-work/data-for-ai.git
cd data-for-ai
git sparse-checkout set semantic-models-in-practice/global-logistics
cd semantic-models-in-practice/global-logistics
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
| W1 | 0 units |
| W2 | 25 units |

If the replay fails, compare the model metric, output order, and expected rows before editing the assertions.

## How it works

The decision uses **one order line and destination**. The Apache OSSIE model defines the calculation. The ontology and mapping give the decision record context in the Agentic Analytics platform.

![Source tables flow through the Apache OSSIE model to the decision workflow](architecture.png)

| File | Role |
| --- | --- |
| [`decision.sql`](decision.sql) | Builds the decision fact from the source tables |
| [`ossie/semantic_model.yaml`](ossie/semantic_model.yaml) | Defines the datasets and decision metric |
| [`ossie/ontology.yaml`](ossie/ontology.yaml) | Defines the business vocabulary |
| [`ossie/mapping.yaml`](ossie/mapping.yaml) | Binds business concepts to model fields |
| [`delivery_commitments.csv`](data/delivery_commitments.csv), [`warehouse_receipts.csv`](data/warehouse_receipts.csv) | Synthetic source tables |
| [`checks/expected.json`](checks/expected.json) | Pins the expected metric and grouped totals |
| [`checks/notebooks.json`](checks/notebooks.json) | Pairs every SQL notebook with its expected rows |
| [`verify.py`](verify.py) | Runs the replay and reports mismatches |

## Notebook checks

- Decision total
- Warehouse breakdown
- Records to review
- Excluded or offsetting records
- Source reconciliation

## Try the result

Expedite the 25 missing units headed to Warehouse W2.
