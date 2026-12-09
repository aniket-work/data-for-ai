"""Builds data/ironbark.db: a synthetic SQLite database for the fictional Ironbark Fitness Clubs (Sep-Nov 2026, seed 37).

Every name, email and phone number is made up. Run:  python data/generate.py
"""
import random, sqlite3, pathlib, datetime as dt

ROOT = pathlib.Path(__file__).resolve().parent
DB = ROOT / "ironbark.db"
rng = random.Random(37)

CLUBS = [(1, "Riverside", "Riverside", "2019-03-01", 420), (2, "Old Mill", "Millbrook", "2021-06-15", 300),
         (3, "Cedar Park", "Cedar Park", "2017-09-10", 520), (4, "Lakeshore", "Lakeshore", "2024-01-20", 360)]
CLASS_TYPES = [(1, "Spin", 45, "high"), (2, "Yoga", 60, "low"), (3, "HIIT", 30, "high"),
               (4, "Pilates", 50, "medium"), (5, "Boxing", 45, "high"), (6, "Strength", 55, "medium")]
FIRST = "Ava Ben Chloe Dev Ella Finn Grace Hugo Isla Jay Kira Liam Maya Noah Olive Pete Quinn Rosa Sam Tara Uma Vik Wes Yara Zane".split()
LAST = "Abbott Baird Carver Dunmore Ellery Fairlie Garrow Hollis Ingram Jessop Kettle Larkin Marsh Nolan Orme Pryce Quarry Rowe Sallow Thorne Upton Vance Wilde Yeoman".split()
PLANS = [("basic", 0.45), ("plus", 0.35), ("premium", 0.20)]
PRICE = {"basic": 39.0, "plus": 59.0, "premium": 89.0}
START, END = dt.date(2026, 9, 1), dt.date(2026, 11, 30)
SLOTS = [6, 7, 9, 12, 17, 18, 19]            # class start hours


def pick(weighted):
    r = rng.random(); acc = 0.0
    for v, w in weighted:
        acc += w
        if r <= acc: return v
    return weighted[-1][0]


def main():
    DB.unlink(missing_ok=True)
    con = sqlite3.connect(DB); c = con.cursor()
    c.executescript("""
    CREATE TABLE clubs (club_id INTEGER PRIMARY KEY, name TEXT NOT NULL, city TEXT NOT NULL, opened_on DATE, capacity INTEGER);
    CREATE TABLE members (member_id INTEGER PRIMARY KEY, full_name TEXT, email TEXT, phone TEXT, birth_date DATE,
        home_club_id INTEGER REFERENCES clubs(club_id), plan TEXT, joined_on DATE, status TEXT);
    CREATE TABLE trainers (trainer_id INTEGER PRIMARY KEY, full_name TEXT, club_id INTEGER REFERENCES clubs(club_id), specialty TEXT);
    CREATE TABLE class_types (class_type_id INTEGER PRIMARY KEY, name TEXT, duration_min INTEGER, intensity TEXT);
    CREATE TABLE class_sessions (session_id INTEGER PRIMARY KEY, club_id INTEGER REFERENCES clubs(club_id),
        class_type_id INTEGER REFERENCES class_types(class_type_id), trainer_id INTEGER REFERENCES trainers(trainer_id),
        starts_at TIMESTAMP, capacity INTEGER);
    CREATE TABLE bookings (booking_id INTEGER PRIMARY KEY, session_id INTEGER REFERENCES class_sessions(session_id),
        member_id INTEGER REFERENCES members(member_id), booked_at TIMESTAMP, status TEXT);
    CREATE TABLE check_ins (check_in_id INTEGER PRIMARY KEY, member_id INTEGER REFERENCES members(member_id),
        club_id INTEGER REFERENCES clubs(club_id), checked_in_at TIMESTAMP);
    CREATE TABLE payments (payment_id INTEGER PRIMARY KEY, member_id INTEGER REFERENCES members(member_id),
        paid_on DATE, amount REAL, kind TEXT, status TEXT);
    """)
    c.executemany("INSERT INTO clubs VALUES (?,?,?,?,?)", CLUBS)
    c.executemany("INSERT INTO class_types VALUES (?,?,?,?)", CLASS_TYPES)
    # trainers: 5 per club
    specs = ["Spin", "Yoga", "HIIT", "Pilates", "Boxing", "Strength"]; tid = 0; trainers = {}
    for club in CLUBS:
        for k in range(5):
            tid += 1; sp = specs[(club[0] + k) % 6]
            c.execute("INSERT INTO trainers VALUES (?,?,?,?)", (tid, f"{rng.choice(FIRST)} {rng.choice(LAST)}", club[0], sp))
            trainers.setdefault(club[0], []).append((tid, sp))
    # members
    members = []; club_w = [(1, 0.28), (2, 0.18), (3, 0.34), (4, 0.20)]
    for mid in range(1, 2401):
        fn, ln = rng.choice(FIRST), rng.choice(LAST); club = pick(club_w); plan = pick(PLANS)
        joined = dt.date(2019, 1, 1) + dt.timedelta(days=rng.randint(0, 2790))
        status = pick([("active", 0.86), ("frozen", 0.06), ("cancelled", 0.08)])
        bd = dt.date(1958, 1, 1) + dt.timedelta(days=rng.randint(0, 17000))
        c.execute("INSERT INTO members VALUES (?,?,?,?,?,?,?,?,?)", (mid, f"{fn} {ln}", f"{fn.lower()}.{ln.lower()}{mid}@example.com",
                  f"555-01{rng.randint(0, 99):02d}", bd.isoformat(), club, plan, joined.isoformat(), status))
        members.append((mid, club, plan, status))
    active = [m for m in members if m[3] == "active"]
    # class sessions, bookings
    sid = 0; bid = 0; d = START
    while d <= END:
        for club in CLUBS:
            for h in SLOTS:
                if rng.random() < 0.15: continue
                ct = rng.choice(CLASS_TYPES); tr = [t for t in trainers[club[0]] if t[1] == ct[1]] or trainers[club[0]]
                sid += 1; cap = 24 if ct[1] in ("Spin", "HIIT") else 20
                starts = dt.datetime(d.year, d.month, d.day, h, 0)
                c.execute("INSERT INTO class_sessions VALUES (?,?,?,?,?,?)", (sid, club[0], ct[0], rng.choice(tr)[0], starts.isoformat(sep=" "), cap))
                fill = 0.55 + (0.25 if h in (17, 18, 19) else 0) + (0.10 if ct[1] == "Spin" else 0) + rng.uniform(-0.15, 0.15)
                n = max(2, min(cap, int(cap * fill)))
                pool = [m for m in active if m[1] == club[0]]
                for m in rng.sample(pool, min(n, len(pool))):
                    # 6 am classes see more no-shows; Lakeshore early classes worst
                    ns = 0.08 + (0.10 if h == 6 else 0) + (0.07 if (h == 6 and club[0] == 4) else 0)
                    st = pick([("cancelled", 0.07), ("no_show", ns), ("attended", 1.0)])
                    bid += 1
                    booked = starts - dt.timedelta(hours=rng.randint(2, 96))
                    c.execute("INSERT INTO bookings VALUES (?,?,?,?,?)", (bid, sid, m[0], booked.isoformat(sep=" "), st))
        d += dt.timedelta(days=1)
    # check-ins: gym floor visits
    cid = 0
    for m in active:
        visits = rng.randint(2, 34)
        for _ in range(visits):
            day = START + dt.timedelta(days=rng.randint(0, (END - START).days))
            club = m[1] if rng.random() < 0.88 else rng.choice(CLUBS)[0]
            cid += 1
            c.execute("INSERT INTO check_ins VALUES (?,?,?,?)", (cid, m[0], club, dt.datetime(day.year, day.month, day.day, rng.randint(5, 21), rng.randint(0, 59)).isoformat(sep=" ")))
    # payments: monthly membership + extras; Old Mill's card terminal issue in October -> more failed payments
    pid = 0
    for m in members:
        if m[3] == "cancelled": continue
        for month in (9, 10, 11):
            paid = dt.date(2026, month, rng.randint(1, 5))
            fail = 0.03 + (0.09 if (month == 10 and m[1] == 2) else 0)
            st = "failed" if rng.random() < fail else "paid"
            amt = PRICE[m[2]] if m[3] == "active" else 10.0
            pid += 1; c.execute("INSERT INTO payments VALUES (?,?,?,?,?,?)", (pid, m[0], paid.isoformat(), amt, "membership", st))
            if rng.random() < 0.12:
                pid += 1; c.execute("INSERT INTO payments VALUES (?,?,?,?,?,?)", (pid, m[0], (paid + dt.timedelta(days=rng.randint(3, 20))).isoformat(),
                                                                                   rng.choice([45.0, 60.0, 75.0]), "personal_training", "paid"))
    con.commit()
    for t in ["clubs", "members", "trainers", "class_types", "class_sessions", "bookings", "check_ins", "payments"]:
        print(f"{t:15s} {c.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0]:>7,}")
    con.close(); print("wrote", DB.name)


if __name__ == "__main__":
    main()
