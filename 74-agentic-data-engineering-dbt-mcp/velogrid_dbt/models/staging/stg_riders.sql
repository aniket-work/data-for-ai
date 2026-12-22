SELECT
    rider_id,
    plan_tier,
    signup_city,
    is_active,
    signup_date
FROM {{ source('raw', 'raw_riders') }}
