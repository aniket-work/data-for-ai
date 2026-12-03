SET 'execution.runtime-mode' = 'streaming';
SET 'parallelism.default' = '1';
-- sources (Kafka topics, JSON)
CREATE TABLE inventory_events (sku STRING, dc STRING, delta INT, reason STRING, event_ts TIMESTAMP(3))
 WITH ('connector'='kafka','topic'='inventory_events','properties.bootstrap.servers'='localhost:9092','properties.group.id'='flink-inv','scan.startup.mode'='earliest-offset','format'='json','json.timestamp-format.standard'='SQL');
CREATE TABLE shipment_events (event_id STRING, shipment_id STRING, status STRING, sku STRING, qty INT, dc STRING, supplier STRING, eta TIMESTAMP(3), new_eta TIMESTAMP(3), reason STRING, event_ts TIMESTAMP(3))
 WITH ('connector'='kafka','topic'='shipment_events','properties.bootstrap.servers'='localhost:9092','properties.group.id'='flink-shp','scan.startup.mode'='earliest-offset','format'='json','json.timestamp-format.standard'='SQL');
CREATE TABLE order_lines (order_id STRING, customer STRING, tier STRING, sku STRING, qty INT, dc STRING, ship_method STRING, promise_date DATE, allocated_shipment_id STRING, placed_ts TIMESTAMP(3))
 WITH ('connector'='kafka','topic'='order_lines','properties.bootstrap.servers'='localhost:9092','properties.group.id'='flink-ord','scan.startup.mode'='earliest-offset','format'='json','json.timestamp-format.standard'='SQL');
-- sinks
CREATE TABLE inventory_live (sku STRING, dc STRING, on_hand BIGINT, last_event_ts TIMESTAMP(3), PRIMARY KEY (sku, dc) NOT ENFORCED)
 WITH ('connector'='upsert-kafka','topic'='inventory_live','properties.bootstrap.servers'='localhost:9092','key.format'='json','value.format'='json','value.json.timestamp-format.standard'='SQL');
CREATE TABLE delay_alerts (event_id STRING, shipment_id STRING, sku STRING, qty INT, dc STRING, supplier STRING, old_eta TIMESTAMP(3), new_eta TIMESTAMP(3), delay_hours BIGINT, reason STRING, event_ts TIMESTAMP(3))
 WITH ('connector'='kafka','topic'='delay_alerts','properties.bootstrap.servers'='localhost:9092','format'='json','json.timestamp-format.standard'='SQL');
CREATE TABLE at_risk_orders (order_id STRING, customer STRING, tier STRING, sku STRING, qty INT, dc STRING, ship_method STRING, promise_date DATE, shipment_id STRING, new_eta TIMESTAMP(3), PRIMARY KEY (order_id) NOT ENFORCED)
 WITH ('connector'='upsert-kafka','topic'='at_risk_orders','properties.bootstrap.servers'='localhost:9092','key.format'='json','value.format'='json','value.json.timestamp-format.standard'='SQL');
-- job 1: live inventory = running sum of every stock movement
SET 'pipeline.name' = 'live-inventory';
INSERT INTO inventory_live SELECT sku, dc, SUM(delta), MAX(event_ts) FROM inventory_events GROUP BY sku, dc;
-- job 2: enrich a DELAYED shipment event with the delay in hours
SET 'pipeline.name' = 'delay-enrichment';
INSERT INTO delay_alerts SELECT event_id, shipment_id, sku, qty, dc, supplier, eta, new_eta, TIMESTAMPDIFF(HOUR, eta, new_eta), reason, event_ts FROM shipment_events WHERE status = 'DELAYED';
-- job 3: join delayed shipments with the orders reserved against them; at risk if new ETA + 2 days handling misses the promise date
SET 'pipeline.name' = 'at-risk-orders-join';
INSERT INTO at_risk_orders SELECT o.order_id, o.customer, o.tier, o.sku, o.qty, o.dc, o.ship_method, o.promise_date, s.shipment_id, s.new_eta
 FROM order_lines o JOIN shipment_events s ON o.allocated_shipment_id = s.shipment_id
 WHERE s.status = 'DELAYED' AND o.promise_date < CAST(s.new_eta + INTERVAL '2' DAY AS DATE);
