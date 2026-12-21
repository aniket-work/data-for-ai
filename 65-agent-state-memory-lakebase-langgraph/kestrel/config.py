from pathlib import Path
import os

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
LAKEHOUSE_DIR = ROOT / "lakehouse"
REPORTS_DIR = ROOT / "reports"

PG_HOST = os.environ.get("KESTREL_PG_HOST", "127.0.0.1")
PG_PORT = int(os.environ.get("KESTREL_PG_PORT", "5465"))
PG_USER = os.environ.get("KESTREL_PG_USER", "lakebase")
PG_PASS = os.environ.get("KESTREL_PG_PASS", "lakebase_local_demo")
PROD_DB = os.environ.get("KESTREL_PROD_DB", "kestrel_prod")
BRANCH_DB = os.environ.get("KESTREL_BRANCH_DB", "kestrel_debug_shp8841")


def pg_uri(dbname: str = PROD_DB) -> str:
    return f"postgresql://{PG_USER}:{PG_PASS}@{PG_HOST}:{PG_PORT}/{dbname}"
