# Rule: Join Grain Safety (Preventing Silent Fan-Out)

- Before joining Table A to Table B, inspect the primary key grain of both tables using `inspect_schema` and `list_models`.
- If Table B can contain multiple rows per join key (for example, `stg_promo_credits` has multiple `promo_credit_id` rows per `trip_id`), a direct `LEFT JOIN` multiplies every numeric column in Table A.
- Required fix: create an intermediate model `int_<entity>_<child>_totals.sql` that `GROUP BY`s the parent key first, then join the 1:1 intermediate model.
- Required verification: add a singular dbt test reconciling `SUM(gross_revenue_usd)` against `stg_trips` with tolerance <= $0.01.
