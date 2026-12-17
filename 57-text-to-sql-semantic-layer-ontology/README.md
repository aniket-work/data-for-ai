# Lesson 57 · Text-to-SQL Is Not Enough: How AI Agents Should Understand Enterprise Data

> **Video:** https://youtu.be/2IsvaUYixlk

Hands-on project for the Data for AI lesson. Alderbrook Industrial Supply is a fictional B2B distributor; all data is synthetic.

A Text-to-SQL query can be valid SQL and still return the wrong business number. This project shows three silent semantic bugs, then fixes them with a semantic layer (dbt Semantic Layer / MetricFlow YAML and Cube YAML) and an enterprise ontology (RDF/OWL, rdflib, SPARQL).

## How the Text-to-SQL side is represented

The "Text-to-SQL + descriptions" queries in `text2sql_demo.py` are fixed, deterministic and reproducible. They represent what a Text-to-SQL generator that sees only the schema and the SQL column comments would write. No language model is called when you run the demo, so every run gives the same numbers. The point is the queries themselves: each one is valid SQL that runs without error, yet returns the wrong business answer.

## Run it

```bash
pip install -r requirements.txt
python setup_data.py                  # builds warehouse.duckdb (5 tables, SQL comments)
python text2sql_demo.py schema        # what a descriptions-only agent sees
python text2sql_demo.py f1            # failure 1: join fan-out inflates Net Revenue
python text2sql_demo.py f2            # failure 2: draft, void and internal invoices leak into Gross Revenue
python text2sql_demo.py f3            # failure 3: group roll-up missed
python text2sql_demo.py active        # Active Customer: same count, different customers
python text2sql_demo.py compare       # scoreboard
python semantic_engine.py defs        # dbt MetricFlow and Cube definitions side by side
python semantic_engine.py query net_revenue --month 2026-11
python semantic_engine.py query net_revenue --month 2026-11 --by region
python semantic_engine.py ontology    # ontology rules, groups, inheritance
python semantic_engine.py query net_revenue --month 2026-11 --group "Northstar Holding"
python semantic_engine.py query net_revenue --month 2026-11 --strategic
python verify.py                      # 39 checks
```

## Results (November 2026)

| Question | Text-to-SQL + descriptions | Semantic layer + ontology |
|---|---|---|
| Net Revenue | 737,000 (join fan-out) | 453,000 |
| Gross Revenue | 624,500 (draft, void, internal) | 478,500 |
| Northstar Holding group Net Revenue | 30,000 (name match only) | 212,500 |
| Active Customers | 9 (2 internal, 2 grace period missed) | 9 (real customers, grace included) |

## Files

- `setup_data.py`: builds `warehouse.duckdb`
- `text2sql_demo.py`: fixed, reproducible descriptions-only Text-to-SQL queries (representing a schema-comments-only SQL generator) versus governed answers
- `semantic_models/revenue.yml`, `metrics/revenue_metrics.yml`: dbt Semantic Layer (MetricFlow) definitions
- `cube_model/invoices.yml`: Cube YAML definitions
- `semantic_engine.py`: compiles the governed MetricFlow filters into fan-out-proof CTE SQL
- `ontology/enterprise.ttl`: enterprise ontology (RDF/OWL)
- `verify.py`: 39 checks
