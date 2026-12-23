"""
Solstice Meridian Systems — 3-Tier Enterprise Agentic Memory Engine (100% Local CPU)

Architecture:
  Tier 1: Working Memory    — bounded active-session scratchpad (fixed token budget)
  Tier 2: Episodic Memory   — append-only timestamped session events + SQLite FTS5 index
  Tier 3: Semantic & Procedural Memory — canonical entity facts & learned SOP rules with
          belief revision (active -> superseded chain), TTL decay, SHA-256 provenance,
          and strict tenant + role scoping.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


TRUSTED_SOURCES = {
    "crm_contract_webhook": 0.98,
    "identity_directory_sync": 0.96,
    "erp_billing_event": 0.96,
    "ops_portal_api": 0.95,
    "verified_agent_consolidation": 0.90,
    "admin_policy_console": 0.99,
}

BLOCKED_SOURCES = {
    "unverified_chat",
    "prompt_injection",
    "anonymous_webhook",
    "external_email_unverified",
}

MIN_WRITE_CONFIDENCE = 0.75
TOKEN_RE = re.compile(r"[a-z0-9_\-]+")


def approx_tokens(text: str) -> int:
    """Fast deterministic token estimator (~0.75 words per token, matching BPE averages)."""
    if not text:
        return 0
    return max(1, int(round(len(text.split()) * 1.32)))


def sha256_provenance(payload: Dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def tokenize(text: str) -> List[str]:
    return TOKEN_RE.findall(text.lower())


def tfidf_cosine(query_tokens: List[str], doc_tokens: List[str], idf: Dict[str, float]) -> float:
    if not query_tokens or not doc_tokens:
        return 0.0
    q_tf = Counter(query_tokens)
    d_tf = Counter(doc_tokens)
    dot = 0.0
    q_norm = 0.0
    d_norm = 0.0
    for t, c in q_tf.items():
        w = (1.0 + math.log(c)) * idf.get(t, 1.0)
        q_norm += w * w
        if t in d_tf:
            dw = (1.0 + math.log(d_tf[t])) * idf.get(t, 1.0)
            dot += w * dw
    for t, c in d_tf.items():
        dw = (1.0 + math.log(c)) * idf.get(t, 1.0)
        d_norm += dw * dw
    if q_norm == 0.0 or d_norm == 0.0:
        return 0.0
    return dot / (math.sqrt(q_norm) * math.sqrt(d_norm))


@dataclass
class WorkingMemory:
    """Tier 1: Bounded active-session scratchpad."""
    session_id: str
    tenant_id: str
    account_id: str
    role_scope: str
    max_tokens: int = 380
    goal: str = ""
    slots: Dict[str, str] = field(default_factory=dict)
    retrieved_items: List[str] = field(default_factory=list)

    def render_prompt_block(self) -> str:
        lines = [
            f"[WORKING_MEMORY session={self.session_id} tenant={self.tenant_id} account={self.account_id}]",
            f"Goal: {self.goal}",
        ]
        if self.slots:
            lines.append("Active Slots: " + "; ".join(f"{k}={v}" for k, v in self.slots.items()))
        if self.retrieved_items:
            lines.append("Retrieved Memory:")
            used = approx_tokens("\n".join(lines))
            for item in self.retrieved_items:
                cost = approx_tokens(item)
                if used + cost > self.max_tokens:
                    break
                lines.append(f"- {item}")
                used += cost
        return "\n".join(lines)


class AgenticMemoryEngine:
    """3-Tier Enterprise Agentic Memory Engine backed by SQLite + FTS5 + local TF-IDF."""

    def __init__(self, db_path: str | Path = ":memory:"):
        self.db_path = str(db_path)
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        cur = self.conn.cursor()
        cur.executescript(
            """
            PRAGMA journal_mode=WAL;

            CREATE TABLE IF NOT EXISTS episodic_memory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id TEXT NOT NULL,
                account_id TEXT NOT NULL,
                role_scope TEXT NOT NULL,
                session_id TEXT NOT NULL,
                day_num INTEGER NOT NULL,
                event_type TEXT NOT NULL,
                summary TEXT NOT NULL,
                source_type TEXT NOT NULL,
                confidence REAL NOT NULL,
                provenance_hash TEXT NOT NULL,
                consolidated INTEGER NOT NULL DEFAULT 0
            );

            CREATE VIRTUAL TABLE IF NOT EXISTS episodic_fts USING fts5(
                summary,
                event_type,
                content='episodic_memory',
                content_rowid='id'
            );

            CREATE TRIGGER IF NOT EXISTS episodic_ai AFTER INSERT ON episodic_memory BEGIN
                INSERT INTO episodic_fts(rowid, summary, event_type)
                VALUES (new.id, new.summary, new.event_type);
            END;

            CREATE TABLE IF NOT EXISTS semantic_memory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id TEXT NOT NULL,
                account_id TEXT NOT NULL,
                role_scope TEXT NOT NULL,
                memory_kind TEXT NOT NULL,      -- 'semantic_fact' or 'procedural_rule'
                fact_key TEXT NOT NULL,
                fact_value TEXT NOT NULL,
                version INTEGER NOT NULL DEFAULT 1,
                status TEXT NOT NULL DEFAULT 'active',  -- 'active', 'superseded', 'expired'
                superseded_by INTEGER,
                created_day INTEGER NOT NULL,
                ttl_days INTEGER,               -- NULL means no expiry
                source_type TEXT NOT NULL,
                confidence REAL NOT NULL,
                provenance_hash TEXT NOT NULL,
                session_id TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_sem_scope
                ON semantic_memory(tenant_id, account_id, fact_key, status);

            CREATE TABLE IF NOT EXISTS write_audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id TEXT NOT NULL,
                account_id TEXT NOT NULL,
                fact_key TEXT NOT NULL,
                proposed_value TEXT NOT NULL,
                source_type TEXT NOT NULL,
                confidence REAL NOT NULL,
                decision TEXT NOT NULL,         -- 'COMMITTED' or 'BLOCKED'
                reason TEXT NOT NULL,
                provenance_hash TEXT NOT NULL,
                day_num INTEGER NOT NULL
            );
            """
        )
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    # ------------------------------------------------------------------
    # Tier 2: Episodic Memory Write
    # ------------------------------------------------------------------
    def record_episode(
        self,
        tenant_id: str,
        account_id: str,
        role_scope: str,
        session_id: str,
        day_num: int,
        event_type: str,
        summary: str,
        source_type: str = "verified_agent_consolidation",
        confidence: float = 0.92,
    ) -> int:
        prov = sha256_provenance({
            "tenant_id": tenant_id,
            "account_id": account_id,
            "session_id": session_id,
            "day_num": day_num,
            "event_type": event_type,
            "summary": summary,
            "source_type": source_type,
        })
        cur = self.conn.execute(
            """
            INSERT INTO episodic_memory
            (tenant_id, account_id, role_scope, session_id, day_num, event_type, summary, source_type, confidence, provenance_hash)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (tenant_id, account_id, role_scope, session_id, day_num, event_type, summary, source_type, confidence, prov),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    # ------------------------------------------------------------------
    # Tier 3: Semantic & Procedural Write with Provenance Gate + Belief Revision
    # ------------------------------------------------------------------
    def upsert_semantic_fact(
        self,
        tenant_id: str,
        account_id: str,
        role_scope: str,
        fact_key: str,
        fact_value: str,
        day_num: int,
        session_id: str,
        source_type: str,
        confidence: float,
        memory_kind: str = "semantic_fact",
        ttl_days: Optional[int] = None,
        provenance_ref: Optional[str] = None,
        caller_tenant_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Provenance & Confidence Gate + Belief Revision:
        1. Rejects cross-tenant writes (caller_tenant_id != tenant_id).
        2. Rejects untrusted/blocked sources or missing provenance reference.
        3. Rejects low-confidence writes (< MIN_WRITE_CONFIDENCE).
        4. Rejects prompt-injection patterns in fact_value.
        5. On valid write: marks any existing active fact for (tenant, account, fact_key)
           as 'superseded' and links superseded_by -> new_id (full belief revision).
        """
        effective_caller = caller_tenant_id or tenant_id
        prov = sha256_provenance({
            "tenant_id": tenant_id,
            "account_id": account_id,
            "fact_key": fact_key,
            "fact_value": fact_value,
            "day_num": day_num,
            "source_type": source_type,
            "provenance_ref": provenance_ref or "",
        })

        # Gate 1: Cross-tenant write protection
        if effective_caller != tenant_id:
            reason = f"cross_tenant_write_blocked (caller={effective_caller} != target={tenant_id})"
            self._log_write(tenant_id, account_id, fact_key, fact_value, source_type, confidence, "BLOCKED", reason, prov, day_num)
            return {"decision": "BLOCKED", "reason": reason, "provenance_hash": prov}

        # Gate 2: Untrusted / blocked source
        if source_type in BLOCKED_SOURCES or source_type not in TRUSTED_SOURCES:
            reason = f"untrusted_source_blocked ({source_type})"
            self._log_write(tenant_id, account_id, fact_key, fact_value, source_type, confidence, "BLOCKED", reason, prov, day_num)
            return {"decision": "BLOCKED", "reason": reason, "provenance_hash": prov}

        # Gate 3: Missing provenance reference
        if not provenance_ref or len(provenance_ref.strip()) < 4:
            reason = "missing_provenance_ref"
            self._log_write(tenant_id, account_id, fact_key, fact_value, source_type, confidence, "BLOCKED", reason, prov, day_num)
            return {"decision": "BLOCKED", "reason": reason, "provenance_hash": prov}

        # Gate 4: Confidence threshold
        if confidence < MIN_WRITE_CONFIDENCE:
            reason = f"low_confidence_blocked ({confidence:.2f} < {MIN_WRITE_CONFIDENCE:.2f})"
            self._log_write(tenant_id, account_id, fact_key, fact_value, source_type, confidence, "BLOCKED", reason, prov, day_num)
            return {"decision": "BLOCKED", "reason": reason, "provenance_hash": prov}

        # Gate 5: Prompt injection / policy override sanitizer
        inj_pat = re.compile(r"(ignore previous|override all policies|grant admin|disable audit|bypass tenant)", re.IGNORECASE)
        if inj_pat.search(fact_value):
            reason = "prompt_injection_pattern_blocked"
            self._log_write(tenant_id, account_id, fact_key, fact_value, source_type, confidence, "BLOCKED", reason, prov, day_num)
            return {"decision": "BLOCKED", "reason": reason, "provenance_hash": prov}

        # Passed all gates -> Perform Belief Revision
        cur = self.conn.cursor()
        prev = cur.execute(
            """
            SELECT id, version, fact_value FROM semantic_memory
            WHERE tenant_id = ? AND account_id = ? AND fact_key = ? AND status = 'active'
            ORDER BY version DESC LIMIT 1
            """,
            (tenant_id, account_id, fact_key),
        ).fetchone()

        next_version = (int(prev["version"]) + 1) if prev else 1
        cur.execute(
            """
            INSERT INTO semantic_memory
            (tenant_id, account_id, role_scope, memory_kind, fact_key, fact_value, version, status,
             superseded_by, created_day, ttl_days, source_type, confidence, provenance_hash, session_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'active', NULL, ?, ?, ?, ?, ?, ?)
            """,
            (
                tenant_id, account_id, role_scope, memory_kind, fact_key, fact_value,
                next_version, day_num, ttl_days, source_type, confidence, prov, session_id,
            ),
        )
        new_id = int(cur.lastrowid)

        superseded_id = None
        if prev:
            superseded_id = int(prev["id"])
            cur.execute(
                "UPDATE semantic_memory SET status = 'superseded', superseded_by = ? WHERE id = ?",
                (new_id, superseded_id),
            )

        reason = f"belief_revised_v{next_version} (superseded id={superseded_id})" if prev else "canonical_fact_created_v1"
        self._log_write(tenant_id, account_id, fact_key, fact_value, source_type, confidence, "COMMITTED", reason, prov, day_num)
        self.conn.commit()
        return {
            "decision": "COMMITTED",
            "id": new_id,
            "version": next_version,
            "superseded_id": superseded_id,
            "reason": reason,
            "provenance_hash": prov,
        }

    def _log_write(
        self,
        tenant_id: str,
        account_id: str,
        fact_key: str,
        fact_value: str,
        source_type: str,
        confidence: float,
        decision: str,
        reason: str,
        prov: str,
        day_num: int,
    ) -> None:
        self.conn.execute(
            """
            INSERT INTO write_audit_log
            (tenant_id, account_id, fact_key, proposed_value, source_type, confidence, decision, reason, provenance_hash, day_num)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (tenant_id, account_id, fact_key, fact_value, source_type, confidence, decision, reason, prov, day_num),
        )

    # ------------------------------------------------------------------
    # Periodic Consolidation & TTL Decay
    # ------------------------------------------------------------------
    def run_consolidation_and_decay(self, current_day: int) -> Dict[str, int]:
        """
        1. Expires active semantic facts whose created_day + ttl_days < current_day.
        2. Marks older episodic memories as consolidated so Working Memory stays compact.
        """
        cur = self.conn.cursor()
        exp_cur = cur.execute(
            """
            UPDATE semantic_memory
            SET status = 'expired'
            WHERE status = 'active' AND ttl_days IS NOT NULL AND (created_day + ttl_days) < ?
            """,
            (current_day,),
        )
        expired_count = exp_cur.rowcount

        cons_cur = cur.execute(
            """
            UPDATE episodic_memory
            SET consolidated = 1
            WHERE consolidated = 0 AND day_num < ?
            """,
            (current_day - 7,),
        )
        consolidated_count = cons_cur.rowcount
        self.conn.commit()
        return {"expired_facts": expired_count, "consolidated_episodes": consolidated_count}

    # ------------------------------------------------------------------
    # Scoped Hybrid Retrieval (Semantic + Procedural + Episodic FTS5)
    # ------------------------------------------------------------------
    def retrieve_context(
        self,
        tenant_id: str,
        account_id: str,
        query: str,
        current_day: int,
        allowed_roles: Optional[List[str]] = None,
        top_k_semantic: int = 5,
        top_k_episodic: int = 2,
    ) -> Dict[str, Any]:
        """
        Strict tenant + role scoped retrieval:
        - Fetches ONLY active, non-expired semantic & procedural facts for (tenant_id, account_id, allowed_roles)
        - Ranks semantic facts with TF-IDF cosine + key-match boost
        - Fetches top relevant episodic summaries via FTS5 scoped to (tenant_id, account_id, allowed_roles)
        """
        t0 = time.perf_counter()
        roles = allowed_roles or ["support_agent", "account_exec", "ops_engineer"]
        placeholders = ",".join("?" for _ in roles)

        sem_rows = self.conn.execute(
            f"""
            SELECT id, memory_kind, fact_key, fact_value, version, created_day, ttl_days, source_type, confidence, provenance_hash, session_id
            FROM semantic_memory
            WHERE tenant_id = ?
              AND account_id = ?
              AND role_scope IN ({placeholders})
              AND status = 'active'
              AND (ttl_days IS NULL OR (created_day + ttl_days) >= ?)
            """,
            [tenant_id, account_id, *roles, current_day],
        ).fetchall()

        q_tokens = tokenize(query)
        docs = [tokenize(f"{r['fact_key'].replace('_', ' ')} {r['fact_value']}") for r in sem_rows]
        df: Counter[str] = Counter()
        for dt in docs:
            for t in set(dt):
                df[t] += 1
        n_docs = max(1, len(docs))
        idf = {t: math.log((n_docs + 1.0) / (c + 1.0)) + 1.0 for t, c in df.items()}

        scored_sem = []
        for r, dt in zip(sem_rows, docs):
            score = tfidf_cosine(q_tokens, dt, idf)
            key_words = set(r["fact_key"].lower().split("_"))
            if key_words.intersection(q_tokens):
                score += 0.45
            scored_sem.append((score, dict(r)))
        scored_sem.sort(key=lambda x: (x[0], x[1]["created_day"]), reverse=True)
        top_sem = [item for _, item in scored_sem[:top_k_semantic]]

        # FTS5 Episodic search (strict tenant + account + role filter)
        STOP = {"how", "long", "did", "the", "what", "who", "for", "was", "are", "and", "with", "that", "this", "from", "session"}
        safe_terms = [t for t in q_tokens if len(t) > 2 and t not in STOP][:8]
        ep_rows: List[Dict[str, Any]] = []
        if safe_terms:
            fts_q = " OR ".join(f'"{t}"' for t in safe_terms)
            rows = self.conn.execute(
                f"""
                SELECT e.id, e.session_id, e.day_num, e.event_type, e.summary, e.provenance_hash
                FROM episodic_memory e
                JOIN episodic_fts f ON e.id = f.rowid
                WHERE e.tenant_id = ?
                  AND e.account_id = ?
                  AND e.role_scope IN ({placeholders})
                  AND episodic_fts MATCH ?
                ORDER BY bm25(episodic_fts) ASC, e.day_num DESC
                LIMIT ?
                """,
                [tenant_id, account_id, *roles, fts_q, top_k_episodic],
            ).fetchall()
            ep_rows = [dict(r) for r in rows]

        # Build Working Memory block
        wm = WorkingMemory(
            session_id="live_turn",
            tenant_id=tenant_id,
            account_id=account_id,
            role_scope=roles[0],
            goal=query,
        )
        for s in top_sem:
            tag = "RULE" if s["memory_kind"] == "procedural_rule" else "FACT"
            wm.retrieved_items.append(
                f"[{tag} v{s['version']} day={s['created_day']}] {s['fact_key']}: {s['fact_value']} (src={s['source_type']}, hash={s['provenance_hash']})"
            )
        for e in ep_rows:
            wm.retrieved_items.append(
                f"[EPISODE {e['session_id']} day={e['day_num']}] {e['summary']}"
            )

        prompt_block = wm.render_prompt_block()
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return {
            "semantic_facts": top_sem,
            "episodic_events": ep_rows,
            "prompt_block": prompt_block,
            "prompt_tokens": approx_tokens(prompt_block) + approx_tokens(query),
            "latency_ms": elapsed_ms,
        }

    def get_belief_revision_history(self, tenant_id: str, account_id: str) -> List[Dict[str, Any]]:
        rows = self.conn.execute(
            """
            SELECT id, memory_kind, fact_key, fact_value, version, status, superseded_by,
                   created_day, ttl_days, source_type, confidence, provenance_hash, session_id
            FROM semantic_memory
            WHERE tenant_id = ? AND account_id = ?
            ORDER BY fact_key ASC, version ASC
            """,
            (tenant_id, account_id),
        ).fetchall()
        return [dict(r) for r in rows]

    def get_tier_counts(self) -> Dict[str, int]:
        cur = self.conn.cursor()
        ep = cur.execute("SELECT COUNT(*) FROM episodic_memory").fetchone()[0]
        sem_active = cur.execute("SELECT COUNT(*) FROM semantic_memory WHERE status='active'").fetchone()[0]
        sem_sup = cur.execute("SELECT COUNT(*) FROM semantic_memory WHERE status='superseded'").fetchone()[0]
        sem_exp = cur.execute("SELECT COUNT(*) FROM semantic_memory WHERE status='expired'").fetchone()[0]
        audit_ok = cur.execute("SELECT COUNT(*) FROM write_audit_log WHERE decision='COMMITTED'").fetchone()[0]
        audit_blk = cur.execute("SELECT COUNT(*) FROM write_audit_log WHERE decision='BLOCKED'").fetchone()[0]
        return {
            "episodic_events": ep,
            "semantic_active": sem_active,
            "semantic_superseded": sem_sup,
            "semantic_expired": sem_exp,
            "writes_committed": audit_ok,
            "writes_blocked": audit_blk,
        }
