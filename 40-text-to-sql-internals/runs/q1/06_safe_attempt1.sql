SELECT
  t.name,
  COUNT(l.lesson_id) AS lessons_held
FROM lessons AS l
JOIN enrollments AS e
  ON e.enrollment_id = l.enrollment_id
JOIN courses AS c
  ON c.course_id = e.course_id
JOIN teachers AS t
  ON t.teacher_id = c.teacher_id
JOIN campuses AS ca
  ON ca.campus_id = c.campus_id
WHERE
  l.status = 'held'
  AND l.lesson_date >= '2026-11-01'
  AND l.lesson_date < '2026-12-01'
  AND ca.name = 'Kingsbridge'
GROUP BY
  t.teacher_id,
  t.name
ORDER BY
  lessons_held DESC
LIMIT 1