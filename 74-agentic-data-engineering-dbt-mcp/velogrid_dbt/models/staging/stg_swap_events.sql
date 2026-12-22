SELECT
    swap_id,
    cabinet_id,
    vehicle_id,
    city_code,
    swapped_at,
    ingested_at,
    DATE_DIFF('hour', swapped_at, ingested_at) AS ingest_lag_hours,
    battery_soc_pct,
    swap_fee_cents,
    is_refunded
FROM {{ source('raw', 'raw_swap_events') }}
