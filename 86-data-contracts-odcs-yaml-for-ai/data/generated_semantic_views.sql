-- Auto-generated from ODCS vv3.0.2 contract: vespera-battery-incidents-v2 (v2.0.1)
-- Target role: analytics_ai_agent (pii_allowed=False)
CREATE OR REPLACE VIEW v_battery_incidents AS
SELECT
    inc_id,
    s_id,
    h_id,
    sev_lv,
    CASE sev_lv WHEN 1 THEN 'low' WHEN 2 THEN 'medium' WHEN 3 THEN 'high' WHEN 4 THEN 'critical' ELSE 'unknown' END AS severity_label,
    ROUND(tmp_dc * 0.1, 4) AS temp_celsius,
    ts_utc
FROM fct_inc_04;


-- Auto-generated from ODCS vv3.0.2 contract: vespera-charging-hubs-v1 (v1.4.0)
-- Target role: analytics_ai_agent (pii_allowed=False)
CREATE OR REPLACE VIEW v_charging_hubs AS
SELECT
    h_id,
    hub_nm,
    rg_cd,
    cap_kw,
    st_flg,
    CASE st_flg WHEN 1 THEN 'active' WHEN 2 THEN 'maintenance' WHEN 3 THEN 'decommissioned' ELSE 'unknown' END AS hub_status,
    '***REDACTED_PII***' AS mgr_em_masked,
    updated_utc
FROM dim_hub_01;


-- Auto-generated from ODCS vv3.0.2 contract: vespera-charging-sessions-v3 (v3.1.0)
-- Target role: analytics_ai_agent (pii_allowed=False)
CREATE OR REPLACE VIEW v_charging_sessions AS
SELECT
    s_id,
    h_id,
    fl_id,
    drv_id,
    ROUND(e_wh * 0.001, 4) AS energy_kwh,
    ROUND(amt_c * 0.01, 4) AS revenue_usd,
    ROUND(dur_s * 0.0166666667, 4) AS duration_min,
    st_cd,
    CASE st_cd WHEN 1 THEN 'completed' WHEN 2 THEN 'aborted' WHEN 3 THEN 'faulted' WHEN 4 THEN 'pending' ELSE 'unknown' END AS session_status,
    ts_utc,
    '***REDACTED_PII***' AS drv_em_masked,
    '***REDACTED_PII***' AS drv_ph_masked
FROM fct_chg_02;


-- Auto-generated from ODCS vv3.0.2 contract: vespera-fleet-accounts-v1 (v1.2.0)
-- Target role: analytics_ai_agent (pii_allowed=False)
CREATE OR REPLACE VIEW v_fleet_accounts AS
SELECT
    fl_id,
    org_nm,
    tier_cd,
    CASE tier_cd WHEN 'T1' THEN 'Enterprise' WHEN 'T2' THEN 'Growth' WHEN 'T3' THEN 'Starter' ELSE 'unknown' END AS fleet_tier,
    bill_ccy,
    '***REDACTED_PII***' AS tax_id_masked,
    updated_utc
FROM dim_flt_03;
