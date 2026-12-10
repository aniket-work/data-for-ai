# Build an Insurance Claims SLA Dashboard

[Watch Lesson 38](https://youtu.be/NU4Skdhoi-0)

Build a Saiku dashboard that shows open claims, mean settlement days, and the SLA breach rate. The dashboard reads metrics defined in OSSIE YAML and calculated over synthetic claims data in DuckDB.

If you have not completed the environment setup yet, start with the [setup instructions](README.md) before following along.

## Dashboard Overview

![Full Saiku app showing the Insurance Claims SLA dashboard with KPI tiles displaying 2 open claims, 30.33 mean settlement days, and 0.5 raw breach rate, with two charts below](docs/figures/01-dashboard.png)

Open Dashboards in the Saiku navigation bar, then select Insurance Claims SLA. The top row shows three loaded KPI tiles. The left tile reads 2, representing open claims. The center tile reads 30.33, the mean settlement days across closed claims. The right tile reads 0.5, the raw breach rate. The lower edge of the frame shows the chart titles. In the [chart close-up at 0:26](https://youtu.be/NU4Skdhoi-0?t=26), the left chart counts open claims by status and the right chart compares average settlement days by adjuster level.

[See the full dashboard at 0:04](https://youtu.be/NU4Skdhoi-0?t=4)

## Architecture

![Static architecture diagram showing Saiku dashboard requesting a named metric, Saiku reading bound OSSIE YAML, Calcite executing through DuckDB JDBC, DuckDB views over materialized synthetic CSVs, and ontology document supplying concept text](docs/figures/architecture.png)

The diagram traces the full request path. A Saiku dashboard requests a named metric. Saiku reads the bound OSSIE YAML definition. Apache Calcite executes the query through a DuckDB JDBC connection. DuckDB views expose fields from tables populated by the CSV loader. The ontology document supplies prepared concept text displayed in separate dashboard tiles.

The metric lives in `semantic_model.yaml`. The ontology describes business concepts and relationships, and the mapping aligns them with model fields. The loader exposes those field names through a Python alias table.

[Watch the architecture explanation at 1:06](https://youtu.be/NU4Skdhoi-0?t=66)

## Project Structure

![Directory tree showing top-level folders data, ossie, scripts, and checks](docs/figures/02-project-tree.png)

The project has four top-level directories. The `data` folder holds the synthetic CSV files. The `ossie` folder contains the semantic definitions. The `scripts` folder holds the loader and verifier. The `checks` folder stores expected values for validation.

Start with these four files.

- [semantic_model.yaml](ossie/semantic_model.yaml) — metric declarations
- [ontology.yaml](ossie/ontology.yaml) — concept vocabulary
- [mapping.yaml](ossie/mapping.yaml) — concept-to-field alignment
- [expected_kpis.json](checks/expected_kpis.json) — checked-in fixture values

[Watch the project tree at 1:26](https://youtu.be/NU4Skdhoi-0?t=86)

## The SLA Breach Rate Metric

![OSSIE YAML excerpt showing the claim dataset and the SQL for sla_breach_rate](docs/figures/03-ossie-yaml.png)

The `sla_breach_rate` metric is defined as a SQL expression in the semantic model. The numerator counts the three closed claims with the breach flag set. The denominator counts all six closed claims. The two open claims stay out of both counts.

The SQL uses `NULLIF` on the denominator to prevent a division-by-zero error. With zero closed claims, `NULLIF` makes the denominator null and the rate is null. With this fixture, 3 ÷ 6 gives 0.5, or 50%.

[Watch the metric SQL explanation at 1:44](https://youtu.be/NU4Skdhoi-0?t=104)

## Loading Data and Running Checks

![Terminal showing the check command executing, displaying counts for each KPI, and a PASS result](docs/figures/04-terminal.png)

After completing setup from the README, run two commands. The first loads the synthetic CSVs into DuckDB views. The second evaluates the three SQL expressions from the YAML definitions in read-only mode and compares results against the checked-in fixture tolerances.

```bash
python scripts/load_duckdb.py --db warehouse/insurance.duckdb
python scripts/check_kpis.py --db warehouse/insurance.duckdb
```

The environment requires Python 3.12 with pinned dependencies. The loader creates five DuckDB views from the CSV files. The verifier reads the metric definitions, executes them, and prints PASS when all values match. A separate scratch run confirmed that changing the expected rate to 0.6 causes the verifier to exit with status 1.

If you need a clean slate, re-run the loader using a fresh database path to avoid stale state.

[Watch the terminal demonstration at 2:05](https://youtu.be/NU4Skdhoi-0?t=125)

## Querying Through Saiku

![Saiku query editor showing the Run button, Values shelf with sla_breach_rate, and a single result of 0.5](docs/figures/05-query-editor.png)

To query the metric directly in Saiku, pick the Insurance Claims SLA model from the Cubes panel. Set the fact dataset to `claim`. Drag `sla_breach_rate` into the Values shelf. Leave Rows and Columns empty. Click Run. The result should show a single value of 0.5.

For full Saiku runtime setup including server configuration and JDBC wiring, see the [Saiku runtime setup guide](../23-insurance-ossie-saiku/README.md). The two commands in this folder validate the DuckDB views and YAML definitions independently of Saiku.

[Watch the query editor walkthrough at 2:51](https://youtu.be/NU4Skdhoi-0?t=171)

## Next Step

Clone the repository, run the two commands above, and confirm the PASS output. Once your local checks pass, connect Saiku and load the Insurance Claims SLA dashboard. Compare the Query Editor result with the KPI tile and the terminal check. All three should report 0.5.
