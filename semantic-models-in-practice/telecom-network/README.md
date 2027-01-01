# Which outage needs a field team?

Dispatch on breached restoration commitments.

The semantic grain is one affected subscription and incident window. Apply the configured restoration target to each subscription. Two tickets can refer to the same interrupted service. A single customer can hold two subscriptions with different targets.

Run the synthetic replay with Python 3.12 and install the pinned dependencies
with `python -m pip install duckdb==2.0.0 PyYAML==6.0.3`. Then execute
`python verify.py` for the declared metric and five notebook checks.

The verified total is 2 subscriptions.
Dispatch a field team to the tower with two breached subscriptions.

## Architecture

![Synthetic records flow through Apache OSSIE to the decision in Agentic Analytics.](architecture.png)
