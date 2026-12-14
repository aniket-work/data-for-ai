---
name: net-revenue
description: How Kettlewick defines and calculates net revenue for any period. Use for revenue, sales totals or finance questions.
---
# Net revenue
Net revenue = gross sales - line discounts - refunds.
- Gross sales = sum of qty_kg x unit_price over order_lines for orders placed in the period (orders.order_ts).
- Discounts = sum of order_lines.discount for those orders.
- Refunds = sum of refunds.amount where refund_date is in the period.
- Exclude sales tax and shipping (they are not in these tables).
- Report in Canadian dollars, rounded to whole dollars.
SQL pattern:
select sum(l.qty_kg*l.unit_price) - sum(l.discount) from order_lines l join orders o on o.order_id = l.order_id where o.order_ts like 'YYYY-MM%'
then subtract: select sum(amount) from refunds where refund_date like 'YYYY-MM%'
