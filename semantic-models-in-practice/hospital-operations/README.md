# Which ward has room for the next admission?

Find staffed capacity at the shift cutoff.

The semantic grain is one staffed bed at the shift cutoff. A transfer ends one bed assignment and starts another at the cutoff. A planned discharge does not free a bed. The denominator includes staffed beds only.

Run the synthetic replay with Python 3.12 and install the pinned dependencies
with `python -m pip install duckdb==2.0.0 PyYAML==6.0.3`. Then execute
`python verify.py` for the declared metric and five notebook checks.

The verified total is 2 beds.
Review East’s staffed capacity and confirm handoff readiness before assigning a patient.

## Architecture

![Synthetic records flow through Apache OSSIE to the decision in Agentic Analytics.](architecture.png)
