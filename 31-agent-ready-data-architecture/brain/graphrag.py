"""GraphRAG with a trust gate: extract -> candidate -> automated provenance validation -> source preserved
-> human approval -> authoritative fact in the knowledge graph. An LLM extraction is never a fact by itself."""
import os, re, json, hashlib, datetime as dt
import httpx
from common import DATA, DOCS_DIR, LLM_URL, NOW
from brain import okf, kg

CAND = os.path.join(DATA, "candidates.json"); FACTS = kg.FACTS
DOCS = ["revenue-recognition-policy", "st-aurelia-msa-2026", "st-aurelia-amendment-draft"]
SCHEMA = {"type": "object", "properties": {"claims": {"type": "array", "items": {"type": "object", "properties": {
    "subject": {"type": "string"}, "predicate": {"type": "string"}, "object": {"type": "string"}, "evidence": {"type": "string"}},
    "required": ["subject", "predicate", "object", "evidence"]}}}, "required": ["claims"]}
PROMPT = """Extract the business facts from this document as claims.
Each claim: subject (the company or customer it is about), predicate (short snake_case, e.g. volume_rebate, payment_terms, return_window, revenue_recognized_when, revenue_excludes),
object (the value, short), evidence (copy the exact sentence from the document, word for word).
Return at most 4 claims about rebates, payment terms, returns and how revenue is recognized.

Document:
{doc}"""

def _load(p): return json.load(open(p)) if os.path.exists(p) else []
def _save(p, v): json.dump(v, open(p, "w"), indent=1)
def norm(s): return re.sub(r"\s+", " ", s.replace("**", "")).strip().lower()

def extract(doc_id, timeout=600):
    text = open(os.path.join(DOCS_DIR, doc_id + ".md")).read()
    r = httpx.post(f"{LLM_URL}/chat/completions", timeout=timeout, json={
        "messages": [{"role": "user", "content": PROMPT.format(doc=text)}], "temperature": 0, "seed": 31,
        "response_format": {"type": "json_schema", "json_schema": {"name": "claims", "schema": SCHEMA}}})
    claims = json.loads(r.json()["choices"][0]["message"]["content"])["claims"]
    sha = hashlib.sha256(text.encode()).hexdigest()[:12]
    cands = _load(CAND); base = len(cands)
    for i, c in enumerate(claims):
        cands.append(dict(id=f"cand-{base + i + 1:03d}", document=doc_id, doc_sha256=sha, extracted_by="qwen2.5-7b-instruct (local)",
                          extracted_at=NOW.isoformat(), status="candidate", **c))
    _save(CAND, cands); return claims

def validate_all():
    """Automated provenance pipeline. Deterministic code, no LLM."""
    cands = _load(CAND)
    for c in cands:
        if c["status"] not in ("candidate",): continue
        text = open(os.path.join(DOCS_DIR, c["document"] + ".md")).read()
        card = okf.read("documents/" + c["document"])
        checks = []
        pos = norm(text).find(norm(c["evidence"]))
        checks.append(dict(check="evidence quoted verbatim in source", ok=pos >= 0 and len(c["evidence"]) > 15))
        checks.append(dict(check="source document is in force (OKF status: stable)", ok=card["status"] == "stable", detail=f"status: {card['status']}"))
        checks.append(dict(check="source document human-reviewed (OKF trust tier)", ok=card["trust"] == "human-reviewed", detail=f"trust: {card['trust']}"))
        subj = c["subject"].lower(); cust = card["frontmatter"].get("x-quillfield-customer")
        known = "quillfield" in subj or subj in ("supplier", "customer") or kg.resolve_customer(c["subject"]) is not None
        ent = (f"customer:{cust}" if cust else "org:quillfield") if known else None
        checks.append(dict(check="subject resolves to a known entity", ok=ent is not None, detail=ent or f"unresolved: '{c['subject']}'"))
        c["provenance"] = dict(source=f"documents/{c['document']}.md", sha256=c["doc_sha256"], char_offset=pos, checks=checks)
        c["entity"] = ent
        c["status"] = "validated - awaiting expert approval" if all(x["ok"] for x in checks) else "rejected by provenance check"
    _save(CAND, cands); return cands

def approve(cid, by="human:finance-controller"):
    cands = _load(CAND); facts = _load(FACTS)
    for c in cands:
        if c["id"] == cid and c["status"].startswith("validated"):
            c["status"] = "approved"; c["approved_by"] = by; c["approved_at"] = NOW.isoformat()
            facts.append(dict(id=c["id"].replace("cand", "fact"), entity=c["entity"], subject=c["subject"], predicate=c["predicate"], object=c["object"],
                              evidence=c["evidence"], document=c["document"], doc_sha256=c["doc_sha256"], approved_by=by, approved_at=c["approved_at"]))
            _save(CAND, cands); _save(FACTS, facts); return c
    raise ValueError(f"{cid} is not awaiting approval")

def revoke_all():
    """Back to 'nothing approved yet': drop approved facts and re-validate the existing candidates (no re-extraction)."""
    if os.path.exists(FACTS): os.remove(FACTS)
    cands = _load(CAND)
    for c in cands:
        c["status"] = "candidate"; c.pop("approved_by", None); c.pop("approved_at", None)
    _save(CAND, cands)
    return validate_all()

def reset():
    for p in (CAND, FACTS):
        if os.path.exists(p): os.remove(p)

if __name__ == "__main__":
    import sys
    reset()
    for d in DOCS: print(d, json.dumps(extract(d), indent=1))
    for c in validate_all(): print(c["id"], c["status"], c["subject"], c["predicate"], c["object"])
