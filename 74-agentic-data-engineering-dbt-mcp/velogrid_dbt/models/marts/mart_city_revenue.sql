SELECT
    t.city_code,
    COUNT(t.trip_id) AS trip_count,
    ROUND(SUM(t.fare_cents) / 100.0, 2) AS gross_revenue_usd,
    ROUND(AVG(t.duration_minutes), 2) AS avg_duration_min
FROM {{ ref('stg_trips') }} AS t
GROUP BY t.city_code
