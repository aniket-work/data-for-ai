-- Gold numbers for Copperkettle Coffee Co. (seed produced by scripts/generate.py).
-- Naive / ungrounded answers vs the certified definitions.
SELECT 'naive_revenue_oct' AS k, round(SUM(total), 2) AS v
  FROM sales.orders
 WHERE order_date >= '2026-10-01' AND order_date < '2026-11-01'
UNION ALL
SELECT 'certified_net_revenue_oct',
       round(SUM(o.subtotal - o.discount_amount - COALESCE(r.refund_amount, 0)), 2)
  FROM sales.orders o
  LEFT JOIN billing.refunds r ON r.order_id = o.order_id
 WHERE o.shipped_date >= '2026-10-01' AND o.shipped_date < '2026-11-01'
UNION ALL
SELECT 'shipped_orders_oct', COUNT(*)
  FROM sales.orders
 WHERE shipped_date >= '2026-10-01' AND shipped_date < '2026-11-01'
UNION ALL
SELECT 'naive_active_customers', COUNT(*) FROM sales.customers WHERE is_active
UNION ALL
SELECT 'certified_active_subscribers', COUNT(*)
  FROM billing.subscriptions WHERE subscription_status = 'active';
-- Expected: 31164.93 / 24292.65 / 330 / 700 / 234
