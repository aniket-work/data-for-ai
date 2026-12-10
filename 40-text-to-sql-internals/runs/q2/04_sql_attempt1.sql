SELECT 
    ca.name AS campus,
    SUM(invoiced.amount_cents / 100) AS total_tuition_dollars,
    COUNT(l.lesson_id) AS lessons_held
FROM 
    lessons l
JOIN 
    enrollments e ON e.enrollment_id = l.enrollment_id
JOIN 
    invoices invoiced ON invoiced.enrollment_id = e.enrollment_id
JOIN 
    courses co ON co.course_id = e.course_id
JOIN 
    campuses ca ON ca.campus_id = co.campus_id
WHERE 
    l.status = 'held' AND l.lesson_date >= '2026-11-01' AND l.lesson_date < '2026-12-01'
GROUP BY 
    ca.name