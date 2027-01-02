# Which outage needs a field team?

Dispatch on breached restoration commitments. Apply the configured restoration target to each subscription. Two tickets can refer to the same interrupted service. A single customer can hold two subscriptions with different targets.

This lesson uses synthetic data.

**Verified result** · 2 subscriptions for `breached_subscriptions`.

[![Watch Telecom Network on YouTube](https://i.ytimg.com/vi/NpddAWoGLdg/maxresdefault.jpg)](https://www.youtube.com/watch?v=NpddAWoGLdg)

## Quickstart

Use Git to check out the lesson folder. If you have already cloned the repository, enter the lesson folder and continue with Python setup.

```bash
git clone --branch semantic-models-in-practice --filter=blob:none --sparse https://github.com/aniket-work/data-for-ai.git
cd data-for-ai
git sparse-checkout set semantic-models-in-practice/telecom-network
cd semantic-models-in-practice/telecom-network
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
| T1 | 2 subscriptions |
| T2 | 0 subscriptions |

If the replay fails, compare the model metric, output order, and expected rows before editing the assertions.

## How it works

The decision uses **one affected subscription and incident window**. The Apache OSSIE model defines the calculation. The ontology and mapping give the decision record context in the Agentic Analytics platform.

![Source tables flow through the Apache OSSIE model to the decision workflow](architecture.png)

| File | Role |
| --- | --- |
| [`decision.sql`](decision.sql) | Builds the decision fact from the source tables |
| [`ossie/semantic_model.yaml`](ossie/semantic_model.yaml) | Defines the datasets and decision metric |
| [`ossie/ontology.yaml`](ossie/ontology.yaml) | Defines the business vocabulary |
| [`ossie/mapping.yaml`](ossie/mapping.yaml) | Binds business concepts to model fields |
| [`subscription_incidents.csv`](data/subscription_incidents.csv), [`tickets.csv`](data/tickets.csv) | Synthetic source tables |
| [`checks/expected.json`](checks/expected.json) | Pins the expected metric and grouped totals |
| [`checks/notebooks.json`](checks/notebooks.json) | Pairs every SQL notebook with its expected rows |
| [`verify.py`](verify.py) | Runs the replay and reports mismatches |

## Notebook checks

- Decision total
- Tower breakdown
- Records to review
- Excluded or offsetting records
- Source reconciliation

## Try the result

Dispatch a field team to the tower with two breached subscriptions.
