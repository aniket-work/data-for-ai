SELECT incident_id||':'||subscription_id AS item,tower_id AS segment,CAST(restored_minute-start_minute>sla_minutes AS INTEGER) AS amount FROM subscription_incidents;
