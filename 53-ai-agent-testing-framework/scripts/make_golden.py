"""Freeze the reviewed results of the current agent as the golden baseline.
  python scripts/make_golden.py v1"""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
from agentcheck.gate import stats
v = sys.argv[1] if len(sys.argv) > 1 else "v1"
res = json.loads((ROOT / "reports" / f"{v}.json").read_text())
(ROOT / "baseline").mkdir(exist_ok=True)
(ROOT / "baseline" / "golden.json").write_text(json.dumps({"variant": v, "stats": stats(res), "results": res}, indent=1, sort_keys=True))
print("golden baseline:", v, stats(res))
