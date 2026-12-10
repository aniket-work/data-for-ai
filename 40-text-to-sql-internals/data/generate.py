"""Builds the synthetic SQLite database for Thistledown Music Schools (a fictional chain of music schools).

  python data/generate.py        -> data/thistledown.db

Seven tables, September to November 2026. Fixed random generator, so every run gives the same data.
"""
import random, sqlite3, pathlib, datetime as dt

DB = pathlib.Path(__file__).resolve().parent / "thistledown.db"
R = random.Random(40)

CAMPUSES = [(1, "Maplewood", "Halifax"), (2, "Kingsbridge", "Ottawa"), (3, "Ashby Lane", "Winnipeg"), (4, "Northgate", "Calgary")]
INSTRUMENTS = ["piano", "guitar", "violin", "voice", "drums", "cello"]
FIRST = ["Ava", "Liam", "Maya", "Noah", "Zara", "Owen", "Isla", "Theo", "Nora", "Eli", "Ruby", "Finn", "Leah", "Kai", "Mila", "Jude",
         "Ivy", "Omar", "Elsa", "Ravi", "Tess", "Hugo", "Lena", "Arjun", "June", "Felix", "Ines", "Sami", "Cora", "Milo"]
LAST = ["Marsh", "Okafor", "Lindqvist", "Brennan", "Tanaka", "Moreau", "Kowalski", "Haddad", "Fraser", "Delgado", "Novak", "Ashworth",
        "Quinn", "Varga", "Sato", "Achebe", "Rourke", "Bianchi", "Nilsen", "Castell"]
LEVEL_FEE = {"beginner": 3500, "intermediate": 4500, "advanced": 6000}      # cents per lesson
START, END = dt.date(2026, 9, 1), dt.date(2026, 11, 30)

SCHEMA = """
CREATE TABLE campuses   (campus_id INTEGER PRIMARY KEY, name TEXT NOT NULL, city TEXT NOT NULL);
CREATE TABLE teachers   (teacher_id INTEGER PRIMARY KEY, name TEXT NOT NULL, campus_id INTEGER NOT NULL REFERENCES campuses,
                         instrument TEXT NOT NULL, hired_on TEXT NOT NULL, email TEXT NOT NULL);
CREATE TABLE students   (student_id INTEGER PRIMARY KEY, name TEXT NOT NULL, campus_id INTEGER NOT NULL REFERENCES campuses,
                         birth_year INTEGER NOT NULL, guardian_email TEXT NOT NULL, joined_on TEXT NOT NULL);
CREATE TABLE courses    (course_id INTEGER PRIMARY KEY, instrument TEXT NOT NULL, level TEXT NOT NULL,
                         campus_id INTEGER NOT NULL REFERENCES campuses, teacher_id INTEGER NOT NULL REFERENCES teachers,
                         fee_per_lesson_cents INTEGER NOT NULL);
CREATE TABLE enrollments(enrollment_id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES students,
                         course_id INTEGER NOT NULL REFERENCES courses, start_date TEXT NOT NULL, status TEXT NOT NULL);
CREATE TABLE lessons    (lesson_id INTEGER PRIMARY KEY, enrollment_id INTEGER NOT NULL REFERENCES enrollments,
                         lesson_date TEXT NOT NULL, status TEXT NOT NULL);          -- held | cancelled | no_show
CREATE TABLE invoices   (invoice_id INTEGER PRIMARY KEY, enrollment_id INTEGER NOT NULL REFERENCES enrollments,
                         billing_month TEXT NOT NULL, amount_cents INTEGER NOT NULL, paid INTEGER NOT NULL);
"""


def main():
    DB.unlink(missing_ok=True)
    con = sqlite3.connect(DB); con.executescript(SCHEMA)
    con.executemany("INSERT INTO campuses VALUES (?,?,?)", CAMPUSES)
    teachers, tid = [], 0
    for cid, *_ in CAMPUSES:
        for inst in INSTRUMENTS:
            for _ in range(1 if inst in ("drums", "cello") else 2 if cid != 2 or inst != "piano" else 3):
                tid += 1; f, l = R.choice(FIRST), R.choice(LAST)
                teachers.append((tid, f"{f} {l}", cid, inst, f"20{R.randint(15, 25)}-0{R.randint(1, 9)}-15",
                                 f"{f.lower()}.{l.lower()}@thistledown.example"))
    con.executemany("INSERT INTO teachers VALUES (?,?,?,?,?,?)", teachers)
    students = []
    for sid in range(1, 721):
        f, l = R.choice(FIRST), R.choice(LAST); cid = R.choices([1, 2, 3, 4], [0.24, 0.3, 0.2, 0.26])[0]
        students.append((sid, f"{f} {l}", cid, R.randint(1960, 2019), f"family{sid}@mail.example", f"202{R.randint(3, 6)}-0{R.randint(1, 8)}-01"))
    con.executemany("INSERT INTO students VALUES (?,?,?,?,?,?)", students)
    courses, crid = [], 0
    for t in teachers:
        for lvl in ("beginner", "intermediate", "advanced"):
            if lvl == "advanced" and R.random() < 0.5: continue
            crid += 1; courses.append((crid, t[3], lvl, t[2], t[0], LEVEL_FEE[lvl]))
    con.executemany("INSERT INTO courses VALUES (?,?,?,?,?,?)", courses)
    by_campus = {c: [k for k in courses if k[3] == c] for c, *_ in CAMPUSES}
    enr, lessons, invoices, eid, lid, iid = [], [], [], 0, 0, 0
    for s in students:
        for _ in range(R.choices([1, 2], [0.75, 0.25])[0]):
            pool = by_campus[s[2]]; weights = [2.5 if k[4] == 12 else 1.0 for k in pool]   # one Kingsbridge teacher is in demand
            c = R.choices(pool, weights)[0]; eid += 1
            start = START + dt.timedelta(days=R.choice([0, 0, 0, 7, 14, 28, 35]))
            status = "active" if R.random() > 0.08 else "withdrawn"
            enr.append((eid, s[0], c[0], start.isoformat(), status))
            stop = END if status == "active" else START + dt.timedelta(days=R.randint(40, 80))
            d = start + dt.timedelta(days=R.randint(0, 6)); months = {}
            while d <= stop:
                lid += 1; st = R.choices(["held", "cancelled", "no_show"], [0.86, 0.08, 0.06])[0]
                lessons.append((lid, eid, d.isoformat(), st)); months[d.strftime("%Y-%m")] = months.get(d.strftime("%Y-%m"), 0) + 1
                d += dt.timedelta(days=7)
            for m, n in sorted(months.items()):
                iid += 1; invoices.append((iid, eid, m, n * c[5], 1 if (m != "2026-11" or R.random() < 0.7) else 0))
    con.executemany("INSERT INTO enrollments VALUES (?,?,?,?,?)", enr)
    con.executemany("INSERT INTO lessons VALUES (?,?,?,?)", lessons)
    con.executemany("INSERT INTO invoices VALUES (?,?,?,?,?)", invoices)
    con.commit()
    for t in ["campuses", "teachers", "students", "courses", "enrollments", "lessons", "invoices"]:
        print(f"  {t:<12} {con.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0]:>7,} rows")
    print(f"Thistledown Music Schools · synthetic, reproducible data · {DB.name}")


if __name__ == "__main__":
    main()
