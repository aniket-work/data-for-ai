# Lesson 63: How to Build a Data Catalog That AI Agents Can Actually Understand

> **Video:** [Watch Lesson 63 on YouTube](https://youtu.be/MuZaRDjwkHA)

Same warehouse, same eight freight analytics questions, two AI data agents. The **Raw Schema Agent** sees only table
definitions and the vague comments humans left behind. It scores **1 of 8**: it reads a deprecated table, inflates revenue
2.8x with a fan-out join, mixes cents with dollars, guesses a cryptic status code and leaks a restricted driver identifier.
The **Agent-Ready Catalog Agent** discovers machine-readable metadata progressively and validates every plan before it runs:
**8 of 8**, with zero deprecated reads, zero fan-out bugs and zero PII leaks. The example is **Northstar Freight & Logistics**,
a fictional freight company (all data is synthetic).

![Architecture](architecture.png)

~~~
Business question -> search_catalog (ranked cards + trust tiers)
   -> inspect_asset (units, enum maps, grain, freshness, PII; only requested layers)
   -> get_safe_join_path (join keys, cardinality, fan-out guard)
   -> validate_plan (approve, rewrite or block)
   -> SQLite warehouse (only validated SQL runs) -> verified answer + catalog evidence
~~~

## The six warehouse traps

| # | Trap | What the schema shows | What actually happens |
| --- | --- | --- | --- |
| 1 | Deprecated vs certified | ship_fact_legacy: "shipment facts used for revenue reporting" | Frozen 2026-06-30, South and West Q3 rows missing; gold_shipments is certified |
| 2 | Unit trap | freight_cents INTEGER next to surcharge_usd REAL | Q3 legacy freight is 680,000 cents = $6,800.00, not $680,000 |
| 3 | Cryptic status codes | status = 'C' in two tables | 'C' = Cancelled in gold_shipments, 'C' = Completed in carrier_pickups |
| 4 | Fan-out join | gold_shipments 1:N shipment_legs | Summing invoice_usd after the join inflates Q3 revenue from $10,000 to $28,000 (2.8x) |
| 5 | PII governance | driver_ssn_raw beside driver_id_masked | driver_ssn_raw is restricted; analytics must use driver_id_masked |
| 6 | Stale staging | stg_invoices_raw: "latest raw invoices" | Freshness SLA failed (last load 2026-09-12), duplicates and mixed units |

## The six layers of an agent-ready catalog

1. **Trust tier and lifecycle:** certified_gold, deprecated with superseded_by, staging_unverified.
2. **Business glossary and column contracts:** semantic description, unit, enum map, grain and metric rules.
3. **Explicit join graph and cardinality:** 1:N fan-out guards and pre-aggregate rules.
4. **Freshness SLA, data quality metrics and column-level lineage.**
5. **Governance and PII classification:** pii_restricted columns with safe alternative columns.
6. **Verified query patterns and negative anti-patterns.**

Progressive discovery keeps context compact: the full catalog is about 2,426 tokens, while the catalog agent uses a few
hundred tokens per question (about 344 on average).

## Scorecard

| Metric | Raw Schema Agent | Agent-Ready Catalog Agent |
| --- | --- | --- |
| Tasks passed | 1 / 8 | 8 / 8 |
| Deprecated table reads | 3 | 0 |
| Fan-out bugs | 1 | 0 |
| PII leaks | 1 | 0 |
| Stale staging reads | 1 | 0 |

## Files

| File | Purpose |
| --- | --- |
| setup_data.py | Builds the synthetic SQLite warehouse warehouse.db (7 tables with the six traps) |
| catalog.py | Builds catalog.json (7 assets x 6 layers) and the progressive discovery API: search_catalog, inspect_asset, get_safe_join_path, validate_plan |
| agents.py | The eight freight analytics tasks, the Raw Schema Agent, the Agent-Ready Catalog Agent and the grader |
| benchmark.py | Terminal views: traps, schema, catalog NAME, discover T1..T8, inspect T1..T8, validate, scorecard |
| verify.py | 157 automated checks over the warehouse traps, catalog layers, discovery API, validator and benchmark |

## Run it

~~~
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python setup_data.py                          # build the synthetic warehouse
python catalog.py build                       # build the agent-ready catalog
python benchmark.py traps                     # the six catalog traps
python benchmark.py schema                    # what the Raw Schema Agent sees
python benchmark.py catalog gold_shipments    # the six catalog layers of one asset
python benchmark.py discover T5               # progressive discovery trace (fan-out rewrite)
python benchmark.py inspect T1                # task deep dive, both agents (T1 to T8)
python benchmark.py validate                  # raw plans checked by validate_plan
python benchmark.py scorecard                 # full 8 task head to head scorecard
python verify.py                              # ALL CHECKS PASSED: 157/157
~~~

## The study behind the lesson

Lei et al., *Spider 2.0: Evaluating Language Models on Real-World Enterprise Text-to-SQL Workflows* (arXiv:2411.07763,
ICLR 2025 Oral). Spider 2.0 has 632 real-world text-to-SQL workflow problems derived from enterprise-level database use
cases; its databases often contain over 1,000 columns, and solving its problems frequently requires understanding and
searching through database metadata. A code agent framework based on o1-preview solved 21.3% of the tasks, compared with
91.2% on Spider 1.0 and 73.0% on BIRD.

## Honest notes

The warehouse, the catalog, the discovery API, the plan validator, both agents and the benchmark are real and run locally
in Python with SQLite. **No language model is called.** Both agents use a deterministic router, which isolates the effect of
the catalog design. Northstar Freight & Logistics is fictional and all data is synthetic.
