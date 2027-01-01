# Which passengers need rebooking first?

Create an outreach queue from protected disrupted itineraries.

The semantic grain is one passenger with a disrupted protected itinerary. Build the passenger queue from protected connections. Codeshare marketing labels can repeat a physical leg. Count leg cancellations separately from affected travelers.

Run the synthetic replay with Python 3.12 and install the pinned dependencies
with `python -m pip install duckdb==2.0.0 PyYAML==6.0.3`. Then execute
`python verify.py` for the declared metric and five notebook checks.

The verified total is 2 passengers.
Review the canceled booking and the missed protected connection with passenger services.

## Architecture

![Synthetic records flow through Apache OSSIE to the decision in Agentic Analytics.](architecture.png)
