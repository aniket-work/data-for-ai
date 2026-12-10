SELECT
  SUM(CAST(invoices.amount_cents AS REAL) / 100) AS total_tuition
FROM invoices
JOIN enrollments
  ON invoices.enrollment_id = enrollments.enrollment_id
JOIN courses
  ON enrollments.course_id = courses.course_id
JOIN students
  ON enrollments.student_id = students.student_id
JOIN teachers
  ON courses.teacher_id = teachers.teacher_id
JOIN campuses
  ON teachers.campus_id = campuses.campus_id
WHERE
  courses.instrument = 'violin'
  AND invoices.billing_month >= '2026-10-01'
  AND invoices.billing_month < '2026-11-01'
LIMIT 200