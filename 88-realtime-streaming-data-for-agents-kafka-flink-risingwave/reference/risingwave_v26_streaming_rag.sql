-- RisingWave v2.6+ Reference: Real-Time Streaming RAG & Materialized Views
-- Connects directly to Kafka/Redpanda topics, maintains incremental 5-minute
-- sliding windows, and indexes live embeddings with native HNSW vector search.

-- 1. Ingest live fleet & hub telemetry from Kafka / Redpanda
CREATE SOURCE hub_telemetry_src (
    event_id        VARCHAR,
    event_ts        TIMESTAMPTZ,
    hub_id          VARCHAR,
    dock_id         VARCHAR,
    dock_status     VARCHAR,     -- OPEN | CONGESTED | OFFLINE
    inverter_volts  DOUBLE PRECISION,
    queue_depth     INT,
    ev_charge_kw    DOUBLE PRECISION
) WITH (
    connector = 'kafka',
    topic = 'fleet.telemetry',
    properties.bootstrap.server = 'redpanda:9092',
    scan.startup.mode = 'earliest'
) FORMAT PLAIN ENCODE JSON;

-- 2. Ingest unstructured live operator incident notes with 384-dim embeddings
CREATE TABLE ops_incident_notes (
    note_id         VARCHAR PRIMARY KEY,
    event_ts        TIMESTAMPTZ,
    hub_id          VARCHAR,
    severity        VARCHAR,
    category        VARCHAR,
    note_text       VARCHAR,
    embedding       VECTOR(384)
);

-- 3. Incremental Materialized View: 5-minute hopping window hub health
CREATE MATERIALIZED VIEW mv_hub_live_health AS
SELECT
    hub_id,
    window_start,
    window_end,
    COUNT(*) AS event_count,
    AVG(inverter_volts) AS avg_volts,
    MAX(queue_depth) AS peak_queue,
    SUM(CASE WHEN dock_status = 'OFFLINE' THEN 1 ELSE 0 END) AS offline_signals,
    CASE
        WHEN SUM(CASE WHEN dock_status = 'OFFLINE' THEN 1 ELSE 0 END) >= 2
          OR AVG(inverter_volts) < 208.0 THEN 'CRITICAL'
        WHEN MAX(queue_depth) >= 12 THEN 'DEGRADED'
        ELSE 'HEALTHY'
    END AS live_health_state
FROM HOP(hub_telemetry_src, event_ts, INTERVAL '1' MINUTE, INTERVAL '5' MINUTE)
GROUP BY hub_id, window_start, window_end;

-- 4. RisingWave v2.6+ Native HNSW Vector Index for Real-Time Streaming RAG
CREATE INDEX idx_ops_notes_hnsw
ON ops_incident_notes
USING hnsw (embedding vector_cosine_ops)
WITH (m = 16, ef_construction = 64);

-- 5. Live Sub-Second Agent Context Query (Structured State + Vector RAG in 1 SQL)
-- $1 = query_embedding (VECTOR(384)), $2 = target hub_id
SELECT
    n.note_id,
    n.event_ts,
    n.hub_id,
    n.severity,
    n.note_text,
    h.live_health_state,
    h.peak_queue,
    1.0 - (n.embedding <=> $1::VECTOR(384)) AS cosine_sim
FROM ops_incident_notes n
LEFT JOIN mv_hub_live_health h ON n.hub_id = h.hub_id
WHERE n.hub_id = $2
  AND n.event_ts >= NOW() - INTERVAL '15' MINUTE
ORDER BY n.embedding <=> $1::VECTOR(384)
LIMIT 5;
