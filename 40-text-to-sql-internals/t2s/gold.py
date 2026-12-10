"""Demo questions and hand-written gold SQL, used by stage 9 to check the pipeline's answer."""
DEMO = {
    1: dict(q="Which teacher held the most lessons at Kingsbridge in November 2026?",
            gold="""SELECT t.name, COUNT(*) AS lessons FROM lessons l
                    JOIN enrollments e ON e.enrollment_id = l.enrollment_id JOIN courses co ON co.course_id = e.course_id
                    JOIN teachers t ON t.teacher_id = co.teacher_id JOIN campuses ca ON ca.campus_id = co.campus_id
                    WHERE ca.name = 'Kingsbridge' AND l.status = 'held' AND l.lesson_date >= '2026-11-01' AND l.lesson_date < '2026-12-01'
                    GROUP BY t.teacher_id ORDER BY lessons DESC LIMIT 1"""),
    2: dict(q="For each campus, what was the total tuition invoiced in dollars and the number of lessons held in November 2026?",
            gold="""WITH i AS (SELECT co.campus_id, SUM(i.amount_cents) / 100.0 AS tuition FROM invoices i
                      JOIN enrollments e ON e.enrollment_id = i.enrollment_id JOIN courses co ON co.course_id = e.course_id
                      WHERE i.billing_month = '2026-11' GROUP BY co.campus_id),
                    l AS (SELECT co.campus_id, COUNT(*) AS held FROM lessons l
                      JOIN enrollments e ON e.enrollment_id = l.enrollment_id JOIN courses co ON co.course_id = e.course_id
                      WHERE l.status = 'held' AND l.lesson_date >= '2026-11-01' AND l.lesson_date < '2026-12-01' GROUP BY co.campus_id)
                    SELECT ca.name, i.tuition, l.held FROM campuses ca JOIN i ON i.campus_id = ca.campus_id JOIN l ON l.campus_id = ca.campus_id"""),
    3: dict(q="What was the total tuition invoiced in dollars for violin courses in October 2026?", no_schema=True, max_repairs=3,
            gold="""SELECT SUM(i.amount_cents) / 100.0 FROM invoices i JOIN enrollments e ON e.enrollment_id = i.enrollment_id
                    JOIN courses co ON co.course_id = e.course_id WHERE co.instrument = 'violin' AND i.billing_month = '2026-10'"""),
}
DEMO[4] = dict(DEMO[3], no_schema=False, max_repairs=2)     # the same question, with every stage switched on


def norm(rows):
    out = []
    for r in rows:
        vals = []
        for v in r:
            if isinstance(v, (int, float)): vals.append(f"{float(v):.2f}")
            else: vals.append(str(v).strip().lower())
        out.append(tuple(sorted(vals)))
    return sorted(out)


def compare(gold_rows, rows):
    """Same rows, ignoring column names and column order."""
    return norm(gold_rows) == norm(rows)
