# Which invoices need review before payment?

Triage unresolved approval and receipt holds.

The semantic grain is one invoice line. Aggregate split receipts by order line before comparing to billed quantity. A missing approval differs from a receipt mismatch. A documented approved exception clears this synthetic control.

Run the synthetic replay with Python 3.12 and install the pinned dependencies
with `python -m pip install duckdb==2.0.0 PyYAML==6.0.3`. Then execute
`python verify.py` for the declared metric and five notebook checks.

The verified total is 2 invoice lines.
Route one hold to the receipt team and one to the approval queue.

## Architecture

![Synthetic records flow through Apache OSSIE to the decision in Agentic Analytics.](architecture.png)
