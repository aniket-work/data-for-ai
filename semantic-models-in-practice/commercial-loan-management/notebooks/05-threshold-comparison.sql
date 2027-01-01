SELECT sum(CASE WHEN days_past_due >= 30 THEN outstanding_principal_usd ELSE 0 END) AS policy_30_usd,
       sum(CASE WHEN days_past_due >= 25 THEN outstanding_principal_usd ELSE 0 END) AS scenario_25_usd
FROM loan_snapshot
WHERE snapshot_date = DATE '2026-09-30'
  AND loan_status = 'active';
