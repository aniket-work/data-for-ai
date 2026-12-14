---
name: reorder-alert
description: When to raise a stock reorder alert for a tea. Use for stock, inventory or reorder questions.
---
# Reorder alert
Raise a reorder alert for a tea when on-hand stock is below 14 days of cover.
- Days of cover uses the average daily kilograms sold over the last 28 full days (from order_lines joined to orders).
- Threshold = max(10 kg, 14 x average daily kg sold).
- Read on-hand kilograms from the inventory table, never from a report.
