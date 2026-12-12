"""Independent gold check: recompute net profit from the RAW tables (no semantic model, no agent)."""
import sqlite3, pathlib
c = sqlite3.connect(pathlib.Path(__file__).with_name("data") / "larkhaven.db")
q = """SELECT a.customer_id, (SELECT SUM(amount) FROM revenue_lines r JOIN accounts x USING(account_id) WHERE x.customer_id=a.customer_id)
      - (SELECT SUM(amount) FROM cost_lines k JOIN accounts y USING(account_id) WHERE y.customer_id=a.customer_id) AS p
      FROM accounts a GROUP BY a.customer_id ORDER BY p DESC LIMIT 6"""
for cid, p in c.execute(q): print(cid, round(p))
print("segments:")
for row in c.execute("""SELECT s, ROUND(SUM(v)) FROM (SELECT c.segment_code s, r.amount v FROM revenue_lines r JOIN accounts a USING(account_id) JOIN customers c USING(customer_id)
   UNION ALL SELECT c.segment_code, -k.amount FROM cost_lines k JOIN accounts a USING(account_id) JOIN customers c USING(customer_id)) GROUP BY s ORDER BY 2 DESC"""): print(*row)
