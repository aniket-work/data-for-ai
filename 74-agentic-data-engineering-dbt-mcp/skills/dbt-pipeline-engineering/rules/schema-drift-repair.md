# Rule: Upstream Schema Drift Repair

- When an upstream raw table renames a column, call `inspect_schema` on the raw table to discover the live column list.
- Call `get_lineage` to identify the exact staging model that wraps the raw source and all downstream marts that depend on it.
- Alias the renamed raw column back to the canonical staging contract name inside `stg_*.sql` (e.g. `gross_fare_cents AS fare_cents`) so zero downstream marts break.
- Run `test_dbt` across the entire downstream DAG (`stg_trips+`) to confirm full recovery.
