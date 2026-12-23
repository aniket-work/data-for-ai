"""Apache Flink Agents Reference Pattern: Event-Driven Stateful Dispatch Agent.

Illustrates the open-source Apache Flink Agents programming model (developed with
Alibaba Cloud, LinkedIn, and Ververica): keyed streaming state, sliding-window
anomaly detection, exactly-once checkpoints, and live tool actions on Kafka streams.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class HubAlertEvent:
    event_id: str
    hub_id: str
    dock_id: str
    signal_type: str       # VOLTAGE_DROP | DOCK_OFFLINE | QUEUE_SPIKE | FRAUD_OVERRIDE
    severity: str
    timestamp_sec: float
    payload: dict[str, Any] = field(default_factory=dict)


class VeloGridDispatchAgent:
    """Reference Flink Agents workflow with keyed short-term memory & tool execution.

    In Apache Flink Agents:
      - Events arrive partitioned by key (hub_id or account_id).
      - Short-term memory lives inside Flink's managed RocksDB state backend,
        protected by exactly-once checkpoints.
      - @action handlers react sub-second to multi-signal patterns without
        polling a batch warehouse.
    """

    WINDOW_SEC = 300.0  # 5-minute stateful sliding window

    def __init__(self, tool_registry: dict[str, Any]):
        self.tools = tool_registry
        self.keyed_window_state: dict[str, list[HubAlertEvent]] = {}

    def on_event(self, event: HubAlertEvent, ctx_memory: dict[str, Any]) -> dict[str, Any] | None:
        """@action(listen_events=[HubAlertEvent])"""
        key = event.hub_id
        buf = self.keyed_window_state.setdefault(key, [])
        buf.append(event)

        # Evict events outside the 5-minute event-time watermark window
        cutoff = event.timestamp_sec - self.WINDOW_SEC
        buf[:] = [e for e in buf if e.timestamp_sec >= cutoff]

        distinct_signals = {e.signal_type for e in buf}

        # Multi-signal cascading outage trigger: >= 2 distinct fault signals within 5 min
        if len(distinct_signals) >= 2 and len(buf) >= 3:
            rag_notes = self.tools["query_live_rag"](hub_id=key, query=f"{key} outage reroute")
            decision = {
                "action": "REROUTE_AND_LOCK_DOCK",
                "hub_id": key,
                "signals_in_window": sorted(distinct_signals),
                "evidence_notes": [n["note_id"] for n in rag_notes[:2]],
                "checkpoint_id": ctx_memory.get("checkpoint_id", 0) + 1,
            }
            ctx_memory["last_action"] = decision
            return decision
        return None
