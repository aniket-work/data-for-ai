SELECT
  ca.name AS campus,
  SUM(CAST(invoiced.amount_cents AS REAL) / 100) AS total_tuition_dollars,
  COUNT(l.lesson_id) AS lessons_held
FROM lessons AS l
JOIN enrollments AS e
  ON e.enrollment_id = l.enrollment_id
JOIN invoices AS invoiced
  ON invoiced.enrollment_id = e.enrollment_id
JOIN courses AS co
  ON co.course_id = e.course_id
JOIN campuses AS ca
  ON ca.campus_id = co.campus_id
WHERE
  l.status = 'held'
  AND l.lesson_date >= '2026-11-01'
  AND l.lesson_date < '2026-12-01'
GROUP BY
  ca.name
LIMIT 200