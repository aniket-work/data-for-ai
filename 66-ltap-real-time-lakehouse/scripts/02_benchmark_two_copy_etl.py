"""Step 2: Run Legacy Two-Copy ETL + Separate Serving Cache benchmark."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from mariner.two_copy_etl import run_two_copy_benchmark

if __name__ == "__main__":
    res = run_two_copy_benchmark()
    print("[02_benchmark_two_copy_etl] Legacy Two-Copy ETL results:")
    print(json.dumps(res, indent=2))
