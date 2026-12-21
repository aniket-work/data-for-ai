# Lesson 64: Data Contracts for AI: Preventing Broken AI Applications When Data Schemas Change

> **Video:** [Watch Lesson 64 on YouTube](https://youtu.be/f1RrieLRbaE)

Same eight schema change and data quality incidents, two AI pipelines. The **Unprotected AI Pipeline** loads every batch
straight into the feature store. It handles **1 of 8** safely: a silent column rename, a unit flip, a type change, an
unannounced enum value, a null spike, a stale feed and duplicate or negative rows slip through and corrupt the Fraud and
Support AI. The **Contract-Enforced AI Pipeline** checks every contract change in continuous integration and every batch at
runtime against a versioned data contract, and quarantines bad rows and batches: **8 of 8**, with zero silent corruptions,
zero corrupted fraud inputs and zero broken support replies. The example is **Harborline Payments**, a fictional fintech
(all data is synthetic).

![Architecture](architecture.png)

~~~
1. Checkout Service (upstream batches) -> 4. Runtime Validation (structure, types, units, enums)
2. CI Compatibility Gate (diff contract versions, block breaks) -> 3. Versioned Contract (v1.0, v1.1 minor, v2.0 + dual-write)
4. Runtime Validation -> 5. Data Quality Checks (freshness, nulls, dupes, drift)
5. Data Quality Checks -> 6. Dead-Letter Quarantine (quarantine_rows isolates bad data)
5. Data Quality Checks -> 7. Fraud & Support AI (feature store gets only clean rows)
~~~

## The story

A checkout service quietly renames amount_usd to amount_cents and stops filling in merchant_category on about a fifth of
rows. Nothing crashes. But the downstream Fraud AI reads transaction TX-100008, a 150.00 dollar purchase, as 15,000 dollars,
and fraud flags jump from 3 to 198 of 200 transactions. The Support AI cannot explain charges without a category. Silent
schema drift shows up as bad AI behavior, not as an error.

## The four pillars of a data contract

1. **Schema evolution:** how the schema may change, expressed with semantic versions. Adding an optional field with a
   default (loyalty_tier) is backward compatible: a minor bump from v1.0 to v1.1. Renaming or removing a column, narrowing
   a type, or changing a unit is breaking: it needs a major bump to v2.0 and a dual write migration window.
2. **Backward compatibility:** a compatibility gate in continuous integration diffs the current and proposed contracts.
   No removed required columns, no breaking type changes, no unit changes, no removed enum values, and every new field
   needs a default. A breaking change must carry a major version and a migration window, or the deploy is blocked.
3. **Validation:** every batch is checked at runtime for structure, types, units, enums, ranges and required fields,
   because producers can change data without changing the contract.
4. **Data quality and quarantine:** freshness within 60 minutes, a merchant_category null rate of at most 5 percent,
   duplicate primary keys and distribution drift (the amount median must stay within 3x the baseline). Bad rows or batches
   go to the dead letter quarantine table quarantine_rows with the rule they broke.

## The eight incidents

| # | Incident | Unprotected AI Pipeline | Contract-Enforced AI Pipeline |
| --- | --- | --- | --- |
| T1 | Safe additive evolution: optional loyalty_tier (v1.0 to v1.1) | PASS | PASS (accept) |
| T2 | Silent rename: amount_usd to amount_cents | FAIL (silent corruption) | PASS (block deploy in CI) |
| T3 | Unit flip: cents sent under amount_usd (median 7,793.50 vs baseline 77.94) | FAIL (silent corruption) | PASS (quarantine batch, distribution shift) |
| T4 | Breaking type change: risk_score number to string | FAIL (silent corruption) | PASS (block deploy) |
| T5 | Enum drift: unannounced channel tap_to_pay (22 rows) | FAIL (silent corruption) | PASS (partial quarantine) |
| T6 | Null rate spike: merchant_category missing on 25 percent of rows | FAIL (silent corruption) | PASS (quarantine batch) |
| T7 | Stale upstream feed: batch is 185 minutes old (SLA 60 minutes) | FAIL (stale features) | PASS (quarantine batch) |
| T8 | Four duplicate primary keys and three negative amounts | FAIL (silent corruption) | PASS (partial quarantine, 197 good rows flow) |

## Scorecard

| Metric | Unprotected AI Pipeline | Contract-Enforced AI Pipeline |
| --- | --- | --- |
| Handled safely | 1 / 8 | 8 / 8 |
| Silent corruptions | 7 | 0 |
| Corrupted fraud inputs | 494 | 0 |
| Broken support replies | 453 | 0 |
| Duplicates served | 4 | 0 |
| Quarantined rows | 0 | 629 |

## Files

| File | Purpose |
| --- | --- |
| setup_data.py | Builds the synthetic SQLite database harborline.db (200 baseline transactions, feature store, quarantine table) and writes the versioned contracts to contracts/ |
| contracts.py | The contract engine: contract versions, the backward compatibility gate, runtime validation, data quality checks and the quarantine |
| pipeline.py | The eight incidents, the Unprotected AI Pipeline, the Contract-Enforced AI Pipeline and the deterministic Fraud and Support scorers |
| benchmark.py | Terminal views: story, contract, evolve, compat, validate T1..T8, quality T1..T8, incident T1..T8, quarantine, scorecard |
| verify.py | 272 automated checks over the database, contracts, compatibility gate, validation, quality checks, quarantine, both pipelines and the scorecard |
| contracts/ | The versioned contracts (transactions_v1.0.json, v1.1.json, v2.0.json) and four CI proposals |

## Run it

~~~
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python setup_data.py               # build the synthetic database and contracts
python benchmark.py story          # the silent checkout change
python benchmark.py contract       # the v1.0 data contract
python benchmark.py evolve         # schema evolution: v1.0, v1.1, v2.0
python benchmark.py compat         # backward compatibility gate on four proposals
python benchmark.py incident T2    # deep dive: both pipelines on one incident (T1 to T8)
python benchmark.py validate T5    # runtime validation of one incident batch
python benchmark.py quality T3     # data quality checks for one incident batch
python benchmark.py quarantine     # the dead letter quarantine table
python benchmark.py scorecard      # full 8 incident head to head scorecard
python verify.py                   # ALL CHECKS PASSED: 272/272
~~~

## The study behind the lesson

Breck, Polyzotis, Roy, Whang and Zinkevich, *Data Validation for Machine Learning* (SysML 2019). The paper describes the
data validation system in Google's TensorFlow Extended (TFX) platform, used by hundreds of product teams to validate
trillions of training and serving examples per day. Its opening example is a seemingly innocuous code refactoring that
pins a feature to minus one while the model keeps predicting, just less accurately. In a production sample of more than
700 ML pipelines, the schema evolved in most of them.

## Honest notes

The database, the versioned contracts, the compatibility gate, the validation and quality checks, the quarantine, both
pipelines and the benchmark are real and run locally in Python with SQLite. **No language model is called.** The Fraud and
Support AI is a deterministic scorer, which isolates the effect of the data contract design. Thresholds such as the five
percent null limit must be tuned per dataset, and a contract is only as good as the producers who register their changes.
Real deployments add contract registries, formats such as JSON Schema or Avro, and alerting for owners. Harborline
Payments is fictional and all data is synthetic.
