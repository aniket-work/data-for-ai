"""4-Stage Local CPU Data Flywheel Engine (BeaconPort Logistics).

Uses fastembed (BAAI/bge-small-en-v1.5) + scikit-learn specialist distillation + SQLite.
"""
from __future__ import annotations

import sqlite3
import time
import warnings
from pathlib import Path
from typing import Any

import numpy as np
from fastembed import TextEmbedding
from sklearn.cluster import KMeans
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score

from dataset import LABELS

HEURISTIC_KEYWORDS = {
    "customs_hold": ["customs", "cbp", "cbsa", "tariff", "hs code", "bonded", "phytosanitary", "commercial invoice", "isf"],
    "cold_chain_alert": ["reefer", "temperature", "thermal", "frozen", "dry-ice", "insulin", "vaccine", "cold-chain", "excursion"],
    "freight_claims": ["damaged", "crushed", "shortage", "missing", "broken", "claim", "forklift", "pod"],
    "billing_dispute": ["invoice", "detention", "demurrage", "surcharge", "overcharge", "credit", "fee", "billing", "billed"],
    "route_reroute": ["storm", "congestion", "divert", "reroute", "chassis", "vessel", "appointment", "hurricane", "expedite"],
    "edi_api_sync": ["edi", "webhook", "sftp", "api", "json", "xml", "graphql", "http", "422", "429", "502", "asn"],
}


def predict_v0_heuristic(text: str) -> tuple[str, float]:
    low = text.lower()
    scores = {lbl: sum(1 for kw in kws if kw in low) for lbl, kws in HEURISTIC_KEYWORDS.items()}
    best_lbl = max(LABELS, key=lambda l: scores[l])
    total = sum(scores.values())
    if total == 0:
        return "route_reroute", 0.25
    return best_lbl, float(round(scores[best_lbl] / max(1, total), 4))


class Embedder:
    def __init__(self, cache_dir: str | None = None):
        self.model = TextEmbedding(model_name="BAAI/bge-small-en-v1.5", cache_dir=cache_dir)

    def encode(self, texts: list[str]) -> np.ndarray:
        vecs = list(self.model.embed(texts))
        arr = np.asarray(vecs, dtype=np.float32)
        norms = np.linalg.norm(arr, axis=1, keepdims=True) + 1e-12
        return arr / norms


def select_diverse_indices(
    embeddings: np.ndarray,
    budget: int,
    prior_uncertainties: np.ndarray | None = None,
    seed: int = 91,
) -> list[int]:
    """Select diverse high-leverage examples via K-Means cluster medoids (one per semantic cluster)."""
    n = embeddings.shape[0]
    budget = min(budget, n)
    km = KMeans(n_clusters=budget, random_state=seed, n_init=10)
    cluster_ids = km.fit_predict(embeddings)

    selected: list[int] = []
    for c in range(budget):
        members = np.where(cluster_ids == c)[0]
        if len(members) == 0:
            continue
        centroid = km.cluster_centers_[c]
        dists = np.linalg.norm(embeddings[members] - centroid, axis=1)
        if prior_uncertainties is not None and len(members) > 1:
            norm_d = dists / (dists.max() + 1e-9)
            score = 0.72 * (1.0 - norm_d) + 0.28 * prior_uncertainties[members]
            best_local = members[int(np.argmax(score))]
        else:
            best_local = members[int(np.argmin(dists))]
        selected.append(int(best_local))
    return selected


def train_specialist_router(X_train: np.ndarray, y_train: list[str], reg_strength: float = 6.0) -> LogisticRegression:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", FutureWarning)
        clf = LogisticRegression(C=reg_strength, max_iter=1000, class_weight="balanced")
        clf.fit(X_train, y_train)
    return clf


def eval_router(
    clf: LogisticRegression | None,
    X_test: np.ndarray,
    texts_test: list[str],
    y_test: list[str],
    teacher_labels: list[str],
    teacher_latencies: list[float],
    teacher_costs: list[float],
    difficulties: list[str],
    mode: str,
    escalate_threshold: float = 0.0,
    embed_p50_ms: float = 5.5,
) -> dict[str, Any]:
    preds: list[str] = []
    confs: list[float] = []
    latencies: list[float] = []
    costs: list[float] = []
    escalated_count = 0

    if mode == "v0_heuristic":
        for text in texts_test:
            t0 = time.perf_counter()
            lbl, conf = predict_v0_heuristic(text)
            dt_ms = (time.perf_counter() - t0) * 1000.0
            preds.append(lbl)
            confs.append(conf)
            latencies.append(round(dt_ms, 3))
            costs.append(0.000005)
    elif mode == "teacher_70b":
        preds = list(teacher_labels)
        confs = [0.97] * len(y_test)
        latencies = list(teacher_latencies)
        costs = list(teacher_costs)
        escalated_count = len(y_test)
    else:
        assert clf is not None
        t0 = time.perf_counter()
        probs = clf.predict_proba(X_test)
        clf_total_ms = (time.perf_counter() - t0) * 1000.0
        per_clf_ms = clf_total_ms / max(1, len(X_test))
        classes = list(clf.classes_)

        for i in range(len(X_test)):
            p_row = probs[i]
            best_i = int(np.argmax(p_row))
            conf = float(p_row[best_i])
            lbl = classes[best_i]
            local_lat = embed_p50_ms + per_clf_ms
            local_cost = 0.000035  # $0.35 / 10k requests

            if escalate_threshold > 0.0 and conf < escalate_threshold:
                lbl = teacher_labels[i]
                latencies.append(round(local_lat + teacher_latencies[i], 2))
                costs.append(local_cost + teacher_costs[i])
                escalated_count += 1
            else:
                latencies.append(round(local_lat, 2))
                costs.append(local_cost)
            preds.append(lbl)
            confs.append(round(conf, 4))

    acc = float(accuracy_score(y_test, preds))
    macro_f1 = float(f1_score(y_test, preds, average="macro", labels=LABELS, zero_division=0))

    by_diff = {}
    for diff in ["standard", "edge_case", "drift"]:
        idxs = [i for i, d in enumerate(difficulties) if d == diff]
        if idxs:
            by_diff[diff] = round(
                float(accuracy_score([y_test[i] for i in idxs], [preds[i] for i in idxs])) * 100.0, 2
            )

    return {
        "accuracy_pct": round(acc * 100.0, 2),
        "macro_f1_pct": round(macro_f1 * 100.0, 2),
        "p50_latency_ms": round(float(np.percentile(latencies, 50)), 2),
        "p95_latency_ms": round(float(np.percentile(latencies, 95)), 2),
        "cost_per_10k_usd": round(float(np.mean(costs) * 10000.0), 2),
        "escalation_rate_pct": round((escalated_count / len(y_test)) * 100.0, 2),
        "by_difficulty_pct": by_diff,
        "preds": preds,
        "confs": confs,
    }


def load_traces(db_path: Path) -> tuple[list[dict], list[dict]]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    train_rows = [dict(r) for r in cur.execute("SELECT * FROM production_traces WHERE split='train_pool' ORDER BY trace_id")]
    test_rows = [dict(r) for r in cur.execute("SELECT * FROM production_traces WHERE split='held_out_test' ORDER BY trace_id")]
    conn.close()
    return train_rows, test_rows
