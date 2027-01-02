# Which passengers need rebooking first?

Create an outreach queue from protected disrupted itineraries. Build the passenger queue from protected connections. Codeshare marketing labels can repeat a physical leg. Count leg cancellations separately from affected travelers.

This lesson uses synthetic data.

**Verified result** · 2 passengers for `passengers_for_recovery`.

[![Watch Airline Operations on YouTube](https://i.ytimg.com/vi/JP8y8yUgH6M/maxresdefault.jpg)](https://www.youtube.com/watch?v=JP8y8yUgH6M)

## Quickstart

Use Git to check out the lesson folder. If you have already cloned the repository, enter the lesson folder and continue with Python setup.

```bash
git clone --branch semantic-models-in-practice --filter=blob:none --sparse https://github.com/aniket-work/data-for-ai.git
cd data-for-ai
git sparse-checkout set semantic-models-in-practice/airline-operations
cd semantic-models-in-practice/airline-operations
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
| missed | 1 passenger |
| cancelled | 1 passenger |

If the replay fails, compare the model metric, output order, and expected rows before editing the assertions.

## How it works

The decision uses **one passenger with a disrupted protected itinerary**. The Apache OSSIE model defines the calculation. The ontology and mapping give the decision record context in the Agentic Analytics platform.

![Source tables flow through the Apache OSSIE model to the decision workflow](architecture.png)

| File | Role |
| --- | --- |
| [`decision.sql`](decision.sql) | Builds the decision fact from the source tables |
| [`ossie/semantic_model.yaml`](ossie/semantic_model.yaml) | Defines the datasets and decision metric |
| [`ossie/ontology.yaml`](ossie/ontology.yaml) | Defines the business vocabulary |
| [`ossie/mapping.yaml`](ossie/mapping.yaml) | Binds business concepts to model fields |
| [`flight_legs.csv`](data/flight_legs.csv), [`marketing_flights.csv`](data/marketing_flights.csv), [`passenger_connections.csv`](data/passenger_connections.csv) | Synthetic source tables |
| [`checks/expected.json`](checks/expected.json) | Pins the expected metric and grouped totals |
| [`checks/notebooks.json`](checks/notebooks.json) | Pairs every SQL notebook with its expected rows |
| [`verify.py`](verify.py) | Runs the replay and reports mismatches |

## Notebook checks

- Decision total
- Disruption breakdown
- Records to review
- Excluded or offsetting records
- Source reconciliation

## Try the result

Review the canceled booking and the missed protected connection with passenger services.
