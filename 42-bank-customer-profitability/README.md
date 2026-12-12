# Lesson 42: Customer Profitability with an Apache OSSIE Semantic Model, an OSSIE Ontology and OKF (Hands-On)

Video: [https://youtu.be/xlpqzOpjUJo](https://youtu.be/xlpqzOpjUJo) · Part of [Data for AI](../README.md)

Larkhaven Bank is fictional. Every customer, name and number here is synthetic.

## The problem

Which customers make the bank money, why, and what are we allowed to say about them? Three layers answer that together:

| Layer | File | What it holds |
|---|---|---|
| Apache OSSIE semantic model | `models/larkhaven_profitability.semantic_model.yaml` | Datasets mapped to the bank tables, dataset metrics (interest income, fee income, funding cost, servicing cost, credit provision) and the model metric `net_profit = AGG(revenue_lines.total_revenue) - AGG(cost_lines.total_cost)` |
| Apache OSSIE ontology + mapping | `models/larkhaven.ontology.yaml`, `models/larkhaven.mapping.yaml` | Customer, CustomerSegment, Account, BankingProduct, RevenueStream, CostComponent, GovernancePolicy and how they relate, mapped onto the semantic model datasets |
| OKF bundle (Open Knowledge Format v0.3) | `okf/` | Metric definitions, five reporting policies, table notes and a skill that tells AI agents how to answer |

All three OSSIE files pass the official Apache OSSIE validator (`validation/validate.py`, with `--schema ontology/ontology.json` and `--schema ontology/mapping.json`).

## The agent

`agent/agent.py` runs seven visible steps:

1. Read the OKF bundle (policies and their trust tier).
2. A local model (Qwen2.5 7B via llama.cpp) turns the question into a small JSON plan. It never does arithmetic.
3. Walk the ontology from the asked concept to RevenueStream and CostComponent.
4. Check the OKF policies before running anything (approved formula, no contact details).
5. Compile the OSSIE metric to SQL. Revenue and cost are aggregated separately, then combined, so rows are never double counted. The compiler is our teaching helper, not an OSSIE feature.
6. Check the policies again on the result rows (restricted and PEP customers withheld, individuals shown by id, groups under 10 suppressed).
7. Build the answer from the returned rows only, with the cost-of-funds caveat.

The OKF policies carry a machine-readable `x-larkhaven-rule` extension key (OKF allows `x-` keys); that is how the agent evaluates them.

## Run it

```bash
python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
# start any OpenAI-compatible local model server, for example:
# llama-server -m qwen2.5-7b-instruct-q4_k_m.gguf --port 8821
./run-local.sh            # builds the data, runs the gold check, opens the UI on http://127.0.0.1:8822
python ask.py "Who are our 5 most profitable customers, and why?"
```

`verify.py` recomputes net profit straight from the raw tables, without the semantic model, so you can check every number the agent quotes.

## Credits

Apache OSSIE (incubating) is an effort undergoing incubation at The Apache Software Foundation. Incubation is required of all newly accepted projects until a further review indicates that the infrastructure, communications, and decision making process have stabilized in a manner consistent with other successful ASF projects. Apache, OSSIE and the Apache feather logo are trademarks of The Apache Software Foundation. Spec version used: 0.3.0.dev0 (unreleased). OKF: github.com/open-knowledge-format/open-knowledge-format, v0.3.
