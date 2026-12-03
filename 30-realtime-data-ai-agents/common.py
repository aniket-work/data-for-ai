"""Shared constants for the Fernhollow demo (fictional outdoor-gear retailer)."""
import os
BOOT = os.environ.get("KAFKA_BOOT", "localhost:9092")
FLINK = "http://localhost:8081"
LLM = "http://127.0.0.1:8090/v1/chat/completions"
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data"); os.makedirs(DATA, exist_ok=True)
SNAPSHOT_DB = os.path.join(DATA, "snapshot_0200.duckdb")
TOPICS = ["inventory_events", "shipment_events", "order_lines", "inventory_live", "delay_alerts", "at_risk_orders"]
SKUS = {
  "TRL-45": "Trailhead 45L Pack", "STV-1": "Ember Camp Stove", "BAG-20": "Summit 20F Sleeping Bag",
  "TNT-2": "Ridgeline 2P Tent", "LMP-3": "Glowline Headlamp",
}
DCS = {"RNO": "Reno", "CMH": "Columbus"}
SHIPMENT = "SHP-7731"
OLD_ETA = "2026-12-03 06:00:00"
NEW_ETA = "2026-12-07 06:00:00"
