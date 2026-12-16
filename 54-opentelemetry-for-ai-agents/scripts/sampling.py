"""Head sampling vs tail sampling on our own traces: which interesting traces would you still have?
Head sampling decides at the first span (before anything went wrong). Tail sampling decides after the trace is complete."""
import json
from rich.console import Console
from common import load_spans, traces_for, dur, root, pct, ROOT

C = Console(width=146, highlight=False)


def main():
    spans = load_spans()
    tr = {}
    for run in ("before", "after", "before_r2", "after_r2"):
        for rid, sp in traces_for(run, spans).items():
            if sp:
                tr[(run, rid)] = sp
    walls = [dur(root(v)) for v in tr.values()]
    slow = pct(walls, .9)
    interesting = {k for k, v in tr.items() if any(s["error"] for s in v) or dur(root(v)) >= slow}
    ratio = 0.10
    head = {k for k, v in tr.items() if int(root(v)["trace"][16:], 16) < ratio * 2 ** 64}   # TraceIdRatioBased: low 64 bits of the trace id
    tail = {k for k, v in tr.items() if k in interesting} | head
    C.print(f"{len(tr)} traces; interesting = has an error span or slower than p90 ({slow:.1f} s): {len(interesting)}")
    C.print(f"head sampling 10%:  keeps {len(head):>2} traces, {len(head & interesting)} of {len(interesting)} interesting ones")
    C.print(f"tail sampling (errors + slow + 10%): keeps {len(tail):>2} traces, {len(tail & interesting)} of {len(interesting)} interesting ones")
    (ROOT / "reports").mkdir(exist_ok=True)
    json.dump({"traces": len(tr), "interesting": len(interesting), "slow_s": round(slow, 1), "head_kept": len(head), "head_interesting": len(head & interesting),
               "tail_kept": len(tail), "tail_interesting": len(tail & interesting)}, open(ROOT / "reports" / "sampling.json", "w"), indent=1)
    C.print("[dim]tail sampling needs every span of a trace at the same collector (see collector/tail_sampling.example.yaml)[/]")


if __name__ == "__main__":
    main()
