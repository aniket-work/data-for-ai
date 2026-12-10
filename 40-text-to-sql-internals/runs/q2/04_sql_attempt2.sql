WITH tuition AS (
    SELECT 
        ca.name AS campus,
        SUM(invoiced.amount_cents / 100) AS total_tuition_dollars
    FROM 
        invoices invoiced
    JOIN 
        enrollments e ON e.enrollment_id = invoiced.enrollment_id
    JOIN 
        courses co ON co.course_id = e.course_id
    JOIN 
        campuses ca ON ca.campus_id = co.campus_id
    WHERE 
        invoiced.billing_month = '2026-11'
    GROUP BY 
        ca.name
),
lessons_held AS (
    SELECT 
        ca.name AS campus,
        COUNT(l.lesson_id) AS lessons_held
    FROM 
        lessons l
    JOIN 
        enrollments e ON e.enrollment_id = l.enrollment_id
    JOIN 
        courses co ON co.course_id = e.course_id
    JOIN 
        campuses ca ON ca.campus_id = co.campus_id
    WHERE 
        l.status = 'held' AND l.lesson_date >= '2026-11-01' AND l.lesson_date < '2026-12-01'
    GROUP BY 
        ca.name
)
SELECT 
    t.campus,
    t.total_tuition_dollars,
    l.lessons_held
FROM 
    tuition t
JOIN 
    lessons_held l ON l.campus = t.campus