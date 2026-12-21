"""Step 3: Run Unified LTAP Single-Copy benchmark (Delta Lake + Real-Time Serving + DuckDB OLAP)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from mariner.ltap_engine import run_ltap_benchmark

if __name__ == "__main__":
    res = run_ltap_benchmark()
    print("[03_benchmark_ltap_unified] Unified LTAP Single-Copy results:")
    print(json.dumps(res, indent=2))
