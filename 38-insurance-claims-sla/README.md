# Lesson 38 · Insurance Claims SLA KPIs with Saiku and DuckDB

[Watch Lesson 38 on YouTube](https://youtu.be/NU4Skdhoi-0) · [Read the illustrated walkthrough](ARTICLE.md)

## What you will build

![Full Saiku dashboard with 2 open claims, 30.33 mean settlement days, and a 0.5 breach rate](docs/figures/01-dashboard.png)

The first dashboard view shows the completed dashboard and the three values you can verify with the commands below. [See the dashboard in the video](https://youtu.be/NU4Skdhoi-0?t=4)

![Architecture diagram showing the path from the Saiku dashboard through the OSSIE semantic model and Calcite to DuckDB, with ontology text feeding the dashboard separately](docs/figures/architecture.png)

The dashboard requests the metric from Saiku. Calcite executes the query against DuckDB through JDBC. The ontology provides the concept text in its own dashboard tiles. [See the architecture walkthrough](https://youtu.be/NU4Skdhoi-0?t=66)

## Setup

Requires **Python 3.12**. Create a fresh virtual environment, then install the dependencies.

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Run both commands from this lesson's own folder. The loader refuses to replace an existing DB; for a repeat run choose a new `--db` path and pass the same path to both commands.

## Usage

```bash
python scripts/load_duckdb.py --db warehouse/insurance.duckdb
python scripts/check_kpis.py --db warehouse/insurance.duckdb
```

## How It Works

`data/` holds synthetic CSVs (adjusters, claims, customers, incidents, policies). `ossie/semantic_model.yaml` contains metric SQL nested inside the YAML; `ontology.yaml` defines business concepts and relationships; `mapping.yaml` aligns them to the semantic model. Unlike the verifier, the loader uses its checked-in Python alias table. `checks/expected_kpis.json` stores expected values and tolerances.

The loader creates DuckDB views from each CSV:

```
view adjuster: 4 rows ← adjusters.csv
view claim: 8 rows ← claims.csv
view customer: 6 rows ← customers.csv
view incident: 6 rows ← incidents.csv
view insurance_policy: 6 rows ← policies.csv
```

The checker evaluates trusted expressions from the YAML (no separate SQL file) and returns nonzero on mismatch. It reports counts and three KPIs:

| Metric | Calculated | Expected | Status |
|---|---|---|---|
| `open_claims_count` | 2 | 2 | PASS |
| `avg_settlement_days` | 30.3333 | 30.3333 | PASS |
| `sla_breach_rate` | 0.5 | 0.5 | PASS |

**Open claims count** (2) counts claims not yet closed out of 8 total. **Average settlement days** (30.33) is the mean resolution time across the 6 closed claims. **SLA breach rate** (0.5) shows half of closed claims exceeded their SLA deadline. A controlled 0.6 mismatch exits with code 1.

## Directory Tree

```
├── data/
├── ossie/
├── scripts/
├── checks/
└── requirements.txt
```

## Optional: Saiku

For a Docker-based Saiku setup, see [Lesson 23](../23-insurance-ossie-saiku/).
