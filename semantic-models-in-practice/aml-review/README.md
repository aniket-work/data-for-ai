# Which alerts belong in the same analyst case?

Consolidate duplicate alerts and prioritize human review.

The semantic grain is one case and unique underlying transaction group. Deduplicate alerts by underlying case evidence and match mirrored transfer rows by the fixture transaction key. Observed exposure is a triage measure. It does not establish wrongdoing.

Run the synthetic replay with Python 3.12 and install the pinned dependencies
with `python -m pip install duckdb==2.0.0 PyYAML==6.0.3`. Then execute
`python verify.py` for the declared metric and five notebook checks.

The verified total is 1,400 dollars.
Have an analyst inspect the case evidence and ownership context before a separate reporting decision.

## Architecture

![Synthetic records flow through Apache OSSIE to the decision in Agentic Analytics.](architecture.png)
