"""What the text-to-SQL pipeline knows about the database: tables, columns, keys, meanings, synonyms and personal data.

Schema linking reads the descriptions and synonyms; validation reads the columns; the fan-out check reads the keys.
"""
TABLES = {
    "campuses": dict(desc="one row per school campus", pk="campus_id",
                     cols={"campus_id": "campus id", "name": "campus name, e.g. Kingsbridge", "city": "city"}),
    "teachers": dict(desc="music teachers; each teaches one instrument at one campus", pk="teacher_id",
                     cols={"teacher_id": "teacher id", "name": "teacher full name", "campus_id": "home campus",
                           "instrument": "instrument taught", "hired_on": "hire date", "email": "work email (personal data)"}),
    "students": dict(desc="students (learners) of all ages", pk="student_id",
                     cols={"student_id": "student id", "name": "student full name", "campus_id": "home campus",
                           "birth_year": "year of birth", "guardian_email": "family contact (personal data)", "joined_on": "join date"}),
    "courses": dict(desc="a course = one teacher, one instrument, one level, at one campus", pk="course_id",
                    cols={"course_id": "course id", "instrument": "instrument, e.g. piano", "level": "beginner | intermediate | advanced",
                          "campus_id": "campus of the course", "teacher_id": "teacher of the course", "fee_per_lesson_cents": "price of one lesson, in cents"}),
    "enrollments": dict(desc="a student signed up for a course", pk="enrollment_id",
                        cols={"enrollment_id": "enrollment id", "student_id": "student", "course_id": "course",
                              "start_date": "first week", "status": "active | withdrawn"}),
    "lessons": dict(desc="one weekly lesson of an enrollment (attendance)", pk="lesson_id",
                    cols={"lesson_id": "lesson id", "enrollment_id": "enrollment", "lesson_date": "date YYYY-MM-DD",
                          "status": "held | cancelled | no_show"}),
    "invoices": dict(desc="monthly tuition bill per enrollment", pk="invoice_id",
                     cols={"invoice_id": "invoice id", "enrollment_id": "enrollment", "billing_month": "month as text YYYY-MM",
                           "amount_cents": "tuition invoiced, in cents", "paid": "1 if paid, else 0"}),
}
# foreign keys: (child_table, child_col) -> parent_table  (the parent column is the parent's primary key)
FKS = {("teachers", "campus_id"): "campuses", ("students", "campus_id"): "campuses", ("courses", "campus_id"): "campuses",
       ("courses", "teacher_id"): "teachers", ("enrollments", "student_id"): "students", ("enrollments", "course_id"): "courses",
       ("lessons", "enrollment_id"): "enrollments", ("invoices", "enrollment_id"): "enrollments"}
PII = {("teachers", "email"), ("students", "guardian_email")}
# business words -> columns (what a person says vs what the schema says)
SYNONYMS = {"tuition": "invoices.amount_cents", "revenue": "invoices.amount_cents", "billed": "invoices.amount_cents",
            "invoiced": "invoices.amount_cents", "fee": "courses.fee_per_lesson_cents", "attendance": "lessons.status",
            "teacher": "teachers.name", "instructor": "teachers.name", "student": "students.name", "learner": "students.name",
            "campus": "campuses.name", "school": "campuses.name", "instrument": "courses.instrument", "lesson": "lessons.lesson_id",
            "lessons": "lessons.lesson_id", "enrolled": "enrollments.enrollment_id", "unpaid": "invoices.paid"}
# values worth indexing, so "Kingsbridge" or "violin" or "held" can be linked to the column that holds them
VALUE_COLUMNS = ["campuses.name", "campuses.city", "courses.instrument", "courses.level", "lessons.status", "enrollments.status"]


def columns(table):
    return list(TABLES[table]["cols"])
