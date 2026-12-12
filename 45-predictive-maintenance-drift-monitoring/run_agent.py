"""Run one monitoring cycle in the terminal: python run_agent.py [--json out.json]"""
import json, sys
from agent.agent import MonitoringAgent
if __name__ == "__main__":
    ev = []
    def show(e):
        ev.append(e)
        if e["step"] == "done": print(f"[{e['t']:>6}s] done"); return
        print(f"[{e['t']:>6}s] {e['step'].upper():<12} {e.get('title','')}")
        for c in e.get("calls", []): print("           -", c["layer"], c["tool"], "|", c.get("label", ""), "|", c.get("check", c.get("n", "")))
        if e.get("finding"): print("           =>", e["finding"])
        if e.get("text"): print("           =>", e["text"])
    out = MonitoringAgent().run(show)
    if "--json" in sys.argv: json.dump(ev, open(sys.argv[sys.argv.index("--json") + 1], "w"), indent=1, default=str)
