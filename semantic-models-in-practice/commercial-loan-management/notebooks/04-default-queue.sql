SELECT loan_id, outstanding_principal_usd
FROM loan_snapshot
WHERE snapshot_date = DATE '2026-09-30'
  AND loan_status = 'in_default'
ORDER BY loan_id;
