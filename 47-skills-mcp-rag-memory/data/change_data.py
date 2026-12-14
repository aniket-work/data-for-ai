"""A busy afternoon at Kettlewick (2026-12-14, 08:00 -> 15:00): new orders, stock movement, subscription changes.
Run it to test FRESHNESS: which context route notices? Reset with: python data/make_data.py"""
import sqlite3, os
DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kettlewick.db")
c = sqlite3.connect(DB); x = c.execute
if x("select count(*) from orders where order_ts >= '2026-12-14 08:00'").fetchone()[0]:
    print("already changed"); raise SystemExit
oid = x("select max(order_id) from orders").fetchone()[0]
new = [("R0007", "web", [("T01", 1.0)]), ("R0110", "web", [("T01", 0.5), ("T05", 0.25)]), ("W01", "wholesale", [("T01", 20), ("T02", 10)]),
       ("R0215", "web", [("T03", 0.25)]), ("R0302", "web", [("T09", 0.5)]), ("W03", "wholesale", [("T03", 12)]),
       ("R0019", "web", [("T08", 0.25), ("T01", 0.25)]), ("R0388", "web", [("T06", 0.25)]), ("R0051", "web", [("T02", 0.5)])]
price = dict(x("select sku, price_per_kg from products").fetchall())
def tier(kg): return 0.20 if kg >= 50 else 0.15 if kg >= 20 else 0.10 if kg >= 5 else 0.0
for k, (who, ch, lines) in enumerate(new):
    oid += 1; x("insert into orders values(?,?,?,?,?)", (oid, f"2026-12-14 {9 + k * 2 // 3:02d}:{(k * 17) % 60:02d}", who, ch, "pending"))
    for sku, kg in lines:
        x("insert into order_lines values(?,?,?,?,?)", (oid, sku, kg, price[sku], round(kg * price[sku] * tier(kg), 2)))
        x("update inventory set on_hand_kg = round(on_hand_kg - ?, 2), updated_ts='2026-12-14 15:00' where sku=?", (kg, sku))
# the morning's four pending orders were shipped
x("update orders set status='shipped' where order_ts like '2026-12-14 0%' and order_ts < '2026-12-14 08:00'")
x("update subscriptions set status='cancelled' where sub_id in (select sub_id from subscriptions where status='active' order by sub_id limit 3)")
c.commit()
print("orders today", x("select count(*) from orders where order_ts like '2026-12-14%'").fetchone()[0])
print("Sencha Morning kg", x("select on_hand_kg from inventory where sku='T01'").fetchone()[0])
print("active subscriptions", x("select count(*) from subscriptions where status='active'").fetchone()[0])
print("pending orders", x("select count(*) from orders where status='pending'").fetchone()[0])
