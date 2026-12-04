"""Shared paths and the demo clock for the Quillfield AADA lesson."""
import os, datetime as dt
ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
FINANCE_DB = os.path.join(DATA, "finance.duckdb")
OMS_DB = os.path.join(DATA, "oms.sqlite")
OKF_DIR = os.path.join(ROOT, "brain", "okf")
OSSIE_MODEL = os.path.join(ROOT, "brain", "ossie", "quillfield_finance.ossie.yaml")
DOCS_DIR = os.path.join(ROOT, "brain", "documents")
OMS_URL = os.environ.get("OMS_URL", "http://127.0.0.1:5062")
OPA_URL = os.environ.get("OPA_URL", "http://127.0.0.1:8181")
MCP_URL = os.environ.get("MCP_URL", "http://127.0.0.1:8731/mcp")
LLM_URL = os.environ.get("LLM_URL", "http://127.0.0.1:8090/v1")
# Fixed demo clock so the freshness checks are reproducible: the morning after the Q3 close load.
NOW = dt.datetime.fromisoformat(os.environ.get("AADA_NOW", "2026-10-06T09:00:00+00:00"))
Q3 = ("2026-07-01", "2026-09-30")
def rel(p): return os.path.relpath(p, ROOT)

AGENT_IDS = ("finance-agent", "custops-agent", "reporting-agent")
def agent_tokens():
    """Random per-install bearer tokens for the three demo agents, created on first use in .runtime/ (never committed).
    In production these come from your identity provider as signed, short-lived tokens."""
    import json, secrets
    p = os.path.join(ROOT, ".runtime", "agent_tokens.json")
    if not os.path.exists(p):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        json.dump({a: secrets.token_urlsafe(24) for a in AGENT_IDS}, open(p, "w"), indent=1); os.chmod(p, 0o600)
    return json.load(open(p))
