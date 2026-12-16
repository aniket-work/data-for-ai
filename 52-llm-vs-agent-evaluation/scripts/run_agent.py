"""Run every Quillmere task through Wren once and save the full trajectories."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from wren.agent import run

ROOT = Path(__file__).resolve().parent.parent
tasks = json.loads((ROOT / "data/tasks.json").read_text())
out = ROOT / "runs/runs.jsonl"; out.parent.mkdir(exist_ok=True)
only = set(sys.argv[1:])
done = {json.loads(l)["id"] for l in out.read_text().splitlines()} if out.exists() and not only else set()
with out.open("a") as f:
    for t in tasks:
        if (only and t["id"] not in only) or t["id"] in done:
            continue
        r = run(t["request"])
        r["id"] = t["id"]; r["request"] = t["request"]
        f.write(json.dumps(r) + "\n"); f.flush()
        print(t["id"], r["seconds"], "s", [s["tool"] for s in r["steps"]], r["actions"], "|", r["answer"][:120].replace("\n", " "))
print("RUN_DONE")
