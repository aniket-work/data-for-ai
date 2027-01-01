SELECT work_package AS item,work_package AS segment,actual_cost_usd+remaining_cost_usd-approved_budget_usd AS amount FROM work_package_forecasts WHERE period=DATE '2026-09-30';
