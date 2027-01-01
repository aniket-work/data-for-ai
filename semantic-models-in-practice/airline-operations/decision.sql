SELECT passenger_id AS item,min(outcome) AS segment,1 AS amount FROM passenger_connections WHERE protected_connection AND outcome IN ('missed','cancelled') GROUP BY passenger_id;
