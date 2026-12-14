"""Shared helpers for Lesson 46. Plain Python + scikit-learn, a local llama.cpp server, no paid APIs."""
import csv, json, os, pathlib, re, hashlib, urllib.request, warnings
warnings.filterwarnings("ignore", category=FutureWarning)

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA, RUNS, GUIDE = ROOT / "data", ROOT / "runs", ROOT / "guidelines"
RUNS.mkdir(exist_ok=True)
LABELS = ["refund_request", "shipping_delay", "damaged_item", "subscription_change", "product_question"]
LLM_URL = os.environ.get("LLM_URL", "http://127.0.0.1:8861/v1/chat/completions")

# two accent colours for terminal output
A = "\033[38;2;139;156;247m"   # periwinkle
B = "\033[38;2;181;229;80m"    # lime
DIM, BOLD, R = "\033[2m", "\033[1m", "\033[0m"

def head(title):
    print(f"\n{BOLD}{A}== {title} =={R}")

def read_csv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))

def write_csv(path, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

def pool():    return read_csv(DATA / "tickets_pool.csv")
def holdout(): return read_csv(DATA / "holdout_gold.csv")
def answer_key():
    return {r["ticket_id"]: r["true_label"] for r in read_csv(DATA / "answer_key.csv")}

def norm(text):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", text.lower())).strip()

# ---------- local LLM (cached, so re-runs are free) ----------
CACHE = RUNS / "llm_cache.jsonl"
_cache = None
def _load_cache():
    global _cache
    if _cache is None:
        _cache = {}
        if CACHE.exists():
            for line in CACHE.open():
                d = json.loads(line); _cache[d["k"]] = d["v"]
    return _cache

def chat(system, user, temperature=0.0, max_tokens=12, seed=46, use_cache=True):
    key = hashlib.sha256(json.dumps([system, user, temperature, max_tokens, seed]).encode()).hexdigest()
    c = _load_cache()
    if use_cache and key in c:
        return c[key]
    body = json.dumps({"messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                       "temperature": temperature, "max_tokens": max_tokens, "seed": seed, "cache_prompt": True}).encode()
    req = urllib.request.Request(LLM_URL, body, {"Content-Type": "application/json"})
    out = json.load(urllib.request.urlopen(req, timeout=600))["choices"][0]["message"]["content"].strip()
    c[key] = out
    with CACHE.open("a") as f:
        f.write(json.dumps({"k": key, "v": out}) + "\n")
    return out

def label_prompt(version):
    guide = (GUIDE / f"labeling_guidelines_{version}.md").read_text()
    return ("You label customer support tickets for Juniper Ridge, an online pet supply store.\n\n" + guide +
            "\nAnswer with exactly one label from: " + ", ".join(LABELS) + ". Output the label only.")

def parse_label(out):
    o = out.lower()
    hits = [(o.find(l), l) for l in LABELS if l in o]
    return min(hits)[1] if hits else "unknown"

def llm_label(text, version="v2"):
    return parse_label(chat(label_prompt(version), "Ticket: " + text))

# ---------- a tiny, cheap classifier: TF-IDF + logistic regression ----------
def make_classifier():
    from sklearn.pipeline import make_pipeline, make_union
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    feats = make_union(TfidfVectorizer(ngram_range=(1, 2), min_df=1, sublinear_tf=True),
                       TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=2, sublinear_tf=True))
    return make_pipeline(feats, LogisticRegression(max_iter=2000, C=4.0, class_weight="balanced"))

def cohen_kappa(a, b):
    from sklearn.metrics import cohen_kappa_score
    return cohen_kappa_score(a, b)
