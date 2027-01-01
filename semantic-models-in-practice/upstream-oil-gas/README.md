# Which facility should investigate its lost production?

Locate the facility with the largest deferred volume.

The semantic grain is one well and production day. Compare actual output with the stated well-day baseline. Shared shutdown and well events can overlap. The production gap is measured once at the well-day grain.

Run the synthetic replay with Python 3.12 and install the pinned dependencies
with `python -m pip install duckdb==2.0.0 PyYAML==6.0.3`. Then execute
`python verify.py` for the declared metric and five notebook checks.

The verified total is 220 barrels.
Review the common facility shutdown before assigning a separate well-level cause.

## Architecture

![Synthetic records flow through Apache OSSIE to the decision in Agentic Analytics.](architecture.png)
