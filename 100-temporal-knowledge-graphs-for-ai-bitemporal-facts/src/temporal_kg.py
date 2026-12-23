"""Bi-Temporal Knowledge Graph Engine (SQLite + NetworkX, 100% local CPU).

Tracks two independent clocks on every relationship edge:
  1. Valid Time (valid_from, valid_to): when the fact was true in the real world.
  2. Transaction / System Time (ingested_at, superseded_at): when our system learned
     or corrected that fact (preserving full retroactive audit lineage).
"""
from __future__ import annotations

import json
import math
import re
import sqlite3
from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import networkx as nx

OPEN_END = "9999-12-31"


def prev_day(iso_date: str) -> str:
    d = date.fromisoformat(iso_date) - timedelta(days=1)
    return d.isoformat()


@dataclass
class WriteResult:
    edge_id: int
    closed_valid_edges: int
    superseded_edges: int
    rejected_overlap: bool = False
    reason: str = "accepted"


class BiTemporalKG:
    """SQLite-backed Bi-Temporal Knowledge Graph with NetworkX multi-hop traversal."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self.db_path = str(db_path)
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        cur = self.conn.cursor()
        cur.executescript(
            """
            CREATE TABLE IF NOT EXISTS entities (
                entity_id TEXT PRIMARY KEY,
                entity_type TEXT NOT NULL,
                label TEXT NOT NULL,
                region TEXT DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS edges (
                edge_id INTEGER PRIMARY KEY AUTOINCREMENT,
                src_id TEXT NOT NULL,
                src_type TEXT NOT NULL,
                rel_type TEXT NOT NULL,
                dst_id TEXT NOT NULL,
                dst_type TEXT NOT NULL,
                props_json TEXT NOT NULL DEFAULT '{}',
                valid_from TEXT NOT NULL,
                valid_to TEXT NOT NULL DEFAULT '9999-12-31',
                ingested_at TEXT NOT NULL,
                superseded_at TEXT NOT NULL DEFAULT '9999-12-31',
                source_doc TEXT NOT NULL DEFAULT '',
                change_reason TEXT NOT NULL DEFAULT '',
                is_restatement INTEGER NOT NULL DEFAULT 0
            );

            CREATE INDEX IF NOT EXISTS idx_edges_src_bitemporal
                ON edges (src_id, rel_type, valid_from, valid_to, ingested_at, superseded_at);
            CREATE INDEX IF NOT EXISTS idx_edges_dst_bitemporal
                ON edges (dst_id, rel_type, valid_from, valid_to, ingested_at, superseded_at);
            CREATE INDEX IF NOT EXISTS idx_edges_time_window
                ON edges (valid_from, valid_to, ingested_at, superseded_at);
            """
        )
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    def upsert_entity(self, entity_id: str, entity_type: str, label: str, region: str = "") -> None:
        self.conn.execute(
            """
            INSERT INTO entities (entity_id, entity_type, label, region)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(entity_id) DO UPDATE SET
                entity_type = excluded.entity_type,
                label = excluded.label,
                region = excluded.region
            """,
            (entity_id, entity_type, label, region),
        )

    def assert_fact(
        self,
        src_id: str,
        src_type: str,
        rel_type: str,
        dst_id: str,
        dst_type: str,
        valid_from: str,
        ingested_at: str,
        valid_to: str = OPEN_END,
        source_doc: str = "",
        change_reason: str = "",
        props: dict[str, Any] | None = None,
        single_valued: bool = True,
        reject_contradiction: bool = False,
    ) -> WriteResult:
        """Non-destructive write gate for state transitions and new facts.

        For single-valued relations (e.g. OWNED_BY, PARENT_OF, PRICING_TIER, CERT_STATUS):
        - Automatically closes prior currently-active edges whose valid interval
          extends into [valid_from, valid_to] by setting their valid_to = valid_from - 1 day
          (while preserving the prior belief in transaction time via superseding + re-inserting
          the closed segment when needed, or closing open-ended active intervals cleanly).
        - If reject_contradiction=True and an exact overlapping active interval already exists
          at the same valid_from with a different dst_id, rejects the write to prevent corruption.
        """
        props_str = json.dumps(props or {}, sort_keys=True)
        cur = self.conn.cursor()
        closed_valid = 0
        superseded = 0

        if single_valued:
            # Find currently believed edges for (src_id, rel_type) that overlap [valid_from, valid_to]
            overlapping = cur.execute(
                """
                SELECT * FROM edges
                WHERE src_id = ? AND rel_type = ?
                  AND superseded_at = ?
                  AND valid_from <= ? AND valid_to >= ?
                ORDER BY valid_from ASC
                """,
                (src_id, rel_type, OPEN_END, valid_to, valid_from),
            ).fetchall()

            for row in overlapping:
                # Exact duplicate check
                if (
                    row["dst_id"] == dst_id
                    and row["valid_from"] == valid_from
                    and row["valid_to"] == valid_to
                ):
                    return WriteResult(
                        edge_id=row["edge_id"],
                        closed_valid_edges=0,
                        superseded_edges=0,
                        rejected_overlap=True,
                        reason="duplicate_ignored",
                    )

                if reject_contradiction and row["valid_from"] >= valid_from:
                    return WriteResult(
                        edge_id=-1,
                        closed_valid_edges=0,
                        superseded_edges=0,
                        rejected_overlap=True,
                        reason="contradiction_rejected",
                    )

                # Close the prior active edge non-destructively:
                # 1. Supersede the old open-ended row at ingested_at
                cur.execute(
                    "UPDATE edges SET superseded_at = ? WHERE edge_id = ?",
                    (ingested_at, row["edge_id"]),
                )
                superseded += 1

                # 2. If the old edge started strictly before valid_from, insert its closed historical prefix
                if row["valid_from"] < valid_from:
                    closed_end = prev_day(valid_from)
                    cur.execute(
                        """
                        INSERT INTO edges (
                            src_id, src_type, rel_type, dst_id, dst_type, props_json,
                            valid_from, valid_to, ingested_at, superseded_at,
                            source_doc, change_reason, is_restatement
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            row["src_id"],
                            row["src_type"],
                            row["rel_type"],
                            row["dst_id"],
                            row["dst_type"],
                            row["props_json"],
                            row["valid_from"],
                            closed_end,
                            ingested_at,
                            OPEN_END,
                            row["source_doc"],
                            f"interval_closed_by:{change_reason or 'transition'}",
                            0,
                        ),
                    )
                    closed_valid += 1

        cur.execute(
            """
            INSERT INTO edges (
                src_id, src_type, rel_type, dst_id, dst_type, props_json,
                valid_from, valid_to, ingested_at, superseded_at,
                source_doc, change_reason, is_restatement
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
            """,
            (
                src_id,
                src_type,
                rel_type,
                dst_id,
                dst_type,
                props_str,
                valid_from,
                valid_to,
                ingested_at,
                OPEN_END,
                source_doc,
                change_reason,
            ),
        )
        new_id = int(cur.lastrowid)
        self.conn.commit()
        return WriteResult(
            edge_id=new_id,
            closed_valid_edges=closed_valid,
            superseded_edges=superseded,
        )

    def restate_fact(
        self,
        src_id: str,
        src_type: str,
        rel_type: str,
        dst_id: str,
        dst_type: str,
        valid_from: str,
        valid_to: str,
        ingested_at: str,
        source_doc: str,
        change_reason: str,
        props: dict[str, Any] | None = None,
    ) -> WriteResult:
        """Retroactive audit restatement: preserves prior system belief in transaction time.

        Any currently-active belief overlapping [valid_from, valid_to] is marked
        superseded_at = ingested_at (so queries with tx_at < ingested_at still see
        what the AI believed before the audit!), and any non-overlapping prefix/suffix
        is cleanly preserved under the new transaction time.
        """
        props_str = json.dumps(props or {}, sort_keys=True)
        cur = self.conn.cursor()
        overlapping = cur.execute(
            """
            SELECT * FROM edges
            WHERE src_id = ? AND rel_type = ?
              AND superseded_at = ?
              AND valid_from <= ? AND valid_to >= ?
            ORDER BY valid_from ASC
            """,
            (src_id, rel_type, OPEN_END, valid_to, valid_from),
        ).fetchall()

        superseded = 0
        closed_valid = 0
        for row in overlapping:
            cur.execute(
                "UPDATE edges SET superseded_at = ? WHERE edge_id = ?",
                (ingested_at, row["edge_id"]),
            )
            superseded += 1

            # Preserve prefix before valid_from
            if row["valid_from"] < valid_from:
                cur.execute(
                    """
                    INSERT INTO edges (
                        src_id, src_type, rel_type, dst_id, dst_type, props_json,
                        valid_from, valid_to, ingested_at, superseded_at,
                        source_doc, change_reason, is_restatement
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
                    """,
                    (
                        row["src_id"],
                        row["src_type"],
                        row["rel_type"],
                        row["dst_id"],
                        row["dst_type"],
                        row["props_json"],
                        row["valid_from"],
                        prev_day(valid_from),
                        ingested_at,
                        OPEN_END,
                        row["source_doc"],
                        f"restatement_prefix:{change_reason}",
                    ),
                )
                closed_valid += 1

            # Preserve suffix after valid_to
            if valid_to != OPEN_END and row["valid_to"] > valid_to:
                next_start = (date.fromisoformat(valid_to) + timedelta(days=1)).isoformat()
                cur.execute(
                    """
                    INSERT INTO edges (
                        src_id, src_type, rel_type, dst_id, dst_type, props_json,
                        valid_from, valid_to, ingested_at, superseded_at,
                        source_doc, change_reason, is_restatement
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
                    """,
                    (
                        row["src_id"],
                        row["src_type"],
                        row["rel_type"],
                        row["dst_id"],
                        row["dst_type"],
                        row["props_json"],
                        next_start,
                        row["valid_to"],
                        ingested_at,
                        OPEN_END,
                        row["source_doc"],
                        f"restatement_suffix:{change_reason}",
                    ),
                )
                closed_valid += 1

        cur.execute(
            """
            INSERT INTO edges (
                src_id, src_type, rel_type, dst_id, dst_type, props_json,
                valid_from, valid_to, ingested_at, superseded_at,
                source_doc, change_reason, is_restatement
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
            """,
            (
                src_id,
                src_type,
                rel_type,
                dst_id,
                dst_type,
                props_str,
                valid_from,
                valid_to,
                ingested_at,
                OPEN_END,
                source_doc,
                change_reason,
            ),
        )
        new_id = int(cur.lastrowid)
        self.conn.commit()
        return WriteResult(
            edge_id=new_id,
            closed_valid_edges=closed_valid,
            superseded_edges=superseded,
            reason="restated",
        )

    def query_relation(
        self,
        src_id: str,
        rel_type: str,
        valid_at: str,
        tx_at: str = OPEN_END,
    ) -> list[dict[str, Any]]:
        """Point-in-time bi-temporal query: what was true at valid_at, as known at tx_at."""
        rows = self.conn.execute(
            """
            SELECT * FROM edges
            WHERE src_id = ? AND rel_type = ?
              AND valid_from <= ? AND valid_to >= ?
              AND ingested_at <= ? AND superseded_at > ?
            ORDER BY valid_from ASC, edge_id ASC
            """,
            (src_id, rel_type, valid_at, valid_at, tx_at, tx_at),
        ).fetchall()
        return [dict(r) for r in rows]

    def evolution_diff(
        self,
        src_id: str,
        rel_type: str,
        start_date: str,
        end_date: str,
        tx_at: str = OPEN_END,
    ) -> list[dict[str, Any]]:
        """Return ordered chronological state transitions in [start_date, end_date] as known at tx_at."""
        rows = self.conn.execute(
            """
            SELECT * FROM edges
            WHERE src_id = ? AND rel_type = ?
              AND valid_from <= ? AND valid_to >= ?
              AND ingested_at <= ? AND superseded_at > ?
            ORDER BY valid_from ASC, edge_id ASC
            """,
            (src_id, rel_type, end_date, start_date, tx_at, tx_at),
        ).fetchall()
        return [dict(r) for r in rows]

    def audit_belief_diff(
        self,
        src_id: str,
        rel_type: str,
        valid_at: str,
        belief_date_before: str,
        belief_date_after: str,
    ) -> dict[str, Any]:
        """Compare what the AI believed at belief_date_before vs belief_date_after for valid_at."""
        before = self.query_relation(src_id, rel_type, valid_at=valid_at, tx_at=belief_date_before)
        after = self.query_relation(src_id, rel_type, valid_at=valid_at, tx_at=belief_date_after)
        return {
            "src_id": src_id,
            "rel_type": rel_type,
            "valid_at": valid_at,
            "belief_before": before[0]["dst_id"] if before else None,
            "belief_after": after[0]["dst_id"] if after else None,
            "before_edge": before[0] if before else None,
            "after_edge": after[0] if after else None,
            "changed_by_audit": (before[0]["dst_id"] if before else None)
            != (after[0]["dst_id"] if after else None),
        }

    def as_of_subgraph(self, valid_at: str, tx_at: str = OPEN_END) -> nx.MultiDiGraph:
        """Materialize a NetworkX MultiDiGraph snapshot at (valid_at, tx_at)."""
        g = nx.MultiDiGraph()
        for ent in self.conn.execute("SELECT * FROM entities").fetchall():
            g.add_node(
                ent["entity_id"],
                entity_type=ent["entity_type"],
                label=ent["label"],
                region=ent["region"],
            )
        rows = self.conn.execute(
            """
            SELECT * FROM edges
            WHERE valid_from <= ? AND valid_to >= ?
              AND ingested_at <= ? AND superseded_at > ?
            """,
            (valid_at, valid_at, tx_at, tx_at),
        ).fetchall()
        for r in rows:
            g.add_edge(
                r["src_id"],
                r["dst_id"],
                key=r["edge_id"],
                rel_type=r["rel_type"],
                valid_from=r["valid_from"],
                valid_to=r["valid_to"],
                ingested_at=r["ingested_at"],
                superseded_at=r["superseded_at"],
                is_restatement=bool(r["is_restatement"]),
                source_doc=r["source_doc"],
                change_reason=r["change_reason"],
            )
        return g

    def two_hop_as_of(self, start_node: str, valid_at: str, tx_at: str = OPEN_END) -> dict[str, Any]:
        """Indexed 2-hop point-in-time traversal using SQLite temporal indexes + NetworkX."""
        hop1 = self.conn.execute(
            """
            SELECT * FROM edges
            WHERE (src_id = ? OR dst_id = ?)
              AND valid_from <= ? AND valid_to >= ?
              AND ingested_at <= ? AND superseded_at > ?
            """,
            (start_node, start_node, valid_at, valid_at, tx_at, tx_at),
        ).fetchall()

        neighbors = set()
        for r in hop1:
            neighbors.add(r["src_id"])
            neighbors.add(r["dst_id"])
        neighbors.discard(start_node)

        hop2 = []
        if neighbors:
            placeholders = ",".join("?" for _ in neighbors)
            params = list(neighbors) + list(neighbors) + [valid_at, valid_at, tx_at, tx_at]
            hop2 = self.conn.execute(
                f"""
                SELECT * FROM edges
                WHERE (src_id IN ({placeholders}) OR dst_id IN ({placeholders}))
                  AND valid_from <= ? AND valid_to >= ?
                  AND ingested_at <= ? AND superseded_at > ?
                """,
                params,
            ).fetchall()

        g = nx.MultiDiGraph()
        seen_ids = set()
        for r in list(hop1) + list(hop2):
            if r["edge_id"] in seen_ids:
                continue
            seen_ids.add(r["edge_id"])
            g.add_edge(
                r["src_id"],
                r["dst_id"],
                key=r["edge_id"],
                rel_type=r["rel_type"],
                valid_from=r["valid_from"],
                valid_to=r["valid_to"],
                ingested_at=r["ingested_at"],
            )
        return {
            "start_node": start_node,
            "nodes": list(g.nodes()),
            "edge_count": g.number_of_edges(),
            "edges": [
                {
                    "src": u,
                    "dst": v,
                    "rel": d["rel_type"],
                    "valid_from": d["valid_from"],
                    "valid_to": d["valid_to"],
                }
                for u, v, d in g.edges(data=True)
            ],
        }

    def count_overlapping_active_intervals(self) -> int:
        """Integrity check: count pairs of currently-believed edges with overlapping valid intervals."""
        rows = self.conn.execute(
            """
            SELECT e1.edge_id AS a, e2.edge_id AS b
            FROM edges e1
            JOIN edges e2
              ON e1.src_id = e2.src_id
             AND e1.rel_type = e2.rel_type
             AND e1.edge_id < e2.edge_id
            WHERE e1.superseded_at = ? AND e2.superseded_at = ?
              AND e1.valid_from <= e2.valid_to
              AND e2.valid_from <= e1.valid_to
            """,
            (OPEN_END, OPEN_END),
        ).fetchall()
        return len(rows)

    def stats(self) -> dict[str, int]:
        total = self.conn.execute("SELECT COUNT(*) FROM edges").fetchone()[0]
        active = self.conn.execute("SELECT COUNT(*) FROM edges WHERE superseded_at = ?", (OPEN_END,)).fetchone()[0]
        superseded = total - active
        restatements = self.conn.execute("SELECT COUNT(*) FROM edges WHERE is_restatement = 1").fetchone()[0]
        entities = self.conn.execute("SELECT COUNT(*) FROM entities").fetchone()[0]
        return {
            "entities": entities,
            "total_edges": total,
            "active_belief_edges": active,
            "superseded_audit_edges": superseded,
            "restatement_edges": restatements,
        }


# ---------------------------------------------------------------------------
# Baseline Engines for Experiment 1 Comparison
# ---------------------------------------------------------------------------

def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9_]+", text.lower())


class FlatVectorRAG:
    """Flat TF-IDF cosine-similarity chunk store with zero temporal awareness."""

    def __init__(self) -> None:
        self.docs: list[dict[str, Any]] = []
        self.df: Counter[str] = Counter()
        self.vecs: list[dict[str, float]] = []

    def add_chunk(self, text: str, meta: dict[str, Any]) -> None:
        self.docs.append({"text": text, "meta": meta})

    def build_index(self) -> None:
        self.df.clear()
        tokenized = []
        for d in self.docs:
            toks = _tokenize(d["text"])
            tokenized.append(toks)
            for t in set(toks):
                self.df[t] += 1
        n = max(1, len(self.docs))
        self.vecs = []
        for toks in tokenized:
            tf = Counter(toks)
            vec = {t: (c / max(1, len(toks))) * (math.log((n + 1) / (self.df[t] + 1)) + 1.0) for t, c in tf.items()}
            norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
            self.vecs.append({t: v / norm for t, v in vec.items()})

    def retrieve(self, query: str, top_k: int = 3) -> list[dict[str, Any]]:
        toks = _tokenize(query)
        tf = Counter(toks)
        n = max(1, len(self.docs))
        qvec = {t: (c / max(1, len(toks))) * (math.log((n + 1) / (self.df[t] + 1)) + 1.0) for t, c in tf.items() if t in self.df}
        qnorm = math.sqrt(sum(v * v for v in qvec.values())) or 1.0
        qvec = {t: v / qnorm for t, v in qvec.items()}

        scored = []
        for idx, vec in enumerate(self.vecs):
            score = sum(qvec[t] * vec.get(t, 0.0) for t in qvec)
            scored.append((score, idx))
        scored.sort(key=lambda x: (-x[0], -x[1]))
        return [self.docs[i] for _, i in scored[:top_k]]


class StaticOverwriteKG:
    """Traditional static KG: overwrites the edge (src, rel) -> dst on every update."""

    def __init__(self) -> None:
        self.edges: dict[tuple[str, str], str] = {}

    def apply(self, src_id: str, rel_type: str, dst_id: str) -> None:
        self.edges[(src_id, rel_type)] = dst_id

    def get(self, src_id: str, rel_type: str) -> str | None:
        return self.edges.get((src_id, rel_type))


class ValidTimeOnlyKG:
    """Single-clock KG: tracks valid_from/valid_to, but overwrites in place on audit restatement."""

    def __init__(self) -> None:
        self.intervals: dict[tuple[str, str], list[dict[str, str]]] = {}

    def assert_fact(self, src_id: str, rel_type: str, dst_id: str, valid_from: str, valid_to: str = OPEN_END) -> None:
        key = (src_id, rel_type)
        items = self.intervals.setdefault(key, [])
        for it in items:
            if it["valid_to"] >= valid_from and it["valid_from"] < valid_from:
                it["valid_to"] = prev_day(valid_from)
        items.append({"dst_id": dst_id, "valid_from": valid_from, "valid_to": valid_to})
        items.sort(key=lambda x: x["valid_from"])

    def restate_fact(self, src_id: str, rel_type: str, dst_id: str, valid_from: str, valid_to: str) -> None:
        # Destructively replaces overlapping intervals (losing prior transaction-time belief!)
        key = (src_id, rel_type)
        items = self.intervals.setdefault(key, [])
        new_items = []
        for it in items:
            if it["valid_to"] < valid_from or it["valid_from"] > valid_to:
                new_items.append(it)
            else:
                if it["valid_from"] < valid_from:
                    new_items.append({"dst_id": it["dst_id"], "valid_from": it["valid_from"], "valid_to": prev_day(valid_from)})
                if valid_to != OPEN_END and it["valid_to"] > valid_to:
                    nxt = (date.fromisoformat(valid_to) + timedelta(days=1)).isoformat()
                    new_items.append({"dst_id": it["dst_id"], "valid_from": nxt, "valid_to": it["valid_to"]})
        new_items.append({"dst_id": dst_id, "valid_from": valid_from, "valid_to": valid_to})
        new_items.sort(key=lambda x: x["valid_from"])
        self.intervals[key] = new_items

    def query(self, src_id: str, rel_type: str, valid_at: str) -> str | None:
        for it in self.intervals.get((src_id, rel_type), []):
            if it["valid_from"] <= valid_at <= it["valid_to"]:
                return it["dst_id"]
        return None

    def evolution(self, src_id: str, rel_type: str, start_date: str, end_date: str) -> list[str]:
        return [
            it["dst_id"]
            for it in self.intervals.get((src_id, rel_type), [])
            if it["valid_from"] <= end_date and it["valid_to"] >= start_date
        ]
