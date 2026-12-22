SELECT
    trip_id,
    rider_id,
    city_code,
    vehicle_id,
    started_at,
    ended_at,
    DATE_DIFF('minute', started_at, ended_at) AS duration_minutes,
    fare_cents,
    battery_swap_id
FROM {{ source('raw', 'raw_trips') }}
