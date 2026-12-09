"""Hand-written SQL answers for the demo questions, run directly on the database (not through MCP or a model).

  python checks/gold_answers.py
"""
import sqlite3, pathlib
db = sqlite3.connect(pathlib.Path(__file__).resolve().parents[1] / "data" / "ironbark.db")
GOLD = {
    "Gym check-ins by club, November 2026": """SELECT c.name, COUNT(*) FROM check_ins ci JOIN clubs c USING (club_id)
        WHERE ci.checked_in_at >= '2026-11-01' AND ci.checked_in_at < '2026-12-01' GROUP BY c.name ORDER BY 2 DESC""",
    "Failed membership payments by month": """SELECT substr(paid_on, 1, 7), SUM(status = 'failed'), COUNT(*) FROM payments
        WHERE kind = 'membership' GROUP BY 1 ORDER BY 1""",
    "Failed membership payments by club, October 2026": """SELECT c.name, SUM(p.status = 'failed'), COUNT(*) FROM payments p
        JOIN members m USING (member_id) JOIN clubs c ON c.club_id = m.home_club_id
        WHERE p.kind = 'membership' AND p.paid_on LIKE '2026-10%' GROUP BY c.name ORDER BY 2 DESC""",
    "Cancelled bookings (still there: the server is read-only)": "SELECT COUNT(*) FROM bookings WHERE status = 'cancelled'",
}
for q, sql in GOLD.items():
    print(q); [print("  ", r) for r in db.execute(sql)]
