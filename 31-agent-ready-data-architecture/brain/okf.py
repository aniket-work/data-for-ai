"""Read the OKF v0.3 bundle: concepts = .md files with a `type` in their YAML frontmatter (index.md / log.md are reserved).

Discovery reads only frontmatter, so an agent learns what exists, who owns it, how fresh and how trusted it is,
without opening a single table.
"""
import os, re, datetime as dt
import yaml
from common import OKF_DIR, NOW

def _split(text):
    if not text.startswith("---\n"): return None, text
    end = text.index("\n---", 4); return yaml.safe_load(text[4:end]) or {}, text[end + 4:].lstrip("\n")

def _ts(v):
    if v in (None, ""): return None
    if isinstance(v, dt.datetime): return v if v.tzinfo else v.replace(tzinfo=dt.timezone.utc)
    if isinstance(v, dt.date): return dt.datetime(v.year, v.month, v.day, tzinfo=dt.timezone.utc)
    return dt.datetime.fromisoformat(str(v).replace("Z", "+00:00"))

def trust_tier(fm):
    """OKF §5.3: only verification events at or after generated.at count; a human: actor gives human-reviewed."""
    gen = _ts((fm.get("generated") or {}).get("at"))
    ver = fm.get("verified") or []
    if isinstance(ver, dict): ver = [ver]
    cur = [v for v in ver if v.get("by") and v.get("at") and (gen is None or _ts(v["at"]) >= gen)]
    if not cur: return "unverified"
    return "human-reviewed" if any(str(v["by"]).startswith("human:") for v in cur) else "machine-confirmed"

def freshness(fm):
    sa = fm.get("stale_after")
    if not sa: return "no review date"
    try: return "stale" if NOW >= _ts(sa) else "fresh"
    except ValueError: return "malformed (treated as not fresh)"

def concepts():
    out = []
    for dp, dn, fn in os.walk(OKF_DIR):
        dn[:] = [d for d in dn if not d.startswith(".")]
        for f in sorted(fn):
            if not f.endswith(".md") or f in ("index.md", "log.md"): continue
            p = os.path.join(dp, f); fm, body = _split(open(p).read())
            if not fm or not fm.get("type"): continue
            cid = os.path.relpath(p, OKF_DIR)[:-3]
            out.append(dict(id=cid, type=fm["type"], title=fm.get("title", cid), description=fm.get("description", ""),
                            resource=fm.get("resource"), tags=fm.get("tags") or [], owner=fm.get("x-quillfield-owner"),
                            status=fm.get("status", "stable"), trust=trust_tier(fm), freshness=freshness(fm),
                            semantic_definition=fm.get("x-quillfield-semantic-definition"), frontmatter=fm, body=body))
    return out

def discover(query=""):
    """Score concepts on frontmatter only (title, description, tags, type). Returns compact cards, no bodies."""
    words = [w for w in re.findall(r"[a-z0-9]+", query.lower()) if len(w) > 2]
    res = []
    for c in concepts():
        hay = " ".join([c["title"], c["description"], " ".join(map(str, c["tags"])), c["type"]]).lower()
        score = sum(hay.count(w) for w in words) if words else 1
        if score: res.append((score, c))
    res.sort(key=lambda x: -x[0])
    keys = ("id", "type", "title", "description", "owner", "status", "trust", "freshness", "semantic_definition", "resource")
    return [{k: c[k] for k in keys} for _, c in res[:6]]

def read(cid):
    for c in concepts():
        if c["id"] == cid: return c
    return None
