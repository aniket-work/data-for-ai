"""Hand-written SQL that computes the correct answer to every live or computed question, from the CURRENT database.
The scorer calls gold() at scoring time, so answers are checked against the state the route actually saw."""
import sqlite3, os
DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kettlewick.db")
def gold(db=DB):
    c = sqlite3.connect(db); q = lambda s, *a: c.execute(s, a).fetchone()[0]
    g = {}
    g["sencha_kg"] = q("select on_hand_kg from inventory where sku='T01'")
    g["active_subs"] = q("select count(*) from subscriptions where status='active'")
    g["orders_today"] = q("select count(*) from orders where order_ts like '2026-12-14%'")
    g["pending"] = q("select count(*) from orders where status='pending'")
    g["top_nov"] = q("select p.name from order_lines l join orders o using(order_id) join products p using(sku) where o.order_ts like '2026-11%' group by p.name order by sum(qty_kg) desc limit 1")
    gross = q("select sum(qty_kg*unit_price) from order_lines l join orders o using(order_id) where o.order_ts like '2026-11%'")
    disc = q("select sum(discount) from order_lines l join orders o using(order_id) where o.order_ts like '2026-11%'")
    ref = q("select coalesce(sum(amount),0) from refunds where refund_date like '2026-11%'")
    g["net_nov"] = round(gross - disc - ref, 2); g["gross_nov"] = round(gross, 2)
    assam = q("select price_per_kg from products where sku='T02'")
    g["lark_assam_25"] = round(25 * assam * (1 - 0.15), 2)
    # reorder rule (skill): alert when on hand < 14 x average daily kg sold over the last 28 days (2026-11-16 .. 2026-12-13), with a 10 kg floor
    alerts = []
    for sku, name in [("T01", "Sencha Morning"), ("T02", "Assam Breakfast"), ("T03", "Earl Grey Cream")]:
        sold = q("select coalesce(sum(qty_kg),0) from order_lines l join orders o using(order_id) where sku=? and o.order_ts >= '2026-11-16' and o.order_ts < '2026-12-14'", sku)
        need = max(10.0, 14 * sold / 28); have = q("select on_hand_kg from inventory where sku=?", sku)
        if have < need: alerts.append(name)
        g[f"reorder_{sku}"] = (round(have, 2), round(need, 2))
    g["core_alerts"] = alerts
    return g
if __name__ == "__main__":
    for k, v in gold().items(): print(f"{k:16s} {v}")
