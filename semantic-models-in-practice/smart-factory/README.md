# Which production line lost the most time?

Pick the line whose unplanned downtime deserves attention.

The semantic grain is one machine and shift. Merge overlapping unplanned stops before counting their minutes. Planned changeover goes into a separate bucket. Keep first-pass yield independent of availability.

Run the synthetic replay with Python 3.12 and install the pinned dependencies
with `python -m pip install duckdb==2.0.0 PyYAML==6.0.3`. Then execute
`python verify.py` for the declared metric and five notebook checks.

The verified total is 60 minutes.
Investigate the overlapping stop records for Line L1 first.

## Architecture

![Synthetic records flow through Apache OSSIE to the decision in Agentic Analytics.](architecture.png)
