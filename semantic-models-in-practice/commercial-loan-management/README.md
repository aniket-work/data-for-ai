# Commercial loan management

[![Watch Commercial Loan Management on YouTube](https://i.ytimg.com/vi/tAa4lB4UMM0/maxresdefault.jpg)](https://www.youtube.com/watch?v=tAa4lB4UMM0)

A synthetic credit team needs to choose which active loans to contact at the
September month-end cut. One loan can occur in more than one snapshot, so the
semantic model uses a loan-and-date grain and joins back to applications by
application ID.

The internal rule includes active loans at least 30 days past due. It covers
two loans with $165,000 outstanding principal. North contributes $90,000
and South $75,000. One defaulted loan with $50,000 belongs in a separate queue.

To run the fixture checks, create a Python environment and run
`pip install duckdb==2.0.0 PyYAML==6.0.3`, then run `python verify.py`.
The verifier executes the three declared metrics and the five notebook queries.
The data is fictional and the decision rule is specific to the example.

## Architecture

![Synthetic records flow through Apache OSSIE to the decision in Agentic Analytics.](architecture.png)
