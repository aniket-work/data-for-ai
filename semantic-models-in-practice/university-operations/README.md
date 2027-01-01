# Which graduation requirements still need attention?

Separate missing credits from pending grades before outreach.

The semantic grain is one student and degree requirement. Credit an approved attempt or accepted transfer course once. A pending grade is its own state. One student can have a missing requirement and a pending grade at the same time.

Run the synthetic replay with Python 3.12 and install the pinned dependencies
with `python -m pip install duckdb==2.0.0 PyYAML==6.0.3`. Then execute
`python verify.py` for the declared metric and five notebook checks.

The verified total is 1 requirements.
Contact the student with the missing requirement and allow the pending result to resolve.

## Architecture

![Synthetic records flow through Apache OSSIE to the decision in Agentic Analytics.](architecture.png)
