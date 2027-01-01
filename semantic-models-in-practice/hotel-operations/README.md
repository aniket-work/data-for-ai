# Which hotel rooms need service first?

Plan room allocation and housekeeping using occupancy.

The semantic grain is one sellable room-night. Use actual check-in for occupied room-nights. A no-show stays outside occupancy. The out-of-service room stays outside sellable inventory.

Run the synthetic replay with Python 3.12 and install the pinned dependencies
with `python -m pip install duckdb==2.0.0 PyYAML==6.0.3`. Then execute
`python verify.py` for the declared metric and five notebook checks.

The verified total is 2 room-nights.
Prioritize the late-checkout room for service and leave the repair room out of allocation.

## Architecture

![Synthetic records flow through Apache OSSIE to the decision in Agentic Analytics.](architecture.png)
