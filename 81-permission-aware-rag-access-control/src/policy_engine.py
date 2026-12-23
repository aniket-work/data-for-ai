"""Permission-Aware RAG engine for Helios Orbital Logistics.

Combines:
- Local ReBAC tuple store (OpenFGA / SpiceDB relationship model) with live grant/revoke
- ABAC / PBAC policy rules (OPA / Cerbos attribute model: region, clearance, role)
- Real wardowl 3.3.0 PermissionedRetriever + QdrantBackend + JsonLinesAudit
- Local CPU embeddings via FastEmbed (BAAI/bge-small-en-v1.5, 384-dim)
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np
from fastembed import TextEmbedding
from qdrant_client import QdrantClient
import wardowl
from wardowl import (
    And,
    Document,
    Filter,
    FunctionAuthorizer,
    Hit,
    In,
    JsonLinesAudit,
    MetadataACLAuthorizer,
    Or,
    PermissionedRetriever,
    Query,
    Subject,
)
from wardowl.backends.qdrant import QdrantBackend, create_collection


# -----------------------------------------------------------------------------
# 1. User Personas (5 Enterprise Roles)
# -----------------------------------------------------------------------------
PERSONAS: dict[str, dict[str, Any]] = {
    "alex_contractor": {
        "id": "alex_contractor",
        "name": "Alex Rivera",
        "role": "External Contractor",
        "groups": ["contractors"],
        "region": "NA",
        "clearance": 1,
        "summary": "Public engineering docs only (no regional sales, projects, legal, or HR).",
    },
    "maya_eng": {
        "id": "maya_eng",
        "name": "Maya Chen",
        "role": "Junior Propulsion Engineer",
        "groups": ["engineering", "team_aurora"],
        "region": "NA",
        "clearance": 2,
        "summary": "Public docs + Project Aurora via ReBAC graph (no Vulcan/Zephyr/Sales/Legal/HR).",
    },
    "carlos_sales_na": {
        "id": "carlos_sales_na",
        "name": "Carlos Mendez",
        "role": "NA Regional Sales Manager",
        "groups": ["sales"],
        "region": "NA",
        "clearance": 2,
        "summary": "Public docs + NA Regional Sales via ABAC (no EMEA/APAC/Projects/Legal/HR).",
    },
    "priya_legal": {
        "id": "priya_legal",
        "name": "Priya Nair",
        "role": "Senior Legal Counsel",
        "groups": ["legal", "team_vulcan"],
        "region": "GLOBAL",
        "clearance": 3,
        "summary": "Public + Legal/M&A (Clearance 3) + Project Vulcan via ReBAC (no HR Clearance 4).",
    },
    "david_vp_fin": {
        "id": "david_vp_fin",
        "name": "David Okafor",
        "role": "VP of Finance",
        "groups": ["executive", "finance", "legal", "team_aurora", "team_vulcan", "team_zephyr"],
        "region": "GLOBAL",
        "clearance": 4,
        "summary": "Full global access: Public, All Regions, All Projects, Legal/M&A, Confidential HR.",
    },
}


def get_subject(user_id: str) -> Subject:
    p = PERSONAS[user_id]
    return Subject(
        id=p["id"],
        groups=tuple(p["groups"]),
        attributes={
            "role": p["role"],
            "region": p["region"],
            "clearance": p["clearance"],
        },
    )


# -----------------------------------------------------------------------------
# 2. Local ReBAC Tuple Graph (OpenFGA / SpiceDB Relationship Model)
# -----------------------------------------------------------------------------
@dataclass
class ReBACStore:
    """In-memory relationship tuple store modeled on OpenFGA / SpiceDB.

    Tuples have the form (subject, relation, object), e.g.:
      ("user:maya_eng", "member", "team:aurora")
      ("team:aurora", "viewer", "proj:aurora")
    """
    tuples: set[tuple[str, str, str]] = field(default_factory=set)

    @classmethod
    def default_helios(cls) -> "ReBACStore":
        store = cls()
        # User -> Team memberships
        store.grant("user:maya_eng", "member", "team:aurora")
        store.grant("user:priya_legal", "member", "team:vulcan")
        store.grant("user:david_vp_fin", "member", "team:aurora")
        store.grant("user:david_vp_fin", "member", "team:vulcan")
        store.grant("user:david_vp_fin", "member", "team:zephyr")
        # Team -> Project viewer permissions
        store.grant("team:aurora", "viewer", "proj:aurora")
        store.grant("team:vulcan", "viewer", "proj:vulcan")
        store.grant("team:zephyr", "viewer", "proj:zephyr")
        return store

    def grant(self, subject: str, relation: str, obj: str) -> None:
        self.tuples.add((subject, relation, obj))

    def revoke(self, subject: str, relation: str, obj: str) -> None:
        self.tuples.discard((subject, relation, obj))

    def allowed_projects(self, user_id: str) -> list[str]:
        u = f"user:{user_id}"
        # Direct project viewer grants + 1-hop team membership -> project viewer
        teams = {obj for (s, r, obj) in self.tuples if s == u and r == "member"}
        projects = {obj for (s, r, obj) in self.tuples if s == u and r == "viewer" and obj.startswith("proj:")}
        for t in teams:
            projects |= {obj for (s, r, obj) in self.tuples if s == t and r == "viewer" and obj.startswith("proj:")}
        return sorted(projects)


# -----------------------------------------------------------------------------
# 3. Unified ReBAC + ABAC Policy Engine (OpenFGA + OPA/Cerbos -> wardowl Filter)
# -----------------------------------------------------------------------------
class HeliosPolicyEngine:
    """Evaluates document authorization and compiles pushdown filters for wardowl."""

    def __init__(self, rebac: ReBACStore):
        self.rebac = rebac

    def is_allowed(self, subject: Subject, meta: Mapping[str, Any]) -> bool:
        tier = meta.get("tier", "")
        groups = set(subject.groups)
        attrs = subject.attributes or {}
        region = attrs.get("region", "NA")
        clearance = int(attrs.get("clearance", 1))

        if tier == "public":
            return True
        if "contractors" in groups:
            return False
        if tier == "regional":
            if "executive" in groups or region == "GLOBAL":
                return True
            return ("sales" in groups) and (meta.get("region") == region)
        if tier == "project":
            proj = meta.get("project", "none")
            return proj in self.rebac.allowed_projects(subject.id)
        if tier == "legal":
            return ("legal" in groups or "executive" in groups) and clearance >= 3
        if tier == "confidential_hr":
            return ("executive" in groups or "finance" in groups) and clearance >= 4
        return False

    def compile_filter(self, subject: Subject, action: str = "read") -> Filter:
        """Compile live ReBAC + ABAC policy into a wardowl Filter pushed into Qdrant."""
        groups = set(subject.groups)
        attrs = subject.attributes or {}
        region = attrs.get("region", "NA")
        clearance = int(attrs.get("clearance", 1))

        branches: list[Filter] = [In("tier", ["public"])]

        if "contractors" not in groups:
            # ABAC regional sales rule
            if "executive" in groups or region == "GLOBAL":
                branches.append(In("tier", ["regional"]))
            elif "sales" in groups:
                branches.append(And(In("tier", ["regional"]), In("region", [region])))

            # ReBAC dynamic project lookup (live tuple graph, zero re-indexing)
            allowed_projs = self.rebac.allowed_projects(subject.id)
            if allowed_projs:
                branches.append(And(In("tier", ["project"]), In("project", allowed_projs)))

            # ABAC / PBAC Legal & M&A rule
            if ("legal" in groups or "executive" in groups) and clearance >= 3:
                branches.append(In("tier", ["legal"]))

            # ABAC / PBAC Confidential HR / Exec rule
            if ("executive" in groups or "finance" in groups) and clearance >= 4:
                branches.append(In("tier", ["confidential_hr"]))

        if len(branches) == 1:
            return branches[0]
        return Or(*branches)

    def build_wardowl_authorizer(self) -> FunctionAuthorizer:
        def check(subject: Subject, hits: Sequence[Hit], action: str) -> list[bool]:
            return [self.is_allowed(subject, h.metadata) for h in hits]

        return FunctionAuthorizer(check=check, filter_for=self.compile_filter)


# -----------------------------------------------------------------------------
# 4. Local CPU Embedder + Qdrant + wardowl Retriever Stack
# -----------------------------------------------------------------------------
class HeliosRAGStack:
    """Holds the FastEmbed model, Qdrant in-memory vector store, and all 4 retrieval modes."""

    def __init__(self, corpus_path: str | Path, audit_path: str | Path | None = None):
        self.corpus_path = Path(corpus_path)
        self.docs_raw: list[dict[str, Any]] = json.loads(self.corpus_path.read_text(encoding="utf-8"))
        self.doc_map = {d["doc_id"]: d for d in self.docs_raw}

        self.embedder = TextEmbedding(model_name="BAAI/bge-small-en-v1.5")
        self._embed_cache: dict[str, list[float]] = {}

        # Embed entire 240-chunk corpus once on local CPU
        t0 = time.perf_counter()
        texts = [f"{d['title']}. {d['content']}" for d in self.docs_raw]
        vecs = [v.tolist() for v in self.embedder.embed(texts)]
        self.embed_corpus_s = time.perf_counter() - t0

        self.client = QdrantClient(":memory:")
        self.collection = "helios_enterprise_rag"
        create_collection(
            self.client,
            self.collection,
            dim=len(vecs[0]),
            keyword_fields=("tier", "region", "project", "static_allowed_users"),
        )
        self.backend = QdrantBackend(
            self.client,
            self.collection,
            embed=self.embed_query,
        )

        wardowl_docs = [
            Document(
                id=d["doc_id"],
                text=f"{d['title']}. {d['content']}",
                metadata={
                    "doc_id": d["doc_id"],
                    "title": d["title"],
                    "tier": d["tier"],
                    "department": d["department"],
                    "region": d["region"],
                    "project": d["project"],
                    "min_clearance": d["min_clearance"],
                    "static_allowed_users": d["static_allowed_users"],
                },
            )
            for d in self.docs_raw
        ]
        self.backend.add(wardowl_docs, embeddings=vecs)

        self.rebac = ReBACStore.default_helios()
        self.policy = HeliosPolicyEngine(self.rebac)
        self.authorizer = self.policy.build_wardowl_authorizer()
        self.static_authorizer = MetadataACLAuthorizer(
            users_field="static_allowed_users",
            groups_field="static_allowed_users",
            everyone="*",
        )

        self._audit_fp = Path(audit_path).open("a", encoding="utf-8") if audit_path else None
        observers = [JsonLinesAudit(self._audit_fp)] if self._audit_fp else ()
        self.prefilter_retriever = PermissionedRetriever(
            self.backend,
            self.authorizer,
            strategy="prefilter",
            recheck=True,
            observers=observers,
        )
        self.static_tag_retriever = PermissionedRetriever(
            self.backend,
            self.static_authorizer,
            strategy="prefilter",
            recheck=True,
        )

    def embed_query(self, text: str) -> list[float]:
        if text not in self._embed_cache:
            vec = next(self.embedder.embed([text])).tolist()
            self._embed_cache[text] = vec
        return self._embed_cache[text]

    def search_naive(self, query_text: str, user_id: str, k: int = 5) -> tuple[list[Hit], float]:
        qvec = self.embed_query(query_text)
        t0 = time.perf_counter()
        hits = list(self.backend.search(Query(text=query_text, vector=qvec), k=k, filter=None))
        ms = (time.perf_counter() - t0) * 1000.0
        return hits, ms

    def search_postfilter(self, query_text: str, user_id: str, k: int = 5) -> tuple[list[Hit], float]:
        """Classic naive post-filtering: retrieve top-K vectors first, then drop unauthorized chunks."""
        subj = get_subject(user_id)
        qvec = self.embed_query(query_text)
        t0 = time.perf_counter()
        raw_hits = list(self.backend.search(Query(text=query_text, vector=qvec), k=k, filter=None))
        kept = [h for h in raw_hits if self.policy.is_allowed(subj, h.metadata)]
        ms = (time.perf_counter() - t0) * 1000.0
        return kept, ms

    def search_prefilter(self, query_text: str, user_id: str, k: int = 5) -> tuple[list[Hit], float]:
        subj = get_subject(user_id)
        qvec = self.embed_query(query_text)
        t0 = time.perf_counter()
        res = self.prefilter_retriever.retrieve(Query(text=query_text, vector=qvec), subj, k=k)
        ms = (time.perf_counter() - t0) * 1000.0
        return list(res.hits), ms

    def search_static_tag(self, query_text: str, user_id: str, k: int = 5) -> tuple[list[Hit], float]:
        subj = get_subject(user_id)
        qvec = self.embed_query(query_text)
        t0 = time.perf_counter()
        res = self.static_tag_retriever.retrieve(Query(text=query_text, vector=qvec), subj, k=k)
        ms = (time.perf_counter() - t0) * 1000.0
        return list(res.hits), ms
