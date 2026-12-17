"""Shared settings for Lesson 60. Local demo values only; override them with environment variables."""
import os
import secrets

HERE = os.path.dirname(os.path.abspath(__file__))
KEYS = os.path.join(HERE, ".keys")          # git-ignored; created on first run
RUNS = os.path.join(HERE, "runs")
PG_PORT = int(os.environ.get("PG_PORT", "18603"))
DB = "brampton_credit"
ADMIN_PASSWORD = os.environ.get("PG_ADMIN_PASSWORD", "local-demo-only")
AGENT_PASSWORD = os.environ.get("AGENT_DB_PASSWORD", "agent-reader-local-demo")
ADMIN_DSN = f"host=127.0.0.1 port={PG_PORT} dbname={DB} user=bcc_admin password={ADMIN_PASSWORD}"
AGENT_DSN = f"host=127.0.0.1 port={PG_PORT} dbname={DB} user=agent_reader password={AGENT_PASSWORD}"
AUDIT_PATH = os.path.join(RUNS, "audit.jsonl")


def key(name: str) -> bytes:
    """Return a 32 byte secret from .keys/<name>.key, creating it once (mode 600)."""
    os.makedirs(KEYS, exist_ok=True)
    path = os.path.join(KEYS, f"{name}.key")
    if not os.path.exists(path):
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(secrets.token_hex(32))
    return bytes.fromhex(open(path).read().strip())
