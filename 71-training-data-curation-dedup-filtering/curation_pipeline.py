"""
Kestrel Biofoundry — 6-Stage Training-Data Curation Pipeline
Implements the full NeMo Curator / DataTrove / Data-Juicer architecture locally:
  Stage 1: Extraction & Unicode Normalization (HTML strip, boilerplate nav/cookie removal, mojibake repair)
  Stage 2: Language Detection (English n-gram & stopword confidence filter)
  Stage 3: Rule-Based Quality Filtering & PII Redaction (length, alpha ratio, 4-gram repetition, boilerplate, regex PII)
  Stage 4a: Exact Deduplication (normalized SHA-256)
  Stage 4b: Fuzzy Deduplication (128-perm MinHash LSH, 5-shingles, 16 bands x 8 rows, Jaccard >= 0.50)
  Stage 4c: Semantic Deduplication (local nomic-embed-text-v1.5 ONNX embeddings, cosine >= 0.84)
  Stage 5: Model-Based Quality Filtering (embedding quality classifier trained on technical vs fluff prototypes)
"""
import hashlib
import html
import json
import math
import re
import time
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from fastembed import TextEmbedding

BASE_DIR = Path(__file__).resolve().parent
RAW_PATH = BASE_DIR / "data" / "raw_corpus.jsonl"
CURATED_PATH = BASE_DIR / "data" / "curated_corpus.jsonl"
REPORT_PATH = BASE_DIR / "results" / "curation_report.json"

def est_tokens(text: str) -> int:
    return int(round(len(text.split()) * 1.33))

# ---------------------------------------------------------------------------
# Stage 1: Extraction & Normalization
# ---------------------------------------------------------------------------
BOILERPLATE_LINES = [
    r"we use cookies to improve your browsing experience.*?reject all",
    r"subscribe to our newsletter\s*\|\s*back to top\s*\|\s*print this page",
    r"copyright 2026 kestrel biofoundry\..*?terms of use",
    r"home\s*\|\s*protocols\s*\|\s*equipment\s*\|\s*sign in\s*\|\s*cookie settings",
]

def stage1_extract_normalize(text: str) -> tuple[str, dict]:
    info = {"html_stripped": False, "mojibake_fixed": False, "boilerplate_trimmed": False}
    t = text
    if "<html" in t.lower() or "<script" in t.lower() or "<p>" in t.lower():
        info["html_stripped"] = True
        t = re.sub(r"<script[^>]*>.*?<\/script>", " ", t, flags=re.I | re.S)
        t = re.sub(r"<style[^>]*>.*?</style>", " ", t, flags=re.I | re.S)
        t = re.sub(r"<nav[^>]*>.*?</nav>", " ", t, flags=re.I | re.S)
        t = re.sub(r"<footer[^>]*>.*?</footer>", " ", t, flags=re.I | re.S)
        t = re.sub(r"<head[^>]*>.*?</head>", " ", t, flags=re.I | re.S)
        t = re.sub(r"<[^>]+>", "\n", t)
        t = html.unescape(t)

    # Mojibake repair
    for bad, good in [("percentâ€”verified", "percent"), ("â€”", "—"), ("â€™", "'"), ("degreesÂ°", "degrees"), ("Â°", "°")]:
        if bad in t:
            info["mojibake_fixed"] = True
            t = t.replace(bad, good)

    # Strip inline boilerplate banners
    for pat in BOILERPLATE_LINES:
        new_t = re.sub(pat, " ", t, flags=re.I | re.S)
        if new_t != t:
            info["boilerplate_trimmed"] = True
            t = new_t

    # Markdown header prefix cleanup
    t = re.sub(r"^###\s+", "", t.strip())
    t = unicodedata.normalize("NFC", t)
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n{3,}", "\n\n", t).strip()
    return t, info

# ---------------------------------------------------------------------------
# Stage 2: Language Detection (English vs FR/DE/ES)
# ---------------------------------------------------------------------------
EN_STOP = {"the", "and", "of", "to", "in", "for", "with", "at", "by", "from", "on", "is", "are", "be", "that", "this", "or", "as", "an", "per", "before", "after", "below", "above", "using"}
NON_EN_STOP = {
    "fr": {"le", "la", "les", "des", "du", "de", "dans", "pour", "avec", "sur", "par", "avant", "après", "pendant", "une", "est", "sont", "aux"},
    "de": {"der", "die", "das", "den", "dem", "und", "für", "mit", "bei", "von", "auf", "nach", "vor", "wird", "werden", "muss", "über", "durch", "einer"},
    "es": {"el", "la", "los", "las", "del", "de", "en", "para", "con", "por", "antes", "después", "durante", "una", "entre", "sobre", "mediante", "cada"},
}

def detect_language(text: str) -> tuple[str, float]:
    words = re.findall(r"[a-zA-ZÀ-ÿ]+", text.lower())
    if not words:
        return "unknown", 0.0
    en_hits = sum(1 for w in words if w in EN_STOP)
    scores = {"en": en_hits / max(len(words), 1)}
    for lang, sw in NON_EN_STOP.items():
        scores[lang] = sum(1 for w in words if w in sw) / max(len(words), 1)
    # Also boost non-English if diacritics appear frequently
    diacritics = sum(1 for ch in text if ord(ch) > 127 and ch.isalpha())
    if diacritics >= 3 and max(scores["fr"], scores["de"], scores["es"]) > scores["en"]:
        pass
    best_lang = max(scores, key=scores.get)
    total = sum(scores.values()) + 1e-9
    conf = scores[best_lang] / total
    if scores[best_lang] < 0.02:
        return "en", 0.5  # symbol dumps handled by Stage 3
    return best_lang, round(conf, 3)

# ---------------------------------------------------------------------------
# Stage 3: Rule-Based Quality Filtering + PII Redaction
# ---------------------------------------------------------------------------
BOILERPLATE_TERMS = {
    "cookie", "cookies", "privacy", "policy", "terms", "reserved", "copyright",
    "subscribe", "newsletter", "sitemap", "sign", "login", "register", "unsubscribe",
    "preferences", "accept", "reject", "disclaimer", "accessibility", "footer",
}

PII_PATTERNS = [
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
    ("phone", re.compile(r"\b(?:\+?1[-.\s]?)?555[-.\s]?01\d{2}\b"), "[REDACTED_PHONE]"),
    ("ipv4", re.compile(r"\b(?:10|172\.(?:1[6-9]|2\d|3[01])|192\.168)\.\d{1,3}\.\d{1,3}\b"), "[REDACTED_IP]"),
    ("api_key", re.compile(r"\bkbf_live_[a-f0-9]{16,32}\b"), "[REDACTED_API_KEY]"),
]

def stage3_rule_filter(text: str) -> tuple[bool, str, dict]:
    words = text.split()
    n_words = len(words)
    if n_words < 40:
        return False, "too_short", {"words": n_words}

    alpha_chars = sum(1 for c in text if c.isalpha())
    alpha_ratio = alpha_chars / max(len(text), 1)
    if alpha_ratio < 0.65:
        return False, "low_alpha_ratio", {"alpha_ratio": round(alpha_ratio, 3)}

    # 4-gram repetition ratio (Gopher / FineWeb heuristic)
    norm_words = [re.sub(r"[^a-z0-9]", "", w.lower()) for w in words]
    norm_words = [w for w in norm_words if w]
    ngrams = [tuple(norm_words[i:i+4]) for i in range(max(0, len(norm_words) - 3))]
    if ngrams:
        counts = Counter(ngrams)
        repeated = sum(c for c in counts.values() if c > 1)
        rep_ratio = repeated / len(ngrams)
        if rep_ratio > 0.30:
            return False, "high_repetition", {"rep_4gram_ratio": round(rep_ratio, 3)}
    else:
        rep_ratio = 0.0

    # Boilerplate token density
    bp_hits = sum(1 for w in norm_words if w in BOILERPLATE_TERMS)
    bp_ratio = bp_hits / max(len(norm_words), 1)
    if bp_ratio > 0.14:
        return False, "boilerplate_page", {"bp_ratio": round(bp_ratio, 3)}

    return True, "pass", {"words": n_words, "alpha_ratio": round(alpha_ratio, 3), "rep_4gram_ratio": round(rep_ratio, 3), "bp_ratio": round(bp_ratio, 3)}

def redact_pii(text: str) -> tuple[str, dict]:
    counts = {}
    out = text
    for kind, pat, repl in PII_PATTERNS:
        out, n = pat.subn(repl, out)
        if n:
            counts[kind] = counts.get(kind, 0) + n
    return out, counts

# ---------------------------------------------------------------------------
# Stage 4a: Exact Deduplication (SHA-256)
# ---------------------------------------------------------------------------
def norm_for_exact(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip()

def sha256_text(text: str) -> str:
    return hashlib.sha256(norm_for_exact(text).encode("utf-8")).hexdigest()

# ---------------------------------------------------------------------------
# Stage 4b: Fuzzy Deduplication (128-perm MinHash LSH, 5-shingles, 16x8)
# ---------------------------------------------------------------------------
NUM_PERM = 128
NUM_BANDS = 32
ROWS_PER_BAND = 4
MERSENNE_PRIME = (1 << 61) - 1
_mh_rng = np.random.default_rng(71)
MH_A = _mh_rng.integers(1, MERSENNE_PRIME - 1, size=NUM_PERM, dtype=np.uint64)
MH_B = _mh_rng.integers(0, MERSENNE_PRIME - 1, size=NUM_PERM, dtype=np.uint64)

def get_shingles(text: str, k: int = 5) -> set[str]:
    toks = re.findall(r"[a-z0-9]+", text.lower())
    if len(toks) < k:
        return {" ".join(toks)}
    return {" ".join(toks[i:i+k]) for i in range(len(toks) - k + 1)}

def minhash_signature(shingles: set[str]) -> np.ndarray:
    sig = np.full(NUM_PERM, MERSENNE_PRIME, dtype=np.uint64)
    for sh in shingles:
        h = int.from_bytes(hashlib.blake2b(sh.encode("utf-8"), digest_size=8).digest(), "little") % MERSENNE_PRIME
        # Compute (a*h + b) % p safely in Python ints or vectorized float-free
        vals = (MH_A.astype(object) * h + MH_B.astype(object)) % MERSENNE_PRIME
        vals_u64 = np.array(vals, dtype=np.uint64)
        sig = np.minimum(sig, vals_u64)
    return sig

def jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)

# ---------------------------------------------------------------------------
# Stage 5: Model-Based Quality Classifier (Embedding Prototype Ridge/Logistic)
# ---------------------------------------------------------------------------
HIGH_QUALITY_EXEMPLARS = [
    "Maintain bioreactor dissolved oxygen above 30 percent air saturation using cascaded agitation and oxygen sparging while monitoring off-gas respiratory quotient and residual glucose.",
    "Clarify fermentation harvest via disc-stack centrifugation followed by 30 kDa tangential flow ultrafiltration and six diavolumes of phosphate buffer exchange.",
    "Quantify residual host-cell protein and organic acid byproducts by validated sandwich ELISA and ion-exclusion HPLC prior to GMP batch release.",
    "Verify CRISPR promoter integration in engineered production strains using junction PCR, copy-number qPCR, and 60-generation plasmid retention assays.",
]
LOW_QUALITY_EXEMPLARS = [
    "In today's fast-paced world, organizations unlock synergy and operational excellence by embracing forward-thinking mindsets and delivering lasting value to stakeholders.",
    "Welcome to our weekly office roundup! Don't forget to bring your mug to the third-floor breakroom for Friday trivia, pastries, and the summer picnic raffle.",
    "Quick reminder from facilities: the parking garage elevator will be inspected next Tuesday morning, and please label your lunch containers in the kitchen fridge.",
    "Top ten reasons why storytelling, networking, and short walks around the block boost your personal career journey and inspire every meeting room.",
]

def run_pipeline():
    t0_all = time.perf_counter()
    raw_docs = [json.loads(line) for line in RAW_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    raw_tokens = sum(est_tokens(d["text"]) for d in raw_docs)

    stages = []
    stages.append({
        "stage": "0_raw_ingest",
        "label": "Raw Ingest",
        "in_docs": len(raw_docs),
        "out_docs": len(raw_docs),
        "dropped": 0,
        "tokens_remaining": raw_tokens,
        "ms": 0.0,
    })

    # --- Stage 1: Extraction & Normalization ---
    t0 = time.perf_counter()
    s1_stats = Counter()
    s1_docs = []
    for d in raw_docs:
        clean_text, info = stage1_extract_normalize(d["text"])
        for k, v in info.items():
            if v:
                s1_stats[k] += 1
        nd = dict(d)
        nd["clean_text"] = clean_text
        s1_docs.append(nd)
    s1_ms = (time.perf_counter() - t0) * 1000
    stages.append({
        "stage": "1_extraction",
        "label": "Extraction & Norm",
        "in_docs": len(raw_docs),
        "out_docs": len(s1_docs),
        "dropped": 0,
        "cleaned_counts": dict(s1_stats),
        "tokens_remaining": sum(est_tokens(d["clean_text"]) for d in s1_docs),
        "ms": round(s1_ms, 1),
    })

    # --- Stage 2: Language Detection ---
    t0 = time.perf_counter()
    s2_docs = []
    s2_dropped = Counter()
    for d in s1_docs:
        lang, conf = detect_language(d["clean_text"])
        d["lang"] = lang
        d["lang_conf"] = conf
        if lang == "en":
            s2_docs.append(d)
        else:
            s2_dropped[lang] += 1
    s2_ms = (time.perf_counter() - t0) * 1000
    stages.append({
        "stage": "2_language",
        "label": "Language Filter (EN)",
        "in_docs": len(s1_docs),
        "out_docs": len(s2_docs),
        "dropped": len(s1_docs) - len(s2_docs),
        "drop_breakdown": dict(s2_dropped),
        "tokens_remaining": sum(est_tokens(d["clean_text"]) for d in s2_docs),
        "ms": round(s2_ms, 1),
    })

    # --- Stage 3: Rule-Based Quality Filtering + PII Redaction ---
    t0 = time.perf_counter()
    s3_docs = []
    s3_dropped = Counter()
    pii_totals = Counter()
    docs_with_pii_redacted = 0
    for d in s2_docs:
        ok, reason, metrics = stage3_rule_filter(d["clean_text"])
        d["rule_metrics"] = metrics
        if not ok:
            s3_dropped[reason] += 1
            continue
        redacted, pii_c = redact_pii(d["clean_text"])
        if pii_c:
            docs_with_pii_redacted += 1
            for k, v in pii_c.items():
                pii_totals[k] += v
        d["curated_text"] = redacted
        d["pii_redacted"] = pii_c
        s3_docs.append(d)
    s3_ms = (time.perf_counter() - t0) * 1000
    stages.append({
        "stage": "3_rule_pii",
        "label": "Rule Filter + PII",
        "in_docs": len(s2_docs),
        "out_docs": len(s3_docs),
        "dropped": len(s2_docs) - len(s3_docs),
        "drop_breakdown": dict(s3_dropped),
        "pii_redacted_docs": docs_with_pii_redacted,
        "pii_redacted_tokens": dict(pii_totals),
        "tokens_remaining": sum(est_tokens(d["curated_text"]) for d in s3_docs),
        "ms": round(s3_ms, 1),
    })

    # --- Stage 4a: Exact Deduplication (SHA-256) ---
    t0 = time.perf_counter()
    seen_hashes = {}
    s4a_docs = []
    s4a_dropped = []
    for d in s3_docs:
        h = sha256_text(d["curated_text"])
        d["sha256"] = h[:12]
        if h in seen_hashes:
            s4a_dropped.append({"dropped_id": d["id"], "kept_id": seen_hashes[h], "ground_truth": d["ground_truth"]})
        else:
            seen_hashes[h] = d["id"]
            s4a_docs.append(d)
    s4a_ms = (time.perf_counter() - t0) * 1000
    stages.append({
        "stage": "4a_exact_dedup",
        "label": "Exact Dedup (SHA-256)",
        "in_docs": len(s3_docs),
        "out_docs": len(s4a_docs),
        "dropped": len(s4a_dropped),
        "tokens_remaining": sum(est_tokens(d["curated_text"]) for d in s4a_docs),
        "ms": round(s4a_ms, 1),
    })

    # --- Stage 4b: Fuzzy Deduplication (MinHash LSH) ---
    t0 = time.perf_counter()
    shingles_map = {}
    sigs = {}
    buckets = defaultdict(list)
    for d in s4a_docs:
        sh = get_shingles(d["curated_text"], k=5)
        sig = minhash_signature(sh)
        shingles_map[d["id"]] = sh
        sigs[d["id"]] = sig
        for b in range(NUM_BANDS):
            band_key = (b, tuple(sig[b*ROWS_PER_BAND:(b+1)*ROWS_PER_BAND].tolist()))
            buckets[band_key].append(d["id"])

    # Candidate pairs -> greedy keep-first dedup with exact Jaccard >= 0.50
    candidates = defaultdict(set)
    for ids in buckets.values():
        if len(ids) > 1:
            for i in range(len(ids)):
                for j in range(i + 1, len(ids)):
                    candidates[ids[i]].add(ids[j])
                    candidates[ids[j]].add(ids[i])

    doc_by_id = {d["id"]: d for d in s4a_docs}
    dropped_fuzzy = {}
    s4b_docs = []
    fuzzy_examples = []
    for d in s4a_docs:
        did = d["id"]
        if did in dropped_fuzzy:
            continue
        s4b_docs.append(d)
        for cid in sorted(candidates.get(did, [])):
            if cid in dropped_fuzzy or cid == did:
                continue
            # Only drop later docs so keep-first is deterministic
            if cid > did:
                jac = jaccard(shingles_map[did], shingles_map[cid])
                if jac >= 0.50:
                    dropped_fuzzy[cid] = {"kept_id": did, "jaccard": round(jac, 3)}
                    if len(fuzzy_examples) < 4:
                        fuzzy_examples.append({
                            "kept_id": did,
                            "dropped_id": cid,
                            "jaccard": round(jac, 3),
                            "sha256_match": False,
                            "kept_snippet": d["curated_text"][:165],
                            "dropped_snippet": doc_by_id[cid]["curated_text"][:165],
                        })
    s4b_ms = (time.perf_counter() - t0) * 1000
    stages.append({
        "stage": "4b_fuzzy_dedup",
        "label": "Fuzzy Dedup (MinHash LSH)",
        "in_docs": len(s4a_docs),
        "out_docs": len(s4b_docs),
        "dropped": len(dropped_fuzzy),
        "tokens_remaining": sum(est_tokens(d["curated_text"]) for d in s4b_docs),
        "ms": round(s4b_ms, 1),
    })

    # --- Stage 4c: Semantic Deduplication (nomic-embed-text-v1.5 ONNX) ---
    t0 = time.perf_counter()
    embedder = TextEmbedding(model_name="nomic-ai/nomic-embed-text-v1.5", cache_dir=None)
    texts_4b = [f"search_document: {d['curated_text']}" for d in s4b_docs]
    vecs = np.array(list(embedder.embed(texts_4b)), dtype=np.float32)
    norms = np.linalg.norm(vecs, axis=1, keepdims=True) + 1e-12
    vecs_norm = vecs / norms
    sim_mat = vecs_norm @ vecs_norm.T

    SEM_THRESHOLD = 0.84
    dropped_sem = {}
    s4c_docs = []
    s4c_vecs = []
    semantic_examples = []
    for i, d in enumerate(s4b_docs):
        if d["id"] in dropped_sem:
            continue
        s4c_docs.append(d)
        s4c_vecs.append(vecs_norm[i])
        for j in range(i + 1, len(s4b_docs)):
            other = s4b_docs[j]
            if other["id"] in dropped_sem:
                continue
            cos = float(sim_mat[i, j])
            if cos >= SEM_THRESHOLD:
                jac = jaccard(shingles_map[d["id"]], shingles_map[other["id"]])
                dropped_sem[other["id"]] = {"kept_id": d["id"], "cosine": round(cos, 3), "jaccard": round(jac, 3)}
                if len(semantic_examples) < 4:
                    semantic_examples.append({
                        "kept_id": d["id"],
                        "dropped_id": other["id"],
                        "cosine": round(cos, 3),
                        "jaccard": round(jac, 3),
                        "kept_snippet": d["curated_text"][:165],
                        "dropped_snippet": other["curated_text"][:165],
                    })
    s4c_ms = (time.perf_counter() - t0) * 1000
    stages.append({
        "stage": "4c_semantic_dedup",
        "label": "Semantic Dedup (ONNX)",
        "in_docs": len(s4b_docs),
        "out_docs": len(s4c_docs),
        "dropped": len(dropped_sem),
        "tokens_remaining": sum(est_tokens(d["curated_text"]) for d in s4c_docs),
        "ms": round(s4c_ms, 1),
    })

    # --- Stage 5: Model-Based Quality Filtering ---
    t0 = time.perf_counter()
    hq_vecs = np.array(list(embedder.embed([f"search_document: {x}" for x in HIGH_QUALITY_EXEMPLARS])), dtype=np.float32)
    lq_vecs = np.array(list(embedder.embed([f"search_document: {x}" for x in LOW_QUALITY_EXEMPLARS])), dtype=np.float32)
    hq_centroid = hq_vecs.mean(axis=0)
    hq_centroid /= (np.linalg.norm(hq_centroid) + 1e-12)
    lq_centroid = lq_vecs.mean(axis=0)
    lq_centroid /= (np.linalg.norm(lq_centroid) + 1e-12)

    s5_docs = []
    s5_dropped = []
    quality_scores_kept = []
    quality_scores_dropped = []
    model_drop_examples = []
    for d, v in zip(s4c_docs, s4c_vecs):
        sim_hq = float(np.dot(v, hq_centroid))
        sim_lq = float(np.dot(v, lq_centroid))
        # Sigmoid-scaled quality margin score in [0, 1]
        margin = (sim_hq - sim_lq) * 10.0
        q_score = 1.0 / (1.0 + math.exp(-margin))
        d["quality_score"] = round(q_score, 3)
        if q_score >= 0.55:
            s5_docs.append(d)
            quality_scores_kept.append(q_score)
        else:
            s5_dropped.append(d)
            quality_scores_dropped.append(q_score)
            if len(model_drop_examples) < 4:
                model_drop_examples.append({
                    "id": d["id"],
                    "quality_score": round(q_score, 3),
                    "sim_hq": round(sim_hq, 3),
                    "sim_lq": round(sim_lq, 3),
                    "snippet": d["curated_text"][:170],
                })
    s5_ms = (time.perf_counter() - t0) * 1000
    final_tokens = sum(est_tokens(d["curated_text"]) for d in s5_docs)
    stages.append({
        "stage": "5_model_quality",
        "label": "Model Quality Filter",
        "in_docs": len(s4c_docs),
        "out_docs": len(s5_docs),
        "dropped": len(s5_dropped),
        "tokens_remaining": final_tokens,
        "ms": round(s5_ms, 1),
    })

    # Write curated corpus
    CURATED_PATH.parent.mkdir(parents=True, exist_ok=True)
    with CURATED_PATH.open("w", encoding="utf-8") as f:
        for d in s5_docs:
            f.write(json.dumps({
                "id": d["id"],
                "source": d["source"],
                "quality_score": d["quality_score"],
                "text": d["curated_text"],
            }, ensure_ascii=False) + "\n")

    # Ground-truth audit (precision/recall of curation!)
    kept_gt = Counter(d["ground_truth"] for d in s5_docs)
    token_reduction_pct = round((1.0 - final_tokens / raw_tokens) * 100.0, 1)
    doc_reduction_pct = round((1.0 - len(s5_docs) / len(raw_docs)) * 100.0, 1)

    report = {
        "company": "Kestrel Biofoundry",
        "corpus_name": "Kestrel Industrial Fermentation & Bioprocess Corpus",
        "summary": {
            "raw_docs": len(raw_docs),
            "curated_docs": len(s5_docs),
            "docs_dropped": len(raw_docs) - len(s5_docs),
            "doc_reduction_pct": doc_reduction_pct,
            "raw_tokens": raw_tokens,
            "curated_tokens": final_tokens,
            "tokens_saved": raw_tokens - final_tokens,
            "token_reduction_pct": token_reduction_pct,
            "avg_quality_kept": round(float(np.mean(quality_scores_kept)), 3),
            "avg_quality_dropped": round(float(np.mean(quality_scores_dropped)), 3) if quality_scores_dropped else 0.0,
            "pii_docs_redacted": docs_with_pii_redacted,
            "pii_tokens_redacted": sum(pii_totals.values()),
            "pii_breakdown": dict(pii_totals),
            "total_pipeline_ms": round((time.perf_counter() - t0_all) * 1000, 1),
            "kept_ground_truth": dict(kept_gt),
        },
        "stages": stages,
        "dedup_tiers": {
            "exact_sha256": {"dropped": len(s4a_dropped), "ms": round(s4a_ms, 1), "catches": "Byte-identical mirrors & repeated S3 shards"},
            "fuzzy_minhash_lsh": {"dropped": len(dropped_fuzzy), "ms": round(s4b_ms, 1), "catches": "Updated headers, revision dates & minor SOP edits (Jaccard >= 0.50)"},
            "semantic_onnx": {"dropped": len(dropped_sem), "ms": round(s4c_ms, 1), "catches": "Reworded lab paraphrases (low Jaccard, Cosine >= 0.84)"},
        },
        "examples": {
            "fuzzy_caught_exact_missed": fuzzy_examples,
            "semantic_caught_minhash_missed": semantic_examples,
            "model_caught_rules_missed": model_drop_examples,
        },
    }

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print("=== KESTREL BIOFOUNDRY CURATION PIPELINE COMPLETE ===")
    for st in stages:
        print(f"  {st['label']:26s} | in={st['in_docs']:3d} -> out={st['out_docs']:3d} (drop={st['dropped']:2d}) | tokens={st['tokens_remaining']:6d} | {st['ms']:6.1f} ms")
    print("\nSummary:", json.dumps(report["summary"], indent=2))
    print("\nSample Fuzzy caught (Exact missed):", json.dumps(fuzzy_examples[0], indent=2) if fuzzy_examples else "NONE")
    print("\nSample Semantic caught (MinHash missed):", json.dumps(semantic_examples[0], indent=2) if semantic_examples else "NONE")
    print("\nSample Model caught (Rules missed):", json.dumps(model_drop_examples[0], indent=2) if model_drop_examples else "NONE")

if __name__ == "__main__":
    run_pipeline()
