# Which facility should investigate its lost production

[Watch the walkthrough](https://youtu.be/5KMak6rnlUk)

## TL;DR

A synthetic walkthrough of the Agentic Analytics decision model that identifies which facility carries the largest deferred production gap.

The results apply to the example fixture.

## Code and resources

[Open the lesson on GitHub](https://github.com/aniket-work/data-for-ai/tree/main/135-upstream-oil-gas)

[Download the runnable code](agentic-analytics-replay.zip)

[Watch on YouTube](https://youtu.be/5KMak6rnlUk)

## The business decision at hand

Operations teams need to decide which facility should investigate its lost production first. The synthetic decision dashboard reports a total deferred production of 220 barrels across all facilities, and the Analytics Agent confirms the same figure when asked for the decision total using the exact measure `deferred_production_barrels` from the Decision model. That agreement between the dashboard and the agent gives confidence that the underlying model is consistent and ready to guide a facility-level investigation.

The decision is straightforward once the numbers are visible. Facility `P1` carries the larger share of the gap, while facility `P2` contributes a smaller amount. The question is not whether production was lost but which facility warrants a deeper look first. The model and its supporting notebooks answer that question by breaking the total into facility segments and ranking individual well-day records by severity.

## The semantic model and why it works this way

The source data lives in two CSV files: `data/asset_outages.csv` and `data/well_day_output.csv`. The decision fact table is built at the grain of one well and one production day, with `item` as its primary key. The transformation in `decision.sql` concatenates the well identifier and the day into a composite key, assigns the facility as a segment, and computes the production gap as planned barrels minus actual barrels. This grain matters because shared shutdown events can overlap with well-level maintenance, and measuring the gap once at the well-day level prevents double counting.

`data/asset_outages.csv (excerpt)`

````csv
event_id,well_id,facility_id,start_minute,end_minute,event_type
E1,W1,P1,90,180,facility_shutdown
E1,W2,P1,90,180,facility_shutdown
E2,W1,P1,120,155,well_maintenance
E3,W3,P2,60,90,well_maintenance
````

`decision.sql`

````sql
SELECT well_id||':'||CAST(day AS VARCHAR) AS item,facility_id AS segment,planned_barrels-actual_barrels AS amount FROM well_day_output;
````

The OSSIE ontology declares a concept called `DecisionRecord` identified by its `item` field. The mapping file binds that concept to `decision_fact.item` at the declared business grain, connecting the published ontology to the fields in the semantic model. The semantic model then defines the metric `deferred_production_barrels` as a sum over the `amount` field in `decision_fact`, expressed in ANSI SQL. Together these three layers — ontology, mapping, and semantic model — ensure that any consumer, whether a dashboard or the Analytics Agent, resolves the same measure from the same underlying rows.

`ossie/mapping.yaml`

````yaml
version: 0.3.0.dev0
name: decision_mapping
ontology_ref:
  name: decision_ontology
  iri: ./ontology.yaml
semantic_model_ref:
  name: default
  iri: ./semantic_model.yaml
concept_mappings:
- concept: DecisionRecord
  object_mappings:
  - expression: decision_fact.item
````

`ossie/ontology.yaml`

````yaml
version: 0.3.0.dev0
name: decision_ontology
prefixes:
  decision: 'urn:upstream-oil-gas:'
ontology:
- concept: DecisionRecord
  type: EntityType
  iri: decision:record
  description: one well and production day
  relationships:
  - name: item
    iri: decision:item
    roles:
    - concept: String
      multiplicity: OneToOne
  identify_by:
  - item
````

`ossie/semantic_model.yaml (metric excerpt)`

````yaml
- name: deferred_production_barrels
  description: Compare actual output with the stated well-day baseline. Shared shutdown
    and well events can overlap. The production gap is measured once at the well-day
    grain.
  datatype: Integer
  expression:
    dialects:
    - dialect: ANSI_SQL
      expression: SUM(decision_fact.amount)
````

The architecture diagram below shows how the source CSVs flow through the decision transformation into the fact table, and how the ontology and mapping connect that table to the semantic model that serves both the dashboard and the agent.

![Architecture diagram showing source CSVs, decision fact table, ontology, mapping, and semantic model connected in a workflow.](media/architecture.png)

The decision workflow connects source CSVs through the fact table to the semantic model serving the dashboard and agent.

## Running the verified replay

Download the replay archive and extract it. From the extracted directory, create a virtual environment with Python and install the two required packages: `duckdb` and `PyYAML`. Then run `python verify.py`. The runner loads the synthetic CSVs, creates `decision_fact` from `decision.sql`, and checks the metric total, the grouped result, and the ordered rows of all five notebooks. A successful run prints a confirmation that the model total, grouped result, and five notebooks are verified.

`Run the verified replay`

````bash
unzip agentic-analytics-replay.zip
cd upstream-oil-gas
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install duckdb==2.0.0 PyYAML==6.0.3
python verify.py
````

Expected output

````text
Verified model total, grouped result and five notebooks.
````

If the verifier fails, check that the CSV files are present in the expected paths and that the DuckDB version matches the pinned dependency. The verifier compares aggregate and grouped totals against `checks/expected.json`, then compares row values and order for every notebook against `checks/notebooks.json`. Any mismatch in row order or value will cause a failure, so inspect the specific notebook output first when diagnosing.

## Walking through each notebook in order

The first notebook, decision total, runs a simple aggregate query that sums the `amount` column across all rows in `decision_fact`. The query has no grouping or filtering, so it returns a single row containing the overall deferred production. The expected output is a single value of 220 barrels, which matches the dashboard total and the Analytics Agent answer. This notebook establishes the baseline: if this number is wrong, every downstream notebook will also be suspect.

`Decision total`

````sql
SELECT sum(amount) AS deferred_production_barrels FROM decision_fact
````

Expected output

````json
[
  [
    220
  ]
]
````

The second notebook, facility breakdown, groups the same `amount` column by `segment` and orders the results alphabetically by segment. It returns one row per facility, showing how much deferred production each facility carries. The expected rows show facility `P1` with the larger share and facility `P2` with the smaller share. This breakdown directly answers the business question: the facility with the larger segment total should be investigated first.

`Facility breakdown`

````sql
SELECT segment, sum(amount) AS deferred_production_barrels FROM decision_fact GROUP BY segment ORDER BY segment
````

Expected output

````json
[
  [
    "P1",
    190
  ],
  [
    "P2",
    30
  ]
]
````

The third notebook, priority queue, selects individual records where the amount is positive, ordered by amount descending and then by item. Each row represents a specific well-day combination with its facility segment and production gap. The expected output lists the highest-gap records first, giving operations a ranked list of well-days to review. This notebook ties the aggregate decision back to the individual records that drive it, so a reviewer can trace any facility total down to its constituent well-days.

`Records to review`

````sql
SELECT item, segment, amount FROM decision_fact WHERE amount>0 ORDER BY amount DESC,item
````

Expected output

````json
[
  [
    "W2:2026-09-30",
    "P1",
    100
  ],
  [
    "W1:2026-09-30",
    "P1",
    90
  ],
  [
    "W3:2026-09-30",
    "P2",
    30
  ]
]
````

The fourth notebook, boundary check, counts records where the amount is zero or negative and sums their amounts using `coalesce` to handle nulls. In this synthetic fixture, the expected output shows zero excluded records and zero offsetting amount. This check confirms that no negative or zero-gap rows are silently distorting the total. If this notebook returned a nonzero count, the decision total would need adjustment before drawing conclusions.

`Excluded or offsetting records`

````sql
SELECT count(*) AS excluded_records, coalesce(sum(amount),0) AS amount FROM decision_fact WHERE amount<=0
````

Expected output

````json
[
  [
    0,
    0
  ]
]
````

The fifth notebook, source reconciliation, queries the original `well_day_output` table directly, grouping by `facility_id` and summing planned minus actual barrels. It bypasses the `decision_fact` table entirely and goes back to the source CSV. The expected rows match the facility breakdown from the second notebook, confirming that the transformation in `decision.sql` preserves the source totals without loss or duplication. This is the strongest evidence that the pipeline is faithful to the raw data.

`Source reconciliation`

````sql
SELECT facility_id, sum(planned_barrels-actual_barrels)
           FROM well_day_output GROUP BY facility_id ORDER BY facility_id;
````

Expected output

````json
[
  [
    "P1",
    190
  ],
  [
    "P2",
    30
  ]
]
````

## Reconciling the outputs

The expected output file declares the metric name as `deferred_production_barrels`, an overall total, and totals by segment for each facility. The verifier compares the aggregate total from the decision total notebook and the grouped totals from the facility breakdown notebook against these declared values. It then compares row values and order for every notebook against the pinned definitions in `checks/notebooks.json`. All five notebooks pass, confirming that the model, the transformation, and the source data are aligned.

`checks/expected.json`

````json
{
  "metric": "deferred_production_barrels",
  "total": 220,
  "bySegment": {
    "P1": 190,
    "P2": 30
  }
}
````

The dashboard displays the same total that the Analytics Agent returns when asked for the decision total. Both sources resolve the measure `deferred_production_barrels` from the Decision model and produce 220 barrels. The agent answer independently confirms the dashboard figure, which means the semantic model is serving consistent results through both interfaces. The facility breakdown shows that `P1` carries the majority of the gap, making it the clear candidate for investigation.

![Dashboard showing the deferred production metric card and a facility segment breakdown.](media/dashboard.png)

The decision dashboard displays the total deferred production and the facility-level breakdown.

## Common diagnostics and limits

If the decision total does not match the dashboard, start by inspecting the `decision_fact` table directly. Check whether the `item` key is unique and whether any rows were dropped during the transformation in `decision.sql`. The source CSVs may contain overlapping events — a facility shutdown and a well maintenance event on the same day — and the model is designed to measure the production gap once at the well-day grain. If duplicate keys appear, the sum will inflate.

Another limit to watch is the boundary check. In this synthetic fixture, no records have zero or negative amounts, but in a real dataset, offsetting records could cancel out positive gaps and mask a facility problem. If the boundary check returns a nonzero count, review those records before trusting the facility ranking. The model description notes that shared shutdown and well events can overlap, so the well-day grain is the safest level for measuring the gap without double counting.

A hypothetical follow-up would be to review the common facility shutdown before assigning a separate well-level cause. This is not verified in the current fixture but is a logical next diagnostic step if the facility breakdown shows a concentrated gap. The model supports this investigation because the segment field maps directly to the facility identifier, and the priority queue notebook ranks individual well-days by severity.

## A grounded next step

With the model verified and the facility breakdown confirmed, the immediate next step is to focus the investigation on the facility carrying the larger deferred production gap. The dashboard and the Analytics Agent both agree on the total, and the source reconciliation notebook confirms the pipeline is faithful to the raw data. Operations can use the priority queue notebook to identify the specific well-days driving the gap and begin root-cause analysis at that level.

A hypothetical follow-up would extend this analysis by examining whether the facility shutdown event explains the concentrated gap or whether independent well-level causes are also contributing. That investigation would require additional source data beyond the current synthetic fixture, but the model structure supports it through the segment and item fields already in place.
