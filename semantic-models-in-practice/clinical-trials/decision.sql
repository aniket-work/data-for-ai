SELECT visit_id AS item,site_id AS segment,CAST(visit_status='scheduled' AND scheduled_date<DATE '2026-09-30' AS INTEGER) AS amount FROM scheduled_visits WHERE visit_status<>'superseded';
