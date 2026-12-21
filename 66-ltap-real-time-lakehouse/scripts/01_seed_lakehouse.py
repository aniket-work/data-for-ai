"""Step 1: Seed Mariner Harbor Energy's single governed Delta Lake tables."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from mariner.seed import seed_all

if __name__ == "__main__":
    res = seed_all()
    print("[01_seed_lakehouse] Seeded single-copy Delta Lake tables:")
    print(json.dumps(res, indent=2))
