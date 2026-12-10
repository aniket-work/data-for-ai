SELECT SUM(invoices.amount) AS total_tuition
FROM invoices
JOIN enrollments ON invoices.enrollment_id = enrollments.id
JOIN courses ON enrollments.course_id = courses.id
JOIN students ON enrollments.student_id = students.id
JOIN teachers ON courses.teacher_id = teachers.id
JOIN campuses ON teachers.campus_id = campuses.id
WHERE courses.instrument = 'violin'
AND invoices.date >= '2026-10-01'
AND invoices.date < '2026-11-01'