# Which ward has room for the next admission?

Find staffed capacity at the shift cutoff. A transfer ends one bed assignment and starts another at the cutoff. A planned discharge does not free a bed. The denominator includes staffed beds only.

This lesson uses synthetic data.

**Verified result** · 2 beds for `occupied_beds`.

[![Watch Hospital Operations on YouTube](https://i.ytimg.com/vi/4NNeGAIAK5w/maxresdefault.jpg)](https://www.youtube.com/watch?v=4NNeGAIAK5w)

## Quickstart

Use Git to check out the lesson folder. If you have already cloned the repository, enter the lesson folder and continue with Python setup.

```bash
git clone --branch semantic-models-in-practice --filter=blob:none --sparse https://github.com/aniket-work/data-for-ai.git
cd data-for-ai
git sparse-checkout set semantic-models-in-practice/hospital-operations
cd semantic-models-in-practice/hospital-operations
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
| East | 0 beds |
| West | 2 beds |

If the replay fails, compare the model metric, output order, and expected rows before editing the assertions.

## How it works

The decision uses **one staffed bed at the shift cutoff**. The Apache OSSIE model defines the calculation. The ontology and mapping give the decision record context in the Agentic Analytics platform.

![Source tables flow through the Apache OSSIE model to the decision workflow](architecture.png)

| File | Role |
| --- | --- |
| [`decision.sql`](decision.sql) | Builds the decision fact from the source tables |
| [`ossie/semantic_model.yaml`](ossie/semantic_model.yaml) | Defines the datasets and decision metric |
| [`ossie/ontology.yaml`](ossie/ontology.yaml) | Defines the business vocabulary |
| [`ossie/mapping.yaml`](ossie/mapping.yaml) | Binds business concepts to model fields |
| [`bed_assignments.csv`](data/bed_assignments.csv), [`staffed_beds.csv`](data/staffed_beds.csv) | Synthetic source tables |
| [`checks/expected.json`](checks/expected.json) | Pins the expected metric and grouped totals |
| [`checks/notebooks.json`](checks/notebooks.json) | Pairs every SQL notebook with its expected rows |
| [`verify.py`](verify.py) | Runs the replay and reports mismatches |

## Notebook checks

- Decision total
- Ward breakdown
- Records to review
- Excluded or offsetting records
- Source reconciliation

## Try the result

Review East’s staffed capacity and confirm handoff readiness before assigning a patient.
