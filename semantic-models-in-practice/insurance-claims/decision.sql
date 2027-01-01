SELECT claim_id AS item, adjuster_id AS segment, CAST(claim_status='open' AND settlement_due<snapshot_date AS INTEGER) AS amount FROM claim_snapshot;
