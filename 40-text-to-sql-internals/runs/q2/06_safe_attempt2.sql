WITH tuition AS (
  SELECT
    ca.name AS campus,
    SUM(CAST(invoiced.amount_cents AS REAL) / 100) AS total_tuition_dollars
  FROM invoices AS invoiced
  JOIN enrollments AS e
    ON e.enrollment_id = invoiced.enrollment_id
  JOIN courses AS co
    ON co.course_id = e.course_id
  JOIN campuses AS ca
    ON ca.campus_id = co.campus_id
  WHERE
    invoiced.billing_month = '2026-11'
  GROUP BY
    ca.name
), lessons_held AS (
  SELECT
    ca.name AS campus,
    COUNT(l.lesson_id) AS lessons_held
  FROM lessons AS l
  JOIN enrollments AS e
    ON e.enrollment_id = l.enrollment_id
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
)
SELECT
  t.campus,
  t.total_tuition_dollars,
  l.lessons_held
FROM tuition AS t
JOIN lessons_held AS l
  ON l.campus = t.campus
LIMIT 200