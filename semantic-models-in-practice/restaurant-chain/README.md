# Which kitchen has the largest unexplained ingredient loss?

Find where ingredient usage needs review.

The semantic grain is one ingredient, location and reporting day. Compare stock movement to the recipe version used on each order. The fixture deducts returned quantities under its stated reconciliation policy. Keep recorded waste separate from unexplained usage.

Run the synthetic replay with Python 3.12 and install the pinned dependencies
with `python -m pip install duckdb==2.0.0 PyYAML==6.0.3`. Then execute
`python verify.py` for the declared metric and five notebook checks.

The verified total is 225 grams.
Audit ingredient handling at Location L1 before changing the recipe or order forecast.

## Architecture

![Synthetic records flow through Apache OSSIE to the decision in Agentic Analytics.](architecture.png)
