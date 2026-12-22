-- Singular dbt test: fails if mart_city_revenue drifts from stg_trips by more than $0.01
WITH src AS (
    SELECT ROUND(SUM(fare_cents) / 100.0, 2) AS src_gross_usd
    FROM {{ ref('stg_trips') }}
),
mart AS (
    SELECT ROUND(SUM(gross_revenue_usd), 2) AS mart_gross_usd
    FROM {{ ref('mart_city_revenue') }}
)
SELECT
    src.src_gross_usd,
    mart.mart_gross_usd,
    ROUND(mart.mart_gross_usd - src.src_gross_usd, 2) AS drift_usd
FROM src
CROSS JOIN mart
WHERE ABS(mart.mart_gross_usd - src.src_gross_usd) > 0.01
