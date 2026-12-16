"""Run every support request in data/tasks.json through the multi-agent team, one trace each."""
import json, logging, os, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from frontdesk import telemetry
provider, sinks = telemetry.setup()
from frontdesk import graph

mode = graph.MODE
(ROOT / "logs").mkdir(exist_ok=True)
logging.basicConfig(filename=ROOT / "logs" / ("frontdesk_%s.log" % mode), level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(name)s %(message)s")
tasks = json.loads((ROOT / "data" / "tasks.json").read_text())
only = sys.argv[1:]
out = ROOT / "checks" / ("runs_%s.jsonl" % mode)
out.parent.mkdir(exist_ok=True)
session = os.getenv("SESSION", "suite-" + mode)
for t in tasks:
    if only and t["id"] not in only:
        continue
    rec = graph.run_task(t, session)
    with out.open("a") as f:
        f.write(json.dumps(rec) + "\n")
    print("%s %-9s hops=%-2d tokens=%-6d %5.1fs %s | %s" % (rec["id"], rec["outcome"], rec["hops"], rec["tokens"], rec["seconds"],
          ">".join(rec["path"])[:80], rec["final"][:110].replace("\n", " ")), flush=True)
provider.force_flush()
print("sinks:", ",".join(sinks))
