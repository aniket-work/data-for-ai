# Which vehicles still need recall service?

Allocate recall outreach between dealerships.

The semantic grain is one eligible vehicle and campaign. Deduplicate completed remedies at vehicle and campaign grain. Use active ownership when contacting customers. Eligibility and completed service remain separate.

Run the synthetic replay with Python 3.12 and install the pinned dependencies
with `python -m pip install duckdb==2.0.0 PyYAML==6.0.3`. Then execute
`python verify.py` for the declared metric and five notebook checks.

The verified total is 2 vehicles.
Assign one outstanding vehicle to each dealer and confirm the current contact record.

## Architecture

![Synthetic records flow through Apache OSSIE to the decision in Agentic Analytics.](architecture.png)
