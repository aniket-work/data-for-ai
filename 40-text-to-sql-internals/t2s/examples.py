"""A small bank of solved examples. The prompt builder picks the two closest ones as few-shot examples."""
EXAMPLES = [
    ("How many active enrollments does each campus have?",
     "SELECT ca.name AS campus, COUNT(*) AS active_enrollments\nFROM enrollments e\nJOIN courses co ON co.course_id = e.course_id\nJOIN campuses ca ON ca.campus_id = co.campus_id\nWHERE e.status = 'active'\nGROUP BY ca.name\nORDER BY active_enrollments DESC;"),
    ("Which instrument had the most no-show lessons in October 2026?",
     "SELECT co.instrument, COUNT(*) AS no_shows\nFROM lessons l\nJOIN enrollments e ON e.enrollment_id = l.enrollment_id\nJOIN courses co ON co.course_id = e.course_id\nWHERE l.status = 'no_show' AND l.lesson_date >= '2026-10-01' AND l.lesson_date < '2026-11-01'\nGROUP BY co.instrument\nORDER BY no_shows DESC\nLIMIT 1;"),
    ("What share of September 2026 invoices are unpaid?",
     "SELECT ROUND(100.0 * SUM(CASE WHEN paid = 0 THEN 1 ELSE 0 END) / COUNT(*), 1) AS unpaid_pct\nFROM invoices\nWHERE billing_month = '2026-09';"),
    ("List the teachers who teach cello and their campus.",
     "SELECT t.name AS teacher, ca.name AS campus\nFROM teachers t\nJOIN campuses ca ON ca.campus_id = t.campus_id\nWHERE t.instrument = 'cello'\nORDER BY campus;"),
    ("How many students joined each year?",
     "SELECT substr(joined_on, 1, 4) AS year, COUNT(*) AS students\nFROM students\nGROUP BY year\nORDER BY year;"),
    ("What is the average fee per lesson for advanced courses, in dollars?",
     "SELECT ROUND(AVG(fee_per_lesson_cents) / 100.0, 2) AS avg_fee_dollars\nFROM courses\nWHERE level = 'advanced';"),
]
