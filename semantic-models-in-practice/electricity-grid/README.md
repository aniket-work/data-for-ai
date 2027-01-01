# Which station had the greatest customer impact?

Prioritize maintenance review using customer impact.

The semantic grain is one service point and interrupted minute. Count a point once per interrupted minute, even across overlapping incident logs. Exclude the scheduled maintenance window from this unplanned impact measure.

Run the synthetic replay with Python 3.12 and install the pinned dependencies
with `python -m pip install duckdb==2.0.0 PyYAML==6.0.3`. Then execute
`python verify.py` for the declared metric and five notebook checks.

The verified total is 70 customer-minutes.
Review the Northern station’s highest-impact equipment history.

## Architecture

![Synthetic records flow through Apache OSSIE to the decision in Agentic Analytics.](architecture.png)
