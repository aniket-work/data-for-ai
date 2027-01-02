# Which graduation requirements still need attention?

Separate missing credits from pending grades before outreach. Credit an approved attempt or accepted transfer course once. A pending grade is its own state. One student can have a missing requirement and a pending grade at the same time.

This lesson uses synthetic data.

**Verified result** · 1 requirement for `missing_requirements`.

[![Watch University Operations on YouTube](https://i.ytimg.com/vi/Mx9j9uzkQn4/maxresdefault.jpg)](https://www.youtube.com/watch?v=Mx9j9uzkQn4)

## Quickstart

Use Git to check out the lesson folder. If you have already cloned the repository, enter the lesson folder and continue with Python setup.

```bash
git clone --branch semantic-models-in-practice --filter=blob:none --sparse https://github.com/aniket-work/data-for-ai.git
cd data-for-ai
git sparse-checkout set semantic-models-in-practice/university-operations
cd semantic-models-in-practice/university-operations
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
| S1 | 0 requirements |
| S2 | 1 requirement |

If the replay fails, compare the model metric, output order, and expected rows before editing the assertions.

## How it works

The decision uses **one student and degree requirement**. The Apache OSSIE model defines the calculation. The ontology and mapping give the decision record context in the Agentic Analytics platform.

![Source tables flow through the Apache OSSIE model to the decision workflow](architecture.png)

| File | Role |
| --- | --- |
| [`decision.sql`](decision.sql) | Builds the decision fact from the source tables |
| [`ossie/semantic_model.yaml`](ossie/semantic_model.yaml) | Defines the datasets and decision metric |
| [`ossie/ontology.yaml`](ossie/ontology.yaml) | Defines the business vocabulary |
| [`ossie/mapping.yaml`](ossie/mapping.yaml) | Binds business concepts to model fields |
| [`course_attempts.csv`](data/course_attempts.csv), [`program_requirements.csv`](data/program_requirements.csv) | Synthetic source tables |
| [`checks/expected.json`](checks/expected.json) | Pins the expected metric and grouped totals |
| [`checks/notebooks.json`](checks/notebooks.json) | Pairs every SQL notebook with its expected rows |
| [`verify.py`](verify.py) | Runs the replay and reports mismatches |

## Notebook checks

- Decision total
- Student breakdown
- Records to review
- Excluded or offsetting records
- Source reconciliation

## Try the result

Contact the student with the missing requirement and allow the pending result to resolve.
