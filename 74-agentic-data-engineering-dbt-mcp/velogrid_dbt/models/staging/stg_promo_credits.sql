SELECT
    promo_credit_id,
    trip_id,
    promo_type,
    credit_cents
FROM {{ source('raw', 'raw_promo_credits') }}
