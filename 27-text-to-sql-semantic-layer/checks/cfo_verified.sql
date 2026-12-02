-- Halcyon Cloud Q3 2026 close, written by hand and signed off by Finance.
-- checks/verify.py runs these and compares them with the semantic-layer agent.

-- name: q3_nrr
WITH snap_open AS (
  SELECT account_id, arr FROM (
    SELECT l.account_id, l.mrr_usd * 12 AS arr,
           row_number() OVER (PARTITION BY l.account_id ORDER BY l.valid_from DESC, l.subscription_line_id DESC) rn
    FROM subscription_lines l JOIN accounts a USING (account_id)
    WHERE NOT l.is_trial AND a.account_type = 'customer'
      AND l.valid_from <= DATE '2026-06-30' AND (l.valid_to IS NULL OR l.valid_to > DATE '2026-06-30')) WHERE rn = 1),
snap_close AS (
  SELECT account_id, arr FROM (
    SELECT l.account_id, l.mrr_usd * 12 AS arr,
           row_number() OVER (PARTITION BY l.account_id ORDER BY l.valid_from DESC, l.subscription_line_id DESC) rn
    FROM subscription_lines l JOIN accounts a USING (account_id)
    WHERE NOT l.is_trial AND a.account_type = 'customer'
      AND l.valid_from <= DATE '2026-09-30' AND (l.valid_to IS NULL OR l.valid_to > DATE '2026-09-30')) WHERE rn = 1)
SELECT SUM(COALESCE(c.arr, 0)) / SUM(o.arr) AS value FROM snap_open o LEFT JOIN snap_close c USING (account_id);

-- name: q3_enterprise_arr
SELECT SUM(arr) AS value FROM (
  SELECT l.account_id, l.mrr_usd * 12 AS arr,
         row_number() OVER (PARTITION BY l.account_id ORDER BY l.valid_from DESC, l.subscription_line_id DESC) rn
  FROM subscription_lines l JOIN accounts a USING (account_id)
  WHERE NOT l.is_trial AND a.account_type = 'customer' AND a.segment = 'Enterprise'
    AND l.valid_from <= DATE '2026-09-30' AND (l.valid_to IS NULL OR l.valid_to > DATE '2026-09-30')) WHERE rn = 1;

-- name: q3_logo_churn_by_segment
WITH snap_open AS (
  SELECT account_id FROM (
    SELECT l.account_id, row_number() OVER (PARTITION BY l.account_id ORDER BY l.valid_from DESC) rn
    FROM subscription_lines l JOIN accounts a USING (account_id)
    WHERE NOT l.is_trial AND a.account_type = 'customer'
      AND l.valid_from <= DATE '2026-06-30' AND (l.valid_to IS NULL OR l.valid_to > DATE '2026-06-30')) WHERE rn = 1),
snap_close AS (
  SELECT DISTINCT l.account_id FROM subscription_lines l
  WHERE NOT l.is_trial AND l.valid_from <= DATE '2026-09-30' AND (l.valid_to IS NULL OR l.valid_to > DATE '2026-09-30'))
SELECT a.segment AS label, COUNT(*) FILTER (WHERE c.account_id IS NULL) * 1.0 / COUNT(*) AS value
FROM snap_open o LEFT JOIN snap_close c USING (account_id) JOIN accounts a USING (account_id)
GROUP BY a.segment ORDER BY value DESC;

-- name: q3_net_revenue_by_region
SELECT a.region AS label,
       SUM(CASE WHEN i.doc_type = 'invoice' THEN i.amount_usd ELSE -i.amount_usd END) AS value
FROM invoices i JOIN accounts a USING (account_id)
WHERE i.status <> 'void' AND a.account_type = 'customer'
  AND i.invoice_date BETWEEN DATE '2026-07-01' AND DATE '2026-09-30'
GROUP BY a.region ORDER BY value DESC;
