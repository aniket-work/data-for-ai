# Which picking wave needs extra capacity?

Rebalance picking before the next carrier cutoff.

The semantic grain is one fulfillment line at its promised cutoff. Measure open units from fulfilled quantities. A robot retry or reassignment does not add a new order line. Keep utilization apart from shipped units.

Run the synthetic replay with Python 3.12 and install the pinned dependencies
with `python -m pip install duckdb==2.0.0 PyYAML==6.0.3`. Then execute
`python verify.py` for the declared metric and five notebook checks.

The verified total is 3 units.
Give the earlier wave attention first and move spare capacity to the remaining wave.

## Architecture

![Synthetic records flow through Apache OSSIE to the decision in Agentic Analytics.](architecture.png)
