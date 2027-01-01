# Which vacant unit can we lease next?

Separate ready vacancy from repair holds.

The semantic grain is one rentable unit-day. Use effective lease dates and a unit-day denominator. Overlapping leases must not count twice. Exclude the repair hold from rentable supply.

Run the synthetic replay with Python 3.12 and install the pinned dependencies
with `python -m pip install duckdb==2.0.0 PyYAML==6.0.3`. Then execute
`python verify.py` for the declared metric and five notebook checks.

The verified total is 1 units.
Prioritize the available vacancy in Building B2 and track the repair hold separately.

## Architecture

![Synthetic records flow through Apache OSSIE to the decision in Agentic Analytics.](architecture.png)
