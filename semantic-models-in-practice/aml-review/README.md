# Which alerts belong in the same analyst case?

Consolidate duplicate alerts and prioritize human review. Deduplicate alerts by underlying case evidence and match mirrored transfer rows by the fixture transaction key. Observed exposure is a triage measure. It does not establish wrongdoing.

This lesson uses synthetic data.

**Verified result** · $1,400 for `unique_case_exposure`.

[![Watch AML Review on YouTube](https://i.ytimg.com/vi/qU7UB5MNMtY/maxresdefault.jpg)](https://www.youtube.com/watch?v=qU7UB5MNMtY)

## Quickstart

Use Git to check out the lesson folder. If you have already cloned the repository, enter the lesson folder and continue with Python setup.

```bash
git clone --branch semantic-models-in-practice --filter=blob:none --sparse https://github.com/aniket-work/data-for-ai.git
cd data-for-ai
git sparse-checkout set semantic-models-in-practice/aml-review
cd semantic-models-in-practice/aml-review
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
| C1 | $900 |
| C2 | $500 |

If the replay fails, compare the model metric, output order, and expected rows before editing the assertions.

## How it works

The decision uses **one case and unique underlying transaction group**. The Apache OSSIE model defines the calculation. The ontology and mapping give the decision record context in the Agentic Analytics platform.

![Source tables flow through the Apache OSSIE model to the decision workflow](architecture.png)

| File | Role |
| --- | --- |
| [`decision.sql`](decision.sql) | Builds the decision fact from the source tables |
| [`ossie/semantic_model.yaml`](ossie/semantic_model.yaml) | Defines the datasets and decision metric |
| [`ossie/ontology.yaml`](ossie/ontology.yaml) | Defines the business vocabulary |
| [`ossie/mapping.yaml`](ossie/mapping.yaml) | Binds business concepts to model fields |
| [`account_owners.csv`](data/account_owners.csv), [`screening_alerts.csv`](data/screening_alerts.csv), [`transfers.csv`](data/transfers.csv) | Synthetic source tables |
| [`checks/expected.json`](checks/expected.json) | Pins the expected metric and grouped totals |
| [`checks/notebooks.json`](checks/notebooks.json) | Pairs every SQL notebook with its expected rows |
| [`verify.py`](verify.py) | Runs the replay and reports mismatches |

## Notebook checks

- Decision total
- Case breakdown
- Records to review
- Excluded or offsetting records
- Source reconciliation

## Try the result

Have an analyst inspect the case evidence and ownership context before a separate reporting decision.
