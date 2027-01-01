# Which claims need attention first?

Assign overdue claims and route review indicators to an adjuster.

The semantic grain is one claim at the reporting cut. Count overdue unsettled claims once. Payments and referral flags are separate evidence. Multiple flags on a claim open one human review item.

Run the synthetic replay with Python 3.12 and install the pinned dependencies
with `python -m pip install duckdb==2.0.0 PyYAML==6.0.3`. Then execute
`python verify.py` for the declared metric and five notebook checks.

The verified total is 2 claims.
Give both adjusters their overdue claim. Review the flagged claim without treating the flags as proof of fraud.

## Architecture

![Synthetic records flow through Apache OSSIE to the decision in Agentic Analytics.](architecture.png)
