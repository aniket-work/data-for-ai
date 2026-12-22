SELECT
    city_code,
    COUNT(swap_id) AS total_swaps,
    SUM(CASE WHEN ingest_lag_hours >= 24 THEN 1 ELSE 0 END) AS late_arriving_swaps,
    ROUND(AVG(battery_soc_pct), 1) AS avg_soc_pct
FROM {{ ref('stg_swap_events') }}
GROUP BY city_code
