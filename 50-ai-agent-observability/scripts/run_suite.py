"""Run all 18 support requests through Deckhand, with tracing on.
Writes checks/runs.jsonl (one line per request) and logs/deckhand.log (the app log)."""
import json, logging, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from deckhand import telemetry
provider, sinks = telemetry.setup()
from deckhand import agent

ROOT = Path(__file__).resolve().parent.parent
(ROOT / "logs").mkdir(exist_ok=True); (ROOT / "checks").mkdir(exist_ok=True)
logging.basicConfig(filename=ROOT / "logs" / ("deckhand_fixed.log" if os.getenv("DECKHAND_FIXES") == "1" else "deckhand.log"), level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(name)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
reqs = json.loads((ROOT / "data" / "requests.json").read_text())
only = set(sys.argv[1:])
out = ROOT / "checks" / ("runs_fixed.jsonl" if agent.FIXED else "runs.jsonl")
done = set()
if out.exists():
    done = {json.loads(l)["id"] for l in out.read_text().splitlines() if l.strip()}
for r in reqs:
    if (only and r["id"] not in only) or (not only and r["id"] in done):
        continue
    res = agent.answer(r["id"], r["text"], session="suite")
    with out.open("a") as f:
        f.write(json.dumps(res) + "\n")
    print(r["id"], res["steps"], res["latency_ms"], "ms", [t["name"] for t in res["tools"]], "|", res["answer"][:110], flush=True)
provider.force_flush(); provider.shutdown()
print("sinks:", ",".join(sinks))
