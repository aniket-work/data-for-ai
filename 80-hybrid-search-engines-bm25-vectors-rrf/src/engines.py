"""Five local CPU search backends for Kestrel MedTech Diagnostics (zero paid API keys)."""
from __future__ import annotations

import json
import math
import re
import shutil
import sqlite3
import time
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
from qdrant_client import QdrantClient, models
from rank_bm25 import BM25Okapi
from rapidfuzz import fuzz, process
from sentence_transformers import SentenceTransformer

TOKEN_RE = re.compile(r"[a-z0-9]+(?:[-.][a-z0-9]+)*", re.IGNORECASE)
EMBED_MODEL = "BAAI/bge-small-en-v1.5"


def tokenize(text: str) -> list[str]:
    """Tokenize preserving hyphenated/dotted codes AND emitting sub-parts."""
    raw = TOKEN_RE.findall(text.lower())
    out: list[str] = []
    for tok in raw:
        out.append(tok)
        if "-" in tok or "." in tok:
            parts = re.split(r"[-.]", tok)
            for p in parts:
                if len(p) >= 2:
                    out.append(p)
    return out


def tokenize_strict(text: str) -> list[str]:
    """Lexical tokens preserving hyphenated/dotted codes as single units."""
    return TOKEN_RE.findall(text.lower())


def doc_text(doc: dict[str, Any]) -> str:
    return f"{doc['code']} | {doc['title']} | {doc['instrument']} | {doc['body']}"


def rrf_fuse(
    ranked_lists: list[list[tuple[str, float]]],
    k: int = 60,
    top_k: int = 10,
) -> list[dict[str, Any]]:
    """Reciprocal Rank Fusion across one or more ranked (doc_id, raw_score) lists."""
    scores: dict[str, float] = {}
    ranks: dict[str, list[int | None]] = {}
    n_lists = len(ranked_lists)
    for list_idx, rlist in enumerate(ranked_lists):
        for rank_idx, (doc_id, _raw) in enumerate(rlist, start=1):
            scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + rank_idx)
            if doc_id not in ranks:
                ranks[doc_id] = [None] * n_lists
            ranks[doc_id][list_idx] = rank_idx
    ordered = sorted(scores.items(), key=lambda x: (-x[1], x[0]))[:top_k]
    return [
        {"doc_id": did, "score": round(sc, 6), "component_ranks": ranks[did]}
        for did, sc in ordered
    ]


class HybridSearchSuite:
    """Builds and serves all 5 local CPU retrieval backends over the Kestrel MedTech corpus."""

    def __init__(self, data_dir: Path, outputs_dir: Path, rebuild: bool = False):
        self.data_dir = Path(data_dir)
        self.outputs_dir = Path(outputs_dir)
        self.outputs_dir.mkdir(parents=True, exist_ok=True)
        self.docs: list[dict[str, Any]] = json.loads((self.data_dir / "corpus.json").read_text(encoding="utf-8"))
        self.doc_map: dict[str, dict[str, Any]] = {d["doc_id"]: d for d in self.docs}
        self.doc_ids: list[str] = [d["doc_id"] for d in self.docs]
        self.id_to_idx: dict[str, int] = {did: i for i, did in enumerate(self.doc_ids)}

        self.sqlite_path = self.outputs_dir / "kestrel_hybrid.db"
        self.qdrant_path = self.outputs_dir / "qdrant_store"
        self.embed_cache = self.outputs_dir / "doc_embeddings.npy"
        self.build_stats: dict[str, Any] = {}

        t0 = time.perf_counter()
        self.model = SentenceTransformer(EMBED_MODEL, device="cpu")
        self.build_stats["model_load_s"] = round(time.perf_counter() - t0, 3)

        # 1. Embeddings
        t0 = time.perf_counter()
        if self.embed_cache.exists() and not rebuild:
            self.embeddings = np.load(self.embed_cache).astype(np.float32)
        else:
            texts = [doc_text(d) for d in self.docs]
            self.embeddings = self.model.encode(
                texts, normalize_embeddings=True, batch_size=32, show_progress_bar=False
            ).astype(np.float32)
            np.save(self.embed_cache, self.embeddings)
        self.build_stats["embed_docs_s"] = round(time.perf_counter() - t0, 3)

        # 2. Pure BM25 (rank_bm25) + Vocabulary for Sparse BM25 & Fuzzy Repair
        t0 = time.perf_counter()
        self.bm25_tokens = [tokenize(doc_text(d)) for d in self.docs]
        self.bm25 = BM25Okapi(self.bm25_tokens)
        self._build_sparse_vocab_and_fuzzy_dict()
        self.build_stats["bm25_index_s"] = round(time.perf_counter() - t0, 4)

        # 3. SQLite FTS5 + Dense Vector BLOBs (Single-file Zero-Infra Embedded Hybrid)
        t0 = time.perf_counter()
        self._build_sqlite(rebuild=rebuild)
        self.build_stats["sqlite_index_s"] = round(time.perf_counter() - t0, 4)
        self.build_stats["sqlite_db_kb"] = round(self.sqlite_path.stat().st_size / 1024, 1)

        # 4. Qdrant Persistent Local Store (Dense + Sparse BM25 + Native Fusion.RRF)
        t0 = time.perf_counter()
        self._build_qdrant(rebuild=rebuild)
        self.build_stats["qdrant_index_s"] = round(time.perf_counter() - t0, 4)
        q_bytes = sum(p.stat().st_size for p in self.qdrant_path.rglob("*") if p.is_file())
        self.build_stats["qdrant_store_kb"] = round(q_bytes / 1024, 1)

    def _build_sparse_vocab_and_fuzzy_dict(self) -> None:
        df: Counter[str] = Counter()
        vocab_freq: Counter[str] = Counter()
        self.compact_code_map: dict[str, str] = {}
        for doc, toks in zip(self.docs, self.bm25_tokens):
            for t in set(toks):
                df[t] += 1
            for t in toks:
                vocab_freq[t] += 1
            code_low = doc["code"].lower()
            compact = re.sub(r"[^a-z0-9]", "", code_low)
            self.compact_code_map[compact] = code_low
            # Also map instrument compact names
            inst_low = doc["instrument"].lower()
            self.compact_code_map[re.sub(r"[^a-z0-9]", "", inst_low)] = inst_low

        self.vocab_to_id: dict[str, int] = {tok: i for i, tok in enumerate(sorted(df.keys()))}
        n_docs = len(self.docs)
        self.idf: dict[str, float] = {
            tok: math.log((n_docs - freq + 0.5) / (freq + 0.5) + 1.0)
            for tok, freq in df.items()
        }
        self.avgdl = sum(len(t) for t in self.bm25_tokens) / max(1, n_docs)
        # Candidate words for RapidFuzz typo correction (len >= 4)
        self.fuzzy_vocab = [w for w, c in vocab_freq.items() if len(w) >= 4]
        self.fuzzy_vocab_set = set(self.fuzzy_vocab)
        self.compact_keys = list(self.compact_code_map.keys())

    def _doc_sparse_bm25(self, toks: list[str], k1: float = 1.5, b: float = 0.75) -> models.SparseVector:
        tf = Counter(toks)
        dl = len(toks)
        indices: list[int] = []
        values: list[float] = []
        for tok, freq in tf.items():
            tid = self.vocab_to_id.get(tok)
            if tid is None:
                continue
            idf = self.idf[tok]
            w = idf * (freq * (k1 + 1.0)) / (freq + k1 * (1.0 - b + b * dl / self.avgdl))
            if w > 0:
                indices.append(tid)
                values.append(float(w))
        return models.SparseVector(indices=indices, values=values)

    def _query_sparse_bm25(self, query: str) -> models.SparseVector:
        toks = tokenize(query)
        tf = Counter(toks)
        indices: list[int] = []
        values: list[float] = []
        for tok, freq in tf.items():
            tid = self.vocab_to_id.get(tok)
            if tid is not None:
                indices.append(tid)
                values.append(float(freq))
        if not indices:
            # Dummy zero entry so Qdrant prefetch never fails on OOV query
            return models.SparseVector(indices=[0], values=[0.0])
        return models.SparseVector(indices=indices, values=values)

    def _build_sqlite(self, rebuild: bool) -> None:
        if rebuild and self.sqlite_path.exists():
            self.sqlite_path.unlink()
        need_populate = not self.sqlite_path.exists()
        self.conn = sqlite3.connect(str(self.sqlite_path), check_same_thread=False)
        if need_populate:
            cur = self.conn.cursor()
            cur.execute(
                """
                CREATE TABLE docs (
                    idx INTEGER PRIMARY KEY,
                    doc_id TEXT UNIQUE,
                    category TEXT,
                    instrument TEXT,
                    code TEXT,
                    title TEXT,
                    body TEXT,
                    embedding BLOB
                )
                """
            )
            cur.execute(
                """
                CREATE VIRTUAL TABLE docs_fts USING fts5(
                    doc_id UNINDEXED,
                    code,
                    title,
                    instrument,
                    body,
                    tokenize = "unicode61 tokenchars '-.'"
                )
                """
            )
            for i, d in enumerate(self.docs):
                emb_blob = self.embeddings[i].tobytes()
                cur.execute(
                    "INSERT INTO docs VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (i, d["doc_id"], d["category"], d["instrument"], d["code"], d["title"], d["body"], emb_blob),
                )
                cur.execute(
                    "INSERT INTO docs_fts VALUES (?, ?, ?, ?, ?)",
                    (d["doc_id"], d["code"], d["title"], d["instrument"], d["body"]),
                )
            self.conn.commit()
        # Load dense matrix from SQLite BLOBs (zero-infra embedded pattern)
        rows = self.conn.execute("SELECT doc_id, embedding FROM docs ORDER BY idx").fetchall()
        self.sqlite_doc_ids = [r[0] for r in rows]
        self.sqlite_emb_matrix = np.vstack([np.frombuffer(r[1], dtype=np.float32) for r in rows])

    def _build_qdrant(self, rebuild: bool) -> None:
        if rebuild and self.qdrant_path.exists():
            shutil.rmtree(self.qdrant_path)
        need_populate = not self.qdrant_path.exists()
        self.qdrant = QdrantClient(path=str(self.qdrant_path))
        self.collection_name = "kestrel_medtech"
        if need_populate or not self.qdrant.collection_exists(self.collection_name):
            self.qdrant.create_collection(
                collection_name=self.collection_name,
                vectors_config={
                    "dense": models.VectorParams(
                        size=int(self.embeddings.shape[1]),
                        distance=models.Distance.COSINE,
                    )
                },
                sparse_vectors_config={
                    "bm25_sparse": models.SparseVectorParams()
                },
            )
            points = []
            for i, (doc, toks) in enumerate(zip(self.docs, self.bm25_tokens)):
                points.append(
                    models.PointStruct(
                        id=i,
                        vector={
                            "dense": self.embeddings[i].tolist(),
                            "bm25_sparse": self._doc_sparse_bm25(toks),
                        },
                        payload={
                            "doc_id": doc["doc_id"],
                            "code": doc["code"],
                            "category": doc["category"],
                            "instrument": doc["instrument"],
                            "title": doc["title"],
                        },
                    )
                )
            self.qdrant.upsert(collection_name=self.collection_name, points=points)

    def close(self) -> None:
        try:
            self.conn.close()
        except Exception:
            pass
        try:
            self.qdrant.close()
        except Exception:
            pass

    def encode_query(self, query: str) -> np.ndarray:
        return self.model.encode(
            [query], normalize_embeddings=True, show_progress_bar=False
        )[0].astype(np.float32)

    def repair_typos(self, query: str) -> tuple[str, list[dict[str, str]]]:
        """Typesense-style vocabulary-aware fuzzy token & compact-code repair."""
        raw_tokens = tokenize_strict(query)
        repaired: list[str] = []
        fixes: list[dict[str, str]] = []
        for tok in raw_tokens:
            compact = re.sub(r"[^a-z0-9]", "", tok)
            # 1. Exact compact code match (e.g. KMT4820B7 -> kmt-4820-b7)
            if compact in self.compact_code_map and self.compact_code_map[compact] != tok:
                fixed = self.compact_code_map[compact]
                repaired.append(fixed)
                fixes.append({"from": tok, "to": fixed, "kind": "code_norm"})
                continue
            # 2. Fuzzy compact code match for alphanumeric codes with digits
            if len(compact) >= 6 and any(c.isdigit() for c in compact) and any(c.isalpha() for c in compact):
                match = process.extractOne(compact, self.compact_keys, scorer=fuzz.ratio)
                if match and match[1] >= 84.0:
                    fixed = self.compact_code_map[match[0]]
                    repaired.append(fixed)
                    if fixed != tok:
                        fixes.append({"from": tok, "to": fixed, "kind": "code_fuzzy"})
                    continue
            # 3. Exact vocabulary hit -> keep as-is
            if tok in self.fuzzy_vocab_set or len(tok) < 4 or tok.isdigit():
                repaired.append(tok)
                continue
            # 4. Fuzzy English/technical term repair
            match = process.extractOne(tok, self.fuzzy_vocab, scorer=fuzz.ratio)
            if match and match[1] >= 78.0:
                repaired.append(match[0])
                fixes.append({"from": tok, "to": match[0], "kind": "typo_fix"})
            else:
                repaired.append(tok)
        return " ".join(repaired), fixes

    # --- Backend 1: Pure BM25 ---
    def search_pure_bm25(self, query: str, top_k: int = 10) -> list[dict[str, Any]]:
        toks = tokenize(query)
        scores = self.bm25.get_scores(toks)
        order = np.argsort(-scores)[:top_k]
        return [
            {"doc_id": self.doc_ids[int(i)], "score": round(float(scores[int(i)]), 4)}
            for i in order
            if scores[int(i)] > 0
        ]

    # --- Backend 2: Pure Dense Vector (Qdrant) ---
    def search_pure_dense(self, query: str, top_k: int = 10, qvec: np.ndarray | None = None) -> list[dict[str, Any]]:
        qv = self.encode_query(query) if qvec is None else qvec
        res = self.qdrant.query_points(
            collection_name=self.collection_name,
            query=qv.tolist(),
            using="dense",
            limit=top_k,
        )
        return [
            {"doc_id": p.payload["doc_id"], "score": round(float(p.score), 4)}
            for p in res.points
        ]

    # --- Backend 3: SQLite FTS5 + Local Dense RRF (Zero-Infra Embedded Hybrid) ---
    def search_sqlite_hybrid(
        self, query: str, top_k: int = 10, rrf_k: int = 60, qvec: np.ndarray | None = None
    ) -> list[dict[str, Any]]:
        toks = tokenize_strict(query)
        fts_ranked: list[tuple[str, float]] = []
        if toks:
            fts_expr = " OR ".join(f'"{t}"' for t in toks)
            try:
                rows = self.conn.execute(
                    "SELECT doc_id, bm25(docs_fts, 4.0, 2.5, 1.5, 1.0) AS rank "
                    "FROM docs_fts WHERE docs_fts MATCH ? ORDER BY rank LIMIT 50",
                    (fts_expr,),
                ).fetchall()
                fts_ranked = [(r[0], float(-r[1])) for r in rows]
            except sqlite3.OperationalError:
                fts_ranked = []

        qv = self.encode_query(query) if qvec is None else qvec
        sims = self.sqlite_emb_matrix @ qv
        order = np.argsort(-sims)[:50]
        dense_ranked = [(self.sqlite_doc_ids[int(i)], float(sims[int(i)])) for i in order]
        return rrf_fuse([fts_ranked, dense_ranked], k=rrf_k, top_k=top_k)

    # --- Backend 4: Qdrant Native Hybrid (Sparse BM25 + Dense + Server-Side Fusion.RRF) ---
    def search_qdrant_hybrid(
        self, query: str, top_k: int = 10, qvec: np.ndarray | None = None
    ) -> list[dict[str, Any]]:
        qv = self.encode_query(query) if qvec is None else qvec
        sv = self._query_sparse_bm25(query)
        res = self.qdrant.query_points(
            collection_name=self.collection_name,
            prefetch=[
                models.Prefetch(query=sv, using="bm25_sparse", limit=50),
                models.Prefetch(query=qv.tolist(), using="dense", limit=50),
            ],
            query=models.FusionQuery(fusion=models.Fusion.RRF),
            limit=top_k,
        )
        return [
            {"doc_id": p.payload["doc_id"], "score": round(float(p.score), 6)}
            for p in res.points
        ]

    # --- Backend 5: Typo-Tolerant Fuzzy + Hybrid RRF (Typesense-style) ---
    def search_typo_hybrid(
        self, query: str, top_k: int = 10, rrf_k: int = 60
    ) -> tuple[list[dict[str, Any]], str, list[dict[str, str]]]:
        repaired_q, fixes = self.repair_typos(query)
        bm25_scores = self.bm25.get_scores(tokenize(repaired_q))
        bm25_order = np.argsort(-bm25_scores)[:50]
        bm25_ranked = [
            (self.doc_ids[int(i)], float(bm25_scores[int(i)]))
            for i in bm25_order
            if bm25_scores[int(i)] > 0
        ]
        qv = self.encode_query(repaired_q)
        sims = self.embeddings @ qv
        dense_order = np.argsort(-sims)[:50]
        dense_ranked = [(self.doc_ids[int(i)], float(sims[int(i)])) for i in dense_order]
        fused = rrf_fuse([bm25_ranked, dense_ranked], k=rrf_k, top_k=top_k)
        return fused, repaired_q, fixes
