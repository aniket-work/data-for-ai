SELECT branch, sum(outstanding_principal_usd) AS overdue_principal_usd
FROM loan_snapshot
WHERE snapshot_date = DATE '2026-09-30'
  AND loan_status = 'active'
  AND days_past_due >= 30
GROUP BY branch
ORDER BY branch;
