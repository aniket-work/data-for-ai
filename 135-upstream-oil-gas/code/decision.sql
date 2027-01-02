SELECT well_id||':'||CAST(day AS VARCHAR) AS item,facility_id AS segment,planned_barrels-actual_barrels AS amount FROM well_day_output;
