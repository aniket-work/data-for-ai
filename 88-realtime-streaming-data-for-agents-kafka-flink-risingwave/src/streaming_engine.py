"""Local CPU Streaming Agent Engine (Kafka-style log + Flink-style windows + RisingWave v2.6-style live vector RAG).

Uses fastembed (BAAI/bge-small-en-v1.5) for 100% local CPU 384-dim embeddings and DuckDB for
materialized view inspection.
"""
from __future__ import annotations

import time
from typing import Any
import numpy as np
from fastembed import TextEmbedding

EMBED_MODEL_NAME = "BAAI/bge-small-en-v1.5"
EMBED_CACHE_DIR = None  # defaults to fastembed cache


class StreamingVectorIndex:
    """RisingWave v2.6-style incremental streaming vector store + materialized hub state."""

    def __init__(self, embedder: TextEmbedding):
        self.embedder = embedder
        self.docs: list[dict[str, Any]] = []
        self.vectors: np.ndarray | None = None
        self.hub_mv: dict[str, dict[str, Any]] = {}
        self.last_ingested_ts: float = 0.0
        self.total_embeddings_computed: int = 0

    def upsert_note(self, note: dict[str, Any]) -> float:
        """Incrementally embed and upsert a single incoming incident note."""
        t0 = time.perf_counter()
        vec = next(self.embedder.embed([note["note_text"]]))
        vec = np.asarray(vec, dtype=np.float32)
        norm = float(np.linalg.norm(vec)) or 1.0
        vec = vec / norm

        self.docs.append(note)
        if self.vectors is None:
            self.vectors = vec.reshape(1, -1)
        else:
            self.vectors = np.vstack([self.vectors, vec.reshape(1, -1)])
        self.last_ingested_ts = max(self.last_ingested_ts, float(note["event_ts"]))
        self.total_embeddings_computed += 1
        return (time.perf_counter() - t0) * 1000.0

    def batch_reindex(self, notes: list[dict[str, Any]]) -> float:
        """Full batch re-embedding of all notes (traditional periodic RAG ETL)."""
        t0 = time.perf_counter()
        texts = [n["note_text"] for n in notes]
        vecs = np.asarray(list(self.embedder.embed(texts)), dtype=np.float32)
        norms = np.linalg.norm(vecs, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        self.vectors = vecs / norms
        self.docs = list(notes)
        if notes:
            self.last_ingested_ts = max(float(n["event_ts"]) for n in notes)
        self.total_embeddings_computed += len(notes)
        return (time.perf_counter() - t0) * 1000.0

    def apply_telemetry(self, ev: dict[str, Any]) -> None:
        """Incrementally update mv_hub_live_health materialized view."""
        hub = ev["hub_id"]
        self.hub_mv[hub] = {
            "hub_id": hub,
            "dock_id": ev["dock_id"],
            "dock_status": ev["dock_status"],
            "inverter_volts": ev["inverter_volts"],
            "queue_depth": ev["queue_depth"],
            "event_ts": ev["event_ts"],
            "signal_type": ev["signal_type"],
        }
        self.last_ingested_ts = max(self.last_ingested_ts, float(ev["event_ts"]))

    def query_live_rag(
        self,
        query: str,
        hub_id: str,
        as_of_ts: float,
        top_k: int = 3,
    ) -> list[dict[str, Any]]:
        """Retrieve most relevant AND freshest notes for a hub as of as_of_ts."""
        if not self.docs or self.vectors is None:
            return []
        qvec = next(self.embedder.embed([query]))
        qvec = np.asarray(qvec, dtype=np.float32)
        qvec = qvec / (float(np.linalg.norm(qvec)) or 1.0)

        sims = self.vectors @ qvec
        candidates = []
        for idx, doc in enumerate(self.docs):
            if doc["hub_id"] != hub_id:
                continue
            if float(doc["event_ts"]) > as_of_ts:
                continue
            age_sec = max(0.0, as_of_ts - float(doc["event_ts"]))
            # Time-aware recency boost (RisingWave streaming RAG pattern)
            recency_bonus = 0.35 / (1.0 + age_sec / 600.0)
            score = float(sims[idx]) + recency_bonus
            candidates.append({
                "note_id": doc["note_id"],
                "event_ts": doc["event_ts"],
                "age_sec": round(age_sec, 1),
                "category": doc["category"],
                "severity": doc["severity"],
                "note_text": doc["note_text"],
                "expected_action": doc["expected_action"],
                "cosine_sim": round(float(sims[idx]), 4),
                "combined_score": round(score, 4),
            })
        candidates.sort(key=lambda x: (x["combined_score"], x["event_ts"]), reverse=True)
        return candidates[:top_k]


class StatefulWindowDetector:
    """Flink Agents-style 5-minute keyed sliding-window anomaly detector."""

    def __init__(self, window_sec: float = 300.0):
        self.window_sec = window_sec

    def detect_stateful_window(self, scenario: dict[str, Any]) -> bool:
        eval_ts = float(scenario["eval_ts"])
        cutoff = eval_ts - self.window_sec
        in_win = [e for e in scenario["events"] if cutoff <= float(e["ts"]) <= eval_ts]
        warn_or_high = [e for e in in_win if e["severity"] in ("WARN", "HIGH", "CRITICAL")]
        distinct_signals = {e["signal"] for e in warn_or_high}
        has_note_evidence = any("note" in e for e in warn_or_high)
        # Fires when >= 3 anomalous signals spanning >= 2 distinct signal types (or note corroboration) occur in 5-min window
        return len(warn_or_high) >= 3 and (len(distinct_signals) >= 2 or has_note_evidence)

    @staticmethod
    def detect_stateless_point(scenario: dict[str, Any]) -> bool:
        """Stateless lookup: looks only at the single latest telemetry event without window memory."""
        if not scenario["events"]:
            return False
        latest = max(scenario["events"], key=lambda e: float(e["ts"]))
        # Only triggers if the single latest event is CRITICAL or has an explicit HIGH note (misses multi-WARN cascades, false-positives on isolated WARN if threshold lowered)
        # Realistic stateless rule: fires on WARN/HIGH on the latest event -> causes false positives on isolated noise & misses when heartbeat follows
        return latest["severity"] in ("WARN", "HIGH", "CRITICAL") and latest["signal"] != "NOTE_MATCH"

    @staticmethod
    def detect_batch_snapshot(scenario: dict[str, Any]) -> bool:
        """Hourly batch snapshot: evaluates only events > 30 min old -> misses live 5-min cascades completely."""
        eval_ts = float(scenario["eval_ts"])
        stale_cutoff = eval_ts - 1800.0
        old_high = [e for e in scenario["events"] if float(e["ts"]) <= stale_cutoff and e["severity"] in ("HIGH", "CRITICAL")]
        return len(old_high) > 0
