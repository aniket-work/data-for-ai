SELECT s.loan_id, a.borrower_id, s.days_past_due, s.risk_grade
FROM loan_snapshot AS s
JOIN loan_applications AS a ON s.application_id = a.application_id
WHERE s.snapshot_date = DATE '2026-09-30'
  AND s.loan_status = 'active'
  AND s.days_past_due >= 30
ORDER BY s.days_past_due DESC, s.loan_id;
