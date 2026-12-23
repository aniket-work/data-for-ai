"""Side-by-side warehouse AISQL syntax reference across 4 major platforms."""
from __future__ import annotations

SYNTAX_REF = {
    "snowflake": {
        "name": "Snowflake Cortex AISQL",
        "operators": ["AI_COMPLETE", "AI_FILTER", "AI_CLASSIFY", "AI_JOIN", "AI_REDACT"],
        "pricing_note": "Billed per million input/output tokens in Snowflake credits + virtual warehouse compute.",
        "sql": """-- Snowflake Cortex AISQL: Predicate Pushdown + Redaction
WITH urgent_open AS (
    SELECT ticket_id, AI_REDACT(ticket_text) AS safe_text
    FROM service_tickets
    WHERE status IN ('OPEN', 'ESCALATED')
      AND priority IN ('P1', 'P2')
      AND created_at >= DATEADD('day', -30, CURRENT_TIMESTAMP())
)
SELECT
    ticket_id,
    AI_CLASSIFY(safe_text, ['refrigerant_leak','compressor_failure',
                            'sensor_calibration','preventive_pm','billing_dispute']):labels[0] AS category,
    AI_COMPLETE('llama3.3-70b', CONCAT('Summarize fix in 1 line: ', safe_text)) AS summary
FROM urgent_open
WHERE AI_FILTER(PROMPT('Is this an active cooling outage? {0}', safe_text));""",
    },
    "bigquery": {
        "name": "Google BigQuery AI Functions",
        "operators": ["AI.GENERATE", "AI.GENERATE_BOOL", "AI.GENERATE_TABLE", "ML.GENERATE_TEXT"],
        "pricing_note": "Billed via BigQuery query bytes scanned + Vertex AI Gemini token pricing per row.",
        "sql": """-- BigQuery AI.GENERATE_BOOL + AI.GENERATE with CTE Pushdown
WITH urgent_open AS (
    SELECT ticket_id, REGEXP_REPLACE(ticket_text, r'[\w.-]+@[\w.-]+', '[EMAIL]') AS safe_text
    FROM analytics.service_tickets
    WHERE status IN ('OPEN', 'ESCALATED')
      AND priority IN ('P1', 'P2')
      AND created_at >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 30 DAY)
)
SELECT
    ticket_id,
    AI.GENERATE(
        CONCAT('Classify and summarize in 1 line: ', safe_text),
        connection_id => 'us.vertex_conn',
        endpoint => 'gemini-2.5-flash'
    ).result AS summary
FROM urgent_open
WHERE AI.GENERATE_BOOL(
    CONCAT('Is this an active cooling outage? ', safe_text),
    connection_id => 'us.vertex_conn'
).result = TRUE;""",
    },
    "databricks": {
        "name": "Databricks SQL AI Functions",
        "operators": ["ai_query", "ai_classify", "ai_mask", "ai_extract", "ai_summarize"],
        "pricing_note": "Billed per Foundation Model API / Provisioned Throughput tokens + SQL Warehouse DBU.",
        "sql": """-- Databricks SQL: ai_mask() + ai_classify() + ai_query()
WITH urgent_open AS (
    SELECT
        ticket_id,
        ai_mask(ticket_text, ARRAY('email', 'phone', 'account_id')) AS safe_text
    FROM main.field_ops.service_tickets
    WHERE status IN ('OPEN', 'ESCALATED')
      AND priority IN ('P1', 'P2')
      AND created_at >= CURRENT_TIMESTAMP() - INTERVAL 30 DAYS
)
SELECT
    ticket_id,
    ai_classify(safe_text, ARRAY('refrigerant_leak','compressor_failure',
                                 'sensor_calibration','preventive_pm','billing_dispute')) AS category,
    ai_query('databricks-meta-llama-3-3-70b-instruct',
             CONCAT('Summarize fix in 1 line: ', safe_text)) AS summary
FROM urgent_open;""",
    },
    "azure_sql": {
        "name": "Azure SQL / Fabric External Models",
        "operators": ["AI_GENERATE_EMBEDDINGS", "sp_invoke_external_rest_endpoint"],
        "pricing_note": "Billed via Azure OpenAI token metering + Azure SQL vCore / DTU compute.",
        "sql": """-- Azure SQL: Pre-filter in CTE, then invoke external model endpoint
WITH urgent_open AS (
    SELECT TOP (200) ticket_id, ticket_text
    FROM dbo.service_tickets
    WHERE status IN ('OPEN', 'ESCALATED')
      AND priority IN ('P1', 'P2')
      AND created_at >= DATEADD(DAY, -30, SYSUTCDATETIME())
)
SELECT
    u.ticket_id,
    JSON_VALUE(resp.response, '$.result.choices[0].message.content') AS summary
FROM urgent_open u
CROSS APPLY (
    -- Invoked via sp_invoke_external_rest_endpoint / external model wrapper
    SELECT dbo.fn_ai_complete_redacted(u.ticket_text) AS response
) resp;""",
    },
}
