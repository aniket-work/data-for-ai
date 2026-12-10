SELECT
  SUM(CAST(invoices.amount_cents AS REAL) / 100.0) AS total_tuition_dollars
FROM invoices
JOIN enrollments
  ON enrollments.enrollment_id = invoices.enrollment_id
JOIN courses
  ON courses.course_id = enrollments.course_id
WHERE
  courses.instrument = 'violin' AND invoices.billing_month = '2026-10'
LIMIT 200