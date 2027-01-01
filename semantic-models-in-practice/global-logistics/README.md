# Which inbound order should we expedite?

Choose a delivery commitment to expedite.

The semantic grain is one order line and destination. Roll split-container receipts up to the order line. A late completed delivery has zero open quantity. A partial receipt still needs follow-up.

Run the synthetic replay with Python 3.12 and install the pinned dependencies
with `python -m pip install duckdb==2.0.0 PyYAML==6.0.3`. Then execute
`python verify.py` for the declared metric and five notebook checks.

The verified total is 25 units.
Expedite the 25 missing units headed to Warehouse W2.

## Architecture

![Synthetic records flow through Apache OSSIE to the decision in Agentic Analytics.](architecture.png)
