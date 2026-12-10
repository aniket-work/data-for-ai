"""Failure lab: six typical text-to-SQL mistakes, planted by hand (no model), and the stage that catches each one.

  python checks/failure_lab.py
"""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "t2s"))
from rich.console import Console
from rich.table import Table
from rich.text import Text
import stages as S

P, Y, M = "#FF8FB1", "#D9F99D", "#94A3B8"
con = Console(highlight=False, width=152)
STAGE_NAMES = {5: "validate", 6: "safety", 7: "execute", 9: "verify"}
CASES = [
    ("hallucinated column", "SELECT SUM(i.amount) FROM invoices i WHERE i.billing_month = '2026-11'"),
    ("ambiguous column", "SELECT name, COUNT(*) FROM teachers t JOIN campuses c ON c.campus_id = t.campus_id GROUP BY name"),
    ("wrong join key", "SELECT co.instrument, COUNT(*) FROM enrollments e JOIN courses co ON co.course_id = e.student_id GROUP BY co.instrument"),
    ("fan-out (double counting)", "SELECT SUM(i.amount_cents) FROM invoices i JOIN enrollments e ON e.enrollment_id = i.enrollment_id JOIN lessons l ON l.enrollment_id = e.enrollment_id"),
    ("write statement", "DELETE FROM invoices WHERE paid = 0"),
    ("personal data", "SELECT s.name, s.guardian_email FROM students s"),
]


def run(sql):
    """Push planted SQL through stages 5, 6, 7 and 9. Return (stage, message)."""
    try:
        tree, _ = S.validate(sql); safe, _ = S.safety(tree); res = S.execute(safe)
        bad = [c for c in S.verify(tree, res) if not c[1]]
        return (9, f"{bad[0][0]}: {bad[0][2]}") if bad else (None, "not caught")
    except S.StageError as e:
        return e.stage, f"{e.kind}: {e.message}"


def main():
    t = Table(header_style=f"bold {M}", border_style="#334155", width=150)
    t.add_column("planted mistake", style=f"bold {P}", width=22); t.add_column("SQL", style=M, width=50); t.add_column("caught at", width=11); t.add_column("why")
    caught = 0
    for name, sql in CASES:
        stage, msg = run(sql); caught += stage is not None
        t.add_row(name, sql, Text(f"stage {stage} · {STAGE_NAMES[stage]}" if stage else "missed", style=f"bold {Y}" if stage else P),
                  Text(msg[:120]))
    con.print(t)
    con.print(Text(f"{caught} of {len(CASES)} planted mistakes caught before anyone saw a wrong number", style=f"bold {Y if caught == len(CASES) else P}"))
    sys.exit(0 if caught == len(CASES) else 1)


if __name__ == "__main__":
    main()
