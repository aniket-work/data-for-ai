# Which claims need attention first?

Assign overdue claims and route review indicators to an adjuster. Count overdue unsettled claims once. Payments and referral flags are separate evidence. Multiple flags on a claim open one human review item.

This lesson uses synthetic data.

**Verified result** · 2 claims for `overdue_claims`.

[![Watch Insurance Claims on YouTube](https://i.ytimg.com/vi/E4WXldWPJkw/maxresdefault.jpg)](https://www.youtube.com/watch?v=E4WXldWPJkw)

## Quickstart

Use Git to check out the lesson folder. If you have already cloned the repository, enter the lesson folder and continue with Python setup.

```bash
git clone --branch semantic-models-in-practice --filter=blob:none --sparse https://github.com/aniket-work/data-for-ai.git
cd data-for-ai
git sparse-checkout set semantic-models-in-practice/insurance-claims
cd semantic-models-in-practice/insurance-claims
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
| A01 | 1 claim |
| A02 | 1 claim |

If the replay fails, compare the model metric, output order, and expected rows before editing the assertions.

## How it works

The decision uses **one claim at the reporting cut**. The Apache OSSIE model defines the calculation. The ontology and mapping give the decision record context in the Agentic Analytics platform.

![Source tables flow through the Apache OSSIE model to the decision workflow](architecture.png)

| File | Role |
| --- | --- |
| [`decision.sql`](decision.sql) | Builds the decision fact from the source tables |
| [`ossie/semantic_model.yaml`](ossie/semantic_model.yaml) | Defines the datasets and decision metric |
| [`ossie/ontology.yaml`](ossie/ontology.yaml) | Defines the business vocabulary |
| [`ossie/mapping.yaml`](ossie/mapping.yaml) | Binds business concepts to model fields |
| [`claim_payments.csv`](data/claim_payments.csv), [`claim_referrals.csv`](data/claim_referrals.csv), [`claim_snapshot.csv`](data/claim_snapshot.csv) | Synthetic source tables |
| [`checks/expected.json`](checks/expected.json) | Pins the expected metric and grouped totals |
| [`checks/notebooks.json`](checks/notebooks.json) | Pairs every SQL notebook with its expected rows |
| [`verify.py`](verify.py) | Runs the replay and reports mismatches |

## Notebook checks

- Decision total
- Adjuster breakdown
- Records to review
- Excluded or offsetting records
- Source reconciliation

## Try the result

Give both adjusters their overdue claim. Review the flagged claim without treating the flags as proof of fraud.
