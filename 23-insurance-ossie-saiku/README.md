# 23 — Insurance Claim SLA KPIs from Apache OSSIE: Saiku on DuckDB

**Stack:** Apache OSSIE (incubating) package → `scripts/bind_ossie_for_saiku.py` → Saiku 4.9 (OSSIE datasource + Apache Calcite) → DuckDB
**Domain:** an insurance claims team (fictional; all names and figures are made up)

![Architecture](docs/saiku-architecture.png)

## Learning objective

Claim SLA metrics are defined once, in an Apache OSSIE semantic model. Saiku consumes
that package and queries DuckDB tables that we load ourselves, so the Query Editor and the
dashboard show the same three numbers without any hand-written KPI SQL. The OSSIE ontology
supplies the concept map shown as dashboard tiles.

## What lives where

| What | Defined in | Becomes |
|------|------------|---------|
| KPI formulas | `ossie/semantic_model.yaml` (3 metrics) | measures Saiku runs |
| Concepts and links | `ossie/ontology.yaml` (5 concepts, 29 relationships) | ontology tiles on the dashboard |
| Concept → dataset | `ossie/mapping.yaml` | ties the two together |
| The rows | `data/*.csv` (5 files) | DuckDB tables |
| Tables and views | `scripts/load_duckdb.py` | `insurance.duckdb` (we create it, not Saiku) |
| Query engine | Saiku 4.9 + Apache Calcite | SQL on DuckDB over JDBC |
| The dashboard | `saiku/dashboards/InsuranceClaimsSLA.saikudash` | KPI, chart and text tiles |

Saiku shows the ontology; it does **not** run an OWL reasoner over it. Need a new KPI? Add
it to the OSSIE package and rerun. Never patch it inside Saiku.

![Metrics](docs/sla-metrics.png)

## The three metrics

| Metric | Formula (from `semantic_model.yaml`) | Value |
|--------|--------------------------------------|-------|
| `open_claims_count` | `SUM(CASE WHEN claim_status = 'open' THEN 1 ELSE 0 END)` | 2 (CL-6003, CL-6006) |
| `avg_settlement_days` | `AVG` of `days_to_settlement` over closed claims | 182 / 6 = 30.33 |
| `sla_breach_rate` | breached closed claims / closed claims | 3 / 6 = 0.5 |

`scripts/bind_ossie_for_saiku.py` writes a bound copy to `saiku/ossie-bound/`: it points each
dataset at the DuckDB view, wraps the model in the list Saiku expects, and tags each metric's
SQL as `ANSI_SQL` with `CAST(... AS DOUBLE)` so Calcite does not integer-divide. The formulas
stay the same.

![Ontology](docs/claims-ontology.png)

## Run the demo

Prerequisites: Docker with Docker Compose, Python 3.11–3.13, network access to pull the image
and the Python packages.

```bash
cd 23-insurance-ossie-saiku
./run-local.sh                 # check package, load DuckDB, bind, MetricFlow check, start Saiku, KPI check
./run-local.sh --no-open       # same, without opening a browser
./run-local.sh --no-mf-smoke   # skip the MetricFlow check
./run-local.sh --saiku-only    # restart Saiku on the existing DuckDB + bound model
./run-local.sh --smoke-only    # MetricFlow KPI re-check only
./run-local.sh --down          # stop Saiku
```

That script runs five steps:

1. Checks the OSSIE package in `ossie/`.
2. Loads `data/*.csv` into `insurance.duckdb` (`scripts/load_duckdb.py`).
3. Binds the model for Saiku (`scripts/bind_ossie_for_saiku.py`).
4. Optional: runs the same model in dbt MetricFlow (`scripts/ossie_to_metricflow.py`, `scripts/smoke_kpis.py`).
5. Stages the datasource, dashboard and DuckDB JDBC driver, starts Saiku in Docker, and checks the
   three KPIs over Saiku's API (`scripts/smoke_saiku_kpis.py` against `checks/expected_kpis.json`).

Then open http://127.0.0.1:18080/ui/ → **Query Editor** (cube *Insurance Claims SLA*, fact
`claim`) or **Dashboards** → *Insurance Claims SLA*.

**Sign-in:** user `admin`. On first run the script creates a random local password in
`.runtime/saiku_admin_password` (git-ignored, never printed). To choose your own, export
`SAIKU_ADMIN_PASSWORD` before running.

## Real numbers from this folder

| Question | Answer |
|----------|--------|
| Saiku API | open claims 2, avg settlement 30.333 days, SLA breach rate 0.5 |
| Query Editor by `claim_status` | open: 2 open claims; closed: 30.333 days, breach rate 0.5 |
| Avg settlement by adjuster level | senior 25, associate 35.67 |
| Same model in MetricFlow | 2, 30.333, 0.5 (identical) |

## Try a what-if

Close claim CL-6006 after 48 days with a breach, rerun, and watch the KPIs move:

```bash
sed -i 's/^CL-6006,PO-3001,IN-5006,AD-4002,open,2025-04-02,,,2100.00,false$/CL-6006,PO-3001,IN-5006,AD-4002,closed,2025-04-02,2025-05-20,48,2100.00,true/' data/claims.csv
./run-local.sh --no-open --no-mf-smoke
# Saiku now reports 1 open claim, 32.86 days, breach rate 0.57 (the check fails on purpose)
git checkout data/claims.csv && ./run-local.sh --no-open --no-mf-smoke
```

## Files

| Path | Purpose |
|------|---------|
| `ossie/semantic_model.yaml`, `ontology.yaml`, `mapping.yaml` | The Apache OSSIE package (passes the official OSSIE validator) |
| `data/*.csv` | Claims, policies, incidents, customers, adjusters |
| `scripts/load_duckdb.py`, `scripts/duckdb_sql_client.py` | DuckDB loader and SQL helper |
| `scripts/bind_ossie_for_saiku.py` | Bound copy of the model for Saiku |
| `scripts/ossie_to_metricflow.py`, `scripts/smoke_kpis.py` | Optional MetricFlow runtime and check |
| `scripts/stage_saiku_home.sh`, `scripts/build_insurance_dashboard.py` | Saiku home staging and dashboard builder |
| `scripts/smoke_saiku_kpis.py`, `checks/expected_kpis.json` | KPI check over Saiku's API |
| `saiku/datasources/insurance-ossie.sds`, `saiku/dashboards/`, `saiku/docker-compose.yml` | Saiku datasource, dashboard, stack |
| `run-local.sh`, `requirements.txt` | Local run |
| `docs/` | Diagrams |

Earlier in the series: Lesson 08, *Semantic Layer with Saiku*.

Part of [Data for AI](https://github.com/aniket-work/data-for-ai). Learn more:
[Apache OSSIE](https://ossie.apache.org) · [Saiku](https://github.com/spiculedata/saiku) · [DuckDB](https://duckdb.org).
